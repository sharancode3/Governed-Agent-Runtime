"""Domain invariant, budget, approval binding, and import-isolation tests."""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.domain.entities import (
    Action,
    AgentRegistration,
    Approval,
    AuthorizationDecision,
    CanonicalAction,
    ExecutionAuthorization,
    PrincipalContext,
    Run,
    RunBudget,
)
from app.domain.states import (
    ActionState,
    ApprovalState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    InvalidStateTransitionError,
    RunState,
    ToolResultClass,
)

UTC = timezone.utc
NOW = datetime(2026, 11, 29, 0, 0, tzinfo=UTC)


def _sample_action() -> CanonicalAction:
    return CanonicalAction(
        tool="expense.submit_claim",
        target={"claim_id": "claim_001", "owner_id": "user_1"},
        arguments={"amount_minor": 125000, "currency": "INR"},
        resource_version="v1",
    )


def _sample_run(max_turns: int = 2, max_proposals: int = 2) -> Run:
    return Run(
        run_id="run_1",
        principal_id="user_1",
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0-phase1",
        task_summary="Submit hotel claim",
        budget=RunBudget(max_model_turns=max_turns, max_action_proposals=max_proposals),
        created_at=NOW,
        updated_at=NOW,
        correlation_id="trace_1234",
        state=RunState.RUNNING,
    )


def test_domain_imports_are_isolated_from_infrastructure() -> None:
    """Domain modules must not import HTTP, DB, OPA, settings, or model SDK modules."""
    forbidden_prefixes = (
        "fastapi",
        "starlette",
        "pydantic",
        "pydantic_settings",
        "httpx",
        "sqlalchemy",
        "psycopg",
        "openai",
        "anthropic",
        "google",
        "uvicorn",
        "app.api",
        "app.configuration",
    )
    domain_dir = Path(__file__).resolve().parents[2] / "app" / "domain"
    py_files = list(domain_dir.glob("*.py"))
    assert py_files

    for file_path in py_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_prefixes), (
                        f"{file_path.name} imports forbidden module {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_prefixes), (
                    f"{file_path.name} imports forbidden module {node.module}"
                )


def test_positive_budgets_and_no_wildcard_capabilities() -> None:
    """RunBudget rejects zero/negative/bool limits and AgentRegistration rejects wildcards."""
    with pytest.raises(DomainViolationError):
        RunBudget(max_model_turns=0, max_action_proposals=5)
    with pytest.raises(DomainViolationError):
        RunBudget(max_model_turns=True, max_action_proposals=5)
    with pytest.raises(DomainViolationError):
        RunBudget(max_model_turns=3, max_action_proposals=-1)

    with pytest.raises(DomainViolationError):
        AgentRegistration(
            profile_id="expense_assistant",
            profile_version=1,
            owner_id="owner_1",
            enabled=True,
            capabilities=frozenset({"expense.*"}),
            model_ref="scripted",
            policy_bundle_ref="demo-policy-1",
            budget=RunBudget(max_model_turns=4, max_action_proposals=4),
            allowed_roles=frozenset({"requester"}),
            created_at=NOW,
        )

    principal = PrincipalContext(
        principal_id="user_1",
        roles=frozenset({"requester"}),
        tenant_id="tenant_demo",
        auth_method="local_fixture",
    )
    assert principal.roles == frozenset({"requester"})


def test_canonical_action_rejects_floats_and_binds_scope_in_digest() -> None:
    """Floats fail canonical validation and digest changes on any security-relevant mutation."""
    with pytest.raises(DomainViolationError):
        CanonicalAction(
            tool="expense.create_draft",
            target={"owner_id": "user_1"},
            arguments={"amount": 125.50},
        )

    ca = _sample_action()
    d1 = ca.compute_digest(
        action_id="act_1",
        principal_id="user_1",
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
    )
    d_changed_principal = ca.compute_digest(
        action_id="act_1",
        principal_id="user_2",
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
    )
    assert d1 != d_changed_principal


def test_authorization_decision_enforces_source_metadata() -> None:
    """AGENT_REGISTRY capability deny cannot masquerade as OPA and vice versa."""
    with pytest.raises(DomainViolationError):
        AuthorizationDecision(
            decision_id="dec_bad",
            action_id="act_1",
            source=DecisionSource.AGENT_REGISTRY,
            decision=DecisionOutcome.ALLOW,
            reason_code="CAPABILITY_NOT_REGISTERED",
            input_digest="digest_1",
            evaluated_at=NOW,
            registry_version=1,
        )

    with pytest.raises(DomainViolationError):
        AuthorizationDecision(
            decision_id="dec_bad_opa",
            action_id="act_1",
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="OK",
            input_digest="digest_1",
            evaluated_at=NOW,
        )


