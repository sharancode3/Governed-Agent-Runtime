-- Phase 2: Two-reviewer blinded semantic annotation and adjudication tables.

CREATE TABLE IF NOT EXISTS semantic_annotations (
    annotation_id TEXT PRIMARY KEY,
    sample_id TEXT NOT NULL REFERENCES online_eval_samples(sample_id) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL,
    rubric_version TEXT NOT NULL DEFAULT 'gar-semantic-rubric-v1',
    reviewer_id TEXT NOT NULL,
    groundedness_score SMALLINT NOT NULL CHECK (groundedness_score BETWEEN 1 AND 5),
    relevance_score SMALLINT NOT NULL CHECK (relevance_score BETWEEN 1 AND 5),
    hallucination_flag BOOLEAN NOT NULL,
    redacted_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (sample_id, reviewer_id)
);

CREATE INDEX IF NOT EXISTS ix_semantic_annotations_sample
    ON semantic_annotations (tenant_id, sample_id, created_at ASC);

CREATE TABLE IF NOT EXISTS semantic_adjudications (
    adjudication_id TEXT PRIMARY KEY,
    sample_id TEXT NOT NULL UNIQUE REFERENCES online_eval_samples(sample_id) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL,
    rubric_version TEXT NOT NULL DEFAULT 'gar-semantic-rubric-v1',
    adjudicator_id TEXT NOT NULL,
    reviewer_count INTEGER NOT NULL CHECK (reviewer_count >= 2),
    final_groundedness_pct INTEGER NOT NULL CHECK (final_groundedness_pct BETWEEN 0 AND 100),
    final_relevance_pct INTEGER NOT NULL CHECK (final_relevance_pct BETWEEN 0 AND 100),
    final_hallucination_flag BOOLEAN NOT NULL,
    hallucination_cohens_kappa DOUBLE PRECISION,
    groundedness_exact_agreement DOUBLE PRECISION,
    redacted_notes TEXT,
    adjudicated_at TIMESTAMPTZ NOT NULL
);
