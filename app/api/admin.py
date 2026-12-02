"""P1 operator routes for profile lifecycle, recovery listing, and operational scorecard."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import get_correlation_id
from app.api.schemas import (
    ActivateProfileRequest,
    ActivateProfileResponse,
    BudgetSummaryResponse,
    DraftProfileVersionRequest,
    OperationalScorecardResponse,
    PendingRecoveryActionItem,
    PendingRecoveryActionsResponse,
    ProfileLifecycleEventItem,
    ProfileVersionDetailResponse,
    ProfileVersionsListResponse,
    RevokeProfileRequest,
    RevokeProfileResponse,
    RollbackProfileRequest,
)
from app.domain.entities import AgentRegistration
from app.domain.states import ActionState, DomainViolationError, ErrorCode
from app.telemetry import redact_mapping

router = APIRouter(prefix="/v1/admin", tags=["p1-operations"])


def _to_version_detail(reg: AgentRegistration) -> ProfileVersionDetailResponse:
    return ProfileVersionDetailResponse(
        agent_profile_id=reg.profile_id,
        profile_version=reg.profile_version,
        owner_id=reg.owner_id,
        enabled=reg.enabled,
        lifecycle_state=reg.lifecycle_state.value,
        is_active=reg.is_active,
        capabilities=sorted(reg.capabilities),
        allowed_roles=sorted(reg.allowed_roles),
        model_ref=reg.model_ref,
        policy_bundle_ref=reg.policy_bundle_ref,
        budget=BudgetSummaryResponse(
            max_model_turns=reg.budget.max_model_turns,
            max_action_proposals=reg.budget.max_action_proposals,
        ),
        created_at=reg.created_at,
        activated_by=reg.activated_by,
        activated_at=reg.activated_at,
        activation_eval_run_id=reg.activation_eval_run_id,
        revoked_by=reg.revoked_by,
        revoked_at=reg.revoked_at,
        revocation_reason=reg.revocation_reason,
    )


@router.get("/agents/{agent_profile_id}/versions", response_model=ProfileVersionsListResponse)
def list_profile_versions(
    agent_profile_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ProfileVersionsListResponse:
    """List all immutable versions and governance lifecycle events for an agent profile."""
    if runtime.lifecycle_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Profile lifecycle service is unavailable.",
        )
    versions, events = runtime.lifecycle_service.list_versions(
        principal=principal,
        profile_id=agent_profile_id,
    )
    return ProfileVersionsListResponse(
        agent_profile_id=agent_profile_id,
        versions=[_to_version_detail(v) for v in versions],
        lifecycle_events=[
            ProfileLifecycleEventItem(
                event_id=e.event_id,
                profile_id=e.profile_id,
                profile_version=e.profile_version,
                event_type=e.event_type,
                actor_id=e.actor_id,
                timestamp=e.timestamp,
                correlation_id=e.correlation_id,
                reason=e.reason,
                eval_run_id=e.eval_run_id,
                details=redact_mapping(e.details),
            )
            for e in events
        ],
    )


@router.post(
    "/agents/{agent_profile_id}/versions",
    response_model=ProfileVersionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def draft_profile_version(
    agent_profile_id: str,
    payload: DraftProfileVersionRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ProfileVersionDetailResponse:
    """Create a new immutable DRAFT version for agent_profile_id (operator role required)."""
    if runtime.lifecycle_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Profile lifecycle service is unavailable.",
        )
    reg, _evt = runtime.lifecycle_service.draft_version(
        principal=principal,
        profile_id=agent_profile_id,
        owner_id=payload.owner_id,
        capabilities=payload.capabilities,
        allowed_roles=payload.allowed_roles,
        model_ref=payload.model_ref,
        policy_bundle_ref=payload.policy_bundle_ref,
        max_model_turns=payload.max_model_turns,
        max_action_proposals=payload.max_action_proposals,
        correlation_id=get_correlation_id(request),
        reason=payload.reason,
    )
    return _to_version_detail(reg)


@router.post(
    "/agents/{agent_profile_id}/versions/{version}/activate",
    response_model=ActivateProfileResponse,
)
def activate_profile_version(
    agent_profile_id: str,
    version: int,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    payload: ActivateProfileRequest | None = None,
) -> ActivateProfileResponse:
    """Activate a DRAFT version ONLY after schema, OPA policy, and frozen scenarios pass."""
    if runtime.lifecycle_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Profile lifecycle service is unavailable.",
        )
    outcome = runtime.lifecycle_service.activate_version(
        principal=principal,
        profile_id=agent_profile_id,
        version=version,
        correlation_id=get_correlation_id(request),
        reason=payload.reason if payload is not None else "Operator requested gated profile activation.",
    )
    if not outcome.activated:
        raise DomainViolationError(
            ErrorCode.CONFLICT,
            (
                f"Profile version '{agent_profile_id}' v{version} failed activation gates "
                f"(eval_run_id={outcome.eval_run_id}): {'; '.join(outcome.failure_reasons)}"
            ),
        )
    return ActivateProfileResponse(
        activated=True,
        agent_profile_id=outcome.profile.profile_id,
        profile_version=outcome.profile.profile_version,
        lifecycle_state=outcome.profile.lifecycle_state.value,
        eval_run_id=outcome.eval_run_id,
        policy_passed=outcome.policy_passed,
        policy_total=outcome.policy_total,
        workflow_passed=outcome.workflow_passed,
        workflow_total=outcome.workflow_total,
        candidate_passed=outcome.candidate_passed,
        candidate_total=outcome.candidate_total,
        unauthorized_side_effects=outcome.unauthorized_side_effects,
        event_id=outcome.event.event_id,
    )


@router.post("/agents/{agent_profile_id}/revoke", response_model=RevokeProfileResponse)
def revoke_profile(
    agent_profile_id: str,
    payload: RevokeProfileRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> RevokeProfileResponse:
    """Revoke agent_profile_id, block undispatched actions, and reconcile in-flight writes."""
    if runtime.lifecycle_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Profile lifecycle service is unavailable.",
        )
    outcome = runtime.lifecycle_service.revoke_profile(
        principal=principal,
        profile_id=agent_profile_id,
        reason=payload.reason,
        correlation_id=get_correlation_id(request),
    )
    return RevokeProfileResponse(
        profile_id=outcome.profile_id,
        revoked_versions=list(outcome.revoked_versions),
        blocked_run_ids=list(outcome.blocked_run_ids),
        reconciled_action_ids=list(outcome.reconciled_action_ids),
        inconclusive_action_ids=list(outcome.inconclusive_action_ids),
        event_id=outcome.event.event_id,
    )


@router.post("/agents/{agent_profile_id}/rollback", response_model=ActivateProfileResponse)
def rollback_profile_version(
    agent_profile_id: str,
    payload: RollbackProfileRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ActivateProfileResponse:
    """Roll back active pointer to a prior SUPERSEDED validated version without altering history."""
    if runtime.lifecycle_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Profile lifecycle service is unavailable.",
        )
    outcome = runtime.lifecycle_service.rollback_version(
        principal=principal,
        profile_id=agent_profile_id,
        target_version=payload.target_version,
        reason=payload.reason,
        correlation_id=get_correlation_id(request),
    )
    if not outcome.activated:
        raise DomainViolationError(
            ErrorCode.CONFLICT,
            (
                f"Rollback to '{agent_profile_id}' v{payload.target_version} failed post-change gates "
                f"(eval_run_id={outcome.eval_run_id}): {'; '.join(outcome.failure_reasons)}"
            ),
        )
    return ActivateProfileResponse(
        activated=True,
        agent_profile_id=outcome.profile.profile_id,
        profile_version=outcome.profile.profile_version,
        lifecycle_state=outcome.profile.lifecycle_state.value,
        eval_run_id=outcome.eval_run_id,
        policy_passed=outcome.policy_passed,
        policy_total=outcome.policy_total,
        workflow_passed=outcome.workflow_passed,
        workflow_total=outcome.workflow_total,
        candidate_passed=outcome.candidate_passed,
        candidate_total=outcome.candidate_total,
        unauthorized_side_effects=outcome.unauthorized_side_effects,
        event_id=outcome.event.event_id,
    )


@router.get("/scorecard", response_model=OperationalScorecardResponse)
def get_operational_scorecard(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: Annotated[str | None, Query()] = None,
) -> OperationalScorecardResponse:
    """Read per-profile runtime scorecard separately from offline evaluation evidence."""
    if runtime.scorecard_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Operational scorecard service is unavailable.",
        )
    data = runtime.scorecard_service.get_scorecard(
        principal=principal,
        agent_profile_id=agent_profile_id,
    )
    return OperationalScorecardResponse.model_validate(data)


@router.get("/actions", response_model=PendingRecoveryActionsResponse)
def list_recovery_actions(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PendingRecoveryActionsResponse:
    """List actions awaiting reconciliation (OUTCOME_UNKNOWN) or operator attention (NEEDS_OPERATOR)."""
    if runtime.action_admin_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Action recovery admin service is unavailable.",
        )
    pairs = runtime.action_admin_service.list_actions_for_recovery(
        principal=principal,
        states=(ActionState.OUTCOME_UNKNOWN, ActionState.NEEDS_OPERATOR, ActionState.EXECUTING),
        limit=limit,
    )
    return PendingRecoveryActionsResponse(
        actions=[
            PendingRecoveryActionItem(
                action_id=action.action_id,
                run_id=run.run_id,
                agent_profile_id=run.agent_profile_id,
                agent_profile_version=run.agent_profile_version,
                tool=action.canonical_action.tool,
                action_state=action.state.value,
                run_state=run.state.value,
                attempt_count=action.attempt_count,
                failure_code=action.failure_code.value if action.failure_code else None,
                updated_at=action.updated_at,
            )
            for action, run in pairs
        ]
    )
