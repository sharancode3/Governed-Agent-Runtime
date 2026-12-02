-- Phase C1/C2: Server-derived sample provenance and immutable semantic adjudication history.

ALTER TABLE online_eval_samples
    ADD COLUMN IF NOT EXISTS sample_provenance TEXT NOT NULL DEFAULT 'RUNTIME'
    CHECK (sample_provenance IN ('RUNTIME', 'TEST_FIXTURE'));

ALTER TABLE semantic_adjudications
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE semantic_adjudications
    ADD COLUMN IF NOT EXISTS supersedes_adjudication_id TEXT NULL
    REFERENCES semantic_adjudications(adjudication_id);

ALTER TABLE semantic_adjudications
    DROP CONSTRAINT IF EXISTS semantic_adjudications_sample_id_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_semantic_adjudications_active_sample
    ON semantic_adjudications (sample_id)
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS ix_semantic_adjudications_history
    ON semantic_adjudications (tenant_id, sample_id, adjudicated_at DESC);
