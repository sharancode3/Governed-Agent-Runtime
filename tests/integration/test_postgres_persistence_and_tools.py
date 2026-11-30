"""PostgreSQL integration tests exercising migrations, constraints, transactions, and synthetic tools."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from app.domain.entities import (
    Action,
    AgentRegistration,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    ModelProposalCandidate,
    PolicyInput,
    PrincipalContext,
    Run,
    RunBudget,
    ToolExecution,
)
from app.domain.states import (
    ActionState,
    ApprovalState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    RunState,
    ToolResultClass,
)
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    apply_migrations,
    create_connection_pool,
    db_transaction,
    reset_local_data,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.pep import PolicyEnforcementPoint
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
)
from app.tools import PostgresExpenseStore, SyntheticExpenseToolAdapter

NOW = datetime(2026, 11, 29, 3, 0, tzinfo=timezone.utc)
REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="local_fixture",
)


class _IntegrationPolicyStub:
    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        if policy_input.canonical_action.tool == OPERATION_EXPENSE_SUBMIT_CLAIM:
            if policy_input.approval_state == ApprovalState.APPROVED:
                return AuthorizationDecision(
                    decision_id=f"dec_{uuid4().hex[:12]}",
                    action_id=action_id,
                    source=DecisionSource.OPA,
                    decision=DecisionOutcome.ALLOW,
                    reason_code="APPROVED_SUBMISSION_ALLOWED",
                    input_digest=input_digest,
                    evaluated_at=NOW,
                    policy_id="expense-policy",
                    policy_version="demo-policy-1",
                    obligations=("audit_redact",),
                )
            return AuthorizationDecision(
                decision_id=f"dec_{uuid4().hex[:12]}",
                action_id=action_id,
                source=DecisionSource.OPA,
                decision=DecisionOutcome.REQUIRE_APPROVAL,
                reason_code="EXPENSE_SUBMISSION_REQUIRES_REVIEW",
                input_digest=input_digest,
                evaluated_at=NOW,
                policy_id="expense-policy",
                policy_version="demo-policy-1",
                obligations=("human_approval",),
            )
        return AuthorizationDecision(
            decision_id=f"dec_{uuid4().hex[:12]}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="DRAFT_ALLOWED_WITHIN_LIMIT",
            input_digest=input_digest,
            evaluated_at=NOW,
            policy_id="expense-policy",
            policy_version="demo-policy-1",
            obligations=("audit_redact",),
        )


def _pg_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL integration tests.")
    return dsn


_PgEnv = tuple[ConnectionPool, PostgresAgentRegistry, PostgresPersistenceRepository, PostgresExpenseStore]


@pytest.fixture()
def pg_env() -> Iterator[_PgEnv]:
    pool = create_connection_pool(database_url=_pg_dsn(), timeout_seconds=5.0)
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        repo.upsert_principal(REQUESTER)
        store = PostgresExpenseStore(pool)
        store.seed_claims()
        yield pool, registry, repo, store
    finally:
        pool.close()


def test_migrations_idempotent_and_agent_registry_immutable_in_db(pg_env: _PgEnv) -> None:
    """Re-running migrations is a no-op and Postgres trigger blocks mutating profile capabilities."""
    pool, registry, _, _ = pg_env
    assert apply_migrations(pool) == []

    profile = registry.resolve_for_run(REQUESTER, ASSISTANT_PROFILE_ID)
    assert profile.profile_version == 1

    # Direct SQL attempt to alter capabilities on an existing version must fail at DB trigger.
    with pytest.raises(psycopg.errors.RaiseException):
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE agent_registry
                    SET capabilities = '["expense.release_funds"]'::jsonb
                    WHERE profile_id = %s AND profile_version = 1
                    """,
                    (ASSISTANT_PROFILE_ID,),
                )


