"""Phase 6 API contract and security integration tests against FastAPI + PostgreSQL + live OPA."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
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
    Run,
    RunBudget,
    ToolExecution,
)
from app.domain.states import (
    ActionState,
    ApprovalState,
    ErrorCode,
    RunState,
    ToolResultClass,
)
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    apply_migrations,
    check_database_ready,
    create_connection_pool,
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
    OPERATION_EXPENSE_UPDATE_DRAFT,
    READER_PROFILE_ID,
)
from app.tools import FaultMode, PostgresExpenseStore, SyntheticExpenseToolAdapter

EMP_101 = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_demo_fixture",
)


class _Phase6Settings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _pg_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 6 PostgreSQL + OPA integration tests.")
    return dsn


def _assert_safe_error_envelope(response: httpx.Response, expected_status: int, expected_code: str) -> None:
    assert response.status_code == expected_status
    body = response.json()
    assert set(body.keys()) == {"error"}
    err = body["error"]
    assert err["code"] == expected_code
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["correlation_id"], str) and err["correlation_id"]
    raw_text = response.text
    for leaked in (
        "Traceback (most recent call last)",
        "SELECT ",
        "INSERT INTO",
        "UPDATE ",
        "postgresql://",
        "postgresql+psycopg://",
        "gar-demo-token-",
        "AIza",
    ):
        assert leaked not in raw_text


@pytest.fixture(scope="module")
def live_opa_url() -> Iterator[str]:
    """Start live OPA server with the repository expense Rego bundle."""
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


def _build_env(
    *,
    dsn: str,
    live_opa_url: str,
    fault_mode: FaultMode = "none",
    allow_dev_identity_fixture: bool = True,
    auto_execute_runs: bool = True,
) -> tuple[
    TestClient,
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    PostgresExpenseStore,
    PolicyEnforcementPoint,
    OpaHttpClient,
    ConnectionPool,
]:
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path="gar/expense/decision",
        timeout_seconds=2.0,
    )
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
        build_version="0.10.0-phase6",
        persistence=repo,
    )
    adapter = SyntheticExpenseToolAdapter(
        store=expense_store,
        fault_injector=(
            (lambda tool, _key: fault_mode if tool == OPERATION_EXPENSE_SUBMIT_CLAIM else "none")
            if fault_mode != "none"
            else None
        ),
    )
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: adapter,
            OPERATION_EXPENSE_UPDATE_DRAFT: adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
        },
        authority=authority,
        build_version="0.10.0-phase6",
        persistence=repo,
    )
    settings = _Phase6Settings(
        environment="test",
        build_version="0.10.0-phase6",
        database_url=SecretStr(dsn),
        opa_url=live_opa_url,  # type: ignore[arg-type]
        allow_dev_identity_fixture=allow_dev_identity_fixture,
        auto_execute_runs=auto_execute_runs,
    )
    app = create_app(
        settings,
        registry=registry,
        store=repo,
        policy_client=opa_client,
        pep=pep,
        executor=executor,
        expense_store=expense_store,
        readiness_checker=lambda: (
            check_database_ready(pool, timeout_seconds=1.0),
            opa_client.check_health(),
        ),
    )
    client = TestClient(app)
    return client, registry, repo, expense_store, pep, opa_client, pool


def test_phase6_auth_fixture_and_untrusted_browser_inputs_enforced(live_opa_url: str) -> None:
    """Browser headers/bodies cannot supply principal, role, tenant, policy decision, capabilities, or digest."""
    dsn = _pg_dsn()
    client, _registry, repo, _store, _pep, opa_client, pool = _build_env(
        dsn=dsn,
        live_opa_url=live_opa_url,
    )
    try:
        with client:
            # 1. X-GAR-Dev-Principal resolves valid demo fixtures and fails closed when unknown/missing.
            emp_dev = {"X-GAR-Dev-Principal": "emp_101"}
            assert client.get("/v1/agents", headers=emp_dev).status_code == 200
            _assert_safe_error_envelope(client.get("/v1/agents"), 401, "AUTHENTICATION_REQUIRED")
            _assert_safe_error_envelope(
                client.get("/v1/agents", headers={"X-GAR-Dev-Principal": "spoofed_admin"}),
                401,
                "AUTHENTICATION_REQUIRED",
            )

            # 2. Spoofed identity/authority headers do NOT grant operator or approver permissions.
            escalated_hdrs = {
                "X-GAR-Dev-Principal": "emp_101",
                "X-Principal-Id": "ops_001",
                "X-Roles": "operator,approver",
                "X-Tenant-Id": "tenant_other",
                "X-Policy-Decision": "ALLOW",
            }
            _assert_safe_error_envelope(
                client.get("/v1/approvals", headers=escalated_hdrs),
                403,
                "FORBIDDEN",
            )
            _assert_safe_error_envelope(
                client.get("/v1/admin/scorecard", headers=escalated_hdrs),
                403,
                "FORBIDDEN",
            )

            # 3. Extra authority fields in request JSON are strictly rejected (422 VALIDATION_ERROR).
            bad_create = client.post(
                "/v1/runs",
                headers={**emp_dev, "Idempotency-Key": "p6-extra-create"},
                json={
                    "task": "Read claims",
                    "agent_profile_id": READER_PROFILE_ID,
                    "principal_id": "ops_001",
                    "roles": ["operator"],
                    "tenant_id": "tenant_other",
                    "capabilities": [OPERATION_EXPENSE_SUBMIT_CLAIM],
                },
            )
            _assert_safe_error_envelope(bad_create, 422, "VALIDATION_ERROR")
            runs_after_bad, total_after_bad = repo.list_runs_scoped(
                tenant_id="tenant_demo",
                limit=50,
            )
            assert total_after_bad == 0 and runs_after_bad == []

            bad_decision = client.post(
                "/v1/approvals/apr_fake/decision",
                headers={"X-GAR-Dev-Principal": "mgr_901"},
                json={
                    "decision": "APPROVE",
                    "action_digest": "tampered_digest",
                    "policy_decision": "ALLOW",
                },
            )
            _assert_safe_error_envelope(bad_decision, 422, "VALIDATION_ERROR")

            bad_draft = client.post(
                "/v1/admin/agents/expense_reader/versions",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={
                    "owner_id": "platform-seed-owner",
                    "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
                    "allowed_roles": ["requester"],
                    "model_ref": "scripted-deterministic-v1",
                    "policy_bundle_ref": "demo-policy-1",
                    "max_model_turns": 8,
                    "max_action_proposals": 12,
                    "is_active": True,
                },
            )
            _assert_safe_error_envelope(bad_draft, 422, "VALIDATION_ERROR")
    finally:
        opa_client.close()
        pool.close()

    # 4. Disabling allow_dev_identity_fixture rejects X-GAR-Dev-Principal even for seeded demo IDs.
    disabled_client, _r2, _repo2, _s2, _pep2, opa2, pool2 = _build_env(
        dsn=dsn,
        live_opa_url=live_opa_url,
        allow_dev_identity_fixture=False,
    )
    try:
        with disabled_client:
            _assert_safe_error_envelope(
                disabled_client.get("/v1/agents", headers={"X-GAR-Dev-Principal": "emp_101"}),
                401,
                "AUTHENTICATION_REQUIRED",
            )
            assert (
                disabled_client.get(
                    "/v1/agents",
                    headers={"Authorization": "Bearer gar-demo-token-emp101"},
                ).status_code
                == 200
            )
    finally:
        opa2.close()
        pool2.close()


def test_phase6_run_scoping_idempotency_and_cross_tenant_isolation(live_opa_url: str) -> None:
    """Verify run list/detail/event/cancel scoping, idempotency, pagination, and tenant isolation in PostgreSQL."""
    dsn = _pg_dsn()
    client, _registry, repo, _store, _pep, opa_client, pool = _build_env(
        dsn=dsn,
        live_opa_url=live_opa_url,
        auto_execute_runs=True,
    )
    try:
        # Insert foreign-tenant principal + run to verify tenant boundary for operators as well.
        now = datetime.now(timezone.utc)
        repo.upsert_principal(
            PrincipalContext(
                principal_id="ext_999",
                roles=frozenset({"requester"}),
                tenant_id="tenant_other",
                auth_method="synthetic_demo_fixture",
            )
        )
        repo.save_run(
            Run(
                run_id="run_foreign_tenant",
                principal_id="ext_999",
                tenant_id="tenant_other",
                agent_profile_id=READER_PROFILE_ID,
                agent_profile_version=1,
                policy_version="demo-policy-1",
                build_version="0.10.0-phase6",
                task_summary="Foreign tenant isolated task",
                budget=RunBudget(max_model_turns=8, max_action_proposals=12),
                created_at=now,
                updated_at=now,
                correlation_id="corr_foreign",
                state=RunState.SUCCEEDED,
                effective_model_ref="scripted-deterministic-v1",
            )
        )

        emp101_hdr = {"X-GAR-Dev-Principal": "emp_101"}
        emp202_hdr = {"X-GAR-Dev-Principal": "emp_202"}
        ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

        with client:
            # 1. Create run with idempotency replay and conflict.
            payload = {"task": "Show my pending expense claims", "agent_profile_id": READER_PROFILE_ID}
            r1 = client.post("/v1/runs", headers={**emp101_hdr, "Idempotency-Key": "p6-idem-1"}, json=payload)
            assert r1.status_code == 201
            run1_id = r1.json()["run_id"]
            assert r1.json()["state"] == "SUCCEEDED"

            replay = client.post("/v1/runs", headers={**emp101_hdr, "Idempotency-Key": "p6-idem-1"}, json=payload)
            assert replay.status_code == 200
            assert replay.json()["run_id"] == run1_id

            conflict = client.post(
                "/v1/runs",
                headers={**emp101_hdr, "Idempotency-Key": "p6-idem-1"},
                json={"task": "Different task body", "agent_profile_id": READER_PROFILE_ID},
            )
            _assert_safe_error_envelope(conflict, 409, "IDEMPOTENCY_CONFLICT")

            # Second run + emp_202 run.
            r2 = client.post(
                "/v1/runs",
                headers={**emp101_hdr, "Idempotency-Key": "p6-idem-2"},
                json={"task": "Submit claim_demo_001 for approval", "agent_profile_id": ASSISTANT_PROFILE_ID},
            )
            assert r2.status_code == 201
            run2_id = r2.json()["run_id"]
            assert r2.json()["state"] == "WAITING_FOR_APPROVAL"

            r202 = client.post(
                "/v1/runs",
                headers={**emp202_hdr, "Idempotency-Key": "p6-idem-202"},
                json={"task": "Show emp202 claims", "agent_profile_id": READER_PROFILE_ID},
            )
            assert r202.status_code == 201
            run202_id = r202.json()["run_id"]

            # 2. Cross-requester isolation across detail, events, list filters, and cancel.
            _assert_safe_error_envelope(client.get(f"/v1/runs/{run2_id}", headers=emp202_hdr), 403, "FORBIDDEN")
            _assert_safe_error_envelope(client.get(f"/v1/runs/{run2_id}/events", headers=emp202_hdr), 403, "FORBIDDEN")
            _assert_safe_error_envelope(client.post(f"/v1/runs/{run2_id}/cancel", headers=emp202_hdr), 403, "FORBIDDEN")
            _assert_safe_error_envelope(
                client.get("/v1/runs?requester_principal_id=emp_101", headers=emp202_hdr),
                403,
                "FORBIDDEN",
            )
            run2_db = repo.get_run(run2_id)
            assert run2_db is not None and run2_db.state == RunState.WAITING_FOR_APPROVAL

            # 3. Pagination & filtering for emp_101 and tenant-scoped operator.
            page = client.get("/v1/runs?limit=1&offset=0", headers=emp101_hdr)
            assert page.status_code == 200
            assert page.json()["total"] == 2
            assert len(page.json()["runs"]) == 1
            assert page.json()["runs"][0]["run_id"] == run2_id

            ev = client.get(f"/v1/runs/{run2_id}/events?limit=2&offset=0", headers=emp101_hdr)
            assert ev.status_code == 200
            assert ev.json()["total"] >= 3 and len(ev.json()["events"]) == 2

            # 4. Foreign tenant run remains hidden/forbidden even from ops_001.
            ops_list = client.get("/v1/runs", headers=ops_hdr)
            assert ops_list.status_code == 200
            ops_ids = {r["run_id"] for r in ops_list.json()["runs"]}
            assert {run1_id, run2_id, run202_id} == ops_ids
            assert "run_foreign_tenant" not in ops_ids
            _assert_safe_error_envelope(client.get("/v1/runs/run_foreign_tenant", headers=ops_hdr), 403, "FORBIDDEN")
    finally:
        opa_client.close()
        pool.close()


def test_phase6_approval_permissions_expiry_and_decision_does_not_imply_completion(
    live_opa_url: str,
) -> None:
    """Verify non-approver denial, expiry conflict, and APPROVED action still failing/non-completed cleanly."""
    dsn = _pg_dsn()
    client, registry, repo, store, pep, opa_client, pool = _build_env(
        dsn=dsn,
        live_opa_url=live_opa_url,
        fault_mode="pre_dispatch_failure",
        auto_execute_runs=False,
    )
    try:
        emp101_hdr = {"X-GAR-Dev-Principal": "emp_101"}
        mgr_hdr = {"X-GAR-Dev-Principal": "mgr_901"}

        def _create_waiting_submit(idem: str) -> tuple[str, str, str]:
            c_res = client.post(
                "/v1/runs",
                headers={**emp101_hdr, "Idempotency-Key": idem},
                json={"task": "Submit claim_demo_001", "agent_profile_id": ASSISTANT_PROFILE_ID},
            )
            assert c_res.status_code == 201
            rid = c_res.json()["run_id"]
            run_obj = repo.get_run(rid)
            assert run_obj is not None
            runtime_svc = SharedRuntimeService(
                registry=registry,
                build_version="0.10.0-phase6",
                pep=pep,
                persistence=repo,
            )
            proposal = ModelProposalCandidate(
                tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
                target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
                arguments={"amount_minor": 45000, "currency": "INR"},
                resource_version="v1",
            )
            submission = runtime_svc.evaluate_proposal(
                run=run_obj,
                principal=EMP_101,
                candidate=proposal,
                idempotency_key=f"act_{idem}",
            )
            assert submission.outcome.approval is not None
            return rid, submission.action.action_id, submission.outcome.approval.approval_id

        with client:
            # 1. Non-approver (emp_101) cannot list/read/decide approvals directly without UI.
            run1_id, act1_id, apr1_id = _create_waiting_submit("p6-apr-1")
            _assert_safe_error_envelope(client.get("/v1/approvals", headers=emp101_hdr), 403, "FORBIDDEN")
            _assert_safe_error_envelope(client.get(f"/v1/approvals/{apr1_id}", headers=emp101_hdr), 403, "FORBIDDEN")
            _assert_safe_error_envelope(
                client.post(
                    f"/v1/approvals/{apr1_id}/decision",
                    headers=emp101_hdr,
                    json={"decision": "APPROVE"},
                ),
                403,
                "FORBIDDEN",
            )
            apr1_db = repo.get_approval(apr1_id)
            assert apr1_db is not None and apr1_db.status == ApprovalState.PENDING

            # 2. Approving an action whose downstream dispatch fails still records APPROVED while action_state=FAILED!
            approve_fail = client.post(
                f"/v1/approvals/{apr1_id}/decision",
                headers=mgr_hdr,
                json={"decision": "APPROVE", "comment": "Approved; verifying non-completion"},
            )
            assert approve_fail.status_code == 200
            body = approve_fail.json()
            assert body["approval_state"] == "APPROVED"
            assert body["action_state"] == "FAILED"
            run1_after = repo.get_run(run1_id)
            act1_after = repo.get_action(act1_id)
            claim_after = store.get_claim("claim_demo_001")
            assert run1_after is not None and run1_after.state == RunState.FAILED
            assert act1_after is not None and act1_after.state == ActionState.FAILED
            assert claim_after is not None and claim_after.status == "DRAFT"

            # Conflicting REJECT after APPROVE fails cleanly 409 CONFLICT.
            conflict = client.post(
                f"/v1/approvals/{apr1_id}/decision",
                headers=mgr_hdr,
                json={"decision": "REJECT", "comment": "Attempt conflicting flip"},
            )
            _assert_safe_error_envelope(conflict, 409, "CONFLICT")

            # 3. Expired approval cannot execute downstream write (keep created_at < expires_at).
            run2_id, act2_id, apr2_id = _create_waiting_submit("p6-apr-exp")
            past_created = datetime.now(timezone.utc) - timedelta(minutes=20)
            past_expires = datetime.now(timezone.utc) - timedelta(minutes=1)
            with pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE approvals SET created_at = %s, expires_at = %s WHERE approval_id = %s",
                        (past_created, past_expires, apr2_id),
                    )
                conn.commit()
            exp_res = client.post(
                f"/v1/approvals/{apr2_id}/decision",
                headers=mgr_hdr,
                json={"decision": "APPROVE"},
            )
            _assert_safe_error_envelope(exp_res, 409, "APPROVAL_EXPIRED")
            act2_db = repo.get_action(act2_id)
            run2_db = repo.get_run(run2_id)
            assert act2_db is not None and act2_db.attempt_count == 0
            assert run2_db is not None and run2_db.state == RunState.DENIED
    finally:
        opa_client.close()
        pool.close()


def test_phase6_operator_permissions_recovery_and_scorecard_disclosures(live_opa_url: str) -> None:
    """Verify server-side P1 operator enforcement, recovery workflow, and scorecard sample disclosures."""
    dsn = _pg_dsn()
    client, _registry, repo, store, _pep, opa_client, pool = _build_env(
        dsn=dsn,
        live_opa_url=live_opa_url,
        auto_execute_runs=True,
    )
    try:
        emp101_hdr = {"X-GAR-Dev-Principal": "emp_101"}
        emp202_hdr = {"X-GAR-Dev-Principal": "emp_202"}
        mgr_hdr = {"X-GAR-Dev-Principal": "mgr_901"}
        ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

        # Seed a deterministic OUTCOME_UNKNOWN run/action with an unrecorded downstream key so reconcile escalates to NEEDS_OPERATOR.
        now = datetime.now(timezone.utc)
        run_id = f"run_p6rec_{uuid4().hex[:8]}"
        act_id = f"act_p6rec_{uuid4().hex[:8]}"
        idem_key = f"dk_absent_{uuid4().hex[:8]}"
        repo.save_run(
            Run(
                run_id=run_id,
                principal_id="emp_101",
                tenant_id="tenant_demo",
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
                policy_version="demo-policy-1",
                build_version="0.10.0-phase6",
                task_summary="Ambiguous create draft operation",
                budget=RunBudget(max_model_turns=8, max_action_proposals=12),
                created_at=now,
                updated_at=now,
                correlation_id="corr_p6_rec",
                state=RunState.NEEDS_RECONCILIATION,
                failure_code=ErrorCode.OUTCOME_UNKNOWN,
                effective_model_ref="scripted-deterministic-v1",
            )
        )
        canonical = CanonicalAction(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"claim_id": "new_draft"},
            arguments={"amount": "120.00", "currency": "USD", "merchant": "Hotel", "receipt_ref": "rc_p6"},
            resource_version=None,
        )
        action = Action(
            action_id=act_id,
            run_id=run_id,
            action_digest=canonical.compute_digest(
                action_id=act_id,
                principal_id="emp_101",
                tenant_id="tenant_demo",
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
            ),
            canonical_action=canonical,
            idempotency_key=idem_key,
            state=ActionState.OUTCOME_UNKNOWN,
            attempt_count=1,
            failure_code=ErrorCode.OUTCOME_UNKNOWN,
            result_class=ToolResultClass.AMBIGUOUS_TIMEOUT,
            created_at=now,
            updated_at=now,
        )
        repo.save_action(action)
        repo.save_tool_execution(
            ToolExecution(
                execution_id=f"exec_{uuid4().hex[:12]}",
                action_id=act_id,
                downstream_idempotency_key=idem_key,
                attempt_sequence=1,
                dispatched_at=now,
                responded_at=now,
                result_class=ToolResultClass.AMBIGUOUS_TIMEOUT,
                error_code=ErrorCode.OUTCOME_UNKNOWN,
            )
        )
        repo.append_audit_event(
            AuditEvent(
                event_id=f"evt_{uuid4().hex[:12]}",
                run_id=run_id,
                action_id=act_id,
                event_type="ACTION_OUTCOME_UNKNOWN",
                actor_type="system",
                actor_id="EXECUTOR",
                timestamp=now,
                correlation_id="corr_p6_rec",
                build_version="0.10.0-phase6",
                registry_version=1,
                policy_version="demo-policy-1",
            )
        )

        with client:
            # 1. Non-operators blocked from every P1 route without UI guards.
            for caller_hdr in (emp101_hdr, mgr_hdr):
                _assert_safe_error_envelope(
                    client.get("/v1/admin/agents/expense_reader/versions", headers=caller_hdr),
                    403,
                    "FORBIDDEN",
                )
                _assert_safe_error_envelope(
                    client.post(
                        "/v1/admin/agents/expense_reader/versions",
                        headers=caller_hdr,
                        json={
                            "owner_id": "platform-seed-owner",
                            "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
                            "allowed_roles": ["requester"],
                            "model_ref": "scripted-deterministic-v1",
                            "policy_bundle_ref": "demo-policy-1",
                            "max_model_turns": 8,
                            "max_action_proposals": 12,
                        },
                    ),
                    403,
                    "FORBIDDEN",
                )
                _assert_safe_error_envelope(
                    client.post(
                        "/v1/admin/agents/expense_reader/versions/1/activate",
                        headers=caller_hdr,
                        json={"reason": "Unauthorized activation"},
                    ),
                    403,
                    "FORBIDDEN",
                )
                _assert_safe_error_envelope(
                    client.post(
                        "/v1/admin/agents/expense_reader/revoke",
                        headers=caller_hdr,
                        json={"reason": "Unauthorized revocation"},
                    ),
                    403,
                    "FORBIDDEN",
                )
                _assert_safe_error_envelope(client.get("/v1/admin/actions", headers=caller_hdr), 403, "FORBIDDEN")
                _assert_safe_error_envelope(client.get("/v1/admin/scorecard", headers=caller_hdr), 403, "FORBIDDEN")
                _assert_safe_error_envelope(
                    client.post(f"/v1/actions/{act_id}/reconcile", headers=caller_hdr),
                    403,
                    "FORBIDDEN",
                )
                _assert_safe_error_envelope(
                    client.post(
                        f"/v1/actions/{act_id}/resolution",
                        headers=caller_hdr,
                        json={
                            "resolution": "EFFECT_ABSENT",
                            "evidence_ref": "ev_unauth",
                            "reason": "Unauthorized manual override attempt",
                        },
                    ),
                    403,
                    "FORBIDDEN",
                )

            # Cross-requester cannot inspect another user's action detail.
            _assert_safe_error_envelope(client.get(f"/v1/actions/{act_id}", headers=emp202_hdr), 403, "FORBIDDEN")
            # Action remains OUTCOME_UNKNOWN in PostgreSQL.
            act_unchanged = repo.get_action(act_id)
            assert act_unchanged is not None and act_unchanged.state == ActionState.OUTCOME_UNKNOWN

            # 2. Operator inspects queue, runs read-only reconcile -> NEEDS_OPERATOR, then manually resolves -> FAILED.
            queue_res = client.get("/v1/admin/actions", headers=ops_hdr)
            assert queue_res.status_code == 200
            assert any(item["action_id"] == act_id for item in queue_res.json()["actions"])

            rec_res = client.post(f"/v1/actions/{act_id}/reconcile", headers=ops_hdr)
            assert rec_res.status_code == 200
            assert rec_res.json()["action_state"] == "NEEDS_OPERATOR"
            assert rec_res.json()["run_state"] == "NEEDS_OPERATOR"

            man_res = client.post(
                f"/v1/actions/{act_id}/resolution",
                headers=ops_hdr,
                json={
                    "resolution": "EFFECT_ABSENT",
                    "evidence_ref": "ledger-check-p6-001",
                    "reason": "Verified downstream store contains zero claim matching downstream key.",
                },
            )
            assert man_res.status_code == 200
            assert man_res.json()["action_state"] == "FAILED"
            assert man_res.json()["run_state"] == "FAILED"
            act_final = repo.get_action(act_id)
            run_final = repo.get_run(run_id)
            assert act_final is not None and act_final.state == ActionState.FAILED
            assert run_final is not None and run_final.state == RunState.FAILED
            assert store.lookup_idempotent_operation(idem_key) is None

            # 3. Scorecard separates telemetry from evaluation runs and preserves unmeasured null/sample disclosures.
            run_res = client.post(
                "/v1/runs",
                headers={**emp101_hdr, "Idempotency-Key": "p6-scorecard-run"},
                json={"task": "Show my claims", "agent_profile_id": READER_PROFILE_ID},
            )
            assert run_res.status_code == 201
            scorecard = client.get("/v1/admin/scorecard", headers=ops_hdr)
            assert scorecard.status_code == 200
            sc = scorecard.json()
            assert sc["tenant_id"] == "tenant_demo"
            assert len(sc["measurement_disclosures"]) >= 1
            reader_entry = next(
                e for e in sc["runtime_telemetry_by_profile"] if e["agent_profile_id"] == READER_PROFILE_ID
            )
            assert reader_entry["small_sample_disclosure"] is not None
            assert reader_entry["provider_cost_usd"] is None
            assert isinstance(sc["deterministic_evaluation_runs"], list)
    finally:
        opa_client.close()
        pool.close()