def test_run_budget_and_cancellation_invariants() -> None:
    """Budget reservation stops at max limit and cancelled runs cannot resume or reserve work."""
    run = _sample_run(max_turns=1, max_proposals=1)
    assert run.reserve_model_turn(now=NOW) == 1
    with pytest.raises(DomainViolationError) as turn_err:
        run.reserve_model_turn(now=NOW)
    assert turn_err.value.code == ErrorCode.BUDGET_EXCEEDED

    assert run.reserve_action_proposal(now=NOW) == 1
    with pytest.raises(DomainViolationError) as prop_err:
        run.reserve_action_proposal(now=NOW)
    assert prop_err.value.code == ErrorCode.BUDGET_EXCEEDED

    run.transition_to(RunState.LIMIT_REACHED, now=NOW, limit_reason="MAX_MODEL_TURNS")
    assert run.finished_at == NOW
    with pytest.raises(InvalidStateTransitionError):
        run.transition_to(RunState.RUNNING, now=NOW)


def test_action_and_approval_execution_binding_and_unknown_outcome() -> None:
    """Execution requires matching authorization & valid approval; timeouts remain OUTCOME_UNKNOWN."""
    ca = _sample_action()
    digest = ca.compute_digest(
        action_id="act_1",
        principal_id="user_1",
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
    )
    action = Action(
        action_id="act_1",
        run_id="run_1",
        canonical_action=ca,
        action_digest=digest,
        idempotency_key="idem_1",
        created_at=NOW,
        updated_at=NOW,
    )
    action.mark_validated(now=NOW)

    req_approval = AuthorizationDecision(
        decision_id="dec_1",
        action_id="act_1",
        source=DecisionSource.OPA,
        decision=DecisionOutcome.REQUIRE_APPROVAL,
        reason_code="SUBMISSION_REQUIRES_APPROVAL",
        input_digest=digest,
        evaluated_at=NOW,
        policy_id="expense-policy",
        policy_version="demo-policy-1",
    )
    action.apply_authorization_decision(req_approval, now=NOW)
    assert action.state == ActionState.PENDING_APPROVAL

    # Cannot begin execution while still PENDING_APPROVAL.
    forged_auth = ExecutionAuthorization(
        authorization_id="auth_1",
        action_id="act_1",
        run_id="run_1",
        action_digest=digest,
        decision_id="dec_1",
        authorized_at=NOW,
    )
    with pytest.raises(InvalidStateTransitionError):
        action.begin_execution(forged_auth, now=NOW)

    approval = Approval(
        approval_id="apr_1",
        action_id="act_1",
        run_id="run_1",
        action_digest=digest,
        requester_principal_id="user_1",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
        policy_version="demo-policy-1",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=10),
    )
    approval.decide(decision=ApprovalState.APPROVED, approver_id="approver_1", decided_at=NOW)
    # Identical retry is idempotent; conflicting retry raises CONFLICT.
    approval.decide(decision=ApprovalState.APPROVED, approver_id="approver_1", decided_at=NOW)
    with pytest.raises(DomainViolationError) as conflict_err:
        approval.decide(decision=ApprovalState.REJECTED, approver_id="approver_2", decided_at=NOW)
    assert conflict_err.value.code == ErrorCode.CONFLICT

    # Mismatched action digest at execution invalidates approval.
    with pytest.raises(DomainViolationError) as mismatch_err:
        approval.verify_for_execution(
            action_digest="tampered_digest",
            requester_principal_id="user_1",
            agent_profile_id="expense_assistant",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            now=NOW + timedelta(minutes=1),
        )
    assert mismatch_err.value.code == ErrorCode.APPROVAL_MISMATCH
    assert approval.status == ApprovalState.INVALIDATED

    # Revalidation ALLOW moves PENDING_APPROVAL -> AUTHORIZED -> EXECUTING -> OUTCOME_UNKNOWN.
    allow_dec = AuthorizationDecision(
        decision_id="dec_2",
        action_id="act_1",
        source=DecisionSource.OPA,
        decision=DecisionOutcome.ALLOW,
        reason_code="APPROVED_AND_VALID",
        input_digest=digest,
        evaluated_at=NOW,
        policy_id="expense-policy",
        policy_version="demo-policy-1",
    )
    action.apply_authorization_decision(allow_dec, now=NOW, approval_id="apr_1")
    exec_auth = ExecutionAuthorization(
        authorization_id="auth_2",
        action_id="act_1",
        run_id="run_1",
        action_digest=digest,
        decision_id="dec_2",
        authorized_at=NOW,
        approval_id="apr_1",
    )
    action.begin_execution(exec_auth, now=NOW)
    action.record_execution_result(result_class=ToolResultClass.AMBIGUOUS_TIMEOUT, now=NOW)
    resolved_state: ActionState = action.state
    assert resolved_state == ActionState.OUTCOME_UNKNOWN
    assert action.failure_code == ErrorCode.OUTCOME_UNKNOWN
