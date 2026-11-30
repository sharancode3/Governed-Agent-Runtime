-- Phase 10 P1 Operations Extensions Migration
-- Adds profile lifecycle metadata/audit log and manual operator resolution records
-- while preserving P0 immutability, existing pinned run bindings, and append-only audit logs.

ALTER TABLE agent_registry
    ADD COLUMN IF NOT EXISTS lifecycle_state TEXT NOT NULL DEFAULT 'DRAFT'
        CHECK (lifecycle_state IN ('DRAFT', 'ACTIVE', 'SUPERSEDED', 'REVOKED')),
    ADD COLUMN IF NOT EXISTS activated_by TEXT NULL,
    ADD COLUMN IF NOT EXISTS activated_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS activation_eval_run_id TEXT NULL,
    ADD COLUMN IF NOT EXISTS revoked_by TEXT NULL,
    ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS revocation_reason TEXT NULL;

UPDATE agent_registry
SET lifecycle_state = CASE
    WHEN enabled = FALSE THEN 'REVOKED'
    WHEN is_active = TRUE THEN 'ACTIVE'
    ELSE 'DRAFT'
END
WHERE lifecycle_state = 'DRAFT'
  AND (is_active = TRUE OR enabled = FALSE);

CREATE TABLE IF NOT EXISTS agent_lifecycle_events (
    event_id TEXT PRIMARY KEY,
    seq_num BIGSERIAL NOT NULL,
    profile_id TEXT NOT NULL,
    profile_version INTEGER NOT NULL,
    event_type TEXT NOT NULL CHECK (
        event_type IN (
            'PROFILE_VERSION_DRAFTED',
            'PROFILE_VERSION_ACTIVATION_REJECTED',
            'PROFILE_VERSION_ACTIVATED',
            'PROFILE_REVOKED'
        )
    ),
    actor_id TEXT NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    correlation_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    eval_run_id TEXT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    FOREIGN KEY (profile_id, profile_version)
        REFERENCES agent_registry (profile_id, profile_version)
);

CREATE INDEX IF NOT EXISTS ix_agent_lifecycle_events_profile_seq
    ON agent_lifecycle_events (profile_id, seq_num);

DROP TRIGGER IF EXISTS trg_agent_lifecycle_events_append_only ON agent_lifecycle_events;
CREATE TRIGGER trg_agent_lifecycle_events_append_only
    BEFORE UPDATE OR DELETE ON agent_lifecycle_events
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_events_mutation();

CREATE TABLE IF NOT EXISTS action_resolutions (
    resolution_id TEXT PRIMARY KEY,
    action_id TEXT NOT NULL UNIQUE REFERENCES actions (action_id),
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    operator_id TEXT NOT NULL,
    resolution TEXT NOT NULL CHECK (resolution IN ('EFFECT_CONFIRMED', 'EFFECT_ABSENT')),
    evidence_ref TEXT NOT NULL,
    reason TEXT NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL,
    correlation_id TEXT NOT NULL
);

CREATE OR REPLACE FUNCTION prevent_action_resolution_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'action_resolutions is append-only once recorded';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_action_resolutions_immutable ON action_resolutions;
CREATE TRIGGER trg_action_resolutions_immutable
    BEFORE UPDATE OR DELETE ON action_resolutions
    FOR EACH ROW
    EXECUTE FUNCTION prevent_action_resolution_mutation();
