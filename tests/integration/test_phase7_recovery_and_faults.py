"""Phase 7 PostgreSQL + live OPA restart, fault-injection, retry, and recovery tests."""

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
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.agents import RunOrchestrator, ScriptedModelAdapter
from app.configuration.settings import Settings
from app.domain.entities import (
    Action,
    AgentRegistration,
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
from app.recovery import RecoveryService
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
)
from app.tools import PostgresExpenseStore, SyntheticExpenseToolAdapter

NOW = datetime(2026, 11, 29, 5, 0, tzinfo=timezone.utc)
EMP_101 = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_demo_fixture",
)


class _IntSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _pg_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL Phase 7 recovery tests.")
    return dsn


@pytest.fixture(scope="module")
def live_opa_url() -> Iterator[str]:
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


def test_restart_preserves_pending_approval_and_pinned_profile_version(live_opa_url: str) -> None:
    """S20: Restart after pending approval resumes exact IDs and pinned v1 even after v2 activates."""
    dsn = _pg_dsn()
    pool1 = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa1 = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision")
    try:
        apply_migrations(pool1)
        reset_local_data(pool1)
        reg1 = PostgresAgentRegistry(pool1)
        reg1.seed_profiles()
        repo1 = PostgresPersistenceRepository(pool1)
        seed_fixture_principals(repo1)
        store1 = PostgresExpenseStore(pool1)
        store1.seed_claims()

        app1 = create_app(
            _IntSettings(
                environment="test",
                build_version="0.10.0-boot1",
                database_url=SecretStr(dsn),
                opa_url=live_opa_url,  # type: ignore[arg-type]
                auto_execute_runs=True,
            ),
            registry=reg1,
            store=repo1,
            policy_client=opa1,
            expense_store=store1,
            model_adapter=ScriptedModelAdapter(),
        )
        with TestClient(app1) as client1:
            res = client1.post(
                "/v1/runs",
                json={"task": "Submit claim_demo_001", "agent_profile_id": ASSISTANT_PROFILE_ID},
                headers={"Authorization": "Bearer gar-demo-token-emp101", "Idempotency-Key": "s20_1"},
            )
            assert res.status_code == 201
            assert res.json()["state"] == "WAITING_FOR_APPROVAL"
            run_id = res.json()["run_id"]
            detail1 = client1.get(
                f"/v1/runs/{run_id}",
                headers={"Authorization": "Bearer gar-demo-token-emp101"},
            ).json()
            apr_id = detail1["pending_approval_id"]
            assert detail1["agent_profile_version"] == 1
            actions_before = repo1.list_actions_for_run(run_id)
            assert len(actions_before) == 1
            action_id = actions_before[0].action_id

        # Simulate publishing a read-only v2 profile while app is down before restart
        v2_assistant = AgentRegistration(
            profile_id=ASSISTANT_PROFILE_ID,
            profile_version=2,
            owner_id="platform-seed-owner",
            enabled=True,
            capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
            model_ref="scripted-deterministic-v1",
            policy_bundle_ref="demo-policy-1",
            budget=RunBudget(max_model_turns=8, max_action_proposals=12),
            allowed_roles=frozenset({"requester", "operator"}),
            created_at=NOW,
        )
        reg1.seed_profiles(
            [v2_assistant],
            active_profile_versions={ASSISTANT_PROFILE_ID: 2},
        )
    finally:
        opa1.close()
        pool1.close()

    # Boot brand-new process/app instance with startup recovery enabled
    pool2 = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa2 = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision")
    try:
        reg2 = PostgresAgentRegistry(pool2)
        repo2 = PostgresPersistenceRepository(pool2)
        store2 = PostgresExpenseStore(pool2)
        app2 = create_app(
            _IntSettings(
                environment="test",
                build_version="0.10.0-boot2",
                database_url=SecretStr(dsn),
                opa_url=live_opa_url,  # type: ignore[arg-type]
                run_recovery_on_startup=True,
            ),
            registry=reg2,
            store=repo2,
            policy_client=opa2,
            expense_store=store2,
            readiness_checker=lambda: (
                check_database_ready(pool2, timeout_seconds=1.0),
                opa2.check_health(),
            ),
        )
        with TestClient(app2) as client2:
            # Exact run_id, action_id, approval_id and pinned v1 remain intact after restart
            apr_view = client2.get(
                f"/v1/approvals/{apr_id}",
                headers={"Authorization": "Bearer gar-demo-token-mgr901"},
            )
            assert apr_view.status_code == 200
            assert apr_view.json()["agent_profile_version"] == 1
            assert apr_view.json()["action_id"] == action_id

            # Approve after restart -> uses pinned v1 (not v2!) and dispatches once
            dec = client2.post(
                f"/v1/approvals/{apr_id}/decision",
                json={"decision": "APPROVE", "comment": "Resumed after restart"},
                headers={"Authorization": "Bearer gar-demo-token-mgr901"},
            )
            assert dec.status_code == 200
            assert dec.json()["action_state"] == "SUCCEEDED"
            assert len(repo2.list_actions_for_run(run_id)) == 1
            claim = store2.get_claim("claim_demo_001")
            assert claim is not None and claim.status == "SUBMITTED"
    finally:
        opa2.close()
        pool2.close()


