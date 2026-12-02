-- Phase 05 Usage, Versioned Pricing Catalog, Concurrent Budget Pools, Anomalies & Recommendations
-- Keeps existing P0/P1 invariants and append-only auditability intact.

CREATE TABLE IF NOT EXISTS pricing_catalog (
    price_id TEXT PRIMARY KEY,
    price_version TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_ref TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    unit TEXT NOT NULL DEFAULT 'PER_1M_TOKENS',
    input_rate_per_1m_usd NUMERIC(14, 6) NOT NULL CHECK (input_rate_per_1m_usd >= 0),
    output_rate_per_1m_usd NUMERIC(14, 6) NOT NULL CHECK (output_rate_per_1m_usd >= 0),
    effective_from TIMESTAMPTZ NOT NULL,
    effective_to TIMESTAMPTZ NULL,
    source TEXT NOT NULL,
    provenance TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (provider, model_ref, price_version)
);

CREATE INDEX IF NOT EXISTS ix_pricing_catalog_lookup
    ON pricing_catalog (provider, model_ref, is_active, effective_from DESC);

CREATE TABLE IF NOT EXISTS usage_ledger (
    usage_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NOT NULL CHECK (agent_profile_version >= 1),
    turn_number INTEGER NULL,
    provider TEXT NOT NULL,
    model_ref TEXT NOT NULL,
    measurement_source TEXT NOT NULL CHECK (
        measurement_source IN ('PROVIDER_REPORTED', 'TOKEN_ESTIMATE', 'UNMEASURED')
    ),
    input_tokens INTEGER NULL CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens INTEGER NULL CHECK (output_tokens IS NULL OR output_tokens >= 0),
    total_tokens INTEGER NULL CHECK (total_tokens IS NULL OR total_tokens >= 0),
    request_count INTEGER NOT NULL DEFAULT 1 CHECK (request_count >= 1),
    latency_ms INTEGER NULL CHECK (latency_ms IS NULL OR latency_ms >= 0),
    price_version TEXT NULL,
    currency TEXT NULL,
    provider_reported_cost_usd NUMERIC(14, 8) NULL CHECK (
        provider_reported_cost_usd IS NULL OR provider_reported_cost_usd >= 0
    ),
    estimated_cost_usd NUMERIC(14, 8) NULL CHECK (
        estimated_cost_usd IS NULL OR estimated_cost_usd >= 0
    ),
    cost_status TEXT NOT NULL CHECK (
        cost_status IN ('PROVIDER_REPORTED', 'ESTIMATED_FROM_PRICE_CATALOG', 'UNKNOWN')
    ),
    cost_reason TEXT NOT NULL,
    outcome_category TEXT NOT NULL,
    event_time TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_usage_ledger_tenant_time
    ON usage_ledger (tenant_id, event_time DESC, usage_id DESC);

CREATE INDEX IF NOT EXISTS ix_usage_ledger_tenant_profile_time
    ON usage_ledger (tenant_id, agent_profile_id, agent_profile_version, event_time DESC);

CREATE INDEX IF NOT EXISTS ix_usage_ledger_run_time
    ON usage_ledger (run_id, event_time DESC);

CREATE TABLE IF NOT EXISTS budget_pools (
    pool_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('RUN', 'PROFILE', 'TENANT')),
    scope_id TEXT NOT NULL,
    max_tokens INTEGER NULL CHECK (max_tokens IS NULL OR max_tokens > 0),
    max_estimated_cost_usd NUMERIC(14, 8) NULL CHECK (
        max_estimated_cost_usd IS NULL OR max_estimated_cost_usd > 0
    ),
    reserved_tokens INTEGER NOT NULL DEFAULT 0 CHECK (reserved_tokens >= 0),
    consumed_tokens INTEGER NOT NULL DEFAULT 0 CHECK (consumed_tokens >= 0),
    reserved_cost_usd NUMERIC(14, 8) NOT NULL DEFAULT 0 CHECK (reserved_cost_usd >= 0),
    consumed_cost_usd NUMERIC(14, 8) NOT NULL DEFAULT 0 CHECK (consumed_cost_usd >= 0),
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_budget_pools_scope
    ON budget_pools (tenant_id, scope_type, scope_id);

CREATE TABLE IF NOT EXISTS budget_reservations (
    reservation_id TEXT PRIMARY KEY,
    pool_id TEXT NOT NULL REFERENCES budget_pools (pool_id),
    run_id TEXT NOT NULL,
    tokens_reserved INTEGER NOT NULL DEFAULT 0 CHECK (tokens_reserved >= 0),
    cost_reserved_usd NUMERIC(14, 8) NOT NULL DEFAULT 0 CHECK (cost_reserved_usd >= 0),
    status TEXT NOT NULL CHECK (status IN ('RESERVED', 'SETTLED', 'REFUNDED')),
    settled_tokens INTEGER NULL CHECK (settled_tokens IS NULL OR settled_tokens >= 0),
    settled_cost_usd NUMERIC(14, 8) NULL CHECK (
        settled_cost_usd IS NULL OR settled_cost_usd >= 0
    ),
    created_at TIMESTAMPTZ NOT NULL,
    settled_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS ix_budget_reservations_pool_status
    ON budget_reservations (pool_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS cost_anomalies (
    anomaly_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NULL,
    anomaly_type TEXT NOT NULL CHECK (
        anomaly_type IN (
            'COST_SPIKE',
            'TOKEN_SPIKE',
            'REPEATED_FAILED_CALLS',
            'UNPRICED_HIGH_VOLUME'
        )
    ),
    rule_version TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    observed_value DOUBLE PRECISION NULL,
    baseline_value DOUBLE PRECISION NULL,
    sample_count INTEGER NOT NULL CHECK (sample_count >= 0),
    reason TEXT NOT NULL,
    evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    detected_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_cost_anomalies_tenant_detected
    ON cost_anomalies (tenant_id, detected_at DESC, anomaly_id DESC);

CREATE TABLE IF NOT EXISTS optimization_recommendations (
    rec_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN (
            'MODEL_RIGHT_SIZING',
            'FAILED_OR_IDLE_RETRY_REDUCTION',
            'CACHEABLE_SYNTHETIC_READ',
            'RISK_TIER_OR_PRICING_HYGIENE'
        )
    ),
    title TEXT NOT NULL,
    evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    sample_count INTEGER NOT NULL CHECK (sample_count >= 0),
    observed_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    expected_effect TEXT NOT NULL,
    confidence_note TEXT NOT NULL,
    uncertainty_note TEXT NOT NULL,
    requires_human_approval BOOLEAN NOT NULL DEFAULT TRUE CHECK (requires_human_approval = TRUE),
    auto_applied BOOLEAN NOT NULL DEFAULT FALSE CHECK (auto_applied = FALSE),
    status TEXT NOT NULL CHECK (
        status IN ('PENDING_REVIEW', 'APPROVED_FOR_MANUAL_CHANGE', 'REJECTED')
    ),
    reviewed_by TEXT NULL,
    review_reason TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    reviewed_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS ix_optimization_recs_tenant_status
    ON optimization_recommendations (tenant_id, status, created_at DESC);
