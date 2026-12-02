-- Phase 01 Fleet Inventory & Explainable Risk Classification Schema
-- Separates synthetic cataloged inventory assets from executable GAR agent_registry profiles.
-- Preserves all existing P0/P1 tables and backwards-compatibility.

CREATE TABLE IF NOT EXISTS fleet_inventory_assets (
    asset_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    owner TEXT NOT NULL,
    purpose TEXT NOT NULL,
    domain TEXT NOT NULL,
    business_criticality TEXT NOT NULL CHECK (
        business_criticality IN ('LOW', 'STANDARD', 'HIGH', 'CRITICAL', 'UNKNOWN')
    ),
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    framework TEXT NOT NULL,
    tools_capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
    data_sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    data_sensitivity TEXT NOT NULL CHECK (
        data_sensitivity IN ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED', 'UNKNOWN')
    ),
    permissions TEXT NOT NULL CHECK (
        permissions IN ('READ_ONLY', 'SCOPED_WRITE', 'PRIVILEGED_WRITE', 'ADMIN', 'UNKNOWN')
    ),
    permission_scope TEXT NOT NULL,
    environment TEXT NOT NULL,
    deployment_status TEXT NOT NULL CHECK (
        deployment_status IN ('SANDBOX', 'STAGING', 'PRODUCTION_SIMULATED', 'RETIRED', 'UNKNOWN')
    ),
    external_exposure TEXT NOT NULL CHECK (
        external_exposure IN ('INTERNAL_ONLY', 'PARTNER', 'PUBLIC_FACING', 'UNKNOWN')
    ),
    side_effect_impact TEXT NOT NULL CHECK (
        side_effect_impact IN (
            'NONE',
            'REVERSIBLE_DRAFT',
            'IRREVERSIBLE_STATE',
            'FINANCIAL_OR_ACCESS',
            'UNKNOWN'
        )
    ),
    discovery_source TEXT NOT NULL,
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE CHECK (is_synthetic = TRUE),
    last_seen_at TIMESTAMPTZ NOT NULL,
    lifecycle_state TEXT NOT NULL CHECK (
        lifecycle_state IN (
            'DISCOVERED',
            'ASSESSED',
            'ONBOARDED',
            'ACTIVE',
            'SUSPENDED',
            'RETIRED'
        )
    ),
    runtime_profile_id TEXT NULL,
    provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
    risk_tier TEXT NULL CHECK (
        risk_tier IS NULL OR risk_tier IN ('LOW', 'MEDIUM', 'HIGH_CRITICAL')
    ),
    risk_rule_version TEXT NULL,
    risk_score INTEGER NULL CHECK (risk_score IS NULL OR risk_score >= 0),
    risk_rationale JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_evidence_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    requires_manual_review BOOLEAN NOT NULL DEFAULT FALSE,
    risk_controls JSONB NULL,
    risk_evaluated_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

-- Measured query indexes for tenant-scoped pagination, tier/lifecycle filters, and profile linkage
CREATE INDEX IF NOT EXISTS ix_fleet_inventory_tenant_lifecycle_tier_id
    ON fleet_inventory_assets (tenant_id, lifecycle_state, risk_tier, asset_id);

CREATE INDEX IF NOT EXISTS ix_fleet_inventory_tenant_domain_crit
    ON fleet_inventory_assets (tenant_id, domain, business_criticality, asset_id);

CREATE INDEX IF NOT EXISTS ix_fleet_inventory_tenant_provider_framework
    ON fleet_inventory_assets (tenant_id, provider, framework, asset_id);

CREATE INDEX IF NOT EXISTS ix_fleet_inventory_runtime_profile
    ON fleet_inventory_assets (runtime_profile_id)
    WHERE runtime_profile_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS fleet_inventory_events (
    event_id TEXT PRIMARY KEY,
    seq_num BIGSERIAL NOT NULL,
    asset_id TEXT NOT NULL REFERENCES fleet_inventory_assets (asset_id),
    tenant_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    correlation_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS ix_fleet_inventory_events_asset_seq
    ON fleet_inventory_events (asset_id, seq_num);

DROP TRIGGER IF EXISTS trg_fleet_inventory_events_append_only ON fleet_inventory_events;
CREATE TRIGGER trg_fleet_inventory_events_append_only
    BEFORE UPDATE OR DELETE ON fleet_inventory_events
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_events_mutation();
