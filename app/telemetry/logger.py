"""Redacted, allowlisted structured operational telemetry for GAR."""

from __future__ import annotations

import json
import logging
from collections import deque
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from app.configuration.settings import DEFAULT_BUILD_VERSION
from app.domain.entities import AuditEvent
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
        "downstream_idempotency_key",
        "effective_model_ref",
        "error_code",
        "execution_id",
        "expired_approvals",
        "from_state",
        "idempotency_key",
        "input_tokens",
        "latency_ms",
        "max_attempts",
        "max_action_proposals",
        "max_model_turns",
        "model_name",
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
    """Structured JSON operational logger implementing TelemetryPort with strict allowlisting."""

    def __init__(
        self,
        *,
        service_name: str = "gar-api",
        build_version: str = DEFAULT_BUILD_VERSION,
        logger: logging.Logger | None = None,
        max_buffered_records: int = 256,
    ) -> None:
        self._service_name = service_name
        self._build_version = build_version
        self._logger = logger or logging.getLogger("gar.telemetry")
        self.recorded_records: deque[dict[str, Any]] = deque(
            maxlen=max(0, max_buffered_records)
        )

    def record_event(self, event: AuditEvent) -> None:
        """Emit an allowlisted, redacted JSON operational record correlated to run/action IDs."""
        record: dict[str, Any] = {
            "service_name": self._service_name,
            "build_version": event.build_version or self._build_version,
            "timestamp": event.timestamp.astimezone(timezone.utc).isoformat(),
            "event_id": redact_text(event.event_id),
            "event_type": redact_text(event.event_type),
            "correlation_id": redact_text(event.correlation_id),
            "run_id": redact_text(event.run_id),
            "action_id": redact_text(event.action_id) if event.action_id else None,
            "actor_type": redact_text(event.actor_type),
            "actor_id": redact_text(event.actor_id),
            "registry_version": event.registry_version,
            "policy_version": redact_text(event.policy_version) if event.policy_version else None,
            "details": _filter_allowlisted_details(event.details),
        }
        self._emit(record)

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
        record: dict[str, Any] = {
            "service_name": self._service_name,
            "build_version": self._build_version,
            "timestamp": datetime.now(timezone.utc).isoformat(),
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
    )
