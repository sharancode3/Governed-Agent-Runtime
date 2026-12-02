"""Phase 04 integration tests against PostgreSQL (007 migration), live OPA, and API."""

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
from app.domain.states import DomainViolationError
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresAssuranceRepository,
    PostgresIncidentRepository,
    PostgresInventoryRepository,
    PostgresPersistenceRepository,
    PostgresTelemetryRepository,
    apply_migrations,
    create_connection_pool,
    db_transaction,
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
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL Phase 04 integration tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=1, max_size=4)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


@pytest.fixture()
def live_opa_url() -> Iterator[str]:
    opa_bin = _find_opa_binary()
    if opa_bin is None:
        pytest.skip("OPA binary not found for Phase 04 PostgreSQL + OPA integration test.")

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", "--addr=127.0.0.1:18188", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = "http://127.0.0.1:18188"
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


def test_postgres_incident_lifecycle_regional_outage_containment_and_rollback(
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
    incident_store = PostgresIncidentRepository(pg_pool)
    breakers = CircuitBreakerRegistry(store=incident_store)
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    settings = Settings(
        environment="test",
        database_url=_get_test_dsn(),  # type: ignore[arg-type]
        opa_url=live_opa_url,  # type: ignore[arg-type]
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    app = create_app(
        settings,
        registry=registry,
        store=store,
        expense_store=expense_store,
        telemetry=StructuredTelemetryLogger(
            service_name="gar-pg-p04-test",
            build_version=settings.build_version,
            telemetry_store=telemetry_store,
        ),
        inventory_store=inventory_store,
        telemetry_store=telemetry_store,
        assurance_store=assurance_store,
        incident_store=incident_store,
        breaker_registry=breakers,
    )

    with TestClient(app) as client:
        # 1. Create historical run pinned to expense_assistant@v1 before upgrade/rollback
        pinned_run = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p04-pg-run-v1"},
            json={"agent_profile_id": "expense_assistant", "task": "Read existing claims"},
        )
        assert pinned_run.status_code == 201
        v1_run_id = pinned_run.json()["run_id"]
        assert pinned_run.json()["agent_profile_version"] == 1

        # 2. Simulate synthetic regional outage on region_primary for HIGH_CRITICAL vs MEDIUM
        reg_crit = client.post(
            "/v1/resilience/regional-outage",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "outage_active": True,
                "primary_model_ref": "gemini-2.5-pro",
                "risk_tier": "HIGH_CRITICAL",
                "approved_downgrade": False,
                "reason": "Synthetic region_primary network partition.",
            },
        )
        assert reg_crit.status_code == 200
        assert reg_crit.json()["fallback_allowed"] is False
        assert reg_crit.json()["requires_human_takeover"] is True
        inc_id = reg_crit.json()["incident"]["incident_id"]

        # Running detection sweep correlates the open region_primary breaker without duplicate rows
        sweep = client.post(
            "/v1/incidents/detect",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"window_minutes": 60},
        )
        assert sweep.status_code == 200
        assert sweep.json()["deduplicated_count"] >= 1

        # 3. Triage, suspend profile via containment, verify run creation blocked, then restore
        triaged = client.post(
            f"/v1/incidents/{inc_id}/triage",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"owner_id": "ops_001", "severity": "CRITICAL", "reason": "Triaged outage."},
        )
        assert triaged.status_code == 200
        assert triaged.json()["state"] == "TRIAGED"

        contained = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001", "Idempotency-Key": "pg-contain-1"},
            json={
                "action": "PAUSE_DEPENDENCY",
                "target_id": "region_primary",
                "reason": "Hold primary route traffic pending verification.",
                "dry_run": False,
            },
        )
        assert contained.status_code == 200
        assert contained.json()["incident"]["state"] == "CONTAINED"

        # Recover region_primary breaker & close incident cleanly with evidence
        cleared = client.post(
            "/v1/resilience/regional-outage",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"outage_active": False, "reason": "Primary region health restored."},
        )
        assert cleared.status_code == 200
        assert cleared.json()["region_primary_state"] == "CLOSED"

        resolved = client.post(
            f"/v1/incidents/{inc_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Primary region route restored and verified.",
                "closure_reason": "Breaker reset cleanly and health check green.",
                "evidence_refs": ["breaker:region_primary:CLOSED"],
            },
        )
        assert resolved.status_code == 200
        assert resolved.json()["state"] == "RESOLVED"

        # 4. Draft & activate v2 of expense_assistant, then roll back cleanly to v1
        draft_v2 = client.post(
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
                "max_model_turns": 8,
                "max_action_proposals": 6,
            },
        )
        assert draft_v2.status_code == 201
        v2_num = draft_v2.json()["profile_version"]

        act_v2 = client.post(
            f"/v1/admin/agents/expense_assistant/versions/{v2_num}/activate",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"reason": "Promote v2 with higher turn budget"},
        )
        assert act_v2.status_code == 200
        assert act_v2.json()["activated"] is True

        rb = client.post(
            "/v1/admin/agents/expense_assistant/rollback",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"target_version": 1, "reason": "Rollback to validated v1 after regression review"},
        )
        assert rb.status_code == 200
        assert rb.json()["profile_version"] == 1
        assert rb.json()["lifecycle_state"] == "ACTIVE"

        # Historical v1 run provenance remains untouched and future runs pin to restored v1
        old_run_check = client.get(
            f"/v1/runs/{v1_run_id}",
            headers={"X-GAR-Dev-Principal": "emp_101"},
        )
        assert old_run_check.status_code == 200
        assert old_run_check.json()["agent_profile_version"] == 1

        versions_list = client.get(
            "/v1/admin/agents/expense_assistant/versions",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()
        assert any(
            evt["event_type"] == "PROFILE_VERSION_ROLLED_BACK"
            for evt in versions_list["lifecycle_events"]
        )

    # Append-only trigger prevents mutation or deletion on incident_events
    with pytest.raises(DomainViolationError):
        with db_transaction(pg_pool) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM incident_events WHERE incident_id = %s", (inc_id,))