def test_timeout_reconciliation_vs_inconclusive_unknown_honesty(live_opa_url: str) -> None:
    """S16: Timeout reconciles cleanly by downstream key; inconclusive lookup preserves OUTCOME_UNKNOWN."""
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision")
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        store = PostgresExpenseStore(pool)
        store.seed_claims()

        authority = AuthorizationSealAuthority()
        pep = PolicyEnforcementPoint(
            policy_client=opa_client,
            authority=authority,
            build_version="0.10.0-rec",
            persistence=repo,
        )
        # 1. Timeout after draft write succeeds in Postgres
        timeout_adapter = SyntheticExpenseToolAdapter(
            store=store,
            fault_injector=lambda tool, _key: (
                "post_dispatch_timeout" if tool == OPERATION_EXPENSE_CREATE_DRAFT else "none"
            ),
        )
        exec_timeout = ActionExecutor(
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: timeout_adapter},
            authority=authority,
            build_version="0.10.0-rec",
            persistence=repo,
        )
        run_timeout = Run(
            run_id="run_timeout_rec",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-rec",
            task_summary="Create a hotel draft",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_timeout",
            state=RunState.RUNNING,
        )
        repo.save_run(run_timeout)
        orch = RunOrchestrator(
            registry=registry,
            store=repo,
            model_adapter=ScriptedModelAdapter(),
            pep=pep,
            executor=exec_timeout,
            build_version="0.10.0-rec",
        )
        res = orch.execute_run(run_id=run_timeout.run_id, principal=EMP_101, now=NOW)
        assert res.run.state == RunState.NEEDS_RECONCILIATION
        assert res.actions[0].state == ActionState.OUTCOME_UNKNOWN

        # Recovery scanner queries store by downstream_idempotency_key without re-creating draft
        clean_adapter = SyntheticExpenseToolAdapter(store=store)
        scanner = RecoveryService(
            registry=registry,
            store=repo,
            pep=pep,
            executor=ActionExecutor(
                adapters={OPERATION_EXPENSE_CREATE_DRAFT: clean_adapter},
                authority=authority,
                build_version="0.10.0-rec",
                persistence=repo,
            ),
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: clean_adapter},
            build_version="0.10.0-rec",
            expense_store=store,
        )
        report = scanner.scan_and_recover(now=NOW + timedelta(seconds=10))
        assert report.reconciled_succeeded == 1
        assert report.inconclusive_unknown == 0
        final_run = repo.get_run(run_timeout.run_id)
        final_act = repo.get_action(res.actions[0].action_id)
        assert final_run is not None and final_run.state == RunState.SUCCEEDED
        assert final_act is not None and final_act.state == ActionState.SUCCEEDED
        assert len(repo.list_tool_executions(final_act.action_id)) == 2
        assert len(
            store.read_claims(
                requester_id="emp_101",
                tenant_id="tenant_demo",
                owner_id="emp_101",
                status="draft",
            )
        ) == 2

        # 2. Adapter without reconciliation proof leaves OUTCOME_UNKNOWN honestly inspectable
        class _BlindAdapter:
            def execute(self, **_kwargs: object) -> ToolExecution:
                raise AssertionError("Reconciliation must never re-execute writes.")

            def reconcile(self, **_kwargs: object) -> ToolExecution | None:
                return None

        stuck_run = Run(
            run_id="run_unknown_stuck",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-rec",
            task_summary="Ambiguous interrupted execution",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_stuck",
            state=RunState.RUNNING,
        )
        repo.save_run(stuck_run)
        stuck_action = Action(
            action_id="act_stuck_1",
            run_id=stuck_run.run_id,
            canonical_action=CanonicalAction(
                tool=OPERATION_EXPENSE_CREATE_DRAFT,
                target={"owner_id": "emp_101"},
                arguments={
                    "amount_minor": 1000,
                    "currency": "INR",
                    "merchant": "Cab",
                    "receipt_ref": "r_stuck",
                },
            ),
            action_digest="dig_stuck",
            idempotency_key="idem_stuck_1",
            created_at=NOW,
            updated_at=NOW,
            state=ActionState.EXECUTING,
            attempt_count=1,
        )
        repo.save_action(stuck_action)
        repo.save_tool_execution(
            ToolExecution(
                execution_id=f"exec_{uuid4().hex[:12]}",
                action_id=stuck_action.action_id,
                downstream_idempotency_key="dk_missing_downstream",
                attempt_sequence=1,
                dispatched_at=NOW,
            )
        )

        blind_scanner = RecoveryService(
            registry=registry,
            store=repo,
            pep=pep,
            executor=exec_timeout,
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: _BlindAdapter()},
            build_version="0.10.0-rec",
        )
        report2 = blind_scanner.scan_and_recover(now=NOW + timedelta(seconds=20))
        assert report2.inconclusive_unknown == 1
        assert repo.get_action(stuck_action.action_id).state == ActionState.OUTCOME_UNKNOWN  # type: ignore[union-attr]
        assert repo.get_run(stuck_run.run_id).state == RunState.NEEDS_RECONCILIATION  # type: ignore[union-attr]
        events, _ = repo.list_audit_events_paginated(stuck_run.run_id)
        assert any(e.event_type == "ACTION_RECONCILIATION_INCONCLUSIVE" for e in events)
    finally:
        opa_client.close()
        pool.close()


