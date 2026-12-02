"""Versioned run lifecycle routes (/v1/runs) enforcing server identity and idempotency."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Body, Header, Query, Request, Response, status

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import get_correlation_id
from app.api.schemas import (
    AuditEventItem,
    CancelRunRequest,
    CancelRunResponse,
    CreateRunRequest,
    CreateRunResponse,
    RunDetailResponse,
    RunEventsResponse,
    RunListResponse,
    RunSummaryItem,
    RunUsageSummary,
)
from app.domain.entities import Run
from app.domain.states import DomainViolationError, ErrorCode, RunState
from app.telemetry import redact_mapping, redact_text

router = APIRouter(prefix="/v1/runs", tags=["runs"])

_IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


def _validate_idempotency_key(raw_key: str | None) -> str:
    if raw_key is None:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            "Idempotency-Key header is required for run creation.",
        )
    cleaned = raw_key.strip()
    if not _IDEMPOTENCY_KEY_PATTERN.fullmatch(cleaned):
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            "Idempotency-Key header has invalid format.",
        )
    return cleaned


def _to_run_detail(run: Run) -> RunDetailResponse:
    return RunDetailResponse(
        run_id=run.run_id,
        state=run.state.value,
        agent_profile_id=run.agent_profile_id,
        agent_profile_version=run.agent_profile_version,
        policy_version=run.policy_version,
        build_version=run.build_version,
        effective_model_ref=run.effective_model_ref,
        task_summary=redact_text(run.task_summary),
        pending_approval_id=run.pending_approval_id,
        failure_code=run.failure_code.value if run.failure_code else None,
        limit_reason=run.limit_reason,
        usage=RunUsageSummary(
            consumed_model_turns=run.consumed_model_turns,
            max_model_turns=run.budget.max_model_turns,
            consumed_action_proposals=run.consumed_action_proposals,
            max_action_proposals=run.budget.max_action_proposals,
        ),
        correlation_id=run.correlation_id,
        created_at=run.created_at,
        updated_at=run.updated_at,
        finished_at=run.finished_at,
    )


def _to_run_summary(run: Run) -> RunSummaryItem:
    return RunSummaryItem(
        run_id=run.run_id,
        principal_id=run.principal_id,
        state=run.state.value,
        agent_profile_id=run.agent_profile_id,
        agent_profile_version=run.agent_profile_version,
        policy_version=run.policy_version,
        build_version=run.build_version,
        effective_model_ref=run.effective_model_ref,
        task_summary=redact_text(run.task_summary),
        pending_approval_id=run.pending_approval_id,
        failure_code=run.failure_code.value if run.failure_code else None,
        limit_reason=run.limit_reason,
        usage=RunUsageSummary(
            consumed_model_turns=run.consumed_model_turns,
            max_model_turns=run.budget.max_model_turns,
            consumed_action_proposals=run.consumed_action_proposals,
            max_action_proposals=run.budget.max_action_proposals,
        ),
        correlation_id=run.correlation_id,
        created_at=run.created_at,
        updated_at=run.updated_at,
        finished_at=run.finished_at,
    )


@router.get("", response_model=RunListResponse)
def list_runs(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    state: Annotated[RunState | None, Query()] = None,
    agent_profile_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    requester_principal_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    created_after: Annotated[datetime | None, Query()] = None,
    created_before: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunListResponse:
    """List paginated runs strictly scoped to owner (requester) or tenant (operator)."""
    runs, total = runtime.run_service.list_runs(
        principal=principal,
        state=state,
        agent_profile_id=agent_profile_id,
        requester_principal_id=requester_principal_id,
        created_after=created_after,
        created_before=created_before,
        limit=limit,
        offset=offset,
    )
    return RunListResponse(
        total=total,
        limit=limit,
        offset=offset,
        runs=[_to_run_summary(r) for r in runs],
    )


@router.post(
    "",
    response_model=CreateRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_run(
    payload: CreateRunRequest,
    request: Request,
    response: Response,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> CreateRunResponse:
    """Resolve authorized profile selector, pin immutable version, and create/replay Run."""
    from app.api.errors import resolve_correlation_id

    valid_key = _validate_idempotency_key(idempotency_key)
    raw_header_corr = request.headers.get("X-Correlation-ID")
    if raw_header_corr and raw_header_corr.strip():
        correlation_id = get_correlation_id(request)
    elif payload.client_request_id:
        correlation_id = resolve_correlation_id(payload.client_request_id)
        request.state.correlation_id = correlation_id
    else:
        correlation_id = get_correlation_id(request)
    run, replayed = runtime.run_service.create_run(
        principal=principal,
        agent_profile_id=payload.agent_profile_id,
        task_summary=payload.task,
        correlation_id=correlation_id,
        idempotency_key=valid_key,
    )
    if (
        not replayed
        and request.app.state.settings.auto_execute_runs
        and runtime.orchestrator is not None
    ):
        orch_result = runtime.orchestrator.execute_run(
            run_id=run.run_id,
            principal=principal,
        )
        run = orch_result.run
    if replayed:
        response.status_code = status.HTTP_200_OK
    return CreateRunResponse(
        run_id=run.run_id,
        state=run.state.value,
        agent_profile_id=run.agent_profile_id,
        agent_profile_version=run.agent_profile_version,
        policy_version=run.policy_version,
        build_version=run.build_version,
        effective_model_ref=run.effective_model_ref,
        created_at=run.created_at,
        status_url=f"/v1/runs/{run.run_id}",
    )


@router.get("/{run_id}", response_model=RunDetailResponse)
def get_run(
    run_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> RunDetailResponse:
    """Read authorized run status, pinned profile metadata, and budget usage."""
    run = runtime.run_service.get_run(principal=principal, run_id=run_id)
    return _to_run_detail(run)


@router.get("/{run_id}/events", response_model=RunEventsResponse)
def get_run_events(
    run_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunEventsResponse:
    """Read paginated, redacted audit event timeline for an authorized Run."""
    events, total = runtime.run_service.list_run_events(
        principal=principal,
        run_id=run_id,
        limit=limit,
        offset=offset,
    )
    items = [
        AuditEventItem(
            event_id=evt.event_id,
            run_id=evt.run_id,
            action_id=evt.action_id,
            event_type=evt.event_type,
            actor_type=evt.actor_type,
            actor_id=evt.actor_id,
            timestamp=evt.timestamp,
            registry_version=evt.registry_version,
            policy_version=evt.policy_version,
            build_version=evt.build_version,
            correlation_id=evt.correlation_id,
            details=redact_mapping(evt.details),
        )
        for evt in events
    ]
    return RunEventsResponse(
        run_id=run_id,
        total=total,
        limit=limit,
        offset=offset,
        events=items,
    )


@router.post("/{run_id}/cancel", response_model=CancelRunResponse)
def cancel_run(
    run_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    payload: Annotated[CancelRunRequest | None, Body()] = None,
) -> CancelRunResponse:
    """Request cancellation when run state permits and no in-flight write awaits reconciliation."""
    run, invalidated = runtime.run_service.cancel_run(
        principal=principal,
        run_id=run_id,
        reason=payload.reason if payload is not None else None,
    )
    return CancelRunResponse(
        run_id=run.run_id,
        state=run.state.value,
        cancelled_at=run.finished_at or run.updated_at,
        pending_approval_invalidated=invalidated,
    )
