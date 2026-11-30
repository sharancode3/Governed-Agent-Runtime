"""End-to-end Phase 5 API integration tests against real PostgreSQL and live OPA server."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.application import SharedRuntimeService
from app.configuration.settings import Settings
from app.domain.entities import (
    Action,
    AuditEvent,
    CanonicalAction,
    ModelProposalCandidate,
    PrincipalContext,
)
from app.domain.states import ActionState, ApprovalState, ErrorCode, RunState
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    apply_migrations,
    check_database_ready,
    create_connection_pool,
    db_transaction,
    reset_local_data,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.opa_client import OpaHttpClient
from app.policy.pep import PolicyEnforcementPoint
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
)
from app.tools import PostgresExpenseStore, SyntheticExpenseToolAdapter

NOW = datetime(2026, 11, 29, 3, 0, tzinfo=timezone.utc)
EMP_101 = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_demo_fixture",
)

_PgApiEnv = tuple[
    TestClient,
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    PostgresExpenseStore,
    PolicyEnforcementPoint,
    ActionExecutor,
    str,
]


class _IntSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _pg_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL Phase 5 integration tests.")
    return dsn


@pytest.fixture(scope="module")
def live_opa_url() -> Iterator[str]:
    """Start real OPA v1.4.2 server with Phase 3 expense policy bundle."""
    venv_opa = Path(sys.executable).parent / "opa.exe"
    opa_bin = str(venv_opa) if venv_opa.exists() else shutil.which("opa")
    if opa_bin is None:
        pytest.skip("OPA binary not installed on host")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [opa_bin, "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        yield base_url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.fixture()
def pg_api_env(live_opa_url: str) -> Iterator[_PgApiEnv]:
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path="gar/expense/decision",
        timeout_seconds=2.0,
    )
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        expense_store = PostgresExpenseStore(pool)
        expense_store.seed_claims()

        authority = AuthorizationSealAuthority()
        pep = PolicyEnforcementPoint(
            policy_client=opa_client,
            authority=authority,
            build_version="0.10.0-phase5-int",
            persistence=repo,
        )
        adapter = SyntheticExpenseToolAdapter(store=expense_store)
        executor = ActionExecutor(
            adapters={
                OPERATION_EXPENSE_READ_CLAIMS: adapter,
                OPERATION_EXPENSE_CREATE_DRAFT: adapter,
                OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
            },
            authority=authority,
            build_version="0.10.0-phase5-int",
            persistence=repo,
        )
        settings = _IntSettings(
            environment="test",
            build_version="0.10.0-phase5-int",
            database_url=SecretStr(dsn),
            opa_url=live_opa_url,  # type: ignore[arg-type]
        )
        app = create_app(
            settings,
            registry=registry,
            store=repo,
            pep=pep,
            executor=executor,
            expense_store=expense_store,
            readiness_checker=lambda: (
                check_database_ready(pool, timeout_seconds=1.0),
                opa_client.check_health(),
            ),
        )
        with TestClient(app) as client:
            yield client, registry, repo, expense_store, pep, executor, dsn
    finally:
        opa_client.close()
        pool.close()


def _create_pending_submit_via_pep(
    *,
    client: TestClient,
    registry: PostgresAgentRegistry,
    repo: PostgresPersistenceRepository,
    pep: PolicyEnforcementPoint,
    idem_key: str,
) -> tuple[str, str, str]:
    create_res = client.post(
        "/v1/runs",
        json={
            "task": "Submit synthetic expense claim_demo_001",
            "agent_profile_id": ASSISTANT_PROFILE_ID,
        },
        headers={
            "Authorization": "Bearer gar-demo-token-emp101",
            "Idempotency-Key": idem_key,
        },
    )
    assert create_res.status_code == 201
    run_id = create_res.json()["run_id"]
    run = repo.get_run(run_id)
    assert run is not None
    runtime_svc = SharedRuntimeService(
        registry=registry,
        build_version="0.10.0-phase5-int",
        pep=pep,
        persistence=repo,
    )
    submission = runtime_svc.evaluate_proposal(
        run=run,
        principal=EMP_101,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
            target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
            arguments={"amount_minor": 45000, "currency": "INR"},
            resource_version="v1",
        ),
        idempotency_key=f"act_{idem_key}",
    )
    assert submission.action.state == ActionState.PENDING_APPROVAL
    assert submission.outcome.approval is not None
    return run_id, submission.action.action_id, submission.outcome.approval.approval_id


def test_health_ready_live_dependencies_and_run_idempotency_redaction(
    pg_api_env: _PgApiEnv,
) -> None:
    """Live Postgres + OPA report ready; runs enforce idempotency, ownership, and event redaction."""
    client, _, repo, _, _, _, dsn = pg_api_env

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["dependencies"] == {"postgres": "ready", "opa": "ready"}
    assert dsn not in ready.text

    # Create run with client_request_id distinct from Idempotency-Key
    r1 = client.post(
        "/v1/runs",
        json={
            "task": "Review my pending claims",
            "agent_profile_id": "expense_assistant",
            "client_request_id": "cli_req_01",
        },
        headers={
            "Authorization": "Bearer gar-demo-token-emp101",
            "Idempotency-Key": "idem_create_1",
        },
    )
    assert r1.status_code == 201
    data1 = r1.json()
    assert data1["agent_profile_id"] == "expense_assistant"
    assert data1["agent_profile_version"] == 1
    assert data1["policy_version"] == "demo-policy-1"
    run_id = data1["run_id"]

    # Replay with different correlation ID still replays existing run_id cleanly
    r2 = client.post(
        "/v1/runs",
        json={
            "task": "Review my pending claims",
            "agent_profile_id": "expense_assistant",
            "client_request_id": "cli_req_02",
        },
        headers={
            "Authorization": "Bearer gar-demo-token-emp101",
            "Idempotency-Key": "idem_create_1",
            "X-Correlation-ID": "corr_retry_99",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["run_id"] == run_id

    # Same Idempotency-Key with different task fails 409 IDEMPOTENCY_CONFLICT
    r_conflict = client.post(
        "/v1/runs",
        json={"task": "Different task payload", "agent_profile_id": "expense_assistant"},
        headers={
            "Authorization": "Bearer gar-demo-token-emp101",
            "Idempotency-Key": "idem_create_1",
        },
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    # Cross-user access denied
    assert (
        client.get(
            f"/v1/runs/{run_id}",
            headers={"Authorization": "Bearer gar-demo-token-emp202"},
        ).status_code
        == 403
    )

    # Inject sensitive audit field and confirm API redacts it
    repo.append_audit_event(
        AuditEvent(
            event_id=f"evt_{uuid4().hex[:12]}",
            run_id=run_id,
            event_type="DIAGNOSTIC_NOTE",
            actor_type="system",
            actor_id="SYSTEM",
            timestamp=datetime.now(timezone.utc),
            correlation_id="cli_req_01",
            build_version="0.10.0-phase5-int",
            details={
                "api_key": "top-secret-key-999",
                "note": f"connected to {dsn}",
            },
        )
    )
    events_res = client.get(
        f"/v1/runs/{run_id}/events",
        headers={"Authorization": "Bearer gar-demo-token-ops001"},
    )
    assert events_res.status_code == 200
    assert "top-secret-key-999" not in events_res.text
    assert "gar_local_test_pw" not in events_res.text
    assert "[REDACTED]" in events_res.text


def test_full_approval_approve_revalidate_dispatch_and_replay_protection(
    pg_api_env: _PgApiEnv,
) -> None:
    """Pending approval survives across reads, blocks requester, approves once, and dispatches cleanly."""
    client, registry, repo, store, pep, _, _ = pg_api_env
    run_id, action_id, apr_id = _create_pending_submit_via_pep(
        client=client,
        registry=registry,
        repo=repo,
        pep=pep,
        idem_key="apr_flow_1",
    )

    # Non-approver / self-requester cannot list or decide
    assert (
        client.get(
            "/v1/approvals", headers={"Authorization": "Bearer gar-demo-token-emp101"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/approvals/{apr_id}/decision",
            json={"decision": "APPROVE"},
            headers={"Authorization": "Bearer gar-demo-token-emp101"},
        ).status_code
        == 403
    )

    # Approver lists and inspects exact normalized details
    list_res = client.get(
        "/v1/approvals", headers={"Authorization": "Bearer gar-demo-token-mgr901"}
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    item = list_res.json()["approvals"][0]
    assert item["approval_id"] == apr_id
    assert item["tool"] == OPERATION_EXPENSE_SUBMIT_CLAIM
    assert item["arguments"] == {"amount_minor": 45000, "currency": "INR"}

    detail_res = client.get(
        f"/v1/approvals/{apr_id}",
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert detail_res.status_code == 200
    assert detail_res.json()["action_digest"] == item["action_digest"]

    # First APPROVE revalidates against live OPA + Postgres and submits once
    approve_res = client.post(
        f"/v1/approvals/{apr_id}/decision",
        json={"decision": "APPROVE", "comment": "Looks good"},
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json() == {
        "approval_id": apr_id,
        "approval_state": "APPROVED",
        "run_id": run_id,
        "action_state": "SUCCEEDED",
        "replayed": False,
    }

    claim = store.get_claim("claim_demo_001")
    assert claim is not None
    assert claim.status == "SUBMITTED"
    assert claim.resource_version == "v2"
    act = repo.get_action(action_id)
    assert act is not None and act.attempt_count == 1
    run_read = client.get(
        f"/v1/runs/{run_id}",
        headers={"Authorization": "Bearer gar-demo-token-emp101"},
    )
    assert run_read.status_code == 200
    assert run_read.json()["state"] == "SUCCEEDED"

    # Identical retry is idempotent and does NOT execute a second time
    replay_res = client.post(
        f"/v1/approvals/{apr_id}/decision",
        json={"decision": "APPROVE"},
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert replay_res.status_code == 200
    assert replay_res.json()["replayed"] is True
    act_after = repo.get_action(action_id)
    assert act_after is not None and act_after.attempt_count == 1

    # Conflicting REJECT or second approver fails 409 CONFLICT
    conflict_res = client.post(
        f"/v1/approvals/{apr_id}/decision",
        json={"decision": "REJECT"},
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert conflict_res.status_code == 409
    assert conflict_res.json()["error"]["code"] == "CONFLICT"

    other_actor_res = client.post(
        f"/v1/approvals/{apr_id}/decision",
        json={"decision": "APPROVE"},
        headers={"Authorization": "Bearer gar-demo-token-ops001"},
    )
    assert other_actor_res.status_code == 409


def test_concurrent_approval_decisions_execute_at_most_once(pg_api_env: _PgApiEnv) -> None:
    """Simultaneous approval POSTs serialize in Postgres FOR UPDATE so dispatch happens once."""
    client, registry, repo, store, pep, _, _ = pg_api_env
    _, action_id, apr_id = _create_pending_submit_via_pep(
        client=client,
        registry=registry,
        repo=repo,
        pep=pep,
        idem_key="concurrent_apr_1",
    )

    tokens = [
        "gar-demo-token-mgr901",
        "gar-demo-token-ops001",
        "gar-demo-token-mgr901",
        "gar-demo-token-ops001",
    ]

    def _submit_decision(tok: str) -> tuple[int, dict[str, object]]:
        res = client.post(
            f"/v1/approvals/{apr_id}/decision",
            json={"decision": "APPROVE"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        return res.status_code, res.json()

    with ThreadPoolExecutor(max_workers=4) as pool_exec:
        results = list(pool_exec.map(_submit_decision, tokens))

    non_replayed_dispatches = [
        body for code, body in results if code == 200 and body.get("replayed") is False
    ]
    assert len(non_replayed_dispatches) == 1
    act = repo.get_action(action_id)
    assert act is not None and act.attempt_count == 1
    claim = store.get_claim("claim_demo_001")
    assert claim is not None and claim.status == "SUBMITTED"


def test_rejection_cancellation_and_inflight_cancel_blocking(pg_api_env: _PgApiEnv) -> None:
    """Reject and cancel invalidate approval with zero side effect; EXECUTING blocks direct cancel."""
    client, registry, repo, store, pep, _, _ = pg_api_env

    # 1. Human rejection -> DENIED, claim stays DRAFT
    run1, act1, apr1 = _create_pending_submit_via_pep(
        client=client, registry=registry, repo=repo, pep=pep, idem_key="reject_1"
    )
    rej = client.post(
        f"/v1/approvals/{apr1}/decision",
        json={"decision": "REJECT", "comment": "Missing hotel folio"},
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert rej.status_code == 200
    assert rej.json()["approval_state"] == "REJECTED"
    assert rej.json()["action_state"] == "DENIED"
    r1_db = repo.get_run(run1)
    a1_db = repo.get_action(act1)
    c1 = store.get_claim("claim_demo_001")
    assert r1_db is not None and r1_db.state == RunState.DENIED
    assert a1_db is not None and a1_db.attempt_count == 0
    assert c1 is not None and c1.status == "DRAFT"

    # 2. Cancel WAITING_FOR_APPROVAL run -> CANCELLED + invalidates pending approval
    run2, _, apr2 = _create_pending_submit_via_pep(
        client=client, registry=registry, repo=repo, pep=pep, idem_key="cancel_wait_2"
    )
    can2 = client.post(
        f"/v1/runs/{run2}/cancel",
        json={"reason": "No longer needed"},
        headers={"Authorization": "Bearer gar-demo-token-emp101"},
    )
    assert can2.status_code == 200
    assert can2.json()["state"] == "CANCELLED"
    assert can2.json()["pending_approval_invalidated"] is True
    apr2_db = repo.get_approval(apr2)
    c2 = store.get_claim("claim_demo_001")
    assert apr2_db is not None and apr2_db.status == ApprovalState.INVALIDATED
    assert c2 is not None and c2.status == "DRAFT"

    # 3. Cancel run with EXECUTING action -> 409 CONFLICT
    r3_res = client.post(
        "/v1/runs",
        json={"task": "In-flight action", "agent_profile_id": ASSISTANT_PROFILE_ID},
        headers={"Authorization": "Bearer gar-demo-token-emp101", "Idempotency-Key": "inflight_3"},
    )
    run3_id = r3_res.json()["run_id"]
    now = datetime.now(timezone.utc)
    inflight_action = Action(
        action_id="act_inflight_3",
        run_id=run3_id,
        canonical_action=CanonicalAction(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={
                "amount_minor": 1000,
                "currency": "INR",
                "merchant": "Cab",
                "receipt_ref": "r",
            },
        ),
        action_digest="dig_inflight",
        idempotency_key="idem_inflight_3",
        created_at=now,
        updated_at=now,
        state=ActionState.EXECUTING,
    )
    repo.save_action(inflight_action)
    can3 = client.post(
        f"/v1/runs/{run3_id}/cancel",
        headers={"Authorization": "Bearer gar-demo-token-emp101"},
    )
    assert can3.status_code == 409
    assert can3.json()["error"]["code"] == "CONFLICT"


def test_revalidation_blocks_expired_resource_changed_and_opa_unavailable(
    pg_api_env: _PgApiEnv,
) -> None:
    """Expired approval, changed resource_version, and OPA outage all block execution."""
    client, registry, repo, store, pep, _, dsn = pg_api_env

    # 1. Expired approval (keep expires_at > created_at to preserve entity invariant)
    run1, act1, apr1 = _create_pending_submit_via_pep(
        client=client, registry=registry, repo=repo, pep=pep, idem_key="exp_1"
    )
    past_created = datetime.now(timezone.utc) - timedelta(minutes=20)
    past_expires = datetime.now(timezone.utc) - timedelta(minutes=1)
    with db_transaction(repo._pool) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE approvals SET created_at = %s, expires_at = %s WHERE approval_id = %s",
                (past_created, past_expires, apr1),
            )
    exp_res = client.post(
        f"/v1/approvals/{apr1}/decision",
        json={"decision": "APPROVE"},
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert exp_res.status_code == 409
    assert exp_res.json()["error"]["code"] == "APPROVAL_EXPIRED"
    apr1_db = repo.get_approval(apr1)
    act1_db = repo.get_action(act1)
    run1_db = repo.get_run(run1)
    assert apr1_db is not None and apr1_db.status == ApprovalState.EXPIRED
    assert act1_db is not None and act1_db.state == ActionState.EXPIRED
    assert run1_db is not None and run1_db.failure_code == ErrorCode.APPROVAL_EXPIRED

    # 2. Target resource version mutated between approval request and approval decision
    _, act2, apr2 = _create_pending_submit_via_pep(
        client=client, registry=registry, repo=repo, pep=pep, idem_key="ver_mismatch_2"
    )
    store.update_draft(
        requester_id="emp_101",
        tenant_id="tenant_demo",
        claim_id="claim_demo_001",
        owner_id="emp_101",
        amount_minor=46000,
        currency="INR",
        merchant="Updated Merchant",
        receipt_ref="rec_updated",
        downstream_idempotency_key="dk_bump_version",
    )
    mismatch_res = client.post(
        f"/v1/approvals/{apr2}/decision",
        json={"decision": "APPROVE"},
        headers={"Authorization": "Bearer gar-demo-token-mgr901"},
    )
    assert mismatch_res.status_code == 409
    assert mismatch_res.json()["error"]["code"] == "APPROVAL_MISMATCH"
    apr2_db = repo.get_approval(apr2)
    act2_db = repo.get_action(act2)
    c2 = store.get_claim("claim_demo_001")
    assert apr2_db is not None and apr2_db.status == ApprovalState.INVALIDATED
    assert act2_db is not None and act2_db.attempt_count == 0
    assert c2 is not None and c2.status == "DRAFT"

    # 3. OPA unavailable during post-approval revalidation fails closed (503, Run FAILED, no dispatch)
    reset_local_data(repo._pool)
    registry.seed_profiles()
    seed_fixture_principals(repo)
    store.seed_claims()

    run3, act3, apr3 = _create_pending_submit_via_pep(
        client=client, registry=registry, repo=repo, pep=pep, idem_key="opa_down_3"
    )
    down_opa = OpaHttpClient(opa_url="http://127.0.0.1:59997", timeout_seconds=0.3)
    down_app = create_app(
        _IntSettings(environment="test", database_url=SecretStr(dsn)),
        registry=registry,
        store=repo,
        policy_client=down_opa,
        expense_store=store,
        readiness_checker=lambda: (True, False),
    )
    try:
        with TestClient(down_app) as down_client:
            assert down_client.get("/health/ready").status_code == 503
            res_down = down_client.post(
                f"/v1/approvals/{apr3}/decision",
                json={"decision": "APPROVE"},
                headers={"Authorization": "Bearer gar-demo-token-mgr901"},
            )
            assert res_down.status_code == 503
            assert res_down.json()["error"]["code"] == "POLICY_UNAVAILABLE"
            act3_db = repo.get_action(act3)
            run3_db = repo.get_run(run3)
            c3 = store.get_claim("claim_demo_001")
            assert act3_db is not None and act3_db.state == ActionState.FAILED
            assert act3_db.attempt_count == 0
            assert run3_db is not None and run3_db.state == RunState.FAILED
            assert c3 is not None and c3.status == "DRAFT"
    finally:
        down_opa.close()


def test_postgres_list_runs_scoping_filters_and_pagination(pg_api_env: _PgApiEnv) -> None:
    """PostgreSQL GET /v1/runs enforces owner/operator scoping, deterministic ordering, filters, and bounds."""
    client, _registry, _repo, _store, _pep, _executor, _dsn = pg_api_env
    emp101_hdr = {"Authorization": "Bearer gar-demo-token-emp101"}
    emp202_hdr = {"Authorization": "Bearer gar-demo-token-emp202"}
    ops_hdr = {"Authorization": "Bearer gar-demo-token-ops001"}

    created_101: list[str] = []
    for idx, (profile_id, task) in enumerate(
        (
            ("expense_reader", "PG list read 1"),
            ("expense_assistant", "PG list draft 2"),
            ("expense_reader", "PG list read 3"),
        )
    ):
        res = client.post(
            "/v1/runs",
            json={"task": task, "agent_profile_id": profile_id},
            headers={**emp101_hdr, "Idempotency-Key": f"pg-list-101-{idx}"},
        )
        assert res.status_code == 201
        created_101.append(res.json()["run_id"])

    res_202 = client.post(
        "/v1/runs",
        json={"task": "PG list emp202 isolated run", "agent_profile_id": "expense_reader"},
        headers={**emp202_hdr, "Idempotency-Key": "pg-list-202-0"},
    )
    assert res_202.status_code == 201
    run_202 = res_202.json()["run_id"]

    # Requester emp_101 sees strictly its 3 runs paginated deterministically newest-first.
    p1 = client.get("/v1/runs?limit=2&offset=0", headers=emp101_hdr)
    p2 = client.get("/v1/runs?limit=2&offset=2", headers=emp101_hdr)
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["total"] == 3 and p2.json()["total"] == 3
    returned_ids = [r["run_id"] for r in p1.json()["runs"]] + [r["run_id"] for r in p2.json()["runs"]]
    assert returned_ids == list(reversed(created_101))
    assert run_202 not in returned_ids

    # Requester emp_202 cannot inspect or filter emp_101's runs.
    r202_list = client.get("/v1/runs", headers=emp202_hdr)
    assert r202_list.status_code == 200
    assert [r["run_id"] for r in r202_list.json()["runs"]] == [run_202]
    assert client.get("/v1/runs?requester_principal_id=emp_101", headers=emp202_hdr).status_code == 403

    # Operator sees all 4 same-tenant runs and can filter by profile, state, and requester_principal_id.
    ops_all = client.get("/v1/runs", headers=ops_hdr)
    assert ops_all.status_code == 200
    assert ops_all.json()["total"] == 4

    ops_filtered = client.get(
        "/v1/runs?agent_profile_id=expense_reader&requester_principal_id=emp_101&state=RUNNING",
        headers=ops_hdr,
    )
    assert ops_filtered.status_code == 200
    assert ops_filtered.json()["total"] == 2
    assert all(r["agent_profile_id"] == "expense_reader" for r in ops_filtered.json()["runs"])

    # Invalid bounds / time ranges rejected 422 cleanly.
    assert client.get("/v1/runs?limit=500", headers=emp101_hdr).status_code == 422
    assert (
        client.get(
            "/v1/runs?created_after=2027-01-01T00:00:00Z&created_before=2026-01-01T00:00:00Z",
            headers=emp101_hdr,
        ).status_code
        == 422
    )