def test_run_and_action_idempotency_constraints_and_audit_immutability(pg_env: _PgEnv) -> None:
    """Postgres enforces scoped run/action idempotency, conflict errors, and append-only audit logs."""
    pool, registry, repo, _ = pg_env
    reg = registry.resolve_for_run(REQUESTER, ASSISTANT_PROFILE_ID)

    run1 = Run(
        run_id="run_pg_1",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id=reg.profile_id,
        agent_profile_version=reg.profile_version,
        policy_version=reg.policy_bundle_ref,
        build_version="0.10.0",
        task_summary="Create a hotel draft",
        budget=reg.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_pg_1",
        idempotency_key="req_idem_1",
        state=RunState.RUNNING,
    )
    saved1, is_replay1 = repo.create_run_idempotent(run=run1, request_hash="hash_same")
    assert not is_replay1
    assert saved1.run_id == "run_pg_1"

    # Replay with same key and same request hash reuses original run.
    run1_dup = Run(
        run_id="run_pg_2",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id=reg.profile_id,
        agent_profile_version=reg.profile_version,
        policy_version=reg.policy_bundle_ref,
        build_version="0.10.0",
        task_summary="Create a hotel draft",
        budget=reg.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_pg_2",  # Different correlation ID must not bypass idempotency!
        idempotency_key="req_idem_1",
        state=RunState.RUNNING,
    )
    replayed, is_replay2 = repo.create_run_idempotent(run=run1_dup, request_hash="hash_same")
    assert is_replay2
    assert replayed.run_id == "run_pg_1"

    # Reusing key with different request hash returns IDEMPOTENCY_CONFLICT.
    with pytest.raises(DomainViolationError) as conflict_err:
        repo.create_run_idempotent(run=run1_dup, request_hash="hash_different")
    assert conflict_err.value.code == ErrorCode.IDEMPOTENCY_CONFLICT

    # Action idempotency round-trip & conflict check
    ca_same = CanonicalAction(
        tool=OPERATION_EXPENSE_CREATE_DRAFT,
        target={"owner_id": "emp_101"},
        arguments={"amount_minor": 12000, "currency": "INR", "merchant": "Stay", "receipt_ref": "r1"},
    )
    act1 = Action(
        action_id="act_pg_1",
        run_id="run_pg_1",
        canonical_action=ca_same,
        action_digest=ca_same.compute_digest(
            action_id="act_pg_1",
            principal_id=REQUESTER.principal_id,
            tenant_id=REQUESTER.tenant_id,
            agent_profile_id=reg.profile_id,
            agent_profile_version=reg.profile_version,
        ),
        idempotency_key="act_idem_1",
        created_at=NOW,
        updated_at=NOW,
        state=ActionState.PROPOSED,
    )
    stored_act, act_replay = repo.register_action_idempotent(action=act1, principal_id=REQUESTER.principal_id)
    assert not act_replay
    assert stored_act.action_id == "act_pg_1"

    ca_diff = CanonicalAction(
        tool=OPERATION_EXPENSE_CREATE_DRAFT,
        target={"owner_id": "emp_101"},
        arguments={"amount_minor": 99999, "currency": "INR", "merchant": "Stay", "receipt_ref": "r1"},
    )
    act2_conflict = Action(
        action_id="act_pg_2",
        run_id="run_pg_1",
        canonical_action=ca_diff,
        action_digest=ca_diff.compute_digest(
            action_id="act_pg_2",
            principal_id=REQUESTER.principal_id,
            tenant_id=REQUESTER.tenant_id,
            agent_profile_id=reg.profile_id,
            agent_profile_version=reg.profile_version,
        ),
        idempotency_key="act_idem_1",
        created_at=NOW,
        updated_at=NOW,
        state=ActionState.PROPOSED,
    )
    with pytest.raises(DomainViolationError) as act_err:
        repo.register_action_idempotent(action=act2_conflict, principal_id=REQUESTER.principal_id)
    assert act_err.value.code == ErrorCode.IDEMPOTENCY_CONFLICT

    # Audit append-only DB trigger blocks mutation
    evt = AuditEvent(
        event_id="evt_pg_1",
        run_id="run_pg_1",
        action_id="act_pg_1",
        event_type="TEST_EVENT",
        actor_type="system",
        actor_id="TEST",
        timestamp=NOW,
        correlation_id="corr_pg_1",
        build_version="0.10.0",
    )
    repo.append_audit_event(evt)
    with pytest.raises(psycopg.errors.RaiseException):
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM audit_events WHERE event_id = 'evt_pg_1'")


