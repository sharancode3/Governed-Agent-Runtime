"""Phase 04 Incident lifecycle, containment dry-run/idempotency, breaker control, and failover service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Any
from uuid import uuid4

from app.application.profile_lifecycle_service import ProfileLifecycleService
from app.configuration.settings import DEFAULT_BUILD_VERSION
from app.domain.entities import (
    AuditEvent,
    DependencyBreakerStatus,
    Incident,
    IncidentEvent,
    OnlineEvalSample,
    PrincipalContext,
    canonical_sha256,
)
from app.domain.ports import (
    ActionResolutionStorePort,
    EvaluationAssuranceStorePort,
    IncidentAndResilienceStorePort,
    TelemetryPort,
    TelemetryStorePort,
    WorkflowStorePort,
)
from app.domain.states import (
    ActionState,
    ContainmentActionType,
    DomainViolationError,
    ErrorCode,
    IncidentSeverity,
    IncidentState,
    IncidentTriggerType,
    RiskTier,
    validate_incident_transition,
)
from app.evaluation.models import EvaluationStorePort
from app.recovery.resilience import (
    DEFAULT_DETECTION_THRESHOLDS,
    DETECTION_RULE_VERSION,
    CircuitBreakerRegistry,
    DetectedIncidentCandidate,
    FallbackDecision,
    evaluate_detection_rules,
    select_compatible_fallback,
)
from app.recovery.service import RecoveryService
from app.telemetry import redact_text

_READ_ROLES = frozenset({"operator", "approver"})

_SEVERITY_RANK: dict[IncidentSeverity, int] = {
    IncidentSeverity.LOW: 1,
    IncidentSeverity.MEDIUM: 2,
    IncidentSeverity.HIGH: 3,
    IncidentSeverity.CRITICAL: 4,
}


def _require_reader(principal: PrincipalContext) -> None:
    if not (principal.roles & _READ_ROLES):
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Operator or approver role is required to inspect incidents and circuit breakers.",
        )


def _require_operator(principal: PrincipalContext) -> None:
    if "operator" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Operator role is required for incident triage, containment, resolution, and breaker control.",
        )


class InMemoryIncidentAndResilienceRepository(IncidentAndResilienceStorePort):
    """Thread-safe in-memory Phase 04 store preserving deduplication, append-only events, and idempotency."""

    def __init__(self) -> None:
        self._incidents: dict[str, Incident] = {}
        self._events: dict[str, list[IncidentEvent]] = {}
        self._breakers: dict[str, DependencyBreakerStatus] = {}
        self._suspensions: dict[str, dict[str, Any]] = {}
        self._containment_idem: dict[tuple[str, str], tuple[str, dict[str, object]]] = {}
        self._lock = RLock()

    def upsert_or_dedup_incident(
        self,
        *,
        incident: Incident,
        event: IncidentEvent,
    ) -> tuple[Incident, bool]:
        with self._lock:
            existing = next(
                (
                    inc
                    for inc in self._incidents.values()
                    if inc.tenant_id == incident.tenant_id
                    and inc.dedup_key == incident.dedup_key
                    and inc.state != IncidentState.RESOLVED
                ),
                None,
            )
            if existing is None:
                self._incidents[incident.incident_id] = incident
                self._events[incident.incident_id] = [event]
                return incident, True

            merged_sev = (
                incident.severity
                if _SEVERITY_RANK[incident.severity] > _SEVERITY_RANK[existing.severity]
                else existing.severity
            )
            merged_inc = Incident(
                incident_id=existing.incident_id,
                tenant_id=existing.tenant_id,
                dedup_key=existing.dedup_key,
                trigger_type=existing.trigger_type,
                source=existing.source,
                title=existing.title,
                severity=merged_sev,
                severity_rationale=incident.severity_rationale,
                state=existing.state,
                affected_asset_ids=tuple(
                    sorted(set(existing.affected_asset_ids) | set(incident.affected_asset_ids))
                ),
                affected_profile_ids=tuple(
                    sorted(set(existing.affected_profile_ids) | set(incident.affected_profile_ids))
                ),
                affected_run_ids=tuple(
                    sorted(set(existing.affected_run_ids) | set(incident.affected_run_ids))
                ),
                affected_action_ids=tuple(
                    sorted(set(existing.affected_action_ids) | set(incident.affected_action_ids))
                ),
                evidence_refs=tuple(
                    sorted(set(existing.evidence_refs) | set(incident.evidence_refs))
                )[:50],
                owner_id=existing.owner_id,
                acknowledged_by=existing.acknowledged_by,
                acknowledged_at=existing.acknowledged_at,
                containment_action=existing.containment_action,
                containment_notes=existing.containment_notes,
                resolution_summary=existing.resolution_summary,
                closure_reason=existing.closure_reason,
                signal_count=existing.signal_count + 1,
                first_seen_at=existing.first_seen_at,
                last_seen_at=max(existing.last_seen_at, incident.last_seen_at),
                resolved_at=existing.resolved_at,
                created_at=existing.created_at,
                updated_at=incident.updated_at,
            )
            corr_evt = IncidentEvent(
                event_id=event.event_id,
                incident_id=existing.incident_id,
                tenant_id=existing.tenant_id,
                event_type="INCIDENT_SIGNAL_CORRELATED",
                from_state=existing.state.value,
                to_state=existing.state.value,
                actor_id=event.actor_id,
                correlation_id=event.correlation_id,
                reason=f"Correlated duplicate signal #{merged_inc.signal_count}: {event.reason}",
                details={"signal_count": merged_inc.signal_count, "dedup_key": existing.dedup_key},
                created_at=event.created_at,
            )
            self._incidents[existing.incident_id] = merged_inc
            self._events.setdefault(existing.incident_id, []).append(corr_evt)
            return merged_inc, False

    def get_incident(self, incident_id: str) -> Incident | None:
        with self._lock:
            return self._incidents.get(incident_id)

    def list_incidents(
        self,
        *,
        tenant_id: str,
        state: IncidentState | None = None,
        severity: IncidentSeverity | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        with self._lock:
            filtered = [
                inc
                for inc in self._incidents.values()
                if inc.tenant_id == tenant_id
                and (state is None or inc.state == state)
                and (severity is None or inc.severity == severity)
            ]
        ordered = sorted(filtered, key=lambda i: (i.last_seen_at, i.incident_id), reverse=True)
        return ordered[offset : offset + limit], len(ordered)

    def list_incident_events(self, incident_id: str) -> list[IncidentEvent]:
        with self._lock:
            return list(self._events.get(incident_id, ()))

    def update_incident_state(
        self,
        *,
        incident: Incident,
        event: IncidentEvent,
    ) -> Incident:
        with self._lock:
            self._incidents[incident.incident_id] = incident
            self._events.setdefault(incident.incident_id, []).append(event)
            return incident

    def get_breaker(self, dependency_name: str) -> DependencyBreakerStatus | None:
        with self._lock:
            return self._breakers.get(dependency_name)

    def save_breaker(self, status: DependencyBreakerStatus) -> None:
        with self._lock:
            self._breakers[status.dependency_name] = status

    def list_breakers(self) -> list[DependencyBreakerStatus]:
        with self._lock:
            return [self._breakers[k] for k in sorted(self._breakers)]

    def set_profile_suspended(
        self,
        *,
        profile_id: str,
        suspended: bool,
        actor_id: str,
        reason: str,
        incident_id: str | None,
        now: datetime,
    ) -> None:
        with self._lock:
            if suspended:
                self._suspensions[profile_id] = {
                    "profile_id": profile_id,
                    "suspended_by": actor_id,
                    "reason": reason,
                    "incident_id": incident_id,
                    "suspended_at": now,
                }
            else:
                self._suspensions.pop(profile_id, None)

    def is_profile_suspended(self, profile_id: str) -> bool:
        with self._lock:
            return profile_id in self._suspensions

    def get_containment_idempotency(
        self,
        *,
        incident_id: str,
        idempotency_key: str,
    ) -> tuple[str, dict[str, object]] | None:
        with self._lock:
            return self._containment_idem.get((incident_id, idempotency_key))

    def save_containment_idempotency(
        self,
        *,
        incident_id: str,
        idempotency_key: str,
        request_hash: str,
        response_payload: dict[str, object],
        created_at: datetime,
    ) -> None:
        _ = created_at
        with self._lock:
            self._containment_idem[(incident_id, idempotency_key)] = (
                request_hash,
                response_payload,
            )


class IncidentAndResilienceService:
    """Coordinates deterministic detection, deduplication, containment, breakers, and failover."""

    def __init__(
        self,
        *,
        store: IncidentAndResilienceStorePort,
        breaker_registry: CircuitBreakerRegistry,
        workflow_store: WorkflowStorePort,
        action_store: ActionResolutionStorePort | None = None,
        telemetry_store: TelemetryStorePort | None = None,
        eval_store: EvaluationStorePort | None = None,
        assurance_store: EvaluationAssuranceStorePort | None = None,
        recovery_service: RecoveryService | None = None,
        lifecycle_service: ProfileLifecycleService | None = None,
        telemetry: TelemetryPort | None = None,
        build_version: str = DEFAULT_BUILD_VERSION,
        detection_thresholds: dict[str, Any] | None = None,
    ) -> None:
        self._store = store
        self._breakers = breaker_registry
        self._workflow_store = workflow_store
        self._action_store = action_store
        self._telemetry_store = telemetry_store
        self._eval_store = eval_store
        self._assurance_store = assurance_store
        self._recovery_service = recovery_service
        self._lifecycle_service = lifecycle_service
        self._telemetry = telemetry
        self._build_version = build_version
        self._thresholds = detection_thresholds or DEFAULT_DETECTION_THRESHOLDS

    def _emit_telemetry(
        self,
        *,
        incident: Incident | None,
        event_type: str,
        actor_id: str,
        correlation_id: str,
        timestamp: datetime,
        extra_details: dict[str, Any] | None = None,
    ) -> None:
        if self._telemetry is None:
            return
        details: dict[str, Any] = {
            "rule_version": DETECTION_RULE_VERSION,
        }
        if incident is not None:
            details["tenant_id"] = incident.tenant_id
            details["incident_id"] = incident.incident_id
            details["state"] = incident.state.value
            details["outcome"] = incident.severity.value
            if incident.affected_profile_ids:
                details["agent_profile_id"] = incident.affected_profile_ids[0]
        if extra_details:
            details.update(extra_details)
        self._telemetry.record_event(
            AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id="__resilience__",
                action_id=(
                    incident.affected_action_ids[0]
                    if incident is not None and incident.affected_action_ids
                    else None
                ),
                event_type=event_type,
                actor_type="principal" if actor_id != "DETECTION_ENGINE" else "system",
                actor_id=actor_id,
                timestamp=timestamp,
                correlation_id=correlation_id,
                build_version=self._build_version,
                registry_version=0,
                policy_version=None,
                details=details,
            )
        )

    def _persist_candidate(
        self,
        *,
        tenant_id: str,
        candidate: DetectedIncidentCandidate,
        actor_id: str,
        correlation_id: str,
        utc_now: datetime,
    ) -> tuple[Incident, bool]:
        inc = Incident(
            incident_id=f"inc_{uuid4().hex[:16]}",
            tenant_id=tenant_id,
            dedup_key=candidate.dedup_key,
            trigger_type=candidate.trigger_type,
            source=candidate.source,
            title=candidate.title,
            severity=candidate.severity,
            severity_rationale=candidate.severity_rationale,
            state=IncidentState.DETECTED,
            affected_asset_ids=candidate.affected_asset_ids,
            affected_profile_ids=candidate.affected_profile_ids,
            affected_run_ids=candidate.affected_run_ids,
            affected_action_ids=candidate.affected_action_ids,
            evidence_refs=candidate.evidence_refs,
            signal_count=1,
            first_seen_at=utc_now,
            last_seen_at=utc_now,
            created_at=utc_now,
            updated_at=utc_now,
        )
        evt = IncidentEvent(
            event_id=f"iev_{uuid4().hex[:16]}",
            incident_id=inc.incident_id,
            tenant_id=tenant_id,
            event_type="INCIDENT_DETECTED",
            from_state=None,
            to_state=IncidentState.DETECTED.value,
            actor_id=actor_id,
            correlation_id=correlation_id,
            reason=candidate.severity_rationale,
            details={"trigger_type": candidate.trigger_type.value, "severity": candidate.severity.value},
            created_at=utc_now,
        )
        persisted, created = self._store.upsert_or_dedup_incident(incident=inc, event=evt)
        self._emit_telemetry(
            incident=persisted,
            event_type="INCIDENT_DETECTED" if created else "INCIDENT_SIGNAL_CORRELATED",
            actor_id=actor_id,
            correlation_id=correlation_id,
            timestamp=utc_now,
        )
        return persisted, created

    def run_detection_sweep(
        self,
        *,
        principal: PrincipalContext,
        window_minutes: int = 60,
        correlation_id: str = "corr-detect",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Run deterministic rules across telemetry, evals, breakers, and OUTCOME_UNKNOWN actions."""
        _require_operator(principal)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        window_start = utc_now - timedelta(minutes=max(1, window_minutes))

        breakers = self._breakers.list_statuses()
        telemetry_summary = (
            self._telemetry_store.summarize_telemetry(
                tenant_id=principal.tenant_id,
                created_after=window_start,
                created_before=utc_now,
            )
            if self._telemetry_store is not None
            else None
        )
        latest_eval = None
        if self._eval_store is not None and hasattr(self._eval_store, "list_evaluation_runs"):
            eval_rows = self._eval_store.list_evaluation_runs(limit=1)
            latest_eval = eval_rows[0] if eval_rows else None

        online_samples: list[OnlineEvalSample] = []
        if self._assurance_store is not None:
            online_samples, _ = self._assurance_store.list_online_samples(
                tenant_id=principal.tenant_id,
                limit=100,
                offset=0,
            )

        inconclusive_actions = []
        if self._action_store is not None:
            inconclusive_actions = self._action_store.list_actions_by_states(
                states=(ActionState.OUTCOME_UNKNOWN, ActionState.NEEDS_OPERATOR),
                tenant_id=principal.tenant_id,
                limit=50,
            )

        candidates = evaluate_detection_rules(
            breakers=breakers,
            telemetry_summary=telemetry_summary,
            latest_eval_run=latest_eval,
            online_samples=online_samples,
            inconclusive_actions=inconclusive_actions,
            thresholds=self._thresholds,
        )
        created_count = 0
        dedup_count = 0
        incidents: list[Incident] = []
        for cand in candidates:
            inc, created = self._persist_candidate(
                tenant_id=principal.tenant_id,
                candidate=cand,
                actor_id="DETECTION_ENGINE",
                correlation_id=correlation_id,
                utc_now=utc_now,
            )
            incidents.append(inc)
            if created:
                created_count += 1
            else:
                dedup_count += 1

        return {
            "rule_version": str(self._thresholds["rule_version"]),
            "evaluated_at": utc_now,
            "created_count": created_count,
            "deduplicated_count": dedup_count,
            "incidents": incidents,
        }

    def create_manual_incident(
        self,
        *,
        principal: PrincipalContext,
        trigger_type: str,
        title: str,
        severity: str,
        severity_rationale: str,
        dedup_key: str | None = None,
        affected_profile_ids: tuple[str, ...] = (),
        affected_run_ids: tuple[str, ...] = (),
        affected_action_ids: tuple[str, ...] = (),
        evidence_refs: tuple[str, ...] = (),
        correlation_id: str = "corr-incident",
        now: datetime | None = None,
    ) -> tuple[Incident, bool]:
        """Record an explicit operator-reported or externally correlated incident."""
        _require_operator(principal)
        try:
            parsed_trig = IncidentTriggerType(trigger_type.strip().upper())
        except ValueError as exc:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Unsupported trigger_type '{trigger_type}'.",
            ) from exc
        try:
            parsed_sev = IncidentSeverity(severity.strip().upper())
        except ValueError as exc:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Unsupported severity '{severity}'.",
            ) from exc
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        clean_title = redact_text(title.strip())
        clean_rat = redact_text(severity_rationale.strip())
        if len(clean_title) < 3 or len(clean_rat) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Incident title and severity_rationale must be at least 3 characters.",
            )
        cand = DetectedIncidentCandidate(
            dedup_key=(dedup_key.strip() if dedup_key and dedup_key.strip() else f"MANUAL:{uuid4().hex[:12]}"),
            trigger_type=parsed_trig,
            source=f"principal:{principal.principal_id}",
            title=clean_title,
            severity=parsed_sev,
            severity_rationale=clean_rat,
            affected_profile_ids=tuple(p.strip() for p in affected_profile_ids if p.strip()),
            affected_run_ids=tuple(r.strip() for r in affected_run_ids if r.strip()),
            affected_action_ids=tuple(a.strip() for a in affected_action_ids if a.strip()),
            evidence_refs=tuple(redact_text(e.strip()) for e in evidence_refs if e.strip()),
        )
        return self._persist_candidate(
            tenant_id=principal.tenant_id,
            candidate=cand,
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            utc_now=utc_now,
        )

    def list_incidents(
        self,
        *,
        principal: PrincipalContext,
        state: str | None = None,
        severity: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        """List incidents scoped to caller tenant (operator/approver only)."""
        _require_reader(principal)
        parsed_state: IncidentState | None = None
        if state is not None:
            try:
                parsed_state = IncidentState(state.strip().upper())
            except ValueError as exc:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Unsupported incident state '{state}'.",
                ) from exc
        parsed_sev: IncidentSeverity | None = None
        if severity is not None:
            try:
                parsed_sev = IncidentSeverity(severity.strip().upper())
            except ValueError as exc:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Unsupported incident severity '{severity}'.",
                ) from exc
        return self._store.list_incidents(
            tenant_id=principal.tenant_id,
            state=parsed_state,
            severity=parsed_sev,
            limit=limit,
            offset=offset,
        )

    def get_incident_detail(
        self,
        *,
        principal: PrincipalContext,
        incident_id: str,
    ) -> tuple[Incident, list[IncidentEvent]]:
        """Inspect incident and append-only audit timeline inside caller tenant."""
        _require_reader(principal)
        inc = self._store.get_incident(incident_id)
        if inc is None or inc.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Incident '{incident_id}' was not found.",
            )
        events = self._store.list_incident_events(inc.incident_id)
        return inc, events

    def triage_incident(
        self,
        *,
        principal: PrincipalContext,
        incident_id: str,
        owner_id: str | None = None,
        severity: str | None = None,
        reason: str = "Operator acknowledged and triaged incident.",
        correlation_id: str = "corr-triage",
        now: datetime | None = None,
    ) -> Incident:
        """Assign ownership/severity and transition DETECTED -> TRIAGED."""
        _require_operator(principal)
        inc, _ = self.get_incident_detail(principal=principal, incident_id=incident_id)
        validate_incident_transition(inc.state, IncidentState.TRIAGED)

        next_sev = inc.severity
        if severity is not None:
            try:
                next_sev = IncidentSeverity(severity.strip().upper())
            except ValueError as exc:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Unsupported severity '{severity}'.",
                ) from exc

        clean_reason = redact_text(reason.strip())
        if len(clean_reason) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Triage reason must be at least 3 characters.",
            )
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        assigned_owner = (owner_id.strip() if owner_id and owner_id.strip() else principal.principal_id)

        updated = Incident(
            incident_id=inc.incident_id,
            tenant_id=inc.tenant_id,
            dedup_key=inc.dedup_key,
            trigger_type=inc.trigger_type,
            source=inc.source,
            title=inc.title,
            severity=next_sev,
            severity_rationale=inc.severity_rationale,
            state=IncidentState.TRIAGED,
            affected_asset_ids=inc.affected_asset_ids,
            affected_profile_ids=inc.affected_profile_ids,
            affected_run_ids=inc.affected_run_ids,
            affected_action_ids=inc.affected_action_ids,
            evidence_refs=inc.evidence_refs,
            owner_id=assigned_owner,
            acknowledged_by=principal.principal_id,
            acknowledged_at=utc_now,
            containment_action=inc.containment_action,
            containment_notes=inc.containment_notes,
            resolution_summary=inc.resolution_summary,
            closure_reason=inc.closure_reason,
            signal_count=inc.signal_count,
            first_seen_at=inc.first_seen_at,
            last_seen_at=inc.last_seen_at,
            resolved_at=inc.resolved_at,
            created_at=inc.created_at,
            updated_at=utc_now,
        )
        evt = IncidentEvent(
            event_id=f"iev_{uuid4().hex[:16]}",
            incident_id=inc.incident_id,
            tenant_id=inc.tenant_id,
            event_type="INCIDENT_TRIAGED",
            from_state=inc.state.value,
            to_state=IncidentState.TRIAGED.value,
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            reason=clean_reason,
            details={"owner_id": assigned_owner, "severity": next_sev.value},
            created_at=utc_now,
        )
        persisted = self._store.update_incident_state(incident=updated, event=evt)
        self._emit_telemetry(
            incident=persisted,
            event_type="INCIDENT_TRIAGED",
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            timestamp=utc_now,
        )
        return persisted

    def contain_incident(
        self,
        *,
        principal: PrincipalContext,
        incident_id: str,
        action: str,
        target_id: str,
        reason: str,
        dry_run: bool = False,
        idempotency_key: str | None = None,
        correlation_id: str = "corr-contain",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Preview (dry_run=True) or idempotently execute concrete audited containment."""
        _require_operator(principal)
        inc, _ = self.get_incident_detail(principal=principal, incident_id=incident_id)
        try:
            parsed_action = ContainmentActionType(action.strip().upper())
        except ValueError as exc:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Unsupported containment action '{action}'.",
            ) from exc

        clean_target = target_id.strip()
        clean_reason = redact_text(reason.strip())
        if not clean_target or len(clean_reason) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "target_id and reason (>= 3 chars) are required for containment.",
            )

        if inc.state == IncidentState.RESOLVED:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                "Cannot execute containment on an already RESOLVED incident.",
            )

        req_hash = canonical_sha256(
            {
                "incident_id": inc.incident_id,
                "action": parsed_action.value,
                "target_id": clean_target,
                "reason": clean_reason,
            }
        )
        if not dry_run and idempotency_key:
            cached = self._store.get_containment_idempotency(
                incident_id=inc.incident_id,
                idempotency_key=idempotency_key,
            )
            if cached is not None:
                prev_hash, prev_resp = cached
                if prev_hash != req_hash:
                    raise DomainViolationError(
                        ErrorCode.IDEMPOTENCY_CONFLICT,
                        "Idempotency-Key already used for a different containment payload.",
                    )
                return {**prev_resp, "incident": inc, "replayed": True}

        # Compute deterministic impact preview before any state mutation.
        non_terminal_runs = (
            self._action_store.list_non_terminal_runs_for_profile(clean_target)
            if self._action_store is not None
            and parsed_action in {ContainmentActionType.SUSPEND_PROFILE, ContainmentActionType.REVOKE_PROFILE}
            else []
        )
        preview = {
            "action": parsed_action.value,
            "target_id": clean_target,
            "affected_non_terminal_runs": len(non_terminal_runs),
            "preserves_pinned_historical_runs": True,
            "never_retries_outcome_unknown": True,
        }
        if dry_run:
            return {
                "dry_run": True,
                "applied": False,
                "replayed": False,
                "incident": inc,
                "impact_preview": preview,
                "notes": (
                    f"Dry-run preview only: {parsed_action.value} on '{clean_target}' "
                    "not persisted."
                ),
            }

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        effect_notes: list[str] = []

        if parsed_action == ContainmentActionType.SUSPEND_PROFILE:
            self._store.set_profile_suspended(
                profile_id=clean_target,
                suspended=True,
                actor_id=principal.principal_id,
                reason=clean_reason,
                incident_id=inc.incident_id,
                now=utc_now,
            )
            effect_notes.append(f"Suspended new run creation for profile '{clean_target}'.")
        elif parsed_action == ContainmentActionType.REVOKE_PROFILE:
            if self._lifecycle_service is None:
                raise DomainViolationError(
                    ErrorCode.DEPENDENCY_NOT_READY,
                    "Profile lifecycle service is unavailable for REVOKE_PROFILE containment.",
                )
            rev = self._lifecycle_service.revoke_profile(
                principal=principal,
                profile_id=clean_target,
                reason=clean_reason,
                correlation_id=correlation_id,
                now=utc_now,
            )
            effect_notes.append(
                f"Revoked profile '{clean_target}' versions {list(rev.revoked_versions)}; blocked {len(rev.blocked_run_ids)} run(s)."
            )
        elif parsed_action == ContainmentActionType.PAUSE_DEPENDENCY:
            self._breakers.operator_control(
                dependency_name=clean_target,
                action="PAUSE",
                reason=clean_reason,
                now=utc_now,
            )
            effect_notes.append(f"Paused dependency circuit breaker '{clean_target}'.")
        elif parsed_action in {
            ContainmentActionType.REQUEST_HUMAN_TAKEOVER,
            ContainmentActionType.OPEN_RECOVERY_TASK,
        }:
            if self._recovery_service is not None:
                rep = self._recovery_service.scan_and_recover(now=utc_now)
                effect_notes.append(
                    f"Executed read-only recovery scan (reconciled={rep.reconciled_succeeded}, "
                    f"inconclusive_needs_operator={rep.inconclusive_unknown})."
                )
            else:
                effect_notes.append(
                    f"Opened human takeover / recovery task targeting '{clean_target}'."
                )

        if inc.state in {IncidentState.DETECTED, IncidentState.TRIAGED}:
            validate_incident_transition(inc.state, IncidentState.CONTAINED)

        joined_notes = "; ".join(effect_notes)
        updated = Incident(
            incident_id=inc.incident_id,
            tenant_id=inc.tenant_id,
            dedup_key=inc.dedup_key,
            trigger_type=inc.trigger_type,
            source=inc.source,
            title=inc.title,
            severity=inc.severity,
            severity_rationale=inc.severity_rationale,
            state=IncidentState.CONTAINED,
            affected_asset_ids=inc.affected_asset_ids,
            affected_profile_ids=inc.affected_profile_ids,
            affected_run_ids=inc.affected_run_ids,
            affected_action_ids=inc.affected_action_ids,
            evidence_refs=inc.evidence_refs,
            owner_id=inc.owner_id or principal.principal_id,
            acknowledged_by=inc.acknowledged_by or principal.principal_id,
            acknowledged_at=inc.acknowledged_at or utc_now,
            containment_action=f"{parsed_action.value}:{clean_target}",
            containment_notes=joined_notes,
            resolution_summary=inc.resolution_summary,
            closure_reason=inc.closure_reason,
            signal_count=inc.signal_count,
            first_seen_at=inc.first_seen_at,
            last_seen_at=inc.last_seen_at,
            resolved_at=inc.resolved_at,
            created_at=inc.created_at,
            updated_at=utc_now,
        )
        evt = IncidentEvent(
            event_id=f"iev_{uuid4().hex[:16]}",
            incident_id=inc.incident_id,
            tenant_id=inc.tenant_id,
            event_type="INCIDENT_CONTAINED",
            from_state=inc.state.value,
            to_state=IncidentState.CONTAINED.value,
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            reason=clean_reason,
            details={"action": parsed_action.value, "target_id": clean_target},
            created_at=utc_now,
        )
        persisted = self._store.update_incident_state(incident=updated, event=evt)
        self._emit_telemetry(
            incident=persisted,
            event_type="INCIDENT_CONTAINED",
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            timestamp=utc_now,
            extra_details={"action_state": parsed_action.value},
        )
        resp: dict[str, Any] = {
            "dry_run": False,
            "applied": True,
            "replayed": False,
            "incident": persisted,
            "impact_preview": preview,
            "notes": joined_notes,
        }
        if idempotency_key:
            self._store.save_containment_idempotency(
                incident_id=inc.incident_id,
                idempotency_key=idempotency_key,
                request_hash=req_hash,
                response_payload={
                    "dry_run": False,
                    "applied": True,
                    "impact_preview": preview,
                    "notes": joined_notes,
                    "incident_id": persisted.incident_id,
                },
                created_at=utc_now,
            )
        return resp

    def resolve_incident(
        self,
        *,
        principal: PrincipalContext,
        incident_id: str,
        resolution_summary: str,
        closure_reason: str,
        evidence_refs: tuple[str, ...] = (),
        correlation_id: str = "corr-resolve",
        now: datetime | None = None,
    ) -> Incident:
        """Resolve an incident with mandatory evidence; refuses to gloss over unreconciled OUTCOME_UNKNOWN actions."""
        _require_operator(principal)
        inc, _ = self.get_incident_detail(principal=principal, incident_id=incident_id)
        validate_incident_transition(inc.state, IncidentState.RESOLVED)

        clean_summary = redact_text(resolution_summary.strip())
        clean_closure = redact_text(closure_reason.strip())
        merged_evidence = tuple(
            sorted(set(inc.evidence_refs) | {redact_text(e.strip()) for e in evidence_refs if e.strip()})
        )
        if len(clean_summary) < 3 or len(clean_closure) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "resolution_summary and closure_reason (>= 3 chars) are required.",
            )
        if not merged_evidence:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Resolving an incident requires at least one evidence reference.",
            )

        # Enforce invariant: unresolved OUTCOME_UNKNOWN / NEEDS_OPERATOR actions cannot be silently resolved.
        for aid in inc.affected_action_ids:
            act = self._workflow_store.get_action(aid)
            if act is not None and act.state in {
                ActionState.OUTCOME_UNKNOWN,
                ActionState.NEEDS_OPERATOR,
            }:
                manual_res = (
                    self._action_store.get_action_resolution(aid)
                    if self._action_store is not None
                    else None
                )
                if manual_res is None:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        (
                            f"Cannot resolve incident '{inc.incident_id}' while linked action '{aid}' "
                            f"is in state {act.state.value} without reconciliation or manual resolution evidence."
                        ),
                    )

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        # Release profile suspension only if it was suspended by this exact incident and closure asks?
        # Keep suspension/revocation explicit until operator explicitly lifts or rolls back.
        updated = Incident(
            incident_id=inc.incident_id,
            tenant_id=inc.tenant_id,
            dedup_key=inc.dedup_key,
            trigger_type=inc.trigger_type,
            source=inc.source,
            title=inc.title,
            severity=inc.severity,
            severity_rationale=inc.severity_rationale,
            state=IncidentState.RESOLVED,
            affected_asset_ids=inc.affected_asset_ids,
            affected_profile_ids=inc.affected_profile_ids,
            affected_run_ids=inc.affected_run_ids,
            affected_action_ids=inc.affected_action_ids,
            evidence_refs=merged_evidence,
            owner_id=inc.owner_id or principal.principal_id,
            acknowledged_by=inc.acknowledged_by or principal.principal_id,
            acknowledged_at=inc.acknowledged_at or utc_now,
            containment_action=inc.containment_action,
            containment_notes=inc.containment_notes,
            resolution_summary=clean_summary,
            closure_reason=clean_closure,
            signal_count=inc.signal_count,
            first_seen_at=inc.first_seen_at,
            last_seen_at=inc.last_seen_at,
            resolved_at=utc_now,
            created_at=inc.created_at,
            updated_at=utc_now,
        )
        evt = IncidentEvent(
            event_id=f"iev_{uuid4().hex[:16]}",
            incident_id=inc.incident_id,
            tenant_id=inc.tenant_id,
            event_type="INCIDENT_RESOLVED",
            from_state=inc.state.value,
            to_state=IncidentState.RESOLVED.value,
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            reason=clean_closure,
            details={"evidence_count": len(merged_evidence)},
            created_at=utc_now,
        )
        persisted = self._store.update_incident_state(incident=updated, event=evt)
        self._emit_telemetry(
            incident=persisted,
            event_type="INCIDENT_RESOLVED",
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            timestamp=utc_now,
        )
        return persisted

    def list_breakers(self, *, principal: PrincipalContext) -> list[DependencyBreakerStatus]:
        """List named dependency breaker states cleanly."""
        _require_reader(principal)
        return self._breakers.list_statuses()

    def control_breaker(
        self,
        *,
        principal: PrincipalContext,
        dependency_name: str,
        action: str,
        reason: str,
        correlation_id: str = "corr-breaker",
        now: datetime | None = None,
    ) -> DependencyBreakerStatus:
        """Apply operator PAUSE, TRIP, PROBE, or RESET to a named dependency breaker."""
        _require_operator(principal)
        clean_reason = redact_text(reason.strip())
        if len(clean_reason) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Breaker control reason must be at least 3 characters.",
            )
        try:
            updated = self._breakers.operator_control(
                dependency_name=dependency_name.strip(),
                action=action,
                reason=clean_reason,
                now=now,
            )
        except ValueError as exc:
            raise DomainViolationError(ErrorCode.VALIDATION_ERROR, str(exc)) from exc

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        self._emit_telemetry(
            incident=None,
            event_type=f"DEPENDENCY_BREAKER_{action.strip().upper()}",
            actor_id=principal.principal_id,
            correlation_id=correlation_id,
            timestamp=utc_now,
            extra_details={
                "tenant_id": principal.tenant_id,
                "dependency_name": updated.dependency_name,
                "state": updated.state.value,
                "outcome": "SUCCEEDED",
            },
        )
        return updated

    def simulate_regional_outage(
        self,
        *,
        principal: PrincipalContext,
        outage_active: bool,
        primary_model_ref: str = "gemini-2.5-pro",
        risk_tier: str = "HIGH_CRITICAL",
        approved_downgrade: bool = False,
        reason: str = "Synthetic regional outage simulation.",
        correlation_id: str = "corr-regional-outage",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Simulate region_primary failure or recovery and compute risk-aware fallback/human-takeover behavior."""
        _require_operator(principal)
        try:
            parsed_tier = RiskTier(risk_tier.strip().upper())
        except ValueError as exc:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Unsupported risk_tier '{risk_tier}'.",
            ) from exc
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        clean_reason = redact_text(reason.strip() or "Synthetic regional outage simulation.")

        breaker = self._breakers.operator_control(
            dependency_name="region_primary",
            action="TRIP" if outage_active else "RESET",
            reason=clean_reason,
            now=utc_now,
        )
        fallback: FallbackDecision = select_compatible_fallback(
            primary_model_ref=primary_model_ref,
            risk_tier=parsed_tier,
            approved_downgrade=approved_downgrade,
            breaker_registry=self._breakers,
        )

        incident: Incident | None = None
        if outage_active:
            incident, _ = self._persist_candidate(
                tenant_id=principal.tenant_id,
                candidate=DetectedIncidentCandidate(
                    dedup_key="REGIONAL_OUTAGE:region_primary",
                    trigger_type=IncidentTriggerType.REGIONAL_OUTAGE,
                    source="synthetic_regional_simulator",
                    title="Synthetic outage on region_primary dependency route",
                    severity=IncidentSeverity.CRITICAL,
                    severity_rationale=clean_reason,
                    affected_profile_ids=(),
                    affected_run_ids=(),
                    affected_action_ids=(),
                    evidence_refs=("breaker:region_primary:OPEN", f"route:{fallback.selected_route}"),
                ),
                actor_id=principal.principal_id,
                correlation_id=correlation_id,
                utc_now=utc_now,
            )

        return {
            "synthetic_simulation": True,
            "outage_active": outage_active,
            "region_primary_state": breaker.state.value,
            "risk_tier": parsed_tier.value,
            "fallback_allowed": fallback.allowed,
            "selected_model_ref": fallback.selected_model_ref,
            "selected_route": fallback.selected_route,
            "degrade_mode": fallback.degrade_mode,
            "requires_human_takeover": fallback.requires_human_takeover,
            "reason": fallback.reason,
            "incident": incident,
        }
