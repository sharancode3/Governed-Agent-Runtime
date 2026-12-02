"""PostgreSQL repository for Phase 02 telemetry records and run feedback."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.entities import RunFeedback, TelemetryRecord
from app.domain.ports import TelemetryStorePort
from app.domain.states import FeedbackRating, TelemetryOutcomeCategory
from app.persistence.db import db_transaction
from app.telemetry.exporter import compute_telemetry_summary_from_records


def _to_plain_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if hasattr(value, "items"):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain_json(v) for v in value]
    return value


def _row_to_telemetry_record(row: tuple[Any, ...]) -> TelemetryRecord:
    (
        record_id,
        schema_version,
        trace_id,
        span_id,
        correlation_id,
        tenant_id,
        category,
        event_type,
        actor_type,
        actor_id,
        outcome_category_raw,
        event_time,
        ingested_at,
        asset_id,
        agent_profile_id,
        agent_profile_version,
        risk_tier,
        provider,
        model_ref,
        policy_version,
        build_version,
        eval_run_id,
        eval_version,
        incident_id,
        run_id,
        action_id,
        approval_id,
        tool_name,
        dependency_name,
        reason_code,
        error_code,
        latency_ms,
        input_tokens,
        output_tokens,
        attributes_raw,
    ) = row
    attrs: dict[str, Any] = {}
    if isinstance(attributes_raw, dict):
        for k, v in attributes_raw.items():
            if not isinstance(v, float):
                attrs[str(k)] = v
    return TelemetryRecord(
        record_id=str(record_id),
        schema_version=str(schema_version),
        trace_id=str(trace_id),
        span_id=str(span_id),
        correlation_id=str(correlation_id),
        tenant_id=str(tenant_id),
        category=str(category),
        event_type=str(event_type),
        actor_type=str(actor_type),
        actor_id=str(actor_id),
        outcome_category=TelemetryOutcomeCategory(str(outcome_category_raw)),
        event_time=event_time,
        ingested_at=ingested_at,
        asset_id=asset_id,
        agent_profile_id=agent_profile_id,
        agent_profile_version=agent_profile_version,
        risk_tier=risk_tier,
        provider=provider,
        model_ref=model_ref,
        policy_version=policy_version,
        build_version=build_version,
        eval_run_id=eval_run_id,
        eval_version=eval_version,
        incident_id=incident_id,
        run_id=run_id,
        action_id=action_id,
        approval_id=approval_id,
        tool_name=tool_name,
        dependency_name=dependency_name,
        reason_code=reason_code,
        error_code=error_code,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        attributes=attrs,
    )


_SELECT_TELEMETRY_COLUMNS = """
    record_id,
    schema_version,
    trace_id,
    span_id,
    correlation_id,
    tenant_id,
    category,
    event_type,
    actor_type,
    actor_id,
    outcome_category,
    event_time,
    ingested_at,
    asset_id,
    agent_profile_id,
    agent_profile_version,
    risk_tier,
    provider,
    model_ref,
    policy_version,
    build_version,
    eval_run_id,
    eval_version,
    incident_id,
    run_id,
    action_id,
    approval_id,
    tool_name,
    dependency_name,
    reason_code,
    error_code,
    latency_ms,
    input_tokens,
    output_tokens,
    attributes