def test_pep_executor_to_postgres_store_with_timeout_reconciliation(pg_env: _PgEnv) -> None:
    """Full PEP + Executor + Postgres persistence + PostgresExpenseStore + OUTCOME_UNKNOWN reconciliation."""
    _, registry, repo, store = pg_env
    reg = registry.resolve_for_run(REQUESTER, ASSISTANT_PROFILE_ID)
    authority = AuthorizationSealAuthority()
    policy_stub = _IntegrationPolicyStub()
    pep = PolicyEnforcementPoint(
        policy_client=policy_stub,
        authority=authority,
        build_version="0.10.0",
        persistence=repo,
    )
    adapter = SyntheticExpenseToolAdapter(
        store=store,
        fault_injector=lambda tool, key: (
            "post_dispatch_timeout" if key == "down_key_submit_timeout" else "none"
        ),
    )
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_CREATE_DRAFT: adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
        },
        authority=authority,
        build_version="0.10.0",
        persistence=repo,
    )

    run = Run(
        run_id="run_e2e_pg",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id=reg.profile_id,
        agent_profile_version=reg.profile_version,
        policy_version=reg.policy_bundle_ref,
        build_version="0.10.0",
        task_summary="Submit claim_demo_001 with simulated timeout",
        budget=reg.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_e2e_pg",
        state=RunState.RUNNING,
    )
    repo.save_run(run)

    # Propose claim submission -> persists PENDING_APPROVAL + Approval row in Postgres
    pending = pep.evaluate_proposal(
        run=run,
        principal=REQUESTER,
        registration=reg,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
            target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
            arguments={"amount_minor": 45000, "currency": "INR"},
        ),
        idempotency_key="submit_key_1",
        now=NOW,
        action_id="act_submit_pg",
    )
    assert pending.action.state == ActionState.PENDING_APPROVAL
    assert pending.approval is not None

    loaded_action = repo.get_action("act_submit_pg")
    loaded_approval = repo.get_approval(pending.approval.approval_id)
    assert loaded_action is not None and loaded_action.state == ActionState.PENDING_APPROVAL
    assert loaded_approval is not None and loaded_approval.status == ApprovalState.PENDING

    # Approve and revalidate
    pending.approval.decide(decision=ApprovalState.APPROVED, approver_id="mgr_1", decided_at=NOW)
    repo.save_approval(pending.approval)

    reval = pep.revalidate_approved_action(
        run=run,
        principal=REQUESTER,
        registration=reg,
        action=pending.action,
        approval=pending.approval,
        approver_roles=frozenset({"approver"}),
        now=NOW,
    )
    assert reval.authorization is not None

    # Execute with injected post-dispatch timeout -> persists OUTCOME_UNKNOWN & ToolExecution
    exec_res = executor.execute(
        action=reval.action,
        authorization=reval.authorization,
        principal=REQUESTER,
        correlation_id=run.correlation_id,
        policy_version=run.policy_version,
        downstream_idempotency_key="down_key_submit_timeout",
        now=NOW,
    )
    assert exec_res.action.state == ActionState.OUTCOME_UNKNOWN
    persisted_action = repo.get_action("act_submit_pg")
    assert persisted_action is not None
    assert persisted_action.state == ActionState.OUTCOME_UNKNOWN
    attempts = repo.list_tool_executions("act_submit_pg")
    assert len(attempts) == 1
    assert attempts[0].downstream_idempotency_key == "down_key_submit_timeout"
    assert attempts[0].result_class == ToolResultClass.AMBIGUOUS_TIMEOUT

    # Reconcile by stable key against PostgresExpenseStore -> finds committed submission without retry
    reconciled = adapter.reconcile(
        action_id="act_submit_pg",
        downstream_idempotency_key="down_key_submit_timeout",
    )
    assert reconciled is not None
    assert reconciled.result_class == ToolResultClass.SUCCEEDED
    persisted_action.resolve_unknown_outcome(target=ActionState.SUCCEEDED, now=NOW)
    repo.save_action(persisted_action)
    final_action = repo.get_action("act_submit_pg")
    assert final_action is not None and final_action.state == ActionState.SUCCEEDED

    events = repo.list_audit_events("run_e2e_pg")
    assert len(events) >= 3


