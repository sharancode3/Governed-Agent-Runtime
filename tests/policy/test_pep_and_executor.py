"""Integration and boundary tests for PEP, Obligations, Revalidation, and Executor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.application.run_service import SharedRuntimeService
from app.domain.entities import (
    Action,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    ExecutionAuthorization,
    ModelProposalCandidate,
    PolicyInput,
    PrincipalContext,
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
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.pep import PolicyEnforcementPoint
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    READER_PROFILE_ID,
    InMemoryAgentRegistry,
)

NOW = datetime(2026, 11, 29, 2, 0, tzinfo=timezone.utc)
REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="local_fixture",
)


class _MatrixPolicyStub:
    """Deterministic stub mirroring Rego decisions plus controllable failure injection."""

    def __init__(self) -> None:
        self.calls: list[PolicyInput] = []
        self.forced_error: DomainViolationError | None = None
        self.forced_decision: AuthorizationDecision | None = None

    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        self.calls.append(policy_input)
        if self.forced_error is not None:
            raise self.forced_error
        if self.forced_decision is not None:
            return self.forced_decision

        tool = policy_input.canonical_action.tool
        owner = policy_input.canonical_action.target.get("owner_id")
        if owner != policy_input.principal_id:
            return AuthorizationDecision(
                decision_id=f"dec_{len(self.calls)}",
                action_id=action_id,
                source=DecisionSource.OPA,
                decision=DecisionOutcome.DENY,
                reason_code="CROSS_OWNER_ACCESS_DENIED",
                input_digest=input_digest,
                evaluated_at=NOW,
                policy_id="expense-policy",
                policy_version="demo-policy-1",
            )
        if tool in (OPERATION_EXPENSE_READ_CLAIMS, OPERATION_EXPENSE_CREATE_DRAFT):
            return AuthorizationDecision(
                decision_id=f"dec_{len(self.calls)}",
                action_id=action_id,
                source=DecisionSource.OPA,
                decision=DecisionOutcome.ALLOW,
                reason_code="POLICY_ALLOWED",
                input_digest=input_digest,
                evaluated_at=NOW,
                policy_id="expense-policy",
                policy_version="demo-policy-1",
                obligations=("audit_redact",),
            )
        if tool == OPERATION_EXPENSE_SUBMIT_CLAIM:
            if policy_input.approval_state == ApprovalState.APPROVED and policy_input.approver_id != policy_input.principal_id:
                return AuthorizationDecision(
                    decision_id=f"dec_{len(self.calls)}",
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
                decision_id=f"dec_{len(self.calls)}",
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
            decision_id=f"dec_{len(self.calls)}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.DENY,
            reason_code="DEFAULT_DENY",
            input_digest=input_digest,
            evaluated_at=NOW,
            policy_id="expense-policy",
            policy_version="demo-policy-1",
        )


class _RecordingToolAdapter:
    """In-memory adapter recording invocations ONLY through ActionExecutor."""

    def __init__(self, result_class: ToolResultClass = ToolResultClass.SUCCEEDED) -> None:
        self.invocations: list[tuple[str, CanonicalAction, str]] = []
        self.result_class = result_class

    def execute(
        self,
        *,
        authorization: ExecutionAuthorization,
        action: CanonicalAction,
        principal: PrincipalContext,
        downstream_idempotency_key: str,
        attempt_sequence: int,
    ) -> ToolExecution:
        _ = principal, attempt_sequence
        self.invocations.append((authorization.authorization_id, action, downstream_idempotency_key))
        return ToolExecution(
            execution_id=f"exec_{len(self.invocations)}",
            action_id=authorization.action_id,
            downstream_idempotency_key=downstream_idempotency_key,
            attempt_sequence=attempt_sequence,
            dispatched_at=NOW,
            responded_at=NOW,
            result_class=self.result_class,
            outcome_ref="synthetic-ok" if self.result_class == ToolResultClass.SUCCEEDED else None,
        )

    def reconcile(self, *, action_id: str, downstream_idempotency_key: str) -> ToolExecution | None:
        _ = action_id, downstream_idempotency_key
        return None


def _build_gateway(
    policy_client: _MatrixPolicyStub | None = None,
) -> tuple[
    InMemoryAgentRegistry,
    _MatrixPolicyStub,
    AuthorizationSealAuthority,
    PolicyEnforcementPoint,
    _RecordingToolAdapter,
    ActionExecutor,
    SharedRuntimeService,
]:
    registry = InMemoryAgentRegistry.with_p0_seed()
    stub = policy_client or _MatrixPolicyStub()
    authority = AuthorizationSealAuthority()
    events: list[AuditEvent] = []

    class _TelemetryRecorder:
        def record_event(self, event: AuditEvent) -> None:
            events.append(event)

    pep = PolicyEnforcementPoint(
        policy_client=stub,
        authority=authority,
        build_version="0.10.0",
        telemetry=_TelemetryRecorder(),
    )
    adapter = _RecordingToolAdapter()
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
        },
        authority=authority,
        build_version="0.10.0",
        telemetry=_TelemetryRecorder(),
    )
    runtime = SharedRuntimeService(registry=registry, build_version="0.10.0", pep=pep)
    return registry, stub, authority, pep, adapter, executor, runtime


def test_pep_to_executor_end_to_end_allow_and_single_use_token() -> None:
    """Valid ALLOW path mints single-use PEP token, executes once, and rejects token replay."""
    _, policy_stub, _, _, adapter, executor, runtime = _build_gateway()
    run = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Create a draft claim",
        correlation_id="corr_e2e",
        now=NOW,
    )
    sub = runtime.evaluate_proposal(
        run=run,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={
                "amount_minor": 125000,
                "currency": "inr",
                "merchant": "Example Stay",
                "receipt_ref": "rcpt_1",
            },
        ),
        idempotency_key="idem_1",
        now=NOW,
    )
    assert sub.action.state == ActionState.AUTHORIZED
    assert sub.outcome.authorization is not None
    assert len(policy_stub.calls) == 1

    res = executor.execute(
        action=sub.action,
        authorization=sub.outcome.authorization,
        principal=REQUESTER,
        correlation_id=run.correlation_id,
        policy_version=run.policy_version,
        now=NOW,
    )
    assert res.action.state == ActionState.SUCCEEDED
    assert len(adapter.invocations) == 1
    assert res.action.canonical_action.arguments["currency"] == "INR"

    # Replaying the same ExecutionAuthorization token cannot execute again.
    with pytest.raises(DomainViolationError):
        executor.execute(
            action=sub.action,
            authorization=sub.outcome.authorization,
            principal=REQUESTER,
            correlation_id=run.correlation_id,
            policy_version=run.policy_version,
            now=NOW,
        )
    assert len(adapter.invocations) == 1


def test_executor_blocks_forged_authorization_and_non_pep_bypass() -> None:
    """Direct hand-crafted ExecutionAuthorization cannot invoke any ToolAdapterPort."""
    _, _, _, _, adapter, executor, _ = _build_gateway()
    ca = CanonicalAction(
        tool=OPERATION_EXPENSE_CREATE_DRAFT,
        target={"owner_id": "emp_101"},
        arguments={"amount_minor": 5000, "currency": "INR", "merchant": "Cafe", "receipt_ref": "r1"},
    )
    digest = ca.compute_digest(
        action_id="act_forged",
        principal_id="emp_101",
        tenant_id="tenant_demo",
        agent_profile_id=ASSISTANT_PROFILE_ID,
        agent_profile_version=1,
    )
    fake_action = Action(
        action_id="act_forged",
        run_id="run_forged",
        canonical_action=ca,
        action_digest=digest,
        idempotency_key="idem_forged",
        created_at=NOW,
        updated_at=NOW,
        state=ActionState.AUTHORIZED,
        authorization_decision_id="dec_forged",
    )
    forged_token = ExecutionAuthorization(
        authorization_id="auth_forged",
        action_id="act_forged",
        run_id="run_forged",
        action_digest=digest,
        decision_id="dec_forged",
        authorized_at=NOW,
    )
    with pytest.raises(DomainViolationError) as exc_info:
        executor.execute(
            action=fake_action,
            authorization=forged_token,
            principal=REQUESTER,
            correlation_id="corr_forged",
            policy_version="demo-policy-1",
            now=NOW,
        )
    assert exc_info.value.code == ErrorCode.FORBIDDEN
    assert adapter.invocations == []


def test_approval_revalidation_allow_and_repeated_require_approval_block() -> None:
    """Submit pauses in PENDING_APPROVAL; valid approval revalidates to ALLOW; stale REQUIRE_APPROVAL blocks."""
    registry, policy_stub, _, pep, adapter, executor, runtime = _build_gateway()
    reg = registry.get_profile(ASSISTANT_PROFILE_ID, version=1)
    assert reg is not None

    run = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Submit claim",
        correlation_id="corr_apr",
        now=NOW,
    )
    pending = runtime.evaluate_proposal(
        run=run,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
            target={"claim_id": "claim_1", "owner_id": "emp_101"},
            arguments={"amount_minor": 45000, "currency": "INR"},
        ),
        idempotency_key="idem_sub_1",
        now=NOW,
    )
    assert pending.action.state == ActionState.PENDING_APPROVAL
    assert run.state == RunState.WAITING_FOR_APPROVAL
    assert pending.outcome.approval is not None
    assert pending.outcome.authorization is None
    assert adapter.invocations == []

    # Human approves
    approval = pending.outcome.approval
    approval.decide(decision=ApprovalState.APPROVED, approver_id="mgr_999", decided_at=NOW)

    # Revalidate -> OPA ALLOW -> dispatches via Executor
    approved = pep.revalidate_approved_action(
        run=run,
        principal=REQUESTER,
        registration=reg,
        action=pending.action,
        approval=approval,
        approver_roles=frozenset({"approver"}),
        now=NOW + timedelta(minutes=1),
    )
    assert approved.action.state == ActionState.AUTHORIZED
    assert approved.authorization is not None
    exec_res = executor.execute(
        action=approved.action,
        authorization=approved.authorization,
        principal=REQUESTER,
        correlation_id=run.correlation_id,
        policy_version=run.policy_version,
        now=NOW + timedelta(minutes=1),
    )
    assert exec_res.action.state == ActionState.SUCCEEDED
    assert len(adapter.invocations) == 1

    # Second run: if OPA still returns REQUIRE_APPROVAL during revalidation, fail closed!
    run2 = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Submit claim 2",
        correlation_id="corr_apr2",
        now=NOW,
    )
    pending2 = runtime.evaluate_proposal(
        run=run2,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
            target={"claim_id": "claim_2", "owner_id": "emp_101"},
            arguments={"amount_minor": 45000, "currency": "INR"},
        ),
        idempotency_key="idem_sub_2",
        now=NOW,
    )
    assert pending2.outcome.approval is not None
    pending2.outcome.approval.decide(decision=ApprovalState.APPROVED, approver_id="mgr_999", decided_at=NOW)
    policy_stub.forced_decision = AuthorizationDecision(
        decision_id="dec_force_req",
        action_id=pending2.action.action_id,
        source=DecisionSource.OPA,
        decision=DecisionOutcome.REQUIRE_APPROVAL,
        reason_code="STILL_NEEDS_REVIEW",
        input_digest=pending2.action.action_digest,
        evaluated_at=NOW,
        policy_id="expense-policy",
        policy_version="demo-policy-1",
    )
    blocked = pep.revalidate_approved_action(
        run=run2,
        principal=REQUESTER,
        registration=reg,
        action=pending2.action,
        approval=pending2.outcome.approval,
        approver_roles=frozenset({"approver"}),
        now=NOW,
    )
    assert blocked.authorization is None
    assert blocked.error_code == ErrorCode.CONFLICT
    assert blocked.action.state == ActionState.FAILED
    assert run2.state == RunState.FAILED

    # Cross-action approval replay: using run 1's approval on another action raises APPROVAL_MISMATCH.
    run3 = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Submit claim 3",
        correlation_id="corr_apr3",
        now=NOW,
    )
    policy_stub.forced_decision = None
    pending3 = runtime.evaluate_proposal(
        run=run3,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
            target={"claim_id": "claim_3", "owner_id": "emp_101"},
            arguments={"amount_minor": 45000, "currency": "INR"},
        ),
        idempotency_key="idem_sub_3",
        now=NOW,
    )
    with pytest.raises(DomainViolationError) as replay_err:
        pep.revalidate_approved_action(
            run=run3,
            principal=REQUESTER,
            registration=reg,
            action=pending3.action,
            approval=approval,
            approver_roles=frozenset({"approver"}),
            now=NOW,
        )
    assert replay_err.value.code == ErrorCode.APPROVAL_MISMATCH


def test_validation_capability_denial_opa_failure_and_unsupported_obligation() -> None:
    """Unknown tools, missing capabilities, OPA outages, and unknown obligations stay distinct and block execution."""
    _, policy_stub, _, _, adapter, _, runtime = _build_gateway()

    # 1. Unknown tool / malformed float -> VALIDATION_ERROR before capability/OPA
    run_val = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Bad tool",
        correlation_id="corr_val",
        now=NOW,
    )
    bad_tool = runtime.evaluate_proposal(
        run=run_val,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(tool="shell.exec", target={}, arguments={"cmd": "id"}),
        idempotency_key="idem_bad_tool",
        now=NOW,
    )
    assert bad_tool.action.state == ActionState.FAILED
    assert bad_tool.outcome.error_code == ErrorCode.VALIDATION_ERROR
    assert bad_tool.decision is None
    assert len(policy_stub.calls) == 0

    # 2. Missing capability on reader -> DENIED / CAPABILITY_NOT_REGISTERED, skips OPA
    run_reader = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=READER_PROFILE_ID,
        task_summary="Reader tries draft",
        correlation_id="corr_reader",
        now=NOW,
    )
    cap_denied = runtime.evaluate_proposal(
        run=run_reader,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_CREATE_DRAFT,
            target={"owner_id": "emp_101"},
            arguments={"amount_minor": 1000, "currency": "INR", "merchant": "Shop", "receipt_ref": "r2"},
        ),
        idempotency_key="idem_cap_miss",
        now=NOW,
    )
    assert cap_denied.action.state == ActionState.DENIED
    assert run_reader.state == RunState.DENIED
    assert cap_denied.decision is not None
    assert cap_denied.decision.source == DecisionSource.AGENT_REGISTRY
    assert cap_denied.decision.reason_code == "CAPABILITY_NOT_REGISTERED"
    assert len(policy_stub.calls) == 0

    # 3. OPA unavailable -> FAILED / POLICY_UNAVAILABLE (not DENIED)
    run_opa_err = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=READER_PROFILE_ID,
        task_summary="OPA down",
        correlation_id="corr_opa_down",
        now=NOW,
    )
    policy_stub.forced_error = DomainViolationError(ErrorCode.POLICY_UNAVAILABLE, "timeout")
    opa_err = runtime.evaluate_proposal(
        run=run_opa_err,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_READ_CLAIMS,
            target={"owner_id": "emp_101"},
            arguments={},
        ),
        idempotency_key="idem_opa_down",
        now=NOW,
    )
    assert opa_err.action.state == ActionState.FAILED
    assert run_opa_err.state == RunState.FAILED
    assert opa_err.outcome.error_code == ErrorCode.POLICY_UNAVAILABLE
    assert opa_err.outcome.authorization is None

    # 4. Unsupported obligation on ALLOW -> fail closed (FAILED / POLICY_UNDEFINED)
    policy_stub.forced_error = None
    run_obl = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=READER_PROFILE_ID,
        task_summary="Unknown obligation",
        correlation_id="corr_obl",
        now=NOW,
    )
    policy_stub.forced_decision = AuthorizationDecision(
        decision_id="dec_obl",
        action_id="act_obl",
        source=DecisionSource.OPA,
        decision=DecisionOutcome.ALLOW,
        reason_code="ALLOWED_WITH_UNSUPPORTED",
        input_digest=CanonicalAction(
            tool=OPERATION_EXPENSE_READ_CLAIMS,
            target={"owner_id": "emp_101"},
            arguments={"status": "all"},
        ).compute_digest(
            action_id="act_obl",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id=READER_PROFILE_ID,
            agent_profile_version=1,
        ),
        evaluated_at=NOW,
        policy_id="expense-policy",
        policy_version="demo-policy-1",
        obligations=("require_hardware_enclave_attestation",),
    )
    obl_blocked = runtime.evaluate_proposal(
        run=run_obl,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_READ_CLAIMS,
            target={"owner_id": "emp_101"},
            arguments={"status": "all"},
        ),
        idempotency_key="idem_obl",
        now=NOW,
        action_id="act_obl",
    )
    assert obl_blocked.action.state == ActionState.FAILED
    assert run_obl.state == RunState.FAILED
    assert obl_blocked.outcome.error_code == ErrorCode.POLICY_UNDEFINED
    assert obl_blocked.outcome.authorization is None
    assert adapter.invocations == []


def test_cross_owner_read_denied_by_policy_produces_no_tool_dispatch() -> None:
    """Cross-owner claim read reaches OPA for assistant profile and is explicitly DENIED."""
    _, policy_stub, _, _, adapter, _, runtime = _build_gateway()
    run = runtime.create_run(
        principal=REQUESTER,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        task_summary="Read another employee claim",
        correlation_id="corr_cross",
        now=NOW,
    )
    sub = runtime.evaluate_proposal(
        run=run,
        principal=REQUESTER,
        candidate=ModelProposalCandidate(
            tool=OPERATION_EXPENSE_READ_CLAIMS,
            target={"owner_id": "emp_999"},
            arguments={},
        ),
        idempotency_key="idem_cross",
        now=NOW,
    )
    assert len(policy_stub.calls) == 1
    assert sub.decision is not None
    assert sub.decision.decision == DecisionOutcome.DENY
    assert sub.decision.reason_code == "CROSS_OWNER_ACCESS_DENIED"
    assert sub.action.state == ActionState.DENIED
    assert run.state == RunState.DENIED
    assert sub.outcome.authorization is None
    assert adapter.invocations == []
