"""Telemetry, OTel correlation, bounded exporter, and audit redaction helpers for GAR."""

from app.telemetry.exporter import (
    BoundedTelemetryDispatcher,
    InMemoryTelemetryExporter,
    InMemoryTelemetryRepository,
    TelemetryExporterPort,
    TelemetryHealthSnapshot,
    compute_telemetry_summary_from_records,
)
from app.telemetry.logger import (
    ALLOWED_LOG_DETAIL_KEYS,
    StructuredTelemetryLogger,
    configure_telemetry_logger,
)
from app.telemetry.otel import (
    ALLOWED_TELEMETRY_ATTRIBUTE_KEYS,
    TELEMETRY_SCHEMA_VERSION,
    build_telemetry_record_from_audit_event,
    classify_event,
)
from app.telemetry.redaction import redact_mapping, redact_text, redact_value

__all__ = [
    "ALLOWED_LOG_DETAIL_KEYS",
    "ALLOWED_TELEMETRY_ATTRIBUTE_KEYS",
    "BoundedTelemetryDispatcher",
    "InMemoryTelemetryExporter",
    "InMemoryTelemetryRepository",
    "StructuredTelemetryLogger",
    "TELEMETRY_SCHEMA_VERSION",
    "TelemetryExporterPort",
    "TelemetryHealthSnapshot",
    "build_telemetry_record_from_audit_event",
    "classify_event",
    "compute_telemetry_summary_from_records",
    "configure_telemetry_logger",
    "redact_mapping",
    "redact_text",
    "redact_value",
]
