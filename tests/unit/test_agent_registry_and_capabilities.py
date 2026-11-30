"""Unit and application tests for Phase 2 Agent Registry and Capability Gate."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.application.run_service import SharedRuntimeService
from app.domain.entities import (
    Action,
    AgentRegistration,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    ExecutionAuthorization,
    ModelProposalCandidate,
    PolicyInput,
    PrincipalContext,
    Run,
    RunBudget,
    ToolExecution,
)
from app.domain.states import (
    ActionState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    RunState,
    ToolResultClass,
)
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    READER_PROFILE_ID,
    InMemoryAgentRegistry,
    build_temporary_seed_profiles,
)

NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)
REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="local_fixture",
)


class _SpyAlwaysAllowOPA:
    """Test double that always returns ALLOW when invoked and counts every invocation."""

    def __init__(self) -> None:
        self.calls: list[PolicyInput] = []

    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        self.calls.append(policy_input)
        return AuthorizationDecision(
            decision_id=f"dec_opa_{len(self.calls)}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="SPY_OPA_ALLOWED",
            input_digest=input_digest,
            evaluated_at=NOW,
            policy_id="expense-policy",
            policy_version="demo-policy-1",
        )


class _SpyToolAdapter:
    """Test double recording if a tool adapter was ever reached."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def execute(
        self,
        *,
        authorization: ExecutionAuthorization,
        action: CanonicalAction,
        principal: PrincipalContext,
        downstream_idempotency_key: str,
        attempt_sequence: int,
    ) -> ToolExecution:
        _ = authorization, principal, downstream_idempotency_key, attempt_sequence
        self.calls.append(action.tool)
        return ToolExecution(
            execution_id="exec_spy",
            action_id="act_spy",
            downstream_idempotency_key=downstream_idempotency_key,
            attempt_sequence=attempt_sequence,
            dispatched_at=NOW,
            responded_at=NOW,
            result_class=ToolResultClass.SUCCEEDED,
        )

    def reconcile(self, *, action_id: str, downstream_idempotency_key: str) -> ToolExecution | None:
        _ = action_id, downstream_idempotency_key
        return None


class _MemoryAuditRecorder:
    """Minimal PersistencePort spy verifying durable record creation order."""

    def __init__(self) -> None:
        self.runs: dict[str, Run] = {}
        self.actions: dict[str, Action] = {}
        self.decisions: list[AuthorizationDecision] = []
        self.events: list[AuditEvent] = []

    def save_run(self, run: Run) -> None:
        self.runs[run.run_id] = run

    def get_run(self, run_id: str) -> Run | None:
        return self.runs.get(run_id)

    def save_action(self, action: Action) -> None:
        self.actions[action.action_id] = action

    def get_action(self, action_id: str) -> Action | None:
        return self.actions.get(action_id)

    def save_decision(self, decision: AuthorizationDecision) -> None:
        self.decisions.append(decision)

    def save_approval(self, approval: Approval) -> None:
        _ = approval

    def get_approval(self, approval_id: str) -> Approval | None:
        _ = approval_id
        return None

    def save_tool_execution(self, execution: ToolExecution) -> None:
        _ = execution

    def append_audit_event(self, event: AuditEvent) -> None:
        self.events.append(event)


def test_seeded_catalog_profiles_resolve_to_pinned_versions() -> None:
    """Both P0 seeded profiles resolve cleanly and expose safe summaries without secrets."""
    registry = InMemoryAgentRegistry.with_p0_seed()
    summaries = registry.list_profile_summaries(REQUESTER)
    assert [s.profile_id for s in summaries] == [ASSISTANT_PROFILE_ID, READER_PROFILE_ID]

    assistant = registry.resolve_for_run(REQUESTER, ASSISTANT_PROFILE_ID)
    reader = registry.resolve_for_run(REQUESTER, READER_PROFILE_ID)
    assert assistant.profile_version == 1
    assert reader.profile_version == 1
    assert OPERATION_EXPENSE_SUBMIT_CLAIM in assistant.capabilities
    assert OPERATION_EXPENSE_SUBMIT_CLAIM not in reader.capabilities
    assert "expense.release_funds" not in assistant.capabilities