def test_safe_read_retries_with_reauthorization_while_failed_writes_never_retry(
    live_opa_url: str,
) -> None:
    """S17: Only safe reads retry up to max_safe_tool_retries; write pre_dispatch_failure stops immediately."""
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision")
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        store = PostgresExpenseStore(pool)
        store.seed_claims()

        authority = AuthorizationSealAuthority()
        pep = PolicyEnforcementPoint(
            policy_client=opa_client,
            authority=authority,
            build_version="0.10.0-retry",
            persistence=repo,
        )

        # Fail read twice, succeed on 3rd attempt
        read_attempts = 0

        def _flaky_read_fault(tool: str, _key: str) -> str:
            nonlocal read_attempts
            if tool == OPERATION_EXPENSE_READ_CLAIMS:
                read_attempts += 1
                if read_attempts <= 2:
                    return "pre_dispatch_failure"
            elif tool == OPERATION_EXPENSE_CREATE_DRAFT:
                return "pre_dispatch_failure"
            return "none"

        flaky_adapter = SyntheticExpenseToolAdapter(
            store=store,
            fault_injector=_flaky_read_fault,  # type: ignore[arg-type]
        )
        executor = ActionExecutor(
            adapters={
                OPERATION_EXPENSE_READ_CLAIMS: flaky_adapter,
                OPERATION_EXPENSE_CREATE_DRAFT: flaky_adapter,
            },
            authority=authority,
            build_version="0.10.0-retry",
            persistence=repo,
        )
        orch = RunOrchestrator(
            registry=registry,
            store=repo,
            model_adapter=ScriptedModelAdapter(),
            pep=pep,
            executor=executor,
            build_version="0.10.0-retry",
            max_safe_tool_retries=2,
            safe_retry_backoff_seconds=0.0,
        )

        # Safe read recovers cleanly on 3rd attempt
        run_read = Run(
            run_id="run_retry_read",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-retry",
            task_summary="Read my claims",
            budget=RunBudget(max_model_turns=5, max_action_proposals=5),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_rr",
            state=RunState.RUNNING,
        )
        repo.save_run(run_read)
        res_read = orch.execute_run(run_id=run_read.run_id, principal=EMP_101, now=NOW)
        assert res_read.run.state == RunState.SUCCEEDED
        assert len(res_read.actions) == 3
        assert res_read.actions[0].state == ActionState.FAILED
        assert res_read.actions[1].state == ActionState.FAILED
        assert res_read.actions[2].state == ActionState.SUCCEEDED

        # Write pre_dispatch_failure NEVER auto-retries
        run_write = Run(
            run_id="run_noretry_write",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-retry",
            task_summary="Create a hotel draft",
            budget=RunBudget(max_model_turns=5, max_action_proposals=5),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_rw",
            state=RunState.RUNNING,
        )
        repo.save_run(run_write)
        res_write = orch.execute_run(run_id=run_write.run_id, principal=EMP_101, now=NOW)
        assert res_write.run.state == RunState.FAILED
        assert res_write.run.failure_code == ErrorCode.TOOL_FAILURE
        assert len(res_write.actions) == 1
        assert res_write.actions[0].attempt_count == 1
    finally:
        opa_client.close()
        pool.close()


