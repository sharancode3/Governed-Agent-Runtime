"""Redacted, allowlisted structured operational telemetry and OTel pipeline for GAR."""

from __future__ import annotations

import json
import logging
from collections import deque
from collections.abc import Mapping
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from app.configuration.settings import DEFAULT_BUILD_VERSION
from app.domain.entities import AuditEvent, TelemetryRecord
from app.domain.ports import TelemetryStorePort
from app.telemetry.exporter import (
    BoundedTelemetryDispatcher,
    TelemetryExporterPort,
    TelemetryHealthSnapshot,
)
from app.telemetry.otel import (
    TELEMETRY_SCHEMA_VERSION,
    build_telemetry_record_from_audit_event,
)
from app.telemetry.redaction import redact_mapping, redact_text

# Strict allowlist of non-sensitive detail keys emitted in operational JSON logs.
# Unlisted keys (including prompts, raw tool payloads, receipts, or arbitrary notes)
# are omitted from operational logs even if present in upstream metadata.
ALLOWED_LOG_DETAIL_KEYS: frozenset[str] = frozenset(
    {
        "action_digest",
        "action_state",
        "agent_profile_id",
        "agent_profile_version",
        "approval_id",
        "asset_id",
        "attempt",
        "budget_type",
        "candidate_passed",
        "candidate_total",
        "consumed_action_proposals",
        "consumed_model_turns",
        "decision",
        "decision_code",
        "decision_id",
        "decision_source",
        "declared_model_ref",
        "dependency_name",
        "discovery_source",
        "downstream_idempotency_key",
        "effective_model_ref",
        "error_code",
        "eval_run_id",
        "eval_version",
        "execution_id",
        "expired_approvals",
        "from_state",
        "idempotency_key",
        "incident_id",
        "input_tokens",
        "latency_ms",
        "lifecycle_state",
        "max_attempts",
        "max_action_proposals",
        "max_model_turns",
        "model_name",
        "onboarding_eligible",
        "operation_name",
        "outcome",
        "output_tokens",
        "proposal_count",
        "provider",
        "reason_code",
        "reconciled",
        "reconciled_succeeded",
        "replayed",
        "result_class",
        "revalidation_blocked",
        "resumed_dispatches",
        "risk_tier",
        "rule_version",
        "run_state",
        "source",
        "state",
        "to_state",
        "tool",
        "tool_result_class",
        "turn_number",
    }
)


def _filter_allowlisted_details(details: Mapping[str, Any]) -> dict[str, Any]:
    """Filter details strictly to ALLOWED_LOG_DETAIL_KEYS and scrub string/nested secrets."""
    subset = {k: v for k, v in details.items() if str(k) in ALLOWED_LOG_DETAIL_KEYS}
    return redact_mapping(subset)


