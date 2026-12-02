"""Phase 04 Incident lifecycle, dependency circuit breakers, and regional failover endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, status

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import resolve_correlation_id
from app.api.schemas import (
    BreakersResponse,
    ContainIncidentRequest,
    ContainIncidentResponse,
    ControlBreakerRequest,
    CreateIncidentRequest,
    CreateIncidentResponse,
    DependencyBreakerItem,
    DetectionSweepRequest,
    DetectionSweepResponse,
    IncidentDetailResponse,
    IncidentEventItem,
    IncidentListResponse,
    IncidentSummaryItem,
    RegionalOutageResponse,
    ResolveIncidentRequest,
    SimulateRegionalOutageRequest,
    TriageIncidentRequest,
)
from app.domain.entities import DependencyBreakerStatus, Incident, IncidentEvent
from app.domain.states import DomainViolationError, ErrorCode

router = APIRouter(prefix="/v1", tags=["resilience"])


def _to_incident_item(inc: Incident) -> IncidentSummaryItem:
    return IncidentSummaryItem(
        incident_id=inc.incident_id,
        tenant_id=inc.tenant_id,
        dedup_key=inc.dedup_key,
        trigger_type=inc.trigger_type.value,
        source=inc.source,
        title=inc.title,
        severity=inc.severity.value,
        severity_rationale=inc.severity_rationale,
        state=inc.state.value,
        affected_asset_ids=list(inc.affected_asset_ids),
        affected_profile_ids=list(inc.affected_profile_ids),
        affected_run_ids=list(inc.affected_run_ids),
        affected_action_ids=list(inc.affected_action_ids),
        evidence_refs=list(inc.evidence_refs),
        owner_id=inc.owner_id,
        acknowledged_by=inc.acknowledged_by,
        acknowledged_at=inc.acknowledged_at,
        containment_action=inc.containment_action,
        containment_notes=inc.containment_notes,
        resolution_summary=inc.resolution_summary,
        closure_reason=inc.closure_reason,
        signal_count=inc.signal_count,
        first_seen_at=inc.first_seen_at,
        last_seen_at=inc.last_seen_at,
        resolved_at=inc.resolved_at,
        created_at=inc.created_at,
        updated_at=inc.updated_at,
    )


def _to_incident_event_item(evt: IncidentEvent) -> IncidentEventItem:
    return IncidentEventItem(
        event_id=evt.event_id,
        incident_id=evt.incident_id,
        tenant_id=evt.tenant_id,
        event_type=evt.event_type,
        from_state=evt.from_state,
        to_state=evt.to_state,
        actor_id=evt.actor_id,
        correlation_id=evt.correlation_id,
        reason=evt.reason,
        details=dict(evt.details),
        created_at=evt.created_at,
    )


def _to_breaker_item(status_obj: DependencyBreakerStatus) -> DependencyBreakerItem:
    return DependencyBreakerItem(
        dependency_name=status_obj.dependency_name,
        state=status_obj.state.value,
        failure_count=status_obj.failure_count,
        failure_threshold=status_obj.failure_threshold,
        cooldown_seconds=status_obj.cooldown_seconds,
        half_open_probe_in_flight=status_obj.half_open_probe_in_flight,
        opened_at=status_obj.opened_at,
        next_probe_at=status_obj.next_probe_at,
        last_failure_code=status_obj.last_failure_code,
        last_state_change_at=status_obj.last_state_change_at,
        paused_by_operator=status_obj.paused_by_operator,
        paused_reason=status_obj.paused_reason,
    )


@router.get("/incidents", response_model=IncidentListResponse)
def list_incidents(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    state: str | None = None,
    severity: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IncidentListResponse:
    """List tenant-scoped operational incidents (operator or approver role)."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    items, total = runtime.incident_service.list_incidents(
        principal=principal,
        state=state,
        severity=severity,
        limit=limit,
        offset=offset,
    )
    return IncidentListResponse(
        total=total,
        limit=limit,
        offset=offset,
        incidents=[_to_incident_item(inc) for inc in items],
    )


