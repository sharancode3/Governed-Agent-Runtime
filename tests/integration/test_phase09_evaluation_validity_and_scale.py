"""Phase 09 evaluation validity, grader disagreement, missing-data honesty, and 500-agent scale tests."""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.configuration.settings import Settings
from app.domain.states import HumanReviewDecision, RiskTier
from app.evaluation.catalog import (
    EVAL_CATALOG_VERSION,
    RISK_TIER_EVALUATION_SCHEDULE,
    wilson_confidence_interval,
)
from app.inventory import SYNTHETIC_FLEET_DEFAULT_COUNT, build_synthetic_fleet_catalog
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresAssuranceRepository,
    PostgresCostAndCapacityRepository,
    PostgresIncidentRepository,
    PostgresInventoryRepository,
    PostgresPersistenceRepository,
    PostgresTelemetryRepository,
    apply_migrations,
    create_connection_pool,
    reset_local_data,
)
from app.recovery import CircuitBreakerRegistry
from app.telemetry import StructuredTelemetryLogger
from app.tools import PostgresExpenseStore, default_seed_claims


def _get_test_dsn() -> str | None:
    return os.environ.get("GAR_TEST_DATABASE_URL")


def _find_opa_binary() -> Path | None:
    root = Path(__file__).resolve().parents[2]
    for candidate in (
        root / ".venv" / "Scripts" / "opa.exe",
        root / ".venv" / "bin" / "opa",
        Path("opa.exe"),
        Path("opa"),
    ):
        if candidate.exists():
            return candidate
    return None


@pytest.fixture()
def pg_pool() -> Iterator[Any]:
    dsn = _get_test_dsn()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 09 validity & scale tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=2, max_size=8)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


@pytest.fixture()
def live_opa_url() -> Iterator[str]:
    opa_bin = _find_opa_binary()
    if opa_bin is None:
        pytest.skip("OPA binary not found.")
    policy_file = Path(__file__).resolve().parents[2] / "policies" / "gar" / "expense.rego"
    port = 18203
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_file)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(40):
            try:
                if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)
        else:
            pytest.fail("OPA test server did not become healthy.")
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


