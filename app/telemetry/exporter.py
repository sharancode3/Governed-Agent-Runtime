"""Bounded non-blocking telemetry dispatcher, exporter interface, and in-memory telemetry store."""

from __future__ import annotations

import math
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Protocol, runtime_checkable

from app.domain.entities import RunFeedback, TelemetryRecord
from app.domain.ports import TelemetryStorePort
from app.domain.states import TelemetryOutcomeCategory


@runtime_checkable
class TelemetryExporterPort(Protocol):
    """Sink port for external or test telemetry export."""

    def export_record(self, record: TelemetryRecord) -> None:
        """Export one sanitized TelemetryRecord."""


@dataclass(frozen=True)
class TelemetryHealthSnapshot:
    """Observable health and degradation snapshot for the telemetry pipeline."""

    status: str
    queue_capacity: int
    buffered_count: int
    exported_count: int
    dropped_count: int
    failure_count: int
    last_error_code: str | None = None
    last_failure_at: datetime | None = None


class InMemoryTelemetryExporter:
    """Test-friendly bounded in-memory exporter with deterministic failure injection."""

    def __init__(self, *, max_records: int = 2048, always_fail: bool = False) -> None:
        self._records: deque[TelemetryRecord] = deque(maxlen=max(1, max_records))
        self._always_fail = always_fail
        self._fail_remaining = 0
        self._lock = Lock()

    def inject_failures(self, count: int = 1) -> None:
        with self._lock:
            self._fail_remaining = max(0, count)

    def set_always_fail(self, enabled: bool) -> None:
        with self._lock:
            self._always_fail = enabled

    def export_record(self, record: TelemetryRecord) -> None:
        with self._lock:
            if self._always_fail:
                raise RuntimeError("TELEMETRY_EXPORTER_UNAVAILABLE")
            if self._fail_remaining > 0:
                self._fail_remaining -= 1
                raise RuntimeError("TELEMETRY_EXPORTER_TRANSIENT_FAILURE")
            self._records.append(record)

    @property
    def exported_records(self) -> list[TelemetryRecord]:
        with self._lock:
            return list(self._records)