"""


class PostgresTelemetryRepository(TelemetryStorePort):
    """PostgreSQL store for redacted, append-only telemetry records and run feedback."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def save_telemetry_record(self, record: TelemetryRecord) -> None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO telemetry_records (
                        record_id,
                        schema_version,
                        trace_id,
                        span_id,
                        correlation_id,
                        tenant_id,
                        category,
                        event_type,
                        actor_type,
                        actor_id,
                        outcome_category,
                        event_time,
                        ingested_at,
                        asset_id,
                        agent_profile_id,
                        agent_profile_version,
                        risk_tier,
                        provider,
                        model_ref,
                        policy_version,
                        build_version,
                        eval_run_id,
                        eval_version,
                        incident_id,
                        run_id,
                        action_id,
                        approval_id,
                        tool_name,
                        dependency_name,
                        reason_code,
                        error_code,
                        latency_ms,
                        input_tokens,
                        output_tokens,
                        attributes
                    )
                    VALUES (
                        %(record_id)s,
                        %(schema_version)s,
                        %(trace_id)s,
                        %(span_id)s,
                        %(correlation_id)s,
                        %(tenant_id)s,
                        %(category)s,
                        %(event_type)s,
                        %(actor_type)s,
                        %(actor_id)s,
                        %(outcome_category)s,
                        %(event_time)s,
                        %(ingested_at)s,
                        %(asset_id)s,
                        %(agent_profile_id)s,
                        %(agent_profile_version)s,
                        %(risk_tier)s,
                        %(provider)s,
                        %(model_ref)s,
                        %(policy_version)s,
                        %(build_version)s,
                        %(eval_run_id)s,
                        %(eval_version)s,
                        %(incident_id)s,
                        %(run_id)s,
                        %(action_id)s,
                        %(approval_id)s,
                        %(tool_name)s,
                        %(dependency_name)s,
                        %(reason_code)s,
                        %(error_code)s,
                        %(latency_ms)s,
                        %(input_tokens)s,
                        %(output_tokens)s,
                        %(attributes)s
                    )
                    ON CONFLICT (record_id) DO NOTHING
                    """,
                    {
                        "record_id": record.record_id,
                        "schema_version": record.schema_version,
                        "trace_id": record.trace_id,
                        "span_id": record.span_id,
                        "correlation_id": record.correlation_id,
                        "tenant_id": record.tenant_id,
                        "category": record.category,
                        "event_type": record.event_type,
                        "actor_type": record.actor_type,
                        "actor_id": record.actor_id,
                        "outcome_category": record.outcome_category.value,
                        "event_time": record.event_time,
                        "ingested_at": record.ingested_at,
                        "asset_id": record.asset_id,
                        "agent_profile_id": record.agent_profile_id,
                        "agent_profile_version": record.agent_profile_version,
                        "risk_tier": record.risk_tier,
                        "provider": record.provider,
                        "model_ref": record.model_ref,
                        "policy_version": record.policy_version,
                        "build_version": record.build_version,
                        "eval_run_id": record.eval_run_id,
                        "eval_version": record.eval_version,
                        "incident_id": record.incident_id,
                        "run_id": record.run_id,
                        "action_id": record.action_id,
                        "approval_id": record.approval_id,
                        "tool_name": record.tool_name,
                        "dependency_name": record.dependency_name,
                        "reason_code": record.reason_code,
                        "error_code": record.error_code,
                        "latency_ms": record.latency_ms,
                        "input_tokens": record.input_tokens,
                        "output_tokens": record.output_tokens,
                        "attributes": Jsonb(_to_plain_json(dict(record.attributes))),
                    },
                )

    def list_telemetry_records(
        self,
        *,
        tenant_id: str,
        run_id: str | None = None,
        action_id: str | None = None,
        correlation_id: str | None = None,
        category: str | None = None,
        outcome_category: TelemetryOutcomeCategory | None = None,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[TelemetryRecord], int]:
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "run_id": run_id,
            "action_id": action_id,
            "correlation_id": correlation_id,
            "category": category,
            "outcome_category": outcome_category.value if outcome_category else None,
            "agent_profile_id": agent_profile_id,
            "created_after": created_after,
            "created_before": created_before,
            "limit": limit,
            "offset": offset,
        }
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM telemetry_records
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(run_id)s::text IS NULL OR run_id = %(run_id)s::text)
                      AND (%(action_id)s::text IS NULL OR action_id = %(action_id)s::text)
                      AND (%(correlation_id)s::text IS NULL OR correlation_id = %(correlation_id)s::text)
                      AND (%(category)s::text IS NULL OR category = %(category)s::text)
                      AND (%(outcome_category)s::text IS NULL OR outcome_category = %(outcome_category)s::text)
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s::text)
                      AND (%(created_after)s::timestamptz IS NULL OR event_time >= %(created_after)s::timestamptz)
                      AND (%(created_before)s::timestamptz IS NULL OR event_time <= %(created_before)s::timestamptz)
                    """,
                    params,
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row is not None else 0

                cur.execute(
                    f"""
                    SELECT {_SELECT_TELEMETRY_COLUMNS}
                    FROM telemetry_records
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(run_id)s::text IS NULL OR run_id = %(run_id)s::text)
                      AND (%(action_id)s::text IS NULL OR action_id = %(action_id)s::text)
                      AND (%(correlation_id)s::text IS NULL OR correlation_id = %(correlation_id)s::text)
                      AND (%(category)s::text IS NULL OR category = %(category)s::text)
                      AND (%(outcome_category)s::text IS NULL OR outcome_category = %(outcome_category)s::text)
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s::text)
                      AND (%(created_after)s::timestamptz IS NULL OR event_time >= %(created_after)s::timestamptz)
                      AND (%(created_before)s::timestamptz IS NULL OR event_time <= %(created_before)s::timestamptz)
                    ORDER BY event_time DESC, ingested_at DESC, record_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,  # noqa: S608
                    params,
                )
                rows = cur.fetchall()
        return [_row_to_telemetry_record(row) for row in rows], total

    def summarize_telemetry(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
    ) -> dict[str, object]:
        now_utc = datetime.now(timezone.utc)
        window_end = (created_before or now_utc).astimezone(timezone.utc)
        window_start = (
            created_after or (window_end - timedelta(hours=24))
        ).astimezone(timezone.utc)
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "agent_profile_id": agent_profile_id,
            "window_start": window_start,
            "window_end": window_end,
        }
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_SELECT_TELEMETRY_COLUMNS}
                    FROM telemetry_records
                    WHERE tenant_id = %(tenant_id)s
                      AND event_time >= %(window_start)s::timestamptz
                      AND event_time <= %(window_end)s::timestamptz
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s::text)
                    ORDER BY event_time DESC, ingested_at DESC, record_id DESC
                    """,  # noqa: S608
                    params,
                )
                rows = cur.fetchall()
        records = [_row_to_telemetry_record(row) for row in rows]
        return compute_telemetry_summary_from_records(
            records=records,
            tenant_id=tenant_id,
            window_start=window_start,
            window_end=window_end,
            agent_profile_id=agent_profile_id,
            source="postgresql_telemetry_store",
        )

    def save_run_feedback(self, feedback: RunFeedback) -> None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO run_feedback (
                        feedback_id,
                        run_id,
                        tenant_id,
                        principal_id,
                        rating,
                        category,
                        comment,
                        created_at
                    )
                    VALUES (
                        %(feedback_id)s,
                        %(run_id)s,
                        %(tenant_id)s,
                        %(principal_id)s,
                        %(rating)s,
                        %(category)s,
                        %(comment)s,
                        %(created_at)s
                    )
                    """,
                    {
                        "feedback_id": feedback.feedback_id,
                        "run_id": feedback.run_id,
                        "tenant_id": feedback.tenant_id,
                        "principal_id": feedback.principal_id,
                        "rating": feedback.rating.value,
                        "category": feedback.category,
                        "comment": feedback.comment,
                        "created_at": feedback.created_at,
                    },
                )

    def list_run_feedback(self, *, run_id: str, tenant_id: str) -> list[RunFeedback]:
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT feedback_id, run_id, tenant_id, principal_id, rating, category, comment, created_at
                    FROM run_feedback
                    WHERE run_id = %(run_id)s AND tenant_id = %(tenant_id)s
                    ORDER BY created_at ASC, feedback_id ASC
                    """,
                    {"run_id": run_id, "tenant_id": tenant_id},
                )
                rows = cur.fetchall()
        return [
            RunFeedback(
                feedback_id=str(row[0]),
                run_id=str(row[1]),
                tenant_id=str(row[2]),
                principal_id=str(row[3]),
                rating=FeedbackRating(str(row[4])),
                category=str(row[5]),
                comment=str(row[6]) if row[6] is not None else None,
                created_at=row[7],
            )
            for row in rows
        ]