def test_db_outage_blocks_pre_dispatch_execution() -> None:
    """S13: Database unavailable before dispatch raises DEPENDENCY_NOT_READY and executes 0 tools."""
    bad_pool = create_connection_pool(
        database_url="postgresql://invalid:invalid@127.0.0.1:59999/none",
        timeout_seconds=1.0,
    )
    try:
        bad_repo = PostgresPersistenceRepository(bad_pool)
        authority = AuthorizationSealAuthority()
        reg = AgentRegistration(
            profile_id=ASSISTANT_PROFILE_ID,
            profile_version=1,
            owner_id="owner",
            enabled=True,
            capabilities=frozenset({OPERATION_EXPENSE_CREATE_DRAFT}),
            model_ref="scripted",
            policy_bundle_ref="demo-policy-1",
            budget=RunBudget(4, 4),
            allowed_roles=frozenset({"requester"}),
            created_at=NOW,
        )
        run = Run(
            run_id="run_db_down",
            principal_id=REQUESTER.principal_id,
            tenant_id=REQUESTER.tenant_id,
            agent_profile_id=reg.profile_id,
            agent_profile_version=reg.profile_version,
            policy_version=reg.policy_bundle_ref,
            build_version="0.10.0",
            task_summary="Draft while DB down",
            budget=reg.budget,
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_db_down",
            state=RunState.RUNNING,
        )
        ca = CanonicalAction(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={"amount_minor": 1000, "currency": "INR", "merchant": "Shop", "receipt_ref": "r"},
        )
        digest = ca.compute_digest(
            action_id="act_db_down",
            principal_id=REQUESTER.principal_id,
            tenant_id=REQUESTER.tenant_id,
            agent_profile_id=reg.profile_id,
            agent_profile_version=reg.profile_version,
        )
        action = Action(
            action_id="act_db_down",
            run_id=run.run_id,
            canonical_action=ca,
            action_digest=digest,
            idempotency_key="idem_db_down",
            created_at=NOW,
            updated_at=NOW,
            state=ActionState.AUTHORIZED,
            authorization_decision_id="dec_db_down",
        )
        auth = authority.issue(action=action, decision_id="dec_db_down", now=NOW)
        called: list[str] = []

        class _NeverCalledAdapter:
            def execute(self, **_kwargs: Any) -> ToolExecution:
                called.append("called")
                raise AssertionError("Adapter must never run when Postgres is unavailable.")

            def reconcile(self, **_kwargs: Any) -> ToolExecution | None:
                return None

        executor = ActionExecutor(
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: _NeverCalledAdapter()},
            authority=authority,
            build_version="0.10.0",
            persistence=bad_repo,
        )
        with pytest.raises(DomainViolationError) as exc_info:
            executor.execute(
                action=action,
                authorization=auth,
                principal=REQUESTER,
                correlation_id="corr_db_down",
                policy_version="demo-policy-1",
                now=NOW,
            )
        assert exc_info.value.code == ErrorCode.DEPENDENCY_NOT_READY
        assert called == []
    finally:
        bad_pool.close()
        _ = db_transaction
