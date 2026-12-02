-- Stage 02 additive schema evolution: structured guardrail posture evidence & freshness tracking.
-- Safe on existing databases: nullable columns allow seamless reads on legacy rows without backfill fabrication.

ALTER TABLE fleet_inventory_assets
    ADD COLUMN IF NOT EXISTS guardrail_posture JSONB NULL,
    ADD COLUMN IF NOT EXISTS guardrail_posture_status TEXT NULL CHECK (
        guardrail_posture_status IS NULL OR guardrail_posture_status IN (
            'VERIFIED',
            'NOT_VERIFIED',
            'UNKNOWN',
            'STALE',
            'NOT_APPLICABLE'
        )
    ),
    ADD COLUMN IF NOT EXISTS guardrail_posture_evaluated_at TIMESTAMPTZ NULL;

CREATE INDEX IF NOT EXISTS ix_fleet_inventory_tenant_posture
    ON fleet_inventory_assets (tenant_id, guardrail_posture_status, risk_tier, asset_id);
