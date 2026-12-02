"""PostgreSQL repository for Phase 04 incidents, append-only events, breakers, and containment."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.entities import DependencyBreakerStatus, Incident, IncidentEvent
from app.domain.ports import IncidentAndResilienceStorePort
from app.domain.states import (
    BreakerState,
    DomainViolationError,
    ErrorCode,
    IncidentSeverity,
    IncidentState,
    IncidentTriggerType,
)
from app.persistence.db import db_transaction

_SEVERITY_RANK: dict[IncidentSeverity, int] = {
    IncidentSeverity.LOW: 1,
    IncidentSeverity.MEDIUM: 2,
    IncidentSeverity.HIGH: 3,
    IncidentSeverity.CRITICAL: 4,
}


def _to_plain_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if hasattr(value, "items"):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain_json(v) for v in value]
    return value


def _str_tuple(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, (list, tuple)):
        return tuple(str(x) for x in raw)
    return ()


def _row_to_incident(row: tuple[Any, ...]) -> Incident:
    (
        incident_id,
        tenant_id,
        dedup_key,
        trigger_type_raw,
        source,
        title,
        severity_raw,
        severity_rationale,
        state_raw,
        affected_asset_ids,
        affected_profile_ids,
        affected_run_ids,
        affected_action_ids,
        evidence_refs,
        owner_id,
        acknowledged_by,
        acknowledged_at,
        containment_action,
        containment_notes,
        resolution_summary,
        closure_reason,
        signal_count,
        first_seen_at,
        last_seen_at,
        resolved_at,
        created_at,
        updated_at,
    ) = row
    return Incident(
        incident_id=str(incident_id),
        tenant_id=str(tenant_id),
        dedup_key=str(dedup_key),
        trigger_type=IncidentTriggerType(str(trigger_type_raw)),
        source=str(source),
        title=str(title),
        severity=IncidentSeverity(str(severity_raw)),
        severity_rationale=str(severity_rationale),
        state=IncidentState(str(state_raw)),
        affected_asset_ids=_str_tuple(affected_asset_ids),
        affected_profile_ids=_str_tuple(affected_profile_ids),
        affected_run_ids=_str_tuple(affected_run_ids),
        affected_action_ids=_str_tuple(affected_action_ids),
        evidence_refs=_str_tuple(evidence_refs),
        owner_id=owner_id,
        acknowledged_by=acknowledged_by,
        acknowledged_at=acknowledged_at,
        containment_action=containment_action,
        containment_notes=containment_notes,
        resolution_summary=resolution_summary,
        closure_reason=closure_reason,
        signal_count=int(signal_count),
        first_seen_at=first_seen_at,
        last_seen_at=last_seen_at,
        resolved_at=resolved_at,
        created_at=created_at,
        updated_at=updated_at,
    )


def _row_to_incident_event(row: tuple[Any, ...]) -> IncidentEvent:
    (
        event_id,
        incident_id,
        tenant_id,
        event_type,
        from_state,
        to_state,
        actor_id,
        correlation_id,
        reason,
        details_raw,
        created_at,
    ) = row
    details: dict[str, Any] = {}
    if isinstance(details_raw, dict):
        for k, v in details_raw.items():
            if not isinstance(v, float):
                details[str(k)] = v
    return IncidentEvent(
        event_id=str(event_id),
        incident_id=str(incident_id),
        tenant_id=str(tenant_id),
        event_type=str(event_type),
        from_state=from_state,
        to_state=str(to_state),
        actor_id=str(actor_id),
        correlation_id=str(correlation_id),
        reason=str(reason),
        details=details,
        created_at=created_at,
    )


def _row_to_breaker(row: tuple[Any, ...]) -> DependencyBreakerStatus:
    (
        dependency_name,
        state_raw,
        failure_count,
        failure_threshold,
        cooldown_seconds,
        half_open_probe_in_flight,
        opened_at,
        next_probe_at,
        last_failure_code,
        last_state_change_at,
        paused_by_operator,
        paused_reason,
    ) = row
    return DependencyBreakerStatus(
        dependency_name=str(dependency_name),
        state=BreakerState(str(state_raw)),
        failure_count=int(failure_count),
        failure_threshold=int(failure_threshold),
        cooldown_seconds=int(cooldown_seconds),
        half_open_probe_in_flight=bool(half_open_probe_in_flight),
        opened_at=opened_at,
        next_probe_at=next_probe_at,
        last_failure_code=last_failure_code,
        last_state_change_at=last_state_change_at,
        paused_by_operator=bool(paused_by_operator),
        paused_reason=paused_reason,
    )


class PostgresIncidentRepository(IncidentAndResilienceStorePort):
    """PostgreSQL store enforcing transactional incident deduplication and append-only audit logs."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _insert_event(self, cur: Any, event: IncidentEvent) -> None:
        cur.execute(
            """
            INSERT INTO incident_events (
                event_id, incident_id, tenant_id, event_type,
                from_state, to_state, actor_id, correlation_id,
                reason, details, created_at
            )
            VALUES (
                %(event_id)s, %(incident_id)s, %(tenant_id)s, %(event_type)s,
                %(from_state)s, %(to_state)s, %(actor_id)s, %(correlation_id)s,
                %(reason)s, %(details)s, %(created_at)s
            )
            """,
            {
                "event_id": event.event_id,
                "incident_id": event.incident_id,
                "tenant_id": event.tenant_id,
                "event_type": event.event_type,
                "from_state": event.from_state,
                "to_state": event.to_state,
                "actor_id": event.actor_id,
                "correlation_id": event.correlation_id,
                "reason": event.reason,
                "details": Jsonb(_to_plain_json(dict(event.details))),
                "created_at": event.created_at,
            },
        )

    def upsert_or_dedup_incident(
        self,
        *,
        incident: Incident,
        event: IncidentEvent,
    ) -> tuple[Incident, bool]:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        incident_id, tenant_id, dedup_key, trigger_type, source, title,
                        severity, severity_rationale, state, affected_asset_ids,
                        affected_profile_ids, affected_run_ids, affected_action_ids,
                        evidence_refs, owner_id, acknowledged_by, acknowledged_at,
                        containment_action, containment_notes, resolution_summary,
                        closure_reason, signal_count, first_seen_at, last_seen_at,
                        resolved_at, created_at, updated_at
                    FROM incidents
                    WHERE tenant_id = %(tenant_id)s
                      AND dedup_key = %(dedup_key)s
                      AND state <> 'RESOLVED'
                    FOR UPDATE
                    """,
                    {"tenant_id": incident.tenant_id, "dedup_key": incident.dedup_key},
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute(
                        """
                        INSERT INTO incidents (
                            incident_id, tenant_id, dedup_key, trigger_type, source, title,
                            severity, severity_rationale, state, affected_asset_ids,
                            affected_profile_ids, affected_run_ids, affected_action_ids,
                            evidence_refs, owner_id, acknowledged_by, acknowledged_at,
                            containment_action, containment_notes, resolution_summary,
                            closure_reason, signal_count, first_seen_at, last_seen_at,
                            resolved_at, created_at, updated_at
                        )
                        VALUES (
                            %(incident_id)s, %(tenant_id)s, %(dedup_key)s, %(trigger_type)s, %(source)s, %(title)s,
                            %(severity)s, %(severity_rationale)s, %(state)s, %(affected_asset_ids)s,
                            %(affected_profile_ids)s, %(affected_run_ids)s, %(affected_action_ids)s,
                            %(evidence_refs)s, %(owner_id)s, %(acknowledged_by)s, %(acknowledged_at)s,
                            %(containment_action)s, %(containment_notes)s, %(resolution_summary)s,
                            %(closure_reason)s, %(signal_count)s, %(first_seen_at)s, %(last_seen_at)s,
                            %(resolved_at)s, %(created_at)s, %(updated_at)s
                        )
                        """,
                        {
                            "incident_id": incident.incident_id,
                            "tenant_id": incident.tenant_id,
                            "dedup_key": incident.dedup_key,
                            "trigger_type": incident.trigger_type.value,
                            "source": incident.source,
                            "title": incident.title,
                            "severity": incident.severity.value,
                            "severity_rationale": incident.severity_rationale,
                            "state": incident.state.value,
                            "affected_asset_ids": Jsonb(list(incident.affected_asset_ids)),
                            "affected_profile_ids": Jsonb(list(incident.affected_profile_ids)),
                            "affected_run_ids": Jsonb(list(incident.affected_run_ids)),
                            "affected_action_ids": Jsonb(list(incident.affected_action_ids)),
                            "evidence_refs": Jsonb(list(incident.evidence_refs)),
                            "owner_id": incident.owner_id,
                            "acknowledged_by": incident.acknowledged_by,
                            "acknowledged_at": incident.acknowledged_at,
                            "containment_action": incident.containment_action,
                            "containment_notes": incident.containment_notes,
                            "resolution_summary": incident.resolution_summary,
                            "closure_reason": incident.closure_reason,
                            "signal_count": incident.signal_count,
                            "first_seen_at": incident.first_seen_at,
                            "last_seen_at": incident.last_seen_at,
                            "resolved_at": incident.resolved_at,
                            "created_at": incident.created_at,
                            "updated_at": incident.updated_at,
                        },
                    )
                    self._insert_event(cur, event)
                    return incident, True

                existing = _row_to_incident(row)
                merged_sev = (
                    incident.severity
                    if _SEVERITY_RANK[incident.severity] > _SEVERITY_RANK[existing.severity]
                    else existing.severity
                )
                merged = Incident(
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
                        sorted(
                            set(existing.affected_profile_ids)
                            | set(incident.affected_profile_ids)
                        )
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
                cur.execute(
                    """
                    UPDATE incidents
                    SET severity = %(severity)s,
                        severity_rationale = %(severity_rationale)s,
                        affected_asset_ids = %(affected_asset_ids)s,
                        affected_profile_ids = %(affected_profile_ids)s,
                        affected_run_ids = %(affected_run_ids)s,
                        affected_action_ids = %(affected_action_ids)s,
                        evidence_refs = %(evidence_refs)s,
                        signal_count = %(signal_count)s,
                        last_seen_at = %(last_seen_at)s,
                        updated_at = %(updated_at)s
                    WHERE incident_id = %(incident_id)s
                    """,
                    {
                        "incident_id": merged.incident_id,
                        "severity": merged.severity.value,
                        "severity_rationale": merged.severity_rationale,
                        "affected_asset_ids": Jsonb(list(merged.affected_asset_ids)),
                        "affected_profile_ids": Jsonb(list(merged.affected_profile_ids)),
                        "affected_run_ids": Jsonb(list(merged.affected_run_ids)),
                        "affected_action_ids": Jsonb(list(merged.affected_action_ids)),
                        "evidence_refs": Jsonb(list(merged.evidence_refs)),
                        "signal_count": merged.signal_count,
                        "last_seen_at": merged.last_seen_at,
                        "updated_at": merged.updated_at,
                    },
                )
                corr_evt = IncidentEvent(
                    event_id=event.event_id,
                    incident_id=merged.incident_id,
                    tenant_id=merged.tenant_id,
                    event_type="INCIDENT_SIGNAL_CORRELATED",
                    from_state=merged.state.value,
                    to_state=merged.state.value,
                    actor_id=event.actor_id,
                    correlation_id=event.correlation_id,
                    reason=f"Correlated duplicate signal #{merged.signal_count}: {event.reason}",
                    details={"signal_count": merged.signal_count, "dedup_key": merged.dedup_key},
                    created_at=event.created_at,
                )
                self._insert_event(cur, corr_evt)
                return merged, False

    def get_incident(self, incident_id: str) -> Incident | None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        incident_id, tenant_id, dedup_key, trigger_type, source, title,
                        severity, severity_rationale, state, affected_asset_ids,
                        affected_profile_ids, affected_run_ids, affected_action_ids,
                        evidence_refs, owner_id, acknowledged_by, acknowledged_at,
                        containment_action, containment_notes, resolution_summary,
                        closure_reason, signal_count, first_seen_at, last_seen_at,
                        resolved_at, created_at, updated_at
                    FROM incidents
                    WHERE incident_id = %(incident_id)s
                    """,
                    {"incident_id": incident_id},
                )
                row = cur.fetchone()
        return _row_to_incident(row) if row is not None else None

    def list_incidents(
        self,
        *,
        tenant_id: str,
        state: IncidentState | None = None,
        severity: IncidentSeverity | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]:
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "state": state.value if state else None,
            "severity": severity.value if severity else None,
            "limit": limit,
            "offset": offset,
        }
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM incidents
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(state)s::text IS NULL OR state = %(state)s::text)
                      AND (%(severity)s::text IS NULL OR severity = %(severity)s::text)
                    """,
                    params,
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row is not None else 0

                cur.execute(
                    """
                    SELECT
                        incident_id, tenant_id, dedup_key, trigger_type, source, title,
                        severity, severity_rationale, state, affected_asset_ids,
                        affected_profile_ids, affected_run_ids, affected_action_ids,
                        evidence_refs, owner_id, acknowledged_by, acknowledged_at,
                        containment_action, containment_notes, resolution_summary,
                        closure_reason, signal_count, first_seen_at, last_seen_at,
                        resolved_at, created_at, updated_at
                    FROM incidents
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(state)s::text IS NULL OR state = %(state)s::text)
                      AND (%(severity)s::text IS NULL OR severity = %(severity)s::text)
                    ORDER BY last_seen_at DESC, incident_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,
                    params,
                )
                rows = cur.fetchall()
        return [_row_to_incident(r) for r in rows], total

    def list_incident_events(self, incident_id: str) -> list[IncidentEvent]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        event_id, incident_id, tenant_id, event_type,
                        from_state, to_state, actor_id, correlation_id,
                        reason, details, created_at
                    FROM incident_events
                    WHERE incident_id = %(incident_id)s
                    ORDER BY seq_num ASC
                    """,
                    {"incident_id": incident_id},
                )
                rows = cur.fetchall()
        return [_row_to_incident_event(r) for r in rows]

    def update_incident_state(
        self,
        *,
        incident: Incident,
        event: IncidentEvent,
    ) -> Incident:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE incidents
                    SET severity = %(severity)s,
                        state = %(state)s,
                        evidence_refs = %(evidence_refs)s,
                        owner_id = %(owner_id)s,
                        acknowledged_by = %(acknowledged_by)s,
                        acknowledged_at = %(acknowledged_at)s,
                        containment_action = %(containment_action)s,
                        containment_notes = %(containment_notes)s,
                        resolution_summary = %(resolution_summary)s,
                        closure_reason = %(closure_reason)s,
                        resolved_at = %(resolved_at)s,
                        updated_at = %(updated_at)s
                    WHERE incident_id = %(incident_id)s
                    """,
                    {
                        "incident_id": incident.incident_id,
                        "severity": incident.severity.value,
                        "state": incident.state.value,
                        "evidence_refs": Jsonb(list(incident.evidence_refs)),
                        "owner_id": incident.owner_id,
                        "acknowledged_by": incident.acknowledged_by,
                        "acknowledged_at": incident.acknowledged_at,
                        "containment_action": incident.containment_action,
                        "containment_notes": incident.containment_notes,
                        "resolution_summary": incident.resolution_summary,
                        "closure_reason": incident.closure_reason,
                        "resolved_at": incident.resolved_at,
                        "updated_at": incident.updated_at,
                    },
                )
                self._insert_event(cur, event)
        updated = self.get_incident(incident.incident_id)
        if updated is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Incident '{incident.incident_id}' was not found.",
            )
        return updated

    def get_breaker(self, dependency_name: str) -> DependencyBreakerStatus | None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        dependency_name, state, failure_count, failure_threshold,
                        cooldown_seconds, half_open_probe_in_flight, opened_at,
                        next_probe_at, last_failure_code, last_state_change_at,
                        paused_by_operator, paused_reason
                    FROM dependency_breakers
                    WHERE dependency_name = %(dependency_name)s
                    """,
                    {"dependency_name": dependency_name},
                )
                row = cur.fetchone()
        return _row_to_breaker(row) if row is not None else None

    def save_breaker(self, status: DependencyBreakerStatus) -> None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO dependency_breakers (
                        dependency_name, state, failure_count, failure_threshold,
                        cooldown_seconds, half_open_probe_in_flight, opened_at,
                        next_probe_at, last_failure_code, last_state_change_at,
                        paused_by_operator, paused_reason
                    )
                    VALUES (
                        %(dependency_name)s, %(state)s, %(failure_count)s, %(failure_threshold)s,
                        %(cooldown_seconds)s, %(half_open_probe_in_flight)s, %(opened_at)s,
                        %(next_probe_at)s, %(last_failure_code)s, %(last_state_change_at)s,
                        %(paused_by_operator)s, %(paused_reason)s
                    )
                    ON CONFLICT (dependency_name) DO UPDATE SET
                        state = EXCLUDED.state,
                        failure_count = EXCLUDED.failure_count,
                        failure_threshold = EXCLUDED.failure_threshold,
                        cooldown_seconds = EXCLUDED.cooldown_seconds,
                        half_open_probe_in_flight = EXCLUDED.half_open_probe_in_flight,
                        opened_at = EXCLUDED.opened_at,
                        next_probe_at = EXCLUDED.next_probe_at,
                        last_failure_code = EXCLUDED.last_failure_code,
                        last_state_change_at = EXCLUDED.last_state_change_at,
                        paused_by_operator = EXCLUDED.paused_by_operator,
                        paused_reason = EXCLUDED.paused_reason
                    """,
                    {
                        "dependency_name": status.dependency_name,
                        "state": status.state.value,
                        "failure_count": status.failure_count,
                        "failure_threshold": status.failure_threshold,
                        "cooldown_seconds": status.cooldown_seconds,
                        "half_open_probe_in_flight": status.half_open_probe_in_flight,
                        "opened_at": status.opened_at,
                        "next_probe_at": status.next_probe_at,
                        "last_failure_code": status.last_failure_code,
                        "last_state_change_at": status.last_state_change_at,
                        "paused_by_operator": status.paused_by_operator,
                        "paused_reason": status.paused_reason,
                    },
                )

    def list_breakers(self) -> list[DependencyBreakerStatus]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        dependency_name, state, failure_count, failure_threshold,
                        cooldown_seconds, half_open_probe_in_flight, opened_at,
                        next_probe_at, last_failure_code, last_state_change_at,
                        paused_by_operator, paused_reason
                    FROM dependency_breakers
                    ORDER BY dependency_name ASC
                    """
                )
                rows = cur.fetchall()
        return [_row_to_breaker(r) for r in rows]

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
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                if suspended:
                    cur.execute(
                        """
                        INSERT INTO profile_suspensions (
                            profile_id, suspended_by, reason, incident_id, suspended_at
                        )
                        VALUES (%(profile_id)s, %(actor_id)s, %(reason)s, %(incident_id)s, %(now)s)
                        ON CONFLICT (profile_id) DO UPDATE SET
                            suspended_by = EXCLUDED.suspended_by,
                            reason = EXCLUDED.reason,
                            incident_id = EXCLUDED.incident_id,
                            suspended_at = EXCLUDED.suspended_at
                        """,
                        {
                            "profile_id": profile_id,
                            "actor_id": actor_id,
                            "reason": reason,
                            "incident_id": incident_id,
                            "now": now,
                        },
                    )
                else:
                    cur.execute(
                        "DELETE FROM profile_suspensions WHERE profile_id = %(profile_id)s",
                        {"profile_id": profile_id},
                    )

    def is_profile_suspended(self, profile_id: str) -> bool:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM profile_suspensions WHERE profile_id = %(profile_id)s",
                    {"profile_id": profile_id},
                )
                return cur.fetchone() is not None

    def get_containment_idempotency(
        self,
        *,
        incident_id: str,
        idempotency_key: str,
    ) -> tuple[str, dict[str, object]] | None:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT request_hash, response_payload
                    FROM containment_idempotency
                    WHERE incident_id = %(incident_id)s AND idempotency_key = %(idempotency_key)s
                    """,
                    {"incident_id": incident_id, "idempotency_key": idempotency_key},
                )
                row = cur.fetchone()
        if row is None:
            return None
        return str(row[0]), dict(row[1]) if isinstance(row[1], dict) else {}

    def save_containment_idempotency(
        self,
        *,
        incident_id: str,
        idempotency_key: str,
        request_hash: str,
        response_payload: dict[str, object],
        created_at: datetime,
    ) -> None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO containment_idempotency (
                        incident_id, idempotency_key, request_hash, response_payload, created_at
                    )
                    VALUES (
                        %(incident_id)s, %(idempotency_key)s, %(request_hash)s, %(response_payload)s, %(created_at)s
                    )
                    ON CONFLICT (incident_id, idempotency_key) DO NOTHING
                    """,
                    {
                        "incident_id": incident_id,
                        "idempotency_key": idempotency_key,
                        "request_hash": request_hash,
                        "response_payload": Jsonb(_to_plain_json(response_payload)),
                        "created_at": created_at,
                    },
                )
