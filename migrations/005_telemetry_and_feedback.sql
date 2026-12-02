-- Phase 02 Privacy-Preserving Telemetry Records & Run Feedback Schema
-- Keeps operational telemetry strictly allowlisted and separated from raw prompts/CoT/secrets.

CREATE TABLE IF NOT EXISTS telemetry_records (
    record_id TEXT PRIMARY KEY,
    seq_num BIGSERIAL NOT NULL,
    schema_version TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    span_id TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    category TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    outcome_category TEXT NOT NULL CHECK (
        outcome_category IN (
            'SUCCEEDED',
            'ALLOWED',
            'DENIED',
            'WAITING_APPROVAL',
            'DEPENDENCY_ERROR',
            'OUTCOME_UNKNOWN',
            'VALIDATION_REJECTED',
            'LIMIT_REACHED',
            'CANCELLED',
            'EXPORTER_DEGRADED',
            'INFO'
        )
    ),
    event_time TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL,
    asset_id TEXT NULL,
    agent_profile_id TEXT NULL,
    agent_profile_version INTEGER NULL,
    risk_tier TEXT NULL,
    provider TEXT NULL,
    model_ref TEXT NULL,
    policy_version TEXT NULL,
    build_version TEXT NULL,
    eval_run_id TEXT NULL,
    eval_version TEXT NULL,
    incident_id TEXT NULL,
    run_id TEXT NULL,
    action_id TEXT NULL,
    approval_id TEXT NULL,
    tool_name TEXT NULL,
    dependency_name TEXT NULL,
    reason_code TEXT NULL,
    error_code TEXT NULL,
    latency_ms INTEGER NULL CHECK (latency_ms IS NULL OR latency_ms >= 0),
    input_tokens INTEGER NULL CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens INTEGER NULL CHECK (output_tokens IS NULL OR output_tokens >= 0),
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS ix_telemetry_tenant_event_time
    ON telemetry_records (tenant_id, event_time DESC, ingested_at DESC, record_id DESC);

CREATE INDEX IF NOT EXISTS ix_telemetry_run_event_time
    ON telemetry_records (run_id, event_time DESC)
    WHERE run_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_telemetry_correlation_event_time
    ON telemetry_records (correlation_id, event_time DESC);

CREATE INDEX IF NOT EXISTS ix_telemetry_tenant_profile_time
    ON telemetry_records (tenant_id, agent_profile_id, event_time DESC)
    WHERE agent_profile_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_telemetry_tenant_outcome_time
    ON telemetry_records (tenant_id, outcome_category, event_time DESC);

DROP TRIGGER IF EXISTS trg_telemetry_records_append_only ON telemetry_records;
CREATE TRIGGER trg_telemetry_records_append_only
    BEFORE UPDATE OR DELETE ON telemetry_records
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_events_mutation();

CREATE TABLE IF NOT EXISTS run_feedback (
    feedback_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    tenant_id TEXT NOT NULL,
    principal_id TEXT NOT NULL,
    rating TEXT NOT NULL CHECK (rating IN ('HELPFUL', 'UNHELPFUL', 'FLAGGED')),
    category TEXT NOT NULL,
    comment TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_run_feedback_run_created
    ON run_feedback (run_id, created_at, feedback_id);
