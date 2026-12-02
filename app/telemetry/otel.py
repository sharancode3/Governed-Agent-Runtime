"""OpenTelemetry span mapping and versioned gar.telemetry.v2 record builder."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from app.domain.entities import AuditEvent, TelemetryRecord
from app.domain.states import TelemetryOutcomeCategory
from app.telemetry.redaction import redact_mapping, redact_text

TELEMETRY_SCHEMA_VERSION = "gar.telemetry.v2"

_TRACER = trace.get_tracer("gar.control_plane", TELEMETRY_SCHEMA_VERSION)

# Strictly non-sensitive operational keys permitted in TelemetryRecord.attributes.
ALLOWED_TELEMETRY_ATTRIBUTE_KEYS: frozenset[str] = frozenset(
    {
        "action_digest",
        "action_state",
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
        "discovery_source",
        "execution_id",
        "expired_approvals",
        "from_state",
        "idempotency_key",
        "lifecycle_state",
        "max_attempts",
        "max_action_proposals",
        "max_model_turns",
        "method",
        "onboarding_eligible",
        "operation_name",
        "outcome",
        "path",
        "proposal_count",
        "reconciled",
        "reconciled_succeeded",
        "replayed",
        "result_class",
        "revalidation_blocked",
        "retryable",
        "rule_version",
        "run_state",
        "source",
        "state",
        "status_code",
        "to_state",
        "tool_result_class",
        "turn_number",
    }
)


def _opt_str(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return redact_text(value.strip())
    return None


def _opt_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    return None


def classify_event(
    event_type: str,
    details: Mapping[str, Any],
) -> tuple[str, TelemetryOutcomeCategory]:
    """Deterministically map an event_type and safe metadata into (category, outcome_category)."""
    upper = event_type.upper()

    # Category classification
    if upper.startswith("INVENTORY_"):
        category = "inventory"
    elif upper.startswith("PROFILE_") or "AGENT_PROFILE" in upper:
        category = "profile"
    elif upper.startswith("EVAL") or "EVALUATION" in upper:
        category = "evaluation"
    elif upper.startswith("INCIDENT_"):
        category = "incident"
    elif upper.startswith("DEPENDENCY_"):
        category = "dependency"
    elif upper.startswith("TELEMETRY_") or upper.startswith("EXPORTER_"):
        category = "telemetry"
    elif upper.startswith("MODEL_"):
        category = "model"
    elif upper.startswith("APPROVAL_"):
        category = "approval"
    elif upper.startswith("CAPABILITY_") or "DECISION" in upper or upper in {
        "ACTION_AUTHORIZED",
        "ACTION_DENIED",
        "ACTION_WAITING_APPROVAL",
        "ACTION_APPROVAL_REQUIRED",
    }:
        category = "policy"
    elif upper.startswith("ACTION_") or "EXECUTION" in upper:
        category = "tool"
    elif upper.startswith("HTTP_"):
        category = "http"
    else:
        category = "run"

    # Outcome classification (keeps denials, dependency errors, outcome_unknown, and exporter issues separate)
    error_code = str(details.get("error_code") or "").upper()
    reason_code = str(details.get("reason_code") or "").upper()
    result_class = str(details.get("result_class") or details.get("tool_result_class") or "").upper()
    decision = str(details.get("decision") or details.get("outcome") or "").upper()
    to_state = str(details.get("to_state") or details.get("state") or details.get("run_state") or "").upper()

    if "EXPORTER_DEGRADED" in upper or "TELEMETRY_DEGRADED" in upper:
        return category, TelemetryOutcomeCategory.EXPORTER_DEGRADED

    if (
        result_class == "AMBIGUOUS_TIMEOUT"
        or "AMBIGUOUS" in upper
        or "OUTCOME_UNKNOWN" in upper
        or to_state == "OUTCOME_UNKNOWN"
    ):
        return category, TelemetryOutcomeCategory.OUTCOME_UNKNOWN

    if (
        "DEPENDENCY" in error_code
        or "POLICY_UNAVAILABLE" in error_code
        or "DEPENDENCY" in reason_code
        or error_code in {"DEPENDENCY_NOT_READY", "MODEL_PROVIDER_ERROR", "OPA_UNAVAILABLE"}
        or upper in {"MODEL_CALL_FAILED", "DEPENDENCY_UNHEALTHY"}
    ):
        return category, TelemetryOutcomeCategory.DEPENDENCY_ERROR

    if (
        "BUDGET" in upper
        or "LIMIT_REACHED" in reason_code
        or error_code == "BUDGET_EXCEEDED"
        or to_state == "BUDGET_EXCEEDED"
    ):
        return category, TelemetryOutcomeCategory.LIMIT_REACHED

    if (
        "CANCEL" in upper
        or to_state == "CANCELLED"
        or "CANCELLED" in reason_code
    ):
        return category, TelemetryOutcomeCategory.CANCELLED

    if (
        "INVALID" in upper
        or "VALIDATION" in error_code
        or "VALIDATION" in reason_code
        or error_code == "VALIDATION_ERROR"
    ):
        return category, TelemetryOutcomeCategory.VALIDATION_REJECTED

    if (
        "WAITING_APPROVAL" in upper
        or "WAITING_FOR_APPROVAL" in upper
        or "APPROVAL_REQUIRED" in upper
        or upper == "APPROVAL_REQUESTED"
        or decision == "REQUIRE_APPROVAL"
        or to_state in {"WAITING_APPROVAL", "WAITING_FOR_APPROVAL"}
    ):
        return category, TelemetryOutcomeCategory.WAITING_APPROVAL

    if (
        "DENIED" in upper
        or "BLOCKED" in upper
        or "CAPABILITY_NOT_REGISTERED" in reason_code
        or decision == "DENY"
        or to_state == "DENIED"
        or error_code == "FORBIDDEN"
    ):
        return category, TelemetryOutcomeCategory.DENIED

    if upper == "ACTION_AUTHORIZED" or decision == "ALLOW":
        return category, TelemetryOutcomeCategory.ALLOWED

    if upper.startswith("HTTP_"):
        status_code = details.get("status_code")
        if isinstance(status_code, int) and status_code >= 500:
            return category, TelemetryOutcomeCategory.DEPENDENCY_ERROR
        if isinstance(status_code, int) and status_code in {401, 403}:
            return category, TelemetryOutcomeCategory.DENIED
        if isinstance(status_code, int) and status_code >= 400:
            return category, TelemetryOutcomeCategory.VALIDATION_REJECTED
        return category, TelemetryOutcomeCategory.SUCCEEDED

    if (
        "FAILED" in upper
        or to_state == "FAILED"
        or result_class in {"FAILED", "TRANSIENT_FAILURE", "PERMANENT_FAILURE"}
    ):
        return category, TelemetryOutcomeCategory.DEPENDENCY_ERROR

    if (
        "COMPLETED" in upper
        or "SUCCEEDED" in upper
        or "RESOLVED" in upper
        or to_state in {"SUCCEEDED", "COMPLETED"}
        or result_class == "SUCCEEDED"
    ):
        return category, TelemetryOutcomeCategory.SUCCEEDED

    return category, TelemetryOutcomeCategory.INFO


def _filter_telemetry_attributes(details: Mapping[str, Any]) -> dict[str, Any]:
    filtered: dict[str, Any] = {}
    for key, val in details.items():
        key_str = str(key)
        if key_str not in ALLOWED_TELEMETRY_ATTRIBUTE_KEYS:
            continue
        if isinstance(val, float):
            continue
        filtered[key_str] = val
    return redact_mapping(filtered)


def emit_otel_span(record: TelemetryRecord) -> tuple[str, str]:
    """Emit a safe, non-blocking OpenTelemetry span returning (trace_id_hex, span_id_hex)."""
    span_attrs: dict[str, str | int | bool] = {
        "gar.telemetry.schema_version": record.schema_version,
        "gar.correlation_id": record.correlation_id,
        "gar.tenant_id": record.tenant_id,
        "gar.category": record.category,
        "gar.event_type": record.event_type,
        "gar.outcome_category": record.outcome_category.value,
    }
    if record.asset_id:
        span_attrs["gar.asset_id"] = record.asset_id
    if record.agent_profile_id:
        span_attrs["gar.agent_profile_id"] = record.agent_profile_id
    if record.agent_profile_version is not None:
        span_attrs["gar.agent_profile_version"] = record.agent_profile_version
    if record.risk_tier:
        span_attrs["gar.risk_tier"] = record.risk_tier
    if record.run_id:
        span_attrs["gar.run_id"] = record.run_id
    if record.action_id:
        span_attrs["gar.action_id"] = record.action_id
    if record.approval_id:
        span_attrs["gar.approval_id"] = record.approval_id
    if record.eval_run_id:
        span_attrs["gar.eval_run_id"] = record.eval_run_id
    if record.incident_id:
        span_attrs["gar.incident_id"] = record.incident_id
    if record.tool_name:
        span_attrs["gar.tool_name"] = record.tool_name
    if record.dependency_name:
        span_attrs["gar.dependency_name"] = record.dependency_name
    if record.provider:
        span_attrs["gen_ai.system"] = record.provider
    if record.model_ref:
        span_attrs["gen_ai.request.model"] = record.model_ref
    if record.input_tokens is not None:
        span_attrs["gen_ai.usage.input_tokens"] = record.input_tokens
    if record.output_tokens is not None:
        span_attrs["gen_ai.usage.output_tokens"] = record.output_tokens
    if record.latency_ms is not None:
        span_attrs["gar.latency_ms"] = record.latency_ms

    try:
        with _TRACER.start_as_current_span(f"gar.{record.category}.{record.event_type.lower()}") as span:
            for attr_key, attr_val in span_attrs.items():
                span.set_attribute(attr_key, attr_val)
            if record.outcome_category in {
                TelemetryOutcomeCategory.DEPENDENCY_ERROR,
                TelemetryOutcomeCategory.OUTCOME_UNKNOWN,
            }:
                span.set_status(Status(StatusCode.ERROR, record.error_code or record.outcome_category.value))
            ctx = span.get_span_context()
            if ctx.trace_id and ctx.span_id:
                return f"{ctx.trace_id:032x}", f"{ctx.span_id:016x}"
    except Exception as exc:
        logging.getLogger(__name__).debug(
            "OpenTelemetry span fallback activated: %s", type(exc).__name__
        )
    return record.trace_id, record.span_id


def build_telemetry_record_from_audit_event(
    event: AuditEvent,
    *,
    build_version: str,
    tenant_id: str = "tenant_demo",
    ingested_at: datetime | None = None,
    enrichment: Mapping[str, Any] | None = None,
) -> TelemetryRecord:
    """Convert an AuditEvent into a correlated, allowlisted TelemetryRecord."""
    merged: dict[str, Any] = dict(event.details)
    if enrichment:
        for key, value in enrichment.items():
            if value is not None and key not in merged:
                merged[key] = value

    category, outcome_category = classify_event(event.event_type, merged)
    now_utc = (ingested_at or datetime.now(timezone.utc)).astimezone(timezone.utc)

    profile_version = _opt_int(merged.get("agent_profile_version"))
    if (
        profile_version is None
        and event.registry_version is not None
        and event.registry_version > 0
    ):
        profile_version = event.registry_version

    model_ref = _opt_str(merged.get("effective_model_ref") or merged.get("model_name"))
    provider = _opt_str(merged.get("provider"))
    if provider is None and model_ref:
        if "gemini" in model_ref.lower():
            provider = "google_gemini"
        elif "scripted" in model_ref.lower():
            provider = "scripted"

    tool_name = _opt_str(merged.get("tool") or merged.get("operation_name"))
    dependency_name = _opt_str(merged.get("dependency_name"))
    if dependency_name is None:
        if category == "model":
            dependency_name = provider or "model_adapter"
        elif category == "policy":
            source = str(merged.get("decision_source") or merged.get("source") or "").upper()
            dependency_name = "opa" if source == "OPA" else (source.lower() or "policy_engine")
        elif category == "tool" and tool_name:
            dependency_name = f"tool:{tool_name}"

    placeholder_trace = uuid4().hex
    placeholder_span = uuid4().hex[:16]

    draft = TelemetryRecord(
        record_id=f"tel_{uuid4().hex[:16]}",
        schema_version=TELEMETRY_SCHEMA_VERSION,
        trace_id=placeholder_trace,
        span_id=placeholder_span,
        correlation_id=redact_text(event.correlation_id),
        tenant_id=redact_text(str(merged.get("tenant_id") or tenant_id)),
        category=category,
        event_type=redact_text(event.event_type),
        actor_type=redact_text(event.actor_type),
        actor_id=redact_text(event.actor_id),
        outcome_category=outcome_category,
        event_time=event.timestamp.astimezone(timezone.utc),
        ingested_at=now_utc,
        asset_id=_opt_str(merged.get("asset_id")),
        agent_profile_id=_opt_str(merged.get("agent_profile_id")),
        agent_profile_version=profile_version,
        risk_tier=_opt_str(merged.get("risk_tier")),
        provider=provider,
        model_ref=model_ref,
        policy_version=_opt_str(event.policy_version),
        build_version=_opt_str(event.build_version or build_version),
        eval_run_id=_opt_str(merged.get("eval_run_id")),
        eval_version=_opt_str(merged.get("eval_version")),
        incident_id=_opt_str(merged.get("incident_id")),
        run_id=_opt_str(event.run_id) if event.run_id and event.run_id != "__http__" else None,
        action_id=_opt_str(event.action_id),
        approval_id=_opt_str(merged.get("approval_id")),
        tool_name=tool_name,
        dependency_name=dependency_name,
        reason_code=_opt_str(merged.get("reason_code")),
        error_code=_opt_str(merged.get("error_code")),
        latency_ms=_opt_int(merged.get("latency_ms")),
        input_tokens=_opt_int(merged.get("input_tokens")),
        output_tokens=_opt_int(merged.get("output_tokens")),
        attributes=_filter_telemetry_attributes(merged),
    )
    resolved_trace, resolved_span = emit_otel_span(draft)
    if resolved_trace != placeholder_trace or resolved_span != placeholder_span:
        return TelemetryRecord(
            record_id=draft.record_id,
            schema_version=draft.schema_version,
            trace_id=resolved_trace,
            span_id=resolved_span,
            correlation_id=draft.correlation_id,
            tenant_id=draft.tenant_id,
            category=draft.category,
            event_type=draft.event_type,
            actor_type=draft.actor_type,
            actor_id=draft.actor_id,
            outcome_category=draft.outcome_category,
            event_time=draft.event_time,
            ingested_at=draft.ingested_at,
            asset_id=draft.asset_id,
            agent_profile_id=draft.agent_profile_id,
            agent_profile_version=draft.agent_profile_version,
            risk_tier=draft.risk_tier,
            provider=draft.provider,
            model_ref=draft.model_ref,
            policy_version=draft.policy_version,
            build_version=draft.build_version,
            eval_run_id=draft.eval_run_id,
            eval_version=draft.eval_version,
            incident_id=draft.incident_id,
            run_id=draft.run_id,
            action_id=draft.action_id,
            approval_id=draft.approval_id,
            tool_name=draft.tool_name,
            dependency_name=draft.dependency_name,
            reason_code=draft.reason_code,
            error_code=draft.error_code,
            latency_ms=draft.latency_ms,
            input_tokens=draft.input_tokens,
            output_tokens=draft.output_tokens,
            attributes=draft.attributes,
        )
    return draft
