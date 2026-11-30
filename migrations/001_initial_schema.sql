-- Phase 4 Initial PostgreSQL Schema for Governed Agent Runtime (GAR)
-- Aligned with docs/backend/BACKEND_SPEC.md and docs/backend/API_AND_DATA_CONTRACTS.md.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS principals (
    principal_id TEXT PRIMARY KEY,
    roles JSONB NOT NULL,
    tenant_id TEXT NOT NULL,
    auth_method TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_registry (
    profile_id TEXT NOT NULL,
    profile_version INTEGER NOT NULL CHECK (profile_version >= 1),
    owner_id TEXT NOT NULL,
    enabled BOOLEAN NOT NULL,
    capabilities JSONB NOT NULL,
    allowed_roles JSONB NOT NULL,
    model_ref TEXT NOT NULL,
    policy_bundle_ref TEXT NOT NULL,
    max_model_turns INTEGER NOT NULL CHECK (max_model_turns > 0),
    max_action_proposals INTEGER NOT NULL CHECK (max_action_proposals > 0),
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (profile_id, profile_version)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_registry_active_profile
    ON agent_registry (profile_id)
    WHERE is_active = TRUE;

CREATE OR REPLACE FUNCTION prevent_immutable_profile_mutation()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.owner_id IS DISTINCT FROM OLD.owner_id
       OR NEW.capabilities IS DISTINCT FROM OLD.capabilities
       OR NEW.allowed_roles IS DISTINCT FROM OLD.allowed_roles
       OR NEW.model_ref IS DISTINCT FROM OLD.model_ref
       OR NEW.policy_bundle_ref IS DISTINCT FROM OLD.policy_bundle_ref
       OR NEW.max_model_turns IS DISTINCT FROM OLD.max_model_turns
       OR NEW.max_action_proposals IS DISTINCT FROM OLD.max_action_proposals THEN
        RAISE EXCEPTION 'Registered agent_registry profile version (% v%) is immutable', OLD.profile_id, OLD.profile_version;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_agent_registry_immutable ON agent_registry;
CREATE TRIGGER trg_agent_registry_immutable
    BEFORE UPDATE ON agent_registry
    FOR EACH ROW
    EXECUTE FUNCTION prevent_immutable_profile_mutation();

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    principal_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NOT NULL,
    policy_version TEXT NOT NULL,
    build_version TEXT NOT NULL,
    task_summary TEXT NOT NULL,
    state TEXT NOT NULL CHECK (
        state IN (
            'RECEIVED',
            'RUNNING',
            'WAITING_FOR_APPROVAL',
            'NEEDS_RECONCILIATION',
            'NEEDS_OPERATOR',
            'SUCCEEDED',
            'DENIED',
            'FAILED',
            'CANCELLED',
            'LIMIT_REACHED'
        )
    ),
    max_model_turns INTEGER NOT NULL CHECK (max_model_turns > 0),
    max_action_proposals INTEGER NOT NULL CHECK (max_action_proposals > 0),
    consumed_model_turns INTEGER NOT NULL DEFAULT 0 CHECK (
        consumed_model_turns >= 0 AND consumed_model_turns <= max_model_turns
    ),
    consumed_action_proposals INTEGER NOT NULL DEFAULT 0 CHECK (
        consumed_action_proposals >= 0 AND consumed_action_proposals <= max_action_proposals
    ),
    pending_approval_id TEXT NULL,
    failure_code TEXT NULL,
    limit_reason TEXT NULL,
    correlation_id TEXT NOT NULL,
    idempotency_key TEXT NULL,
    idempotency_request_hash TEXT NULL,
    prior_run_id TEXT NULL REFERENCES runs (run_id),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NULL,
    FOREIGN KEY (agent_profile_id, agent_profile_version)
        REFERENCES agent_registry (profile_id, profile_version)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_runs_principal_profile_idempotency
    ON runs (principal_id, agent_profile_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS actions (
    action_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    principal_id TEXT NOT NULL,
    tool TEXT NOT NULL,
    target JSONB NOT NULL,
    canonical_arguments JSONB NOT NULL,
    resource_version TEXT NULL,
    action_digest TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    state TEXT NOT NULL CHECK (
        state IN (
            'PROPOSED',
            'VALIDATED',
            'PENDING_APPROVAL',
            'AUTHORIZED',
            'EXECUTING',
            'OUTCOME_UNKNOWN',
            'NEEDS_OPERATOR',
            'SUCCEEDED',
            'DENIED',
            'FAILED',
            'EXPIRED'
        )
    ),
    authorization_decision_id TEXT NULL,
    approval_id TEXT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    result_class TEXT NULL CHECK (
        result_class IS NULL
        OR result_class IN ('SUCCEEDED', 'DEFINITIVE_FAILURE', 'AMBIGUOUS_TIMEOUT')
    ),
    failure_code TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_actions_principal_tool_idempotency
    ON actions (principal_id, tool, idempotency_key);

CREATE TABLE IF NOT EXISTS authorization_decisions (
    decision_id TEXT PRIMARY KEY,
    action_id TEXT NOT NULL REFERENCES actions (action_id),
    source TEXT NOT NULL CHECK (source IN ('AGENT_REGISTRY', 'OPA')),
    decision TEXT NOT NULL CHECK (decision IN ('ALLOW', 'DENY', 'REQUIRE_APPROVAL')),
    reason_code TEXT NOT NULL,
    registry_version INTEGER NULL,
    policy_id TEXT NULL,
    policy_version TEXT NULL,
    obligations JSONB NOT NULL DEFAULT '[]'::jsonb,
    input_digest TEXT NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    action_id TEXT NOT NULL REFERENCES actions (action_id),
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    action_digest TEXT NOT NULL,
    requester_principal_id TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NOT NULL,
    policy_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'INVALIDATED')
    ),
    approver_id TEXT NULL,
    decision_comment TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    decided_at TIMESTAMPTZ NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_approvals_one_pending_per_action
    ON approvals (action_id)
    WHERE status = 'PENDING';

CREATE TABLE IF NOT EXISTS tool_executions (
    execution_id TEXT PRIMARY KEY,
    action_id TEXT NOT NULL REFERENCES actions (action_id),
    downstream_idempotency_key TEXT NOT NULL,
    attempt_sequence INTEGER NOT NULL CHECK (attempt_sequence >= 1),
    dispatched_at TIMESTAMPTZ NOT NULL,
    responded_at TIMESTAMPTZ NULL,
    result_class TEXT NULL CHECK (
        result_class IS NULL
        OR result_class IN ('SUCCEEDED', 'DEFINITIVE_FAILURE', 'AMBIGUOUS_TIMEOUT')
    ),
    outcome_ref TEXT NULL,
    error_code TEXT NULL,
    UNIQUE (action_id, attempt_sequence),
    UNIQUE (downstream_idempotency_key, attempt_sequence)
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    seq_num BIGSERIAL NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    action_id TEXT NULL REFERENCES actions (action_id),
    event_type TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    registry_version INTEGER NULL,
    policy_version TEXT NULL,
    build_version TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS ix_audit_events_run_seq
    ON audit_events (run_id, seq_num);

CREATE OR REPLACE FUNCTION prevent_audit_events_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only at the application boundary';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_events_append_only ON audit_events;
CREATE TRIGGER trg_audit_events_append_only
    BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_events_mutation();

CREATE TABLE IF NOT EXISTS evaluation_runs (
    eval_run_id TEXT PRIMARY KEY,
    scenario_set_version TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NOT NULL,
    policy_version TEXT NOT NULL,
    build_version TEXT NOT NULL,
    model_ref TEXT NOT NULL,
    sample_count INTEGER NOT NULL CHECK (sample_count >= 1),
    summary JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

-- Synthetic expense store tables (local non-production test workload)
CREATE TABLE IF NOT EXISTS synthetic_claims (
    claim_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
    currency TEXT NOT NULL,
    merchant TEXT NOT NULL,
    receipt_ref TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'SUBMITTED')),
    resource_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS synthetic_tool_idempotency (
    downstream_idempotency_key TEXT PRIMARY KEY,
    tool TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    claim_id TEXT NULL REFERENCES synthetic_claims (claim_id),
    result_payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
