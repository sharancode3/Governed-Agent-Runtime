"""P1 routes for action recovery inspection, read-only reconciliation, and manual resolution."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import get_correlation_id
from app.api.schemas import (
    ActionDetailResponse,
    ActionResolutionSummaryItem,
    ManualResolutionRequest,
    ManualResolutionResponse,
    ReconcileActionResponse,
    ToolExecutionSummaryItem,
)
from app.domain.states import DomainViolationError, ErrorCode, ManualResolutionOutcome

router = APIRouter(prefix="/v1/actions", tags=["actions"])


@router.get("/{action_id}", response_model=ActionDetailResponse)
def get_action_detail(
    action_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ActionDetailResponse:
    """Read action state, execution records, and manual resolution summary in caller scope."""
    if runtime.action_admin_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Action inspection service is unavailable.",
        )
    view = runtime.action_admin_service.get_action_detail(
        principal=principal,
        action_id=action_id,
    )
    res_item = (
        ActionResolutionSummaryItem(
            resolution_id=view.resolution.resolution_id,
            operator_id=view.resolution.operator_id,
            resolution=view.resolution.resolution.value,
            evidence_ref=view.resolution.evidence_ref,
            reason=view.resolution.reason,
            resolved_at=view.resolution.resolved_at,
            correlation_id=view.resolution.correlation_id,
        )
        if view.resolution is not None
        else None
    )
    return ActionDetailResponse(
        action_id=view.action.action_id,
        run_id=view.action.run_id,
        state=view.action.state.value,
        tool=view.action.canonical_action.tool,
        result_class=view.action.result_class.value if view.action.result_class else None,
        failure_code=view.action.failure_code.value if view.action.failure_code else None,
        attempt_count=view.action.attempt_count,
        authorization_decision_id=view.action.authorization_decision_id,
        approval_id=view.action.approval_id,
        executions=[
            ToolExecutionSummaryItem(
                execution_id=e.execution_id,
                attempt_sequence=e.attempt_sequence,
                downstream_idempotency_key=e.downstream_idempotency_key,
                dispatched_at=e.dispatched_at,
                responded_at=e.responded_at,
                result_class=e.result_class.value if e.result_class else None,
                outcome_ref=e.outcome_ref,
                error_code=e.error_code.value if e.error_code else None,
            )
            for e in view.executions
        ],
        manual_resolution=res_item,
        created_at=view.action.created_at,
        updated_at=view.action.updated_at,
    )


@router.post("/{action_id}/reconcile", response_model=ReconcileActionResponse)
def reconcile_action(
    action_id: str,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ReconcileActionResponse:
    """Trigger a read-only reconciliation check by downstream idempotency key (operator only)."""
    if runtime.action_admin_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Action recovery admin service is unavailable.",
        )
    res = runtime.action_admin_service.trigger_reconciliation(
        principal=principal,
        action_id=action_id,
        correlation_id=get_correlation_id(request),
    )
    return ReconcileActionResponse(
        action_id=res.action.action_id,
        run_id=res.run.run_id,
        action_state=res.action.state.value,
        run_state=res.run.state.value,
        reconciliation_outcome=res.outcome,
        executions=[
            ToolExecutionSummaryItem(
                execution_id=e.execution_id,
                attempt_sequence=e.attempt_sequence,
                downstream_idempotency_key=e.downstream_idempotency_key,
                dispatched_at=e.dispatched_at,
                responded_at=e.responded_at,
                result_class=e.result_class.value if e.result_class else None,
                outcome_ref=e.outcome_ref,
                error_code=e.error_code.value if e.error_code else None,
            )
            for e in res.executions
        ],
    )


@router.post("/{action_id}/resolution", response_model=ManualResolutionResponse)
def resolve_action_manually(
    action_id: str,
    payload: ManualResolutionRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ManualResolutionResponse:
    """Record an evidence-backed manual resolution for a NEEDS_OPERATOR action (operator only)."""
    if runtime.action_admin_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Action recovery admin service is unavailable.",
        )
    outcome = runtime.action_admin_service.record_manual_resolution(
        principal=principal,
        action_id=action_id,
        resolution=ManualResolutionOutcome(payload.resolution),
        evidence_ref=payload.evidence_ref,
        reason=payload.reason,
        correlation_id=get_correlation_id(request),
    )
    return ManualResolutionResponse(
        resolution_id=outcome.resolution.resolution_id,
        action_id=outcome.action.action_id,
        run_id=outcome.run.run_id,
        action_state=outcome.action.state.value,
        run_state=outcome.run.state.value,
        resolution=outcome.resolution.resolution.value,
        evidence_ref=outcome.resolution.evidence_ref,
        resolved_at=outcome.resolution.resolved_at,
    )
