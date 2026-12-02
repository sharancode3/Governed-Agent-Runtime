"""Role-scoped operational telemetry query, aggregation, and run feedback endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import resolve_correlation_id
from app.api.schemas import (
    RunFeedbackItem,
    RunFeedbackListResponse,
    SubmitRunFeedbackRequest,
    TelemetryRecordItem,
    TelemetryRecordsResponse,
    TelemetrySummaryResponse,
)
from app.domain.entities import RunFeedback, TelemetryRecord
from app.domain.states import DomainViolationError, ErrorCode
from app.telemetry import redact_mapping

router = APIRouter(prefix="/v1", tags=["telemetry"])


def _to_telemetry_item(record: TelemetryRecord) -> TelemetryRecordItem:
    return TelemetryRecordItem(
        record_id=record.record_id,
        schema_version=record.schema_version,
        trace_id=record.trace_id,
        span_id=record.span_id,
        correlation_id=record.correlation_id,
        tenant_id=record.tenant_id,
        category=record.category,
        event_type=record.event_type,
        actor_type=record.actor_type,
        actor_id=record.actor_id,
        outcome_category=record.outcome_category.value,
        event_time=record.event_time,
        ingested_at=record.ingested_at,
        asset_id=record.asset_id,
        agent_profile_id=record.agent_profile_id,
        agent_profile_version=record.agent_profile_version,
        risk_tier=record.risk_tier,
        provider=record.provider,
        model_ref=record.model_ref,
        policy_version=record.policy_version,
        build_version=record.build_version,
        eval_run_id=record.eval_run_id,
        eval_version=record.eval_version,
        incident_id=record.incident_id,
        run_id=record.run_id,
        action_id=record.action_id,
        approval_id=record.approval_id,
        tool_name=record.tool_name,
        dependency_name=record.dependency_name,
        reason_code=record.reason_code,
        error_code=record.error_code,
        latency_ms=record.latency_ms,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        attributes=redact_mapping(dict(record.attributes)),
    )


def _to_feedback_item(feedback: RunFeedback) -> RunFeedbackItem:
    return RunFeedbackItem(
        feedback_id=feedback.feedback_id,
        run_id=feedback.run_id,
        tenant_id=feedback.tenant_id,
        principal_id=feedback.principal_id,
        rating=feedback.rating.value,
        category=feedback.category,
        comment=feedback.comment,
        created_at=feedback.created_at,
    )


@router.get("/telemetry/records", response_model=TelemetryRecordsResponse)
def list_telemetry_records(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    run_id: str | None = None,
    action_id: str | None = None,
    correlation_id: str | None = None,
    category: str | None = None,
    outcome_category: str | None = None,
    agent_profile_id: str | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TelemetryRecordsResponse:
    """List redacted operational telemetry records enforcing tenant & run-ownership RBAC."""
    if runtime.telemetry_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Telemetry service is not configured.",
        )
    records, total = runtime.telemetry_service.list_records(
        principal=principal,
        run_id=run_id,
        action_id=action_id,
        correlation_id=correlation_id,
        category=category,
        outcome_category=outcome_category,
        agent_profile_id=agent_profile_id,
        created_after=created_after,
        created_before=created_before,
        limit=limit,
        offset=offset,
    )
    return TelemetryRecordsResponse(
        total=total,
        limit=limit,
        offset=offset,
        records=[_to_telemetry_item(rec) for rec in records],
    )


@router.get("/telemetry/summary", response_model=TelemetrySummaryResponse)
def get_telemetry_summary(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: str | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
) -> TelemetrySummaryResponse:
    """Summarize operational telemetry inside an explicit time window without fabricating missing zeroes."""
    if runtime.telemetry_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Telemetry service is not configured.",
        )
    raw = runtime.telemetry_service.get_summary(
        principal=principal,
        agent_profile_id=agent_profile_id,
        created_after=created_after,
        created_before=created_before,
    )
    health_raw = raw["exporter_health"]
    if not isinstance(health_raw, dict):
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Telemetry exporter health metadata is unavailable.",
        )
    return TelemetrySummaryResponse.model_validate(raw)


@router.post(
    "/runs/{run_id}/feedback",
    response_model=RunFeedbackItem,
    status_code=status.HTTP_201_CREATED,
)
def submit_run_feedback(
    run_id: str,
    payload: SubmitRunFeedbackRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> RunFeedbackItem:
    """Record qualitative human feedback bound to an authorized Run."""
    if runtime.telemetry_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Telemetry service is not configured.",
        )
    correlation_id = resolve_correlation_id(
        getattr(request.state, "correlation_id", None)
    )
    feedback = runtime.telemetry_service.submit_feedback(
        principal=principal,
        run_id=run_id,
        rating=payload.rating,
        category=payload.category,
        comment=payload.comment,
        correlation_id=correlation_id,
    )
    return _to_feedback_item(feedback)


@router.get("/runs/{run_id}/feedback", response_model=RunFeedbackListResponse)
def list_run_feedback(
    run_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> RunFeedbackListResponse:
    """List qualitative feedback entries for an authorized Run."""
    if runtime.telemetry_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Telemetry service is not configured.",
        )
    items = runtime.telemetry_service.list_feedback(principal=principal, run_id=run_id)
    return RunFeedbackListResponse(
        run_id=run_id,
        total=len(items),
        feedback=[_to_feedback_item(fb) for fb in items],
    )