def compute_telemetry_summary_from_records(
    *,
    records: list[TelemetryRecord],
    tenant_id: str,
    window_start: datetime,
    window_end: datetime,
    agent_profile_id: str | None = None,
    source: str = "in_memory_telemetry_store",
) -> dict[str, object]:
    """Compute time-windowed aggregations with explicit denominators and null for missing data."""
    scoped = [
        rec
        for rec in records
        if rec.tenant_id == tenant_id
        and rec.event_time >= window_start
        and rec.event_time <= window_end
        and (agent_profile_id is None or rec.agent_profile_id == agent_profile_id)
    ]

    total_events = len(scoped)
    fixture_events = [
        rec for rec in scoped if rec.actor_id.strip().upper() == "CAPACITY_FIXTURE"
    ]
    runtime_events = [
        rec for rec in scoped if rec.actor_id.strip().upper() != "CAPACITY_FIXTURE"
    ]
    outcome_counts = Counter(rec.outcome_category.value for rec in scoped)
    category_counts = Counter(rec.category for rec in scoped)
    risk_tier_counts = Counter(rec.risk_tier or "UNSPECIFIED" for rec in scoped)
    distinct_runs = {rec.run_id for rec in scoped if rec.run_id}

    latencies = sorted(rec.latency_ms for rec in scoped if rec.latency_ms is not None)
    latency_sample_count = len(latencies)
    median_latency_ms: int | None = None
    p95_latency_ms: int | None = None
    if latencies:
        mid = latency_sample_count // 2
        if latency_sample_count % 2 == 1:
            median_latency_ms = latencies[mid]
        else:
            median_latency_ms = (latencies[mid - 1] + latencies[mid]) // 2
        p95_idx = min(latency_sample_count - 1, max(0, math.ceil(0.95 * latency_sample_count) - 1))
        p95_latency_ms = latencies[p95_idx]

    input_token_values = [rec.input_tokens for rec in scoped if rec.input_tokens is not None]
    output_token_values = [rec.output_tokens for rec in scoped if rec.output_tokens is not None]
    token_sample_count = len(
        [
            rec
            for rec in scoped
            if rec.input_tokens is not None or rec.output_tokens is not None
        ]
    )
    input_tokens_total: int | None = sum(input_token_values) if input_token_values else None
    output_tokens_total: int | None = sum(output_token_values) if output_token_values else None

    disclosures: list[str] = []
    if total_events == 0:
        disclosures.append("No telemetry records exist inside the selected time window.")
    if latency_sample_count == 0:
        disclosures.append(
            "Latency percentiles are null because no records in this window reported latency_ms."
        )
    if token_sample_count == 0:
        disclosures.append(
            "Token totals are null because no model turn records in this window supplied token usage."
        )

    small_sample = (
        f"Small sample (n={total_events} events across {len(distinct_runs)} runs); treat summary rates as descriptive only."
        if total_events < 10
        else None
    )

    return {
        "source": source,
        "window_start": window_start,
        "window_end": window_end,
        "evaluated_at": datetime.now(timezone.utc),
        "total_events": total_events,
        "runtime_events": len(runtime_events),
        "capacity_fixture_events": len(fixture_events),
        "source_breakdown": {
            "runtime": len(runtime_events),
            "capacity_fixture": len(fixture_events),
        },
        "distinct_runs": len(distinct_runs),
        "outcome_counts": dict(sorted(outcome_counts.items())),
        "category_counts": dict(sorted(category_counts.items())),
        "risk_tier_counts": dict(sorted(risk_tier_counts.items())),
        "latency_sample_count": latency_sample_count,
        "median_latency_ms": median_latency_ms,
        "p95_latency_ms": p95_latency_ms,
        "token_sample_count": token_sample_count,
        "input_tokens_total": input_tokens_total,
        "output_tokens_total": output_tokens_total,
        "small_sample_disclosure": small_sample,
        "missing_data_disclosures": tuple(disclosures),
    }


class InMemoryTelemetryRepository(TelemetryStorePort):
    """In-memory implementation of TelemetryStorePort for unit and contract tests."""

    def __init__(self) -> None:
        self._records: list[TelemetryRecord] = []
        self._feedback: list[RunFeedback] = []
        self._lock = Lock()

    def save_telemetry_record(self, record: TelemetryRecord) -> None:
        with self._lock:
            self._records.append(record)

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
        with self._lock:
            filtered = [
                rec
                for rec in self._records
                if rec.tenant_id == tenant_id
                and (run_id is None or rec.run_id == run_id)
                and (action_id is None or rec.action_id == action_id)
                and (correlation_id is None or rec.correlation_id == correlation_id)
                and (category is None or rec.category == category)
                and (outcome_category is None or rec.outcome_category == outcome_category)
                and (agent_profile_id is None or rec.agent_profile_id == agent_profile_id)
                and (created_after is None or rec.event_time >= created_after)
                and (created_before is None or rec.event_time <= created_before)
            ]
            ordered = sorted(
                filtered,
                key=lambda item: (item.event_time, item.ingested_at, item.record_id),
                reverse=True,
            )
            return ordered[offset : offset + limit], len(ordered)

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
        with self._lock:
            records_copy = list(self._records)
        return compute_telemetry_summary_from_records(
            records=records_copy,
            tenant_id=tenant_id,
            window_start=window_start,
            window_end=window_end,
            agent_profile_id=agent_profile_id,
            source="in_memory_telemetry_store",
        )

    def save_run_feedback(self, feedback: RunFeedback) -> None:
        with self._lock:
            self._feedback.append(feedback)

    def list_run_feedback(self, *, run_id: str, tenant_id: str) -> list[RunFeedback]:
        with self._lock:
            items = [
                fb
                for fb in self._feedback
                if fb.run_id == run_id and fb.tenant_id == tenant_id
            ]
        return sorted(items, key=lambda item: (item.created_at, item.feedback_id))