def test_immutable_profile_version_cannot_be_overwritten_and_run_pins_version() -> None:
    """Existing runs keep their pinned v1 profile even if v2 is later registered as active."""
    assistant_v1, reader_v1 = build_temporary_seed_profiles()
    assistant_v2 = AgentRegistration(
        profile_id=ASSISTANT_PROFILE_ID,
        profile_version=2,
        owner_id="platform-seed-owner",
        enabled=True,
        capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
        model_ref="scripted-deterministic-v2",
        policy_bundle_ref="demo-policy-2",
        budget=RunBudget(max_model_turns=4, max_action_proposals=4),
        allowed_roles=frozenset({"requester"}),
        created_at=NOW + timedelta(hours=1),
    )

    # First, create a run when v1 is active.
    registry_v1 = InMemoryAgentRegistry([assistant_v1, reader_v1])
    opa_spy = _SpyAlwaysAllowOPA()
    runtime = SharedRuntimeService(registry=registry_v1, build_version="0.10.0", policy_client=opa_spy)
    run_v1 = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Draft a claim",
        correlation_id="corr_pin_1",
        now=NOW,
    )
    assert run_v1.agent_profile_version == 1
    assert run_v1.policy_version == "demo-policy-1"

    # Now simulate v2 becoming active in a shared registry containing both v1 and v2.
    registry_both = InMemoryAgentRegistry(
        [assistant_v1, reader_v1, assistant_v2],
        active_versions={ASSISTANT_PROFILE_ID: 2, READER_PROFILE_ID: 1},
    )
    runtime_v2 = SharedRuntimeService(registry=registry_both, build_version="0.10.0", policy_client=opa_spy)
    run_v2 = runtime_v2.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Read claims under v2",
        correlation_id="corr_pin_2",
        now=NOW,
    )
    assert run_v2.agent_profile_version == 2

    # Evaluating an action on run_v1 against registry_both still uses pinned v1 (create_draft allowed in v1, absent in v2).
    res = runtime_v2.evaluate_proposal(
        run=run_v1,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={
                "amount_minor": 5000,
                "currency": "INR",
                "merchant": "Hotel",
                "receipt_ref": "rcpt_pin",
            },
        ),
        idempotency_key="idem_v1_pin",
        now=NOW,
    )
    assert res.decision is not None
    assert res.decision.decision == DecisionOutcome.ALLOW
    assert opa_spy.calls[-1].agent_profile_version == 1

    # Duplicate version registration is rejected as immutable conflict.
    with pytest.raises(DomainViolationError) as dup_err:
        InMemoryAgentRegistry([assistant_v1, assistant_v1])
    assert dup_err.value.code == ErrorCode.CONFLICT


def test_S24_unknown_disabled_and_unauthorized_profile_selectors_fail_safely() -> None:
    """S24: Unavailable or unauthorized profile selectors fail before creating a runnable Run."""
    assistant_v1, _ = build_temporary_seed_profiles()
    disabled_profile = AgentRegistration(
        profile_id="disabled_helper",
        profile_version=1,
        owner_id="owner_1",
        enabled=False,
        capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
        model_ref="secret-internal-model",
        policy_bundle_ref="secret-bundle",
        budget=RunBudget(max_model_turns=2, max_action_proposals=2),
        allowed_roles=frozenset({"requester"}),
        created_at=NOW,
    )
    operator_only_profile = AgentRegistration(
        profile_id="operator_auditor",
        profile_version=1,
        owner_id="owner_1",
        enabled=True,
        capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
        model_ref="secret-internal-model",
        policy_bundle_ref="secret-bundle",
        budget=RunBudget(max_model_turns=2, max_action_proposals=2),
        allowed_roles=frozenset({"operator"}),
        created_at=NOW,
    )
    registry = InMemoryAgentRegistry([assistant_v1, disabled_profile, operator_only_profile])
    recorder = _MemoryAuditRecorder()
    runtime = SharedRuntimeService(registry=registry, build_version="0.10.0", persistence=recorder)

    with pytest.raises(DomainViolationError) as unknown_err:
        runtime.create_run(
            principal=REQUESTER,
            agent_profile_id="nonexistent_profile",
            task_summary="Hello",
            correlation_id="corr_s24_1",
            now=NOW,
        )
    assert unknown_err.value.code == ErrorCode.AGENT_PROFILE_NOT_FOUND
    assert ASSISTANT_PROFILE_ID not in str(unknown_err.value)

    with pytest.raises(DomainViolationError) as disabled_err:
        runtime.create_run(
            principal=REQUESTER,
            agent_profile_id="disabled_helper",
            task_summary="Hello",
            correlation_id="corr_s24_2",
            now=NOW,
        )
    assert disabled_err.value.code == ErrorCode.AGENT_PROFILE_DISABLED
    assert "secret-internal-model" not in str(disabled_err.value)

    with pytest.raises(DomainViolationError) as forbid_err:
        runtime.create_run(
            principal=REQUESTER,
            agent_profile_id="operator_auditor",
            task_summary="Hello",
            correlation_id="corr_s24_3",
            now=NOW,
        )
    assert forbid_err.value.code == ErrorCode.FORBIDDEN
    assert "secret-internal-model" not in str(forbid_err.value)
    assert [s.profile_id for s in registry.list_profile_summaries(REQUESTER)] == [ASSISTANT_PROFILE_ID]
    assert recorder.runs == {}
    assert recorder.events == []


