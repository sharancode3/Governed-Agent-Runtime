"""Versioned human-approval inspection and one-time decision routes (/v1/approvals)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import get_correlation_id
from app.api.schemas import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalListResponse,
    ApprovalSummaryItem,
)
from app.application.approval_service import ApprovalView
from app.domain.states import ApprovalState
from app.telemetry import redact_mapping

router = APIRouter(prefix="/v1/approvals", tags=["approvals"])


def _to_approval_item(view: ApprovalView) -> ApprovalSummaryItem:
    apr = view.approval
    act = view.action
    return ApprovalSummaryItem(
        approval_id=apr.approval_id,
        action_id=apr.action_id,
        run_id=apr.run_id,
        status=apr.status.value,
        requester_principal_id=apr.requester_principal_id,
        agent_profile_id=apr.agent_profile_id,
        agent_profile_version=apr.agent_profile_version,
        policy_version=apr.policy_version,
        tool=act.canonical_action.tool,
        target=redact_mapping(act.canonical_action.target),
        arguments=redact_mapping(act.canonical_action.arguments),
        resource_version=act.canonical_action.resource_version,
        action_digest=apr.action_digest,
        reason_code=view.decision.reason_code if view.decision else None,
        created_at=apr.created_at,
        expires_at=apr.expires_at,
        decided_at=apr.decided_at,
        approver_id=apr.approver_id,
        decision_comment=apr.decision_comment,
    )


@router.get("", response_model=ApprovalListResponse)
def list_approvals(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    approval_status: Annotated[
        ApprovalState | None, Query(alias="status")
    ] = ApprovalState.PENDING,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApprovalListResponse:
    """List pending approvals inside authorized approver tenant scope."""
    items, total = runtime.approval_service.list_approvals(
        principal=principal,
        status=approval_status,
        limit=limit,
        offset=offset,
    )
    return ApprovalListResponse(
        total=total,
        limit=limit,
        offset=offset,
        approvals=[_to_approval_item(v) for v in items],
    )


@router.get("/{approval_id}", response_model=ApprovalSummaryItem)
def get_approval_detail(
    approval_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ApprovalSummaryItem:
    """Inspect exact normalized action details and digest for one approval."""
    view = runtime.approval_service.get_approval(principal=principal, approval_id=approval_id)
    return _to_approval_item(view)


@router.post("/{approval_id}/decision", response_model=ApprovalDecisionResponse)
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> ApprovalDecisionResponse:
    """Submit a one-time human APPROVE/REJECT decision with pre-dispatch revalidation."""
    target_state = (
        ApprovalState.APPROVED if payload.decision == "APPROVE" else ApprovalState.REJECTED
    )
    outcome = runtime.approval_service.decide_approval(
        principal=principal,
        approval_id=approval_id,
        decision=target_state,
        comment=payload.comment,
        correlation_id=get_correlation_id(request),
    )
    return ApprovalDecisionResponse(
        approval_id=outcome.approval.approval_id,
        approval_state=outcome.approval.status.value,
        run_id=outcome.run.run_id,
        action_state=outcome.action.state.value,
        replayed=outcome.replayed,
    )