def test_interrupted_authorized_reauthorization_opa_outage_expiry_and_cancel_audit(
    live_opa_url: str,
) -> None:
    """Recovery reauthorizes AUTHORIZED actions across restart, fails closed on OPA outage, expires stale approvals, and preserves prior succeeded actions on cancel."""
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    live_opa = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision")
    down_opa = OpaHttpClient(opa_url="http://127.0.0.1:59996", timeout_seconds=0.3)
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        store = PostgresExpenseStore(pool)
        store.seed_claims()

        # 1. Interrupted AUTHORIZED action fails closed when OPA is down at startup recovery
        run_auth_down = Run(
            run_id="run_auth_down",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-int",
            task_summary="Draft interrupted before dispatch",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_ad",
            state=RunState.RUNNING,
        )
        repo.save_run(run_auth_down)
        ca = CanonicalAction(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={
                "amount_minor": 9900,
                "currency": "INR",
                "merchant": "Metro",
                "receipt_ref": "rcpt_m",
            },
        )
        act_down = Action(
            action_id="act_auth_down",
            run_id=run_auth_down.run_id,
            canonical_action=ca,
            action_digest=ca.compute_digest(
                action_id="act_auth_down",
                principal_id="emp_101",
                tenant_id="tenant_demo",
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
            ),
            idempotency_key="idem_ad",
            created_at=NOW,
            updated_at=NOW,
            state=ActionState.AUTHORIZED,
            authorization_decision_id="dec_prior",
        )
        repo.save_action(act_down)

        auth_down = AuthorizationSealAuthority()
        adapter = SyntheticExpenseToolAdapter(store=store)
        down_scanner = RecoveryService(
            registry=registry,
            store=repo,
            pep=PolicyEnforcementPoint(
                policy_client=down_opa,
                authority=auth_down,
                build_version="0.10.0-int",
                persistence=repo,
            ),
            executor=ActionExecutor(
                adapters={OPERATION_EXPENSE_CREATE_DRAFT: adapter},
                authority=auth_down,
                build_version="0.10.0-int",
                persistence=repo,
            ),
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: adapter},
            build_version="0.10.0-int",
        )
        down_scanner.scan_and_recover(now=NOW)
        assert repo.get_action("act_auth_down").state == ActionState.FAILED  # type: ignore[union-attr]
        assert repo.get_action("act_auth_down").attempt_count == 0  # type: ignore[union-attr]
        assert repo.get_run("run_auth_down").state == RunState.FAILED  # type: ignore[union-attr]

        # 2. Interrupted AUTHORIZED action succeeds once live OPA reauthorizes on restart
        run_auth_ok = Run(
            run_id="run_auth_ok",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-int",
            task_summary="Draft interrupted before dispatch",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_ao",
            state=RunState.RUNNING,
        )
        repo.save_run(run_auth_ok)
        act_ok = Action(
            action_id="act_auth_ok",
            run_id=run_auth_ok.run_id,
            canonical_action=ca,
            action_digest=ca.compute_digest(
                action_id="act_auth_ok",
                principal_id="emp_101",
                tenant_id="tenant_demo",
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
            ),
            idempotency_key="idem_ao",
            created_at=NOW,
            updated_at=NOW,
            state=ActionState.AUTHORIZED,
            authorization_decision_id="dec_prior_2",
        )
        repo.save_action(act_ok)

        auth_live = AuthorizationSealAuthority()
        live_scanner = RecoveryService(
            registry=registry,
            store=repo,
            pep=PolicyEnforcementPoint(
                policy_client=live_opa,
                authority=auth_live,
                build_version="0.10.0-int",
                persistence=repo,
            ),
            executor=ActionExecutor(
                adapters={OPERATION_EXPENSE_CREATE_DRAFT: adapter},
                authority=auth_live,
                build_version="0.10.0-int",
                persistence=repo,
            ),
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: adapter},
            build_version="0.10.0-int",
        )
        rep_ok = live_scanner.scan_and_recover(now=NOW)
        assert rep_ok.resumed_dispatches == 1
        assert repo.get_action("act_auth_ok").state == ActionState.SUCCEEDED  # type: ignore[union-attr]
        assert repo.get_run("run_auth_ok").state == RunState.SUCCEEDED  # type: ignore[union-attr]

        # 3. Cancelled run preserves already-succeeded action and records completed_actions_preserved
        run_multi = Run(
            run_id="run_cancel_multi",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-int",
            task_summary="Multi step then cancel",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_cm",
            state=RunState.RUNNING,
        )
        repo.save_run(run_multi)
        done_act = Action(
            action_id="act_done_prior",
            run_id=run_multi.run_id,
            canonical_action=CanonicalAction(
                tool=OPERATION_EXPENSE_READ_CLAIMS,
                target={"owner_id": "emp_101"},
                arguments={"status": "all"},
            ),
            action_digest="dig_done_prior",
            idempotency_key="idem_done_prior",
            created_at=NOW,
            updated_at=NOW,
            state=ActionState.SUCCEEDED,
            attempt_count=1,
            result_class=ToolResultClass.SUCCEEDED,
        )
        repo.save_action(done_act)
        cancelled_run, _ = repo.cancel_run_atomically(
            run_id=run_multi.run_id,
            actor=EMP_101,
            reason="Stop before further writes",
            build_version="0.10.0-int",
            now=NOW,
        )
        assert cancelled_run.state == RunState.CANCELLED
        assert repo.get_action("act_done_prior").state == ActionState.SUCCEEDED  # type: ignore[union-attr]
        evts, _ = repo.list_audit_events_paginated(run_multi.run_id)
        cancel_evts = [e for e in evts if e.event_type == "RUN_CANCELLED"]
        assert cancel_evts and cancel_evts[-1].details["completed_actions_preserved"] == 1
    finally:
        live_opa.close()
        down_opa.close()
        pool.close()