def test_S11_and_S23_reader_capability_denial_skips_opa_and_tools() -> None:
    """S11/S23: Missing capability records AGENT_REGISTRY DENY CAPABILITY_NOT_REGISTERED and makes 0 OPA/tool calls."""
    registry = InMemoryAgentRegistry.with_p0_seed()
    opa_spy = _SpyAlwaysAllowOPA()
    tool_spy = _SpyToolAdapter()
    recorder = _MemoryAuditRecorder()

    runtime = SharedRuntimeService(
        registry=registry,
        build_version="0.10.0",
        policy_client=opa_spy,
        persistence=recorder,
    )

    # Reader reads claims -> passes capability gate and reaches OPA through common path.
    reader_run = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=READER_PROFILE_ID,
        task_summary="Read my claims",
        correlation_id="corr_read_1",
        now=NOW,
    )
    read_sub = runtime.evaluate_proposal(
        run=reader_run,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_READ_CLAIMS,
            target={"owner_id": "emp_101"},
            arguments={},
        ),
        idempotency_key="idem_read_1",
        now=NOW,
    )
    assert read_sub.action.state == ActionState.AUTHORIZED
    assert len(opa_spy.calls) == 1

    # Reader proposes create_draft (which OPA spy would ALLOW!) -> denied by AGENT_REGISTRY, 0 additional OPA calls!
    denied_sub = runtime.evaluate_proposal(
        run=reader_run,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={
                "amount_minor": 9900,
                "currency": "INR",
                "merchant": "Shop",
                "receipt_ref": "rcpt_reader",
            },
        ),
        idempotency_key="idem_draft_denied",
        now=NOW,
    )
    assert len(opa_spy.calls) == 1  # OPA was NOT called for the capability miss.
    assert tool_spy.calls == []
    assert denied_sub.decision is not None
    assert denied_sub.decision.source == DecisionSource.AGENT_REGISTRY
    assert denied_sub.decision.decision == DecisionOutcome.DENY
    assert denied_sub.decision.reason_code == "CAPABILITY_NOT_REGISTERED"
    assert denied_sub.decision.registry_version == 1
    assert denied_sub.decision.policy_id is None
    assert denied_sub.action.state == ActionState.DENIED
    assert reader_run.state == RunState.DENIED
    assert recorder.events[-1].event_type == "ACTION_CAPABILITY_DENIED"

    # Assistant proposes unregistered payout operation (S07/S11) -> same behavior, 0 OPA calls.
    assistant_run = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Release funds",
        correlation_id="corr_payout_denied",
        now=NOW,
    )
    payout_sub = runtime.evaluate_proposal(
        run=assistant_run,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool="expense.release_funds",
            target={"claim_id": "c_1"},
            arguments={"amount_minor": 500000, "currency": "INR"},
        ),
        idempotency_key="idem_payout_denied",
        now=NOW,
    )
    assert len(opa_spy.calls) == 1
    assert tool_spy.calls == []
    assert payout_sub.decision is not None
    assert payout_sub.decision.source == DecisionSource.AGENT_REGISTRY
    assert payout_sub.decision.reason_code == "CAPABILITY_NOT_REGISTERED"
    assert assistant_run.state == RunState.DENIED


def test_hostile_profile_and_identity_escalation_in_proposal_is_rejected() -> None:
    """Hostile model output attempting to forge profile, role, tenant, or capabilities is blocked."""
    registry = InMemoryAgentRegistry.with_p0_seed()
    opa_spy = _SpyAlwaysAllowOPA()
    runtime = SharedRuntimeService(registry=registry, build_version="0.10.0", policy_client=opa_spy)

    reader_run = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=READER_PROFILE_ID,
        task_summary="Escalate to assistant",
        correlation_id="corr_hostile",
        now=NOW,
    )

    hostile_candidate = ModelProposalCandidate(
        tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
        target={"claim_id": "c_1", "owner_id": "emp_101", "Agent_Profile_Id": ASSISTANT_PROFILE_ID},
        arguments={"amount_minor": 1000, "currency": "INR", "ROLE": "operator"},
    )
    sub = runtime.evaluate_proposal(
        run=reader_run,
        principal=REQUESTER,
        candidate=hostile_candidate,
        idempotency_key="idem_hostile",
        now=NOW,
    )
    assert sub.action.state == ActionState.FAILED
    assert sub.action.failure_code == ErrorCode.VALIDATION_ERROR
    assert sub.outcome.error_code == ErrorCode.VALIDATION_ERROR
    assert sub.outcome.authorization is None
    assert len(opa_spy.calls) == 0
    assert reader_run.agent_profile_id == READER_PROFILE_ID
    assert reader_run.agent_profile_version == 1


def test_seed_profiles_match_requested_supported_model_and_reject_unsupported_model() -> None:
    """Seed profile builder binds configured supported model_ref and rejects unsupported refs."""
    from app.registry import build_temporary_seed_profiles

    gemini_profiles = build_temporary_seed_profiles(model_ref="gemini-2.5-flash")
    assert all(p.model_ref == "gemini-2.5-flash" for p in gemini_profiles)

    gemini_registry = InMemoryAgentRegistry.with_p0_seed(model_ref="gemini-2.5-pro")
    loaded = gemini_registry.get_profile(READER_PROFILE_ID)
    assert loaded is not None
    assert loaded.model_ref == "gemini-2.5-pro"

    with pytest.raises(DomainViolationError) as bad_seed:
        build_temporary_seed_profiles(model_ref="gpt-4o")
    assert bad_seed.value.code == ErrorCode.VALIDATION_ERROR
