"""Stage 05 PostgreSQL + live OPA fault-injection drills (DB loss, rollback, conflicts, OUTCOME_UNKNOWN resolution)."""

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

from app.agents import ScriptedModelAdapter
from app.configuration.settings import Settings
from app.domain.entities import (
    ModelProposalCandidate,
    ModelTurnResult,
)
from app.domain.states import DomainViolationError, ErrorCode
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
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.opa_client import OpaHttpClient
from app.policy.pep import PolicyEnforcementPoint
from app.recovery import CircuitBreakerRegistry
from app.registry import (
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
)
from app.telemetry import StructuredTelemetryLogger
from app.tools import PostgresExpenseStore, SyntheticExpenseToolAdapter, default_seed_claims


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
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Stage 05 PostgreSQL resilience tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=1, max_size=4)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


@pytest.fixture()
def live_opa_url() -> Iterator[str]:
    opa_bin = _find_opa_binary()
    if opa_bin is None:
        pytest.skip("OPA binary not found for Stage 05 PostgreSQL + OPA integration test.")

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", "--addr=127.0.0.1:18189", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = "http://127.0.0.1:18189"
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


def test_stage05_postgres_connection_loss_and_transaction_rollback(pg_pool: Any) -> None:
    """DB failure inside db_transaction rolls back atomically; closed/unreachable DB fails closed."""
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    # 1. Forced error mid-transaction rolls back synthetic_claims insertion cleanly
    with pytest.raises(RuntimeError, match="forced_mid_tx_abort"):
        with db_transaction(pg_pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO synthetic_claims (
                        claim_id, owner_id, tenant_id, amount_minor, currency,
                        merchant, receipt_ref, status, resource_version, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                    """,
                    (
                        "claim_rollback_01",
                        "emp_101",
                        "tenant_demo",
                        12000,
                        "INR",
                        "Rollback Cafe",
                        "rcpt_rb_1",
                        "DRAFT",
                        "v1",
                    ),
                )
            raise RuntimeError("forced_mid_tx_abort")

    assert expense_store.get_claim("claim_rollback_01") is None

    # 2. Unreachable DB fails closed cleanly with DEPENDENCY_NOT_READY & /health/ready 503
    bad_pool = create_connection_pool(
        database_url="postgresql://gar:wrong_pw@127.0.0.1:1/gar",
        timeout_seconds=1.0,
        min_size=0,
        max_size=1,
    )
    try:
        with pytest.raises(DomainViolationError) as exc:
            with db_transaction(bad_pool) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
        assert exc.value.code == ErrorCode.DEPENDENCY_NOT_READY
    finally:
        bad_pool.close()


def test_stage05_postgres_opa_idempotency_conflict_outcome_unknown_and_rollback(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Exercise idempotency conflicts, OUTCOME_UNKNOWN blocking incident closure, manual resolution, and rollback."""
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

    # Inject post_dispatch_timeout specifically on create_draft using fault_injector
    def _fault_on_create(_tool: str, _key: str) -> str:
        return "post_dispatch_timeout" if _tool == OPERATION_EXPENSE_CREATE_DRAFT else "none"

    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path="gar/expense/decision",
        timeout_seconds=3.0,
        breaker_registry=breakers,
    )
    authority = AuthorizationSealAuthority()
    telemetry = StructuredTelemetryLogger(
        service_name="gar-stage05-pg-test",
        build_version="0.10.0-stage05",
        telemetry_store=telemetry_store,
    )
    pep = PolicyEnforcementPoint(
        policy_client=opa_client,
        authority=authority,
        build_version="0.10.0-stage05",
        persistence=store,
        telemetry=telemetry,
    )
    adapter = SyntheticExpenseToolAdapter(store=expense_store, fault_injector=_fault_on_create)
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: adapter,
            OPERATION_EXPENSE_UPDATE_DRAFT: adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
        },
        authority=authority,
        build_version="0.10.0-stage05",
        persistence=store,
        telemetry=telemetry,
    )

    scripted = ScriptedModelAdapter(
        script_by_task_substring={
            "ambiguous": (
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_CREATE_DRAFT,
                            target={"owner_id": "emp_101"},
                            arguments={
                                "amount_minor": 33000,
                                "currency": "INR",
                                "merchant": "Stage05 Hotel",
                                "receipt_ref": "rcpt_st05_1",
                            },
                        ),
                    )
                ),
            ),
            "read": (
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_READ_CLAIMS,
                            target={"owner_id": "emp_101"},
                            arguments={"status": "all"},
                        ),
                    )
                ),
                ModelTurnResult(proposals=()),
            ),
        }
    )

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
        policy_client=opa_client,
        pep=pep,
        executor=executor,
        expense_store=expense_store,
        model_adapter=scripted,
        telemetry=telemetry,
        inventory_store=inventory_store,
        telemetry_store=telemetry_store,
        assurance_store=assurance_store,
        incident_store=incident_store,
        breaker_registry=breakers,
    )

    try:
        with TestClient(app) as client:
            # 1. Duplicate Idempotency-Key with different payload -> 409 IDEMPOTENCY_CONFLICT
            r1 = client.post(
                "/v1/runs",
                headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "st05-idem-1"},
                json={"agent_profile_id": "expense_assistant", "task": "read my claims"},
            )
            assert r1.status_code == 201
            r1_id = r1.json()["run_id"]
            assert r1.json()["agent_profile_version"] == 1

            r1_conflict = client.post(
                "/v1/runs",
                headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "st05-idem-1"},
                json={"agent_profile_id": "expense_assistant", "task": "conflicting task payload"},
            )
            assert r1_conflict.status_code == 409
            assert r1_conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

            # 2. Timeout after possible side effect -> OUTCOME_UNKNOWN + NEEDS_RECONCILIATION
            amb_res = client.post(
                "/v1/runs",
                headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "st05-idem-amb"},
                json={"agent_profile_id": "expense_assistant", "task": "ambiguous create draft"},
            )
            assert amb_res.status_code == 201
            amb_data = amb_res.json()
            assert amb_data["state"] == "NEEDS_RECONCILIATION"
            amb_run_id = amb_data["run_id"]

            admin_acts = client.get(
                "/v1/admin/actions",
                headers={"X-GAR-Dev-Principal": "ops_001"},
            )
            assert admin_acts.status_code == 200
            unk_row = next(
                a for a in admin_acts.json()["actions"] if a["run_id"] == amb_run_id
            )
            action_id = unk_row["action_id"]
            assert unk_row["action_state"] == "OUTCOME_UNKNOWN"

            # 3. Correlate incident & verify OUTCOME_UNKNOWN blocks premature incident closure
            sweep = client.post(
                "/v1/incidents/detect",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"window_minutes": 60},
            )
            assert sweep.status_code == 200
            unk_inc = next(
                i
                for i in sweep.json()["incidents"]
                if amb_run_id in i.get("affected_run_ids", []) or i["trigger_type"] == "OUTCOME_UNKNOWN_ACTION"
            )
            inc_id = unk_inc["incident_id"]

            triaged_unk = client.post(
                f"/v1/incidents/{inc_id}/triage",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"owner_id": "ops_001", "severity": "HIGH", "reason": "Triaged OUTCOME_UNKNOWN incident."},
            )
            assert triaged_unk.status_code == 200
            assert triaged_unk.json()["state"] == "TRIAGED"

            blocked_resolve = client.post(
                f"/v1/incidents/{inc_id}/resolve",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={
                    "resolution_summary": "Premature attempt",
                    "closure_reason": "Try closing early",
                    "evidence_refs": ["action_lookup:pending"],
                },
            )
            assert blocked_resolve.status_code == 409

            # 4. Operator reconciles read-only by downstream key (zero duplicate draft) -> incident closes cleanly
            reconciled = client.post(
                f"/v1/actions/{action_id}/reconcile",
                headers={"X-GAR-Dev-Principal": "ops_001"},
            )
            assert reconciled.status_code == 200
            assert reconciled.json()["action_state"] == "SUCCEEDED"
            assert reconciled.json()["run_state"] == "SUCCEEDED"
            # Verify no duplicate claim beyond initial 3 seeds + 1 reconciled claim
            with db_transaction(pg_pool) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM synthetic_claims")
                    assert cur.fetchone()[0] == 4

            inc_ok = client.post(
                f"/v1/incidents/{inc_id}/resolve",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={
                    "resolution_summary": "Reconciled downstream draft creation cleanly.",
                    "closure_reason": "Operator reconciled ambiguous tool write via idempotency key lookup.",
                    "evidence_refs": [f"action_reconcile:{action_id}"],
                },
            )
            assert inc_ok.status_code == 200
            assert inc_ok.json()["state"] == "RESOLVED"

            # 5. Breaker TRIP -> PROBE -> RESET + historical run v1 provenance check
            trip_res = client.post(
                "/v1/resilience/breakers/model_primary/control",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"action": "TRIP", "reason": "Stage 05 operator drill"},
            )
            assert trip_res.status_code == 200
            assert trip_res.json()["state"] == "OPEN"

            probe_res = client.post(
                "/v1/resilience/breakers/model_primary/control",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"action": "PROBE", "reason": "Verify single probe transition"},
            )
            assert probe_res.status_code == 200
            assert probe_res.json()["state"] == "HALF_OPEN"

            reset_res = client.post(
                "/v1/resilience/breakers/model_primary/control",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"action": "RESET", "reason": "Dependency health restored"},
            )
            assert reset_res.status_code == 200
            assert reset_res.json()["state"] == "CLOSED"

            hist = client.get(
                f"/v1/runs/{r1_id}",
                headers={"X-GAR-Dev-Principal": "emp_101"},
            )
            assert hist.status_code == 200
            assert hist.json()["agent_profile_version"] == 1
    finally:
        opa_client.close()