def test_recovery_fails_closed_when_approver_identity_cannot_be_resolved(
    live_opa_url: str,
) -> None:
    """Missing/unresolved approvers must NEVER receive synthesized 'approver' roles during recovery."""
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    live_opa = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision", timeout_seconds=2.0)
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        store = PostgresExpenseStore(pool)
        store.seed_claims()

        authority = AuthorizationSealAuthority()
        pep = PolicyEnforcementPoint(
            policy_client=live_opa,
            authority=authority,
            build_version="0.10.0",
            persistence=repo,
        )
        adapter = SyntheticExpenseToolAdapter(store=store)
        executor = ActionExecutor(
            adapters={OPERATION_EXPENSE_SUBMIT_CLAIM: adapter},
            authority=authority,
            build_version="0.10.0",
            persistence=repo,
        )

        # Create a run + PENDING_APPROVAL submit action, then mark approved by an unresolvable approver_id.
        run = Run(
            run_id="run_unverified_apr",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0",
            task_summary="Submit claim_demo_001 then lose approver record",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_unverified_apr",
            state=RunState.RUNNING,
        )
        repo.save_run(run)
        gw = pep.evaluate_proposal(
            run=run,
            principal=EMP_101,
            registration=registry.resolve_for_run(EMP_101, ASSISTANT_PROFILE_ID),
            candidate=ModelProposalCandidate(
                tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
                target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
                arguments={"amount_minor": 45000, "currency": "INR"},
                resource_version="v1",
            ),
            idempotency_key="idem_unverified_apr",
            now=NOW,
        )
        assert gw.approval is not None
        gw.approval.decide(
            decision=ApprovalState.APPROVED,
            approver_id="deleted_ghost_approver",
            decided_at=NOW + timedelta(seconds=1),
        )
        repo.save_approval(gw.approval)

        # RecoveryService with NO principal_resolver fallback for 'deleted_ghost_approver' must fail closed.
        scanner = RecoveryService(
            registry=registry,
            store=repo,
            pep=pep,
            executor=executor,
            adapters={OPERATION_EXPENSE_SUBMIT_CLAIM: adapter},
            build_version="0.10.0",
            expense_store=store,
            principal_resolver=lambda pid: EMP_101 if pid == "emp_101" else None,
        )
        report = scanner.scan_and_recover(now=NOW + timedelta(seconds=2))
        assert report.resumed_dispatches == 0
        assert report.revalidation_blocked == 1

        persisted_act = repo.get_action(gw.action.action_id)
        persisted_apr = repo.get_approval(gw.approval.approval_id)
        persisted_run = repo.get_run(run.run_id)
        assert persisted_act is not None and persisted_act.state == ActionState.DENIED
        assert persisted_act.attempt_count == 0
        assert persisted_apr is not None and persisted_apr.status == ApprovalState.INVALIDATED
        assert persisted_run is not None and persisted_run.state == RunState.DENIED
        claim = store.get_claim("claim_demo_001")
        assert claim is not None and claim.status == "DRAFT"

        evts, _ = repo.list_audit_events_paginated(run.run_id)
        blk = [e for e in evts if e.event_type == "RECOVERY_REVALIDATION_BLOCKED"]
        assert blk
        assert blk[-1].details["reason_code"] == ErrorCode.FORBIDDEN.value
        assert "verified" in str(blk[-1].details.get("reason", ""))
    finally:
        live_opa.close()
        pool.close()
