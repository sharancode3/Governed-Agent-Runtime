-- Phase 04 Explicit Incident Lifecycle, Dependency Circuit Breakers, Profile Suspensions & Rollback
-- Preserves P0/P1 invariants, immutable historical runs, and append-only auditability.

ALTER TABLE agent_lifecycle_events
    DROP CONSTRAINT IF EXISTS agent_lifecycle_events_event_type_check;

ALTER TABLE agent_lifecycle_events
    ADD CONSTRAINT agent_lifecycle_events_event_type_check CHECK (
        event_type IN (
            'PROFILE_VERSION_DRAFTED',
            'PROFILE_VERSION_ACTIVATION_REJECTED',
            'PROFILE_VERSION_ACTIVATED',
            'PROFILE_VERSION_ROLLED_BACK',
            'PROFILE_REVOKED'
        )
    );

CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    dedup_key TEXT NOT NULL,
    trigger_type TEXT NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    severity_rationale TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('DETECTED', 'TRIAGED', 'CONTAINED', 'RESOLVED')),
    affected_asset_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    affected_profile_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    affected_run_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    affected_action_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    owner_id TEXT NULL,
    acknowledged_by TEXT NULL,
    acknowledged_at TIMESTAMPTZ NULL,
    containment_action TEXT NULL,
    containment_notes TEXT NULL,
    resolution_summary TEXT NULL,
    closure_reason TEXT NULL,
    signal_count INTEGER NOT NULL DEFAULT 1 CHECK (signal_count >= 1),
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    resolved_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_incidents_tenant_state_sev
    ON incidents (tenant_id, state, severity, last_seen_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS ix_incidents_open_dedup_key
    ON incidents (tenant_id, dedup_key)
    WHERE state <> 'RESOLVED';

CREATE TABLE IF NOT EXISTS incident_events (
    event_id TEXT PRIMARY KEY,
    seq_num BIGSERIAL NOT NULL,
    incident_id TEXT NOT NULL REFERENCES incidents (incident_id),
    tenant_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    from_state TEXT NULL,
    to_state TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_incident_events_incident_seq
    ON incident_events (incident_id, seq_num);

DROP TRIGGER IF EXISTS trg_incident_events_append_only ON incident_events;
CREATE TRIGGER trg_incident_events_append_only
    BEFORE UPDATE OR DELETE ON incident_events
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_events_mutation();

CREATE TABLE IF NOT EXISTS dependency_breakers (
    dependency_name TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK (state IN ('CLOSED', 'OPEN', 'HALF_OPEN')),
    failure_count INTEGER NOT NULL DEFAULT 0 CHECK (failure_count >= 0),
    failure_threshold INTEGER NOT NULL CHECK (failure_threshold >= 1),
    cooldown_seconds INTEGER NOT NULL CHECK (cooldown_seconds >= 1),
    half_open_probe_in_flight BOOLEAN NOT NULL DEFAULT FALSE,
    opened_at TIMESTAMPTZ NULL,
    next_probe_at TIMESTAMPTZ NULL,
    last_failure_code TEXT NULL,
    last_state_change_at TIMESTAMPTZ NOT NULL,
    paused_by_operator BOOLEAN NOT NULL DEFAULT FALSE,
    paused_reason TEXT NULL
);

CREATE TABLE IF NOT EXISTS profile_suspensions (
    profile_id TEXT PRIMARY KEY,
    suspended_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    incident_id TEXT NULL,
    suspended_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS containment_idempotency (
    incident_id TEXT NOT NULL REFERENCES incidents (incident_id),
    idempotency_key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (incident_id, idempotency_key)
);