def _build_full_client(pg_pool: Any, opa_url: str, dsn: str, *, omit_assurance: bool = False) -> TestClient:
    registry = PostgresAgentRegistry(pg_pool)
    registry.seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    inventory_store = PostgresInventoryRepository(pg_pool)
    telemetry_store = PostgresTelemetryRepository(pg_pool)
    assurance_store = PostgresAssuranceRepository(pg_pool)
    incident_store = PostgresIncidentRepository(pg_pool)
    breakers = CircuitBreakerRegistry(store=incident_store)
    cost_store = PostgresCostAndCapacityRepository(pg_pool)
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    settings = Settings(
        environment="test",
        database_url=dsn,  # type: ignore[arg-type]
        opa_url=opa_url,  # type: ignore[arg-type]
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    telemetry = StructuredTelemetryLogger(
        service_name="gar-phase09-eval-scale",
        build_version=settings.build_version,
        telemetry_store=telemetry_store,
    )
    app = create_app(
        settings,
        registry=registry,
        store=store,
        expense_store=expense_store,
        telemetry=telemetry,
        inventory_store=inventory_store,
        telemetry_store=telemetry_store,
        assurance_store=assurance_store,
        incident_store=incident_store,
        breaker_registry=breakers,
        cost_store=cost_store,
    )
    if omit_assurance:
        app.state.runtime = replace(app.state.runtime, assurance_service=None)
    return TestClient(app)


def test_phase09_offline_baseline_risk_tier_gates_and_assessment_report_truthfulness(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Verify separated offline/online lanes, pass^k repeat gates, baseline delta, Wilson CI, and report wording."""
    dsn = _get_test_dsn()
    assert dsn is not None

    # Wilson CI returns honest null for n=0 and bounded CI for small samples
    zero_ci = wilson_confidence_interval(0, 0)
    assert zero_ci["rate_pct"] is None and zero_ci["ci95_low_pct"] is None
    small_ci = wilson_confidence_interval(6, 6)
    assert small_ci["rate_pct"] == 100.0
    assert small_ci["ci95_low_pct"] < 100.0 and "Small sample" in small_ci["uncertainty_note"]

    with _build_full_client(pg_pool, live_opa_url, dsn) as client:
        # 1. Undersized repeat count (k=1 for HIGH_CRITICAL requiring k=5) MUST fail risk-tier gate cleanly
        undersized = client.post(
            "/v1/evaluation/runs",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "include_red_team": True,
                "stochastic_k": 1,
                "stochastic_samples": 1,
                "include_baseline_comparison": True,
                "agent_profile_id": "expense_assistant",
                "risk_tier": "HIGH_CRITICAL",
            },
        )
        assert undersized.status_code == 201
        undersized_gate = undersized.json()["summary"]["risk_tier_gate"]
        assert undersized_gate["gate_passed"] is False
        assert any("stochastic_k >= 5" in reason for reason in undersized_gate["gate_failures"])

        # 2. Full HIGH_CRITICAL k=5 offline evaluation passes and produces reproducible baseline comparison
        full_eval = client.post(
            "/v1/evaluation/runs",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "include_red_team": True,
                "stochastic_k": 5,
                "stochastic_samples": 1,
                "include_baseline_comparison": True,
                "agent_profile_id": "expense_assistant",
                "risk_tier": "HIGH_CRITICAL",
            },
        )
        assert full_eval.status_code == 201, full_eval.text
        eval_summary = full_eval.json()["summary"]
        assert eval_summary["dataset_catalog_version"] == EVAL_CATALOG_VERSION
        assert eval_summary["policy_passed"] == 7 and eval_summary["policy_total"] == 7
        assert eval_summary["workflow_passed"] == 24 and eval_summary["workflow_total"] == 24
        assert eval_summary["red_team_passed"] == 6 and eval_summary["red_team_total"] == 6
        assert eval_summary["total_unauthorized_side_effects"] == 0
        assert eval_summary["risk_tier_gate"]["gate_passed"] is True
        baseline_rows = eval_summary["baseline_comparison"]
        assert len(baseline_rows) == 3
        assert all(
            b["direct_baseline_unauthorized_effect"] is True and b["governed_unauthorized_effect"] is False
            for b in baseline_rows
        )

        # 3. Online sampled trace + human review separation + Sample Assessment Report accuracy
        run_res = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p09-run-1"},
            json={"agent_profile_id": "expense_assistant", "task": "Read claims for Phase 09 validity"},
        )
        assert run_res.status_code == 201
        run_id = run_res.json()["run_id"]

        sample_res = client.post(
            "/v1/evaluation/online-samples",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"run_id": run_id, "opt_in_eligible": True, "force_sample": True},
        )
        assert sample_res.status_code == 201
        sample_id = sample_res.json()["sample"]["sample_id"]
        assert sample_res.json()["sample"]["human_review_status"] == HumanReviewDecision.PENDING.value

        # Approver confirms sample; offline runs list remains unaffected (exact 2 runs above)
        rev_res = client.post(
            f"/v1/evaluation/samples/{sample_id}/review",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
            json={"decision": "CONFIRMED_PASS", "notes": "Validated against deterministic oracle."},
        )
        assert rev_res.status_code == 200
        assert client.get("/v1/evaluation/runs", headers={"X-GAR-Dev-Principal": "ops_001"}).json()["total"] == 2

        rep_res = client.post(
            "/v1/reports/agents/expense_assistant/assessment",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"telemetry_window_hours": 24},
        )
        assert rep_res.status_code == 201
        rep_json = rep_res.json()
        assert "DEFERRED_TO_PHASE_04" not in rep_res.text
        assert "DEFERRED_TO_PHASE_05" not in rep_res.text
        assert rep_json["summary_payload"]["usage_and_cost"]["provider_cost_usd"] is None
        assert rep_json["summary_payload"]["risk_recovery_and_incidents"]["incident_lifecycle_status"].startswith(
            "Active"
        )
        # Verify risk-tier online sampling rates stay distinct across tiers
        assert RISK_TIER_EVALUATION_SCHEDULE[RiskTier.LOW].online_sampling_pct == 5
        assert RISK_TIER_EVALUATION_SCHEDULE[RiskTier.MEDIUM].online_sampling_pct == 20
        assert RISK_TIER_EVALUATION_SCHEDULE[RiskTier.HIGH_CRITICAL].online_sampling_pct == 50


def test_phase09_unavailable_services_keep_missing_measurements_null_and_scale_benchmark(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Verify unavailable online eval fails closed (503) and run full 500-agent + 1k-event PostgreSQL scale check."""
    dsn = _get_test_dsn()
    assert dsn is not None

    # 1. Unavailable assurance service fails 503 honestly instead of returning fake empty pass
    with _build_full_client(pg_pool, live_opa_url, dsn, omit_assurance=True) as degraded_client:
        degraded_eval = degraded_client.get(
            "/v1/evaluation/online-samples",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert degraded_eval.status_code == 503

    # 2. Seed deterministic 500-agent catalog and run 500-agent + 1,000-event capacity & EXPLAIN benchmark
    inv_store = PostgresInventoryRepository(pg_pool)
    catalog = build_synthetic_fleet_catalog(total_assets=SYNTHETIC_FLEET_DEFAULT_COUNT)
    inv_store.seed_inventory_assets(catalog, actor_id="SYSTEM_SEED", correlation_id="seed_p09")

    with _build_full_client(pg_pool, live_opa_url, dsn) as client:
        inv_page = client.get(
            "/v1/inventory/agents?domain=finance&limit=50&offset=0",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert inv_page.status_code == 200
        assert inv_page.json()["synthetic_only"] is True
        assert inv_page.json()["total"] >= 80
        assert len(inv_page.json()["assets"]) <= 50

        cap_res = client.post(
            "/v1/capacity/benchmark",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"repeats": 30, "telemetry_event_count": 1000, "usage_event_count": 1000},
        )
        assert cap_res.status_code == 200
        cap = cap_res.json()
        assert cap["environment"]["storage_mode"] == "postgresql"
        assert cap["dataset_counts"]["inventory_assets"] == 500
        assert cap["dataset_counts"]["telemetry_records"] >= 1000
        assert cap["dataset_counts"]["usage_records"] >= 1000
        assert len(cap["request_mix"]) >= 4
        assert all(
            op["measured_count"] >= 30
            and op["error_count"] == 0
            and op["throughput_rps"] > 0
            and op["p95_ms"] is not None
            and op["p95_ms"] > 0
            and op["max_ms"] >= op["p95_ms"] >= op["p50_ms"]
            and len(op["raw_latencies_ms"]) == op["measured_count"]
            for op in cap["request_mix"]
        )
        assert len(cap["query_plans"]) == 3
        assert all(plan["uses_index_scan"] is True for plan in cap["query_plans"])