@router.post(
    "/incidents",
    response_model=CreateIncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_or_dedup_incident(
    payload: CreateIncidentRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> CreateIncidentResponse:
    """Create a manual incident or correlate against an existing open incident by dedup_key."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    inc, created = runtime.incident_service.create_manual_incident(
        principal=principal,
        trigger_type=payload.trigger_type,
        title=payload.title,
        severity=payload.severity,
        severity_rationale=payload.severity_rationale,
        dedup_key=payload.dedup_key,
        affected_profile_ids=tuple(payload.affected_profile_ids),
        affected_run_ids=tuple(payload.affected_run_ids),
        affected_action_ids=tuple(payload.affected_action_ids),
        evidence_refs=tuple(payload.evidence_refs),
        correlation_id=correlation_id,
    )
    return CreateIncidentResponse(created=created, incident=_to_incident_item(inc))


@router.post("/incidents/detect", response_model=DetectionSweepResponse)
def run_detection_sweep(
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    payload: DetectionSweepRequest | None = None,
) -> DetectionSweepResponse:
    """Run deterministic incident detection rules over breakers, evals, telemetry, and OUTCOME_UNKNOWN actions."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    res = runtime.incident_service.run_detection_sweep(
        principal=principal,
        window_minutes=payload.window_minutes if payload else 60,
        correlation_id=correlation_id,
    )
    return DetectionSweepResponse(
        rule_version=str(res["rule_version"]),
        evaluated_at=res["evaluated_at"],
        created_count=int(res["created_count"]),
        deduplicated_count=int(res["deduplicated_count"]),
        incidents=[_to_incident_item(i) for i in res["incidents"]],
    )


@router.get("/incidents/{incident_id}", response_model=IncidentDetailResponse)
def get_incident_detail(
    incident_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> IncidentDetailResponse:
    """Inspect single incident record and append-only event timeline."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    inc, events = runtime.incident_service.get_incident_detail(
        principal=principal,
        incident_id=incident_id,
    )
    return IncidentDetailResponse(
        incident=_to_incident_item(inc),
        events=[_to_incident_event_item(evt) for evt in events],
    )


@router.post("/incidents/{incident_id}/triage", response_model=IncidentSummaryItem)
def triage_incident(
    incident_id: str,
    payload: TriageIncidentRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> IncidentSummaryItem:
    """Acknowledge, assign owner/severity, and transition DETECTED -> TRIAGED."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    updated = runtime.incident_service.triage_incident(
        principal=principal,
        incident_id=incident_id,
        owner_id=payload.owner_id,
        severity=payload.severity,
        reason=payload.reason,
        correlation_id=correlation_id,
    )
    return _to_incident_item(updated)


@router.post("/incidents/{incident_id}/contain", response_model=ContainIncidentResponse)
def contain_incident(
    incident_id: str,
    payload: ContainIncidentRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ContainIncidentResponse:
    """Preview (dry_run=true) or idempotently apply concrete audited containment."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    res = runtime.incident_service.contain_incident(
        principal=principal,
        incident_id=incident_id,
        action=payload.action,
        target_id=payload.target_id,
        reason=payload.reason,
        dry_run=payload.dry_run,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )
    return ContainIncidentResponse(
        dry_run=bool(res["dry_run"]),
        applied=bool(res["applied"]),
        replayed=bool(res["replayed"]),
        incident=_to_incident_item(res["incident"]),
        impact_preview=dict(res["impact_preview"]),
        notes=str(res["notes"]),
    )


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentSummaryItem)
def resolve_incident(
    incident_id: str,
    payload: ResolveIncidentRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> IncidentSummaryItem:
    """Resolve an incident with mandatory evidence; blocks closure while linked actions remain OUTCOME_UNKNOWN."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    resolved = runtime.incident_service.resolve_incident(
        principal=principal,
        incident_id=incident_id,
        resolution_summary=payload.resolution_summary,
        closure_reason=payload.closure_reason,
        evidence_refs=tuple(payload.evidence_refs),
        correlation_id=correlation_id,
    )
    return _to_incident_item(resolved)


@router.get("/resilience/breakers", response_model=BreakersResponse)
def list_dependency_breakers(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> BreakersResponse:
    """Inspect current states of named measurable dependency circuit breakers."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    return BreakersResponse(
        breakers=[_to_breaker_item(b) for b in runtime.incident_service.list_breakers(principal=principal)]
    )


@router.post("/resilience/breakers/{dependency_name}/control", response_model=DependencyBreakerItem)
def control_dependency_breaker(
    dependency_name: str,
    payload: ControlBreakerRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> DependencyBreakerItem:
    """Operator PAUSE, TRIP, PROBE, or RESET for a named dependency breaker."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    updated = runtime.incident_service.control_breaker(
        principal=principal,
        dependency_name=dependency_name,
        action=payload.action,
        reason=payload.reason,
        correlation_id=correlation_id,
    )
    return _to_breaker_item(updated)


@router.post("/resilience/regional-outage", response_model=RegionalOutageResponse)
def simulate_regional_outage(
    payload: SimulateRegionalOutageRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> RegionalOutageResponse:
    """Trigger or clear synthetic region_primary outage verifying risk-tier fallback or human takeover."""
    if runtime.incident_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Incident and resilience service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    res = runtime.incident_service.simulate_regional_outage(
        principal=principal,
        outage_active=payload.outage_active,
        primary_model_ref=payload.primary_model_ref,
        risk_tier=payload.risk_tier,
        approved_downgrade=payload.approved_downgrade,
        reason=payload.reason,
        correlation_id=correlation_id,
    )
    inc_obj = res.get("incident")
    return RegionalOutageResponse(
        synthetic_simulation=bool(res["synthetic_simulation"]),
        outage_active=bool(res["outage_active"]),
        region_primary_state=str(res["region_primary_state"]),
        risk_tier=str(res["risk_tier"]),
        fallback_allowed=bool(res["fallback_allowed"]),
        selected_model_ref=res.get("selected_model_ref"),
        selected_route=str(res["selected_route"]),
        degrade_mode=str(res["degrade_mode"]),
        requires_human_takeover=bool(res["requires_human_takeover"]),
        reason=str(res["reason"]),
        incident=_to_incident_item(inc_obj) if isinstance(inc_obj, Incident) else None,
    )