class StructuredTelemetryLogger:
    """Structured JSON logger, OTel tracer, and bounded exporter implementing TelemetryPort."""

    def __init__(
        self,
        *,
        service_name: str = "gar-api",
        build_version: str = DEFAULT_BUILD_VERSION,
        logger: logging.Logger | None = None,
        max_buffered_records: int = 256,
        tenant_id: str = "tenant_demo",
        telemetry_store: TelemetryStorePort | None = None,
        exporter: TelemetryExporterPort | None = None,
        dispatcher: BoundedTelemetryDispatcher | None = None,
    ) -> None:
        self._service_name = service_name
        self._build_version = build_version
        self._logger = logger or logging.getLogger("gar.telemetry")
        self._default_tenant_id = tenant_id
        self.recorded_records: deque[dict[str, Any]] = deque(
            maxlen=max(0, max_buffered_records)
        )
        self.dispatcher = dispatcher or BoundedTelemetryDispatcher(
            store=telemetry_store,
            exporter=exporter,
            max_queue_size=max(1, max_buffered_records),
        )
        self._run_context: dict[str, dict[str, Any]] = {}
        self._ctx_order: deque[str] = deque(maxlen=2048)
        self._lock = Lock()

    def attach_store(self, telemetry_store: TelemetryStorePort) -> None:
        """Attach a persistence telemetry store after logger construction."""
        self.dispatcher.attach_store(telemetry_store)

    def register_run_context(
        self,
        *,
        run_id: str,
        tenant_id: str | None = None,
        agent_profile_id: str | None = None,
        agent_profile_version: int | None = None,
        risk_tier: str | None = None,
        asset_id: str | None = None,
        effective_model_ref: str | None = None,
    ) -> None:
        """Cache safe correlation context for a run_id so downstream events inherit tier/asset metadata."""
        if not run_id or run_id == "__http__":
            return
        with self._lock:
            existing = dict(self._run_context.get(run_id, {}))
            if tenant_id:
                existing["tenant_id"] = tenant_id
            if agent_profile_id:
                existing["agent_profile_id"] = agent_profile_id
            if agent_profile_version is not None:
                existing["agent_profile_version"] = agent_profile_version
            if risk_tier:
                existing["risk_tier"] = risk_tier
            if asset_id:
                existing["asset_id"] = asset_id
            if effective_model_ref:
                existing["effective_model_ref"] = effective_model_ref
            if run_id not in self._run_context and len(self._ctx_order) >= 2048:
                evict = self._ctx_order.popleft()
                self._run_context.pop(evict, None)
            if run_id not in self._run_context:
                self._ctx_order.append(run_id)
            self._run_context[run_id] = existing

    def health_snapshot(self) -> TelemetryHealthSnapshot:
        """Return bounded telemetry dispatcher and exporter health."""
        return self.dispatcher.health_snapshot()

    def record_event(self, event: AuditEvent) -> None:
        """Emit an allowlisted, redacted JSON operational record + OTel TelemetryRecord."""
        if event.run_id and event.run_id != "__http__":
            self.register_run_context(
                run_id=event.run_id,
                tenant_id=str(event.details.get("tenant_id"))
                if isinstance(event.details.get("tenant_id"), str)
                else None,
                agent_profile_id=str(event.details.get("agent_profile_id"))
                if isinstance(event.details.get("agent_profile_id"), str)
                else None,
                agent_profile_version=event.details.get("agent_profile_version")
                if isinstance(event.details.get("agent_profile_version"), int)
                else (
                    event.registry_version
                    if event.registry_version is not None and event.registry_version > 0
                    else None
                ),
                risk_tier=str(event.details.get("risk_tier"))
                if isinstance(event.details.get("risk_tier"), str)
                else None,
                asset_id=str(event.details.get("asset_id"))
                if isinstance(event.details.get("asset_id"), str)
                else None,
                effective_model_ref=str(event.details.get("effective_model_ref"))
                if isinstance(event.details.get("effective_model_ref"), str)
                else None,
            )

        with self._lock:
            enrichment = dict(self._run_context.get(event.run_id, {}))

        tel_record = build_telemetry_record_from_audit_event(
            event,
            build_version=self._build_version,
            tenant_id=str(enrichment.get("tenant_id") or self._default_tenant_id),
            enrichment=enrichment,
        )
        self.dispatcher.dispatch(tel_record)

        log_record: dict[str, Any] = {
            "schema_version": TELEMETRY_SCHEMA_VERSION,
            "service_name": self._service_name,
            "build_version": event.build_version or self._build_version,
            "timestamp": event.timestamp.astimezone(timezone.utc).isoformat(),
            "event_time": tel_record.event_time.isoformat(),
            "ingested_at": tel_record.ingested_at.isoformat(),
            "trace_id": tel_record.trace_id,
            "span_id": tel_record.span_id,
            "category": tel_record.category,
            "outcome_category": tel_record.outcome_category.value,
            "event_id": redact_text(event.event_id),
            "event_type": redact_text(event.event_type),
            "correlation_id": redact_text(event.correlation_id),
            "tenant_id": tel_record.tenant_id,
            "run_id": redact_text(event.run_id),
            "action_id": redact_text(event.action_id) if event.action_id else None,
            "agent_profile_id": tel_record.agent_profile_id,
            "agent_profile_version": tel_record.agent_profile_version,
            "risk_tier": tel_record.risk_tier,
            "asset_id": tel_record.asset_id,
            "actor_type": redact_text(event.actor_type),
            "actor_id": redact_text(event.actor_id),
            "registry_version": event.registry_version,
            "policy_version": redact_text(event.policy_version) if event.policy_version else None,
            "details": _filter_allowlisted_details(event.details),
        }
        self._emit(log_record)

    def record_telemetry_event(
        self,
        *,
        event_type: str,
        actor_type: str,
        actor_id: str,
        correlation_id: str,
        tenant_id: str | None = None,
        run_id: str = "__control_plane__",
        action_id: str | None = None,
        registry_version: int = 0,
        policy_version: str | None = None,
        event_time: datetime | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> TelemetryRecord:
        """Emit an operational telemetry event outside the Run AuditEvent stream (inventory, eval, feedback)."""
        utc_now = (event_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
        audit_like = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run_id,
            action_id=action_id,
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            build_version=self._build_version,
            registry_version=registry_version,
            policy_version=policy_version,
            details=dict(details or {}),
        )
        enrichment = {"tenant_id": tenant_id or self._default_tenant_id}
        tel_record = build_telemetry_record_from_audit_event(
            audit_like,
            build_version=self._build_version,
            tenant_id=tenant_id or self._default_tenant_id,
            enrichment=enrichment,
        )
        self.dispatcher.dispatch(tel_record)
        log_record: dict[str, Any] = {
            "schema_version": TELEMETRY_SCHEMA_VERSION,
            "service_name": self._service_name,
            "build_version": self._build_version,
            "timestamp": utc_now.isoformat(),
            "event_time": tel_record.event_time.isoformat(),
            "ingested_at": tel_record.ingested_at.isoformat(),
            "trace_id": tel_record.trace_id,
            "span_id": tel_record.span_id,
            "category": tel_record.category,
            "outcome_category": tel_record.outcome_category.value,
            "event_id": audit_like.event_id,
            "event_type": tel_record.event_type,
            "correlation_id": tel_record.correlation_id,
            "tenant_id": tel_record.tenant_id,
            "run_id": tel_record.run_id,
            "action_id": tel_record.action_id,
            "agent_profile_id": tel_record.agent_profile_id,
            "risk_tier": tel_record.risk_tier,
            "asset_id": tel_record.asset_id,
            "details": _filter_allowlisted_details(audit_like.details),
        }
        self._emit(log_record)
        return tel_record

    def log_http_request(
        self,
        *,
        correlation_id: str,
        method: str,
        path: str,
        status_code: int,
        latency_ms: int,
    ) -> None:
        """Emit an allowlisted HTTP operational summary excluding headers, queries, and bodies."""
        utc_now = datetime.now(timezone.utc)
        audit_like = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id="__http__",
            action_id=None,
            event_type="HTTP_REQUEST_COMPLETED",
            actor_type="system",
            actor_id="HTTP_MIDDLEWARE",
            timestamp=utc_now,
            correlation_id=correlation_id,
            build_version=self._build_version,
            registry_version=0,
            policy_version=None,
            details={
                "method": method,
                "path": path,
                "status_code": int(status_code),
                "latency_ms": max(0, int(latency_ms)),
            },
        )
        tel_record = build_telemetry_record_from_audit_event(
            audit_like,
            build_version=self._build_version,
            tenant_id=self._default_tenant_id,
            ingested_at=utc_now,
        )
        self.dispatcher.dispatch(tel_record)
        record: dict[str, Any] = {
            "schema_version": TELEMETRY_SCHEMA_VERSION,
            "service_name": self._service_name,
            "build_version": self._build_version,
            "timestamp": utc_now.isoformat(),
            "event_time": tel_record.event_time.isoformat(),
            "ingested_at": tel_record.ingested_at.isoformat(),
            "trace_id": tel_record.trace_id,
            "span_id": tel_record.span_id,
            "category": tel_record.category,
            "outcome_category": tel_record.outcome_category.value,
            "event_type": "HTTP_REQUEST_COMPLETED",
            "correlation_id": redact_text(correlation_id),
            "method": redact_text(method),
            "path": redact_text(path),
            "status_code": int(status_code),
            "latency_ms": max(0, int(latency_ms)),
        }
        self._emit(record)

    def _emit(self, record: dict[str, Any]) -> None:
        if self.recorded_records.maxlen:
            self.recorded_records.append(record)
        self._logger.info(json.dumps(record, separators=(",", ":"), sort_keys=True, default=str))


def configure_telemetry_logger(
    *,
    service_name: str,
    build_version: str,
    log_level: str = "INFO",
    telemetry_store: TelemetryStorePort | None = None,
    exporter: TelemetryExporterPort | None = None,
) -> StructuredTelemetryLogger:
    """Configure root/telemetry logger level and return a StructuredTelemetryLogger."""
    telemetry_logger = logging.getLogger("gar.telemetry")
    level = getattr(logging, log_level.upper(), logging.INFO)
    telemetry_logger.setLevel(level)
    if not telemetry_logger.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        telemetry_logger.addHandler(handler)
    return StructuredTelemetryLogger(
        service_name=service_name,
        build_version=build_version,
        logger=telemetry_logger,
        telemetry_store=telemetry_store,
        exporter=exporter,
    )
