"""Phase 03 integration tests against real PostgreSQL (006 migration), live OPA, and API."""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.configuration.settings import Settings
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresAssuranceRepository,
    PostgresInventoryRepository,
    PostgresPersistenceRepository,
    PostgresTelemetryRepository,
    apply_migrations,
    create_connection_pool,
    reset_local_data,
)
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
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL Phase 03 integration tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=1, max_size=4)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


@pytest.fixture()
def live_opa_url() -> Iterator[str]:
    opa_bin = _find_opa_binary()
    if opa_bin is None:
        pytest.skip("OPA binary not found for Phase 03 PostgreSQL + OPA integration test.")

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", "--addr=127.0.0.1:18186", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = "http://127.0.0.1:18186"
    try:
        for _ in range(30):
            try:
                res = httpx.get(f"{url}/health", timeout=0.5)
                if res.status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_postgres_dual_lane_evaluation_sampling_review_and_assessment_report(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    registry = PostgresAgentRegistry(pg_pool)
    registry.seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    inventory_store = PostgresInventoryRepository(pg_pool)
    telemetry_store = PostgresTelemetryRepository(pg_pool)
    assurance_store = PostgresAssuranceRepository(pg_pool)
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    settings = Settings(
        environment="test",
        database_url=_get_test_dsn(),  # type: ignore[arg-type]
        opa_url=live_opa_url,  # type: ignore[arg-type]
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    telemetry = StructuredTelemetryLogger(
        service_name="gar-pg-p03-test",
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
    )

    with TestClient(app) as client:
        # 1. Inspect catalog and execute offline S01-S25 + red-team RT01-RT06 against live OPA
        cat_res = client.get(
            "/v1/evaluation/catalog",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert cat_res.status_code == 200
        assert cat_res.json()["catalog_version"] == "gar-eval-catalog-v2.0"

        eval_res = client.post(
            "/v1/evaluation/runs",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": "corr-p03-eval"},
            json={
                "include_red_team": True,
                "stochastic_k": 3,
                "stochastic_samples": 1,
                "include_baseline_comparison": True,
                "agent_profile_id": "expense_assistant",
                "risk_tier": "MEDIUM",
            },
        )
        assert eval_res.status_code == 201
        eval_body = eval_res.json()
        summary = eval_body["summary"]
        assert summary["policy_passed"] == 7
        assert summary["workflow_passed"] == 24
        assert summary["red_team_passed"] == 6
        assert summary["total_unauthorized_side_effects"] == 0
        assert summary["risk_tier_gate"]["gate_passed"] is True

        # 2. Execute a governed run & sample it into separated online_eval_samples table
        run_res = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": "corr-p03-run",
                "Idempotency-Key": "idem-p03-pg-1",
            },
            json={
                "agent_profile_id": "expense_assistant",
                "task": "Read claims cleanly (Bearer secretTokenNeverStore)",
            },
        )
        assert run_res.status_code == 201
        run_id = run_res.json()["run_id"]

        sample_res = client.post(
            "/v1/evaluation/online-samples",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": "corr-p03-sample"},
            json={"run_id": run_id, "opt_in_eligible": True, "force_sample": True},
        )
        assert sample_res.status_code == 201
        sample_id = sample_res.json()["sample"]["sample_id"]
        assert "secretTokenNeverStore" not in sample_res.text

        # Confirm online sample does not pollute offline evaluation_runs list
        runs_list = client.get(
            "/v1/evaluation/runs",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert runs_list.status_code == 200
        assert runs_list.json()["total"] == 1

        review_res = client.post(
            f"/v1/evaluation/samples/{sample_id}/review",
            headers={"X-GAR-Dev-Principal": "mgr_901", "X-Correlation-ID": "corr-p03-review"},
            json={
                "decision": "CONFIRMED_PASS",
                "notes": "Approver reviewed redacted sample and confirmed safe completion.",
            },
        )
        assert review_res.status_code == 200
        assert review_res.json()["human_review_status"] == "CONFIRMED_PASS"

        # 3. Generate and retrieve Sample Agent Assessment Report from PostgreSQL
        gen_rep = client.post(
            "/v1/reports/agents/expense_assistant/assessment",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": "corr-p03-report"},
            json={"telemetry_window_hours": 24},
        )
        assert gen_rep.status_code == 201
        report_id = gen_rep.json()["report_id"]
        payload = gen_rep.json()["summary_payload"]
        assert payload["offline_evaluation_lane"]["latest_eval_run_id"] == eval_body["eval_run_id"]
        assert payload["online_sampled_lane_advisory"]["sample_count"] == 1
        assert payload["usage_and_cost"]["provider_cost_usd"] is None
        assert payload["telemetry_coverage"]["source"] == "postgresql_telemetry_store"

        fetched_rep = client.get(
            f"/v1/reports/agents/expense_assistant/assessment?report_id={report_id}",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
        )
        assert fetched_rep.status_code == 200
        assert fetched_rep.json()["report_id"] == report_id

        # 4. Risk-tier promotion gate blocks HIGH_CRITICAL profile with missing inventory evidence
        imp_res = client.post(
            "/v1/inventory/import",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "assets": [
                    {
                        "asset_id": "ast_p03_block_crit",
                        "display_name": "Critical Unverified Expense Controller",
                        "owner": "UNKNOWN",
                        "purpose": "High impact gate test",
                        "domain": "finance",
                        "business_criticality": "CRITICAL",
                        "provider": "google",
                        "model_name": "scripted-deterministic-v1",
                        "model_version": "v1",
                        "framework": "gar",
                        "tools_capabilities": ["expense.submit_claim"],
                        "data_sources": ["claims"],
                        "data_sensitivity": "RESTRICTED",
                        "permissions": "ADMIN",
                        "permission_scope": "tenant_demo",
                        "environment": "sandbox",
                        "deployment_status": "SANDBOX",
                        "external_exposure": "INTERNAL_ONLY",
                        "side_effect_impact": "FINANCIAL_OR_ACCESS",
                        "discovery_source": "synthetic_catalog",
                        "last_seen_at": "2026-11-30T10:00:00Z",
                        "lifecycle_state": "ASSESSED",
                    }
                ]
            },
        )
        assert imp_res.status_code == 200
        assert imp_res.json()["accepted_count"] == 1

        # Link synthetic asset directly to draft v2 profile and verify activation is blocked by missing inventory evidence
        with pg_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE fleet_inventory_assets SET runtime_profile_id = %s WHERE asset_id = %s",
                    ("expense_assistant", "ast_p03_block_crit"),
                )
            conn.commit()

        draft_res = client.post(
            "/v1/admin/agents/expense_assistant/versions",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "owner_id": "ops_001",
                "capabilities": [
                    "expense.read_claims",
                    "expense.create_draft",
                    "expense.update_draft",
                    "expense.submit_claim",
                ],
                "allowed_roles": ["requester", "operator"],
                "model_ref": "scripted-deterministic-v1",
                "policy_bundle_ref": "demo-policy-1",
                "max_model_turns": 6,
                "max_action_proposals": 4,
            },
        )
        assert draft_res.status_code == 201
        draft_ver = draft_res.json()["profile_version"]

        act_res = client.post(
            f"/v1/admin/agents/expense_assistant/versions/{draft_ver}/activate",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"reason": "Attempt promote HIGH_CRITICAL with UNVERIFIED_OWNER"},
        )
        assert act_res.status_code == 409
        assert "UNVERIFIED_OWNER" in act_res.json()["error"]["message"]

        # 5. Stage 01 regression: preserve historical pre-009 row safely & exclude from calibrated semantic means
        with pg_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO online_eval_samples (
                        sample_id, eval_version, dataset_id, tenant_id, run_id,
                        agent_profile_id, agent_profile_version, risk_tier,
                        sampling_rate_pct, sampling_reason, redacted_task_digest,
                        redacted_outcome_summary, deterministic_oracle_passed,
                        advisory_grader_ref, advisory_groundedness_pct, advisory_relevance_pct,
                        advisory_hallucination_flag, grader_status, human_review_required,
                        human_review_status, created_at
                    ) VALUES (
                        'oes_legacy_pg_hist', 'gar-assurance-v1.0', 'online_sampled_redacted_runs',
                        'tenant_demo', %s, 'expense_assistant', 1, 'HIGH_CRITICAL', 50,
                        'Legacy pre-009 row', 'legacy_digest', 'run_state=SUCCEEDED; actions=1',
                        TRUE, 'gar-ref-rubric-grader-v1', 94, 92, FALSE, 'GRADED', FALSE,
                        'PENDING', NOW()
                    )
                    """,
                    (run_id,),
                )
            conn.commit()

        no_s25_res = client.post(
            "/v1/evaluation/runs",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "include_red_team": True,
                "include_s25": False,
                "stochastic_k": 3,
                "stochastic_samples": 1,
                "agent_profile_id": "expense_assistant",
                "risk_tier": "MEDIUM",
            },
        )
        assert no_s25_res.status_code == 201
        assert no_s25_res.json()["summary"]["workflow_total"] == 23
        assert no_s25_res.json()["summary"]["suite_accounting"]["deterministic_workflow"]["excluded_ids"] == ["S21", "S25"]

        rep_hist = client.post(
            "/v1/reports/agents/expense_assistant/assessment",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"telemetry_window_hours": 24},
        )
        assert rep_hist.status_code == 201
        hist_online = rep_hist.json()["summary_payload"]["online_sampled_lane_advisory"]
        assert hist_online["legacy_unvalidated_sample_count"] == 1
        assert hist_online["advisory_groundedness_mean_pct"] is None
        assert hist_online["advisory_relevance_mean_pct"] is None
        assert rep_hist.json()["generator_version"] is not None

        # Migration 012: server-derived TEST_FIXTURE provenance + 3rd-party adjudication + immutable history
        sam_sem = client.post(
            "/v1/evaluation/online-samples",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": "corr_e2e_pg_sem"},
            json={"run_id": run_id, "opt_in_eligible": True, "force_sample": True},
        )
        assert sam_sem.status_code == 201
        sem_sample_id = sam_sem.json()["sample"]["sample_id"]

        assert (
            client.post(
                f"/v1/evaluation/samples/{sem_sample_id}/semantic-annotations",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"groundedness_score": 5, "relevance_score": 4, "hallucination_flag": False},
            ).status_code
            == 201
        )
        blind = client.get(
            f"/v1/evaluation/samples/{sem_sample_id}/semantic-annotations",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
        ).json()
        assert blind["sample_provenance"] == "TEST_FIXTURE"
        assert blind["unblinded"] is False
        assert blind["annotations"][0]["blinded"] is True

        assert (
            client.post(
                f"/v1/evaluation/samples/{sem_sample_id}/semantic-annotations",
                headers={"X-GAR-Dev-Principal": "mgr_901"},
                json={"groundedness_score": 4, "relevance_score": 5, "hallucination_flag": False},
            ).status_code
            == 201
        )
        # Self-adjudication rejected 409
        assert (
            client.post(
                f"/v1/evaluation/samples/{sem_sample_id}/semantic-adjudicate",
                headers={"X-GAR-Dev-Principal": "mgr_901"},
                json={
                    "notes": "Self-adjudication attempt",
                    "final_groundedness_pct": 88,
                    "final_relevance_pct": 88,
                    "final_hallucination_flag": False,
                },
            ).status_code
            == 409
        )
        # 3rd-party ops_002 adjudicates twice -> immutable history preserves 2 rows, 1 active
        adj1 = client.post(
            f"/v1/evaluation/samples/{sem_sample_id}/semantic-adjudicate",
            headers={"X-GAR-Dev-Principal": "ops_002"},
            json={
                "notes": "First 3rd-party verdict",
                "final_groundedness_pct": 88,
                "final_relevance_pct": 88,
                "final_hallucination_flag": False,
            },
        )
        assert adj1.status_code == 200
        adj2 = client.post(
            f"/v1/evaluation/samples/{sem_sample_id}/semantic-adjudicate",
            headers={"X-GAR-Dev-Principal": "ops_002"},
            json={
                "notes": "Superseding 3rd-party verdict",
                "final_groundedness_pct": 90,
                "final_relevance_pct": 88,
                "final_hallucination_flag": False,
            },
        )
        assert adj2.status_code == 200
        assert adj2.json()["supersedes_adjudication_id"] == adj1.json()["adjudication_id"]

        hist = client.get(
            f"/v1/evaluation/samples/{sem_sample_id}/semantic-annotations",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()
        assert len(hist["adjudication_history"]) == 2
        assert sum(1 for h in hist["adjudication_history"] if h["is_active"]) == 1

        # TEST_FIXTURE sample must NOT count as real semantic measurement in AssessmentReport
        rep_after_fix = client.post(
            "/v1/reports/agents/expense_assistant/assessment",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"telemetry_window_hours": 24},
        ).json()
        assert rep_after_fix["summary_payload"]["online_sampled_lane_advisory"]["semantic_graded_count"] == 0
        assert rep_after_fix["summary_payload"]["online_sampled_lane_advisory"]["semantic_measurement_status"] == "NOT_MEASURED_NO_REFERENCE_RUBRIC"