class BoundedTelemetryDispatcher:
    """Non-blocking bounded dispatcher protecting runtime authorization paths from telemetry faults."""

    def __init__(
        self,
        *,
        store: TelemetryStorePort | None = None,
        exporter: TelemetryExporterPort | None = None,
        max_queue_size: int = 256,
    ) -> None:
        self._store = store
        self._exporter = exporter
        self._queue_capacity = max(1, max_queue_size)
        self._pending_buffer: deque[TelemetryRecord] = deque(maxlen=self._queue_capacity)
        self._exported_count = 0
        self._dropped_count = 0
        self._failure_count = 0
        self._currently_degraded = False
        self._last_error_code: str | None = None
        self._last_failure_at: datetime | None = None
        self._lock = Lock()

    def attach_store(self, store: TelemetryStorePort) -> None:
        with self._lock:
            self._store = store

    def dispatch(self, record: TelemetryRecord) -> None:
        """Persist and export one record with bounded buffering; never raises to callers."""
        with self._lock:
            store = self._store
            exporter = self._exporter

        if store is not None:
            try:
                store.save_telemetry_record(record)
            except Exception as exc:
                self._record_degradation(error_code=self._classify_error(exc), buffer_record=record)
                return

        if exporter is not None:
            try:
                self._flush_pending_with_exporter(exporter)
                exporter.export_record(record)
                with self._lock:
                    self._exported_count += 1
                    if not self._pending_buffer:
                        self._currently_degraded = False
            except Exception as exc:
                self._record_degradation(error_code=self._classify_error(exc), buffer_record=record)
        else:
            with self._lock:
                self._exported_count += 1
                if not self._pending_buffer:
                    self._currently_degraded = False

    def flush(self) -> int:
        """Attempt to flush buffered records when exporter recovers; returns count flushed."""
        with self._lock:
            exporter = self._exporter
        if exporter is None:
            return 0
        flushed = self._flush_pending_with_exporter(exporter)
        with self._lock:
            if not self._pending_buffer:
                self._currently_degraded = False
        return flushed

    def _flush_pending_with_exporter(self, exporter: TelemetryExporterPort) -> int:
        flushed = 0
        while True:
            with self._lock:
                if not self._pending_buffer:
                    return flushed
                next_rec = self._pending_buffer[0]
            exporter.export_record(next_rec)
            with self._lock:
                if self._pending_buffer and self._pending_buffer[0].record_id == next_rec.record_id:
                    self._pending_buffer.popleft()
                self._exported_count += 1
                flushed += 1

    def _record_degradation(self, *, error_code: str, buffer_record: TelemetryRecord) -> None:
        with self._lock:
            self._failure_count += 1
            self._currently_degraded = True
            self._last_error_code = error_code
            self._last_failure_at = datetime.now(timezone.utc)
            if len(self._pending_buffer) >= self._queue_capacity:
                self._dropped_count += 1
            self._pending_buffer.append(buffer_record)

    @staticmethod
    def _classify_error(exc: Exception) -> str:
        msg = str(exc).strip()
        if "TIMEOUT" in msg.upper():
            return "EXPORTER_TIMEOUT"
        if msg and msg.replace("_", "").isalnum() and msg.isupper():
            return msg[:64]
        return "EXPORTER_WRITE_FAILED"

    def health_snapshot(self) -> TelemetryHealthSnapshot:
        with self._lock:
            status = "degraded" if (self._currently_degraded or len(self._pending_buffer) > 0) else "healthy"
            return TelemetryHealthSnapshot(
                status=status,
                queue_capacity=self._queue_capacity,
                buffered_count=len(self._pending_buffer),
                exported_count=self._exported_count,
                dropped_count=self._dropped_count,
                failure_count=self._failure_count,
                last_error_code=self._last_error_code,
                last_failure_at=self._last_failure_at,
            )
