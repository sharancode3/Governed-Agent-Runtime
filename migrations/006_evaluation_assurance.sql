-- Phase 03 Sampled Online Evaluation, Human Review Queue, and Agent Assessment Reports
-- Strictly isolates sampled online evaluations and advisory grader metadata from offline evaluation_runs.

CREATE TABLE IF NOT EXISTS online_eval_samples (
    sample_id TEXT PRIMARY KEY,
    eval_version TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs (run_id),
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NOT NULL,
    risk_tier TEXT NOT NULL,
    sampling_rate_pct INTEGER NOT NULL CHECK (sampling_rate_pct >= 0 AND sampling_rate_pct <= 100),
    sampling_reason TEXT NOT NULL,
    redacted_task_digest TEXT NOT NULL,
    redacted_outcome_summary TEXT NOT NULL,
    deterministic_oracle_passed BOOLEAN NULL,
    deterministic_signals JSONB NOT NULL DEFAULT '{}'::jsonb,
    advisory_grader_ref TEXT NULL,
    advisory_groundedness_pct INTEGER NULL CHECK (
        advisory_groundedness_pct IS NULL OR (advisory_groundedness_pct >= 0 AND advisory_groundedness_pct <= 100)
    ),
    advisory_relevance_pct INTEGER NULL CHECK (
        advisory_relevance_pct IS NULL OR (advisory_relevance_pct >= 0 AND advisory_relevance_pct <= 100)
    ),
    advisory_hallucination_flag BOOLEAN NULL,
    advisory_rationale TEXT NULL,
    advisory_disagreement BOOLEAN NOT NULL DEFAULT FALSE,
    grader_status TEXT NOT NULL CHECK (
        grader_status IN (
            'SAMPLED_PENDING_GRADER',
            'GRADED',
            'ESCALATED_HUMAN_REVIEW',
            'REVIEWED',
            'GRADER_UNAVAILABLE'
        )
    ),
    human_review_required BOOLEAN NOT NULL DEFAULT FALSE,
    human_review_status TEXT NOT NULL CHECK (
        human_review_status IN (
            'PENDING',
            'CONFIRMED_PASS',
            'CONFIRMED_ISSUE',
            'ESCALATED_INCIDENT'
        )
    ),
    human_reviewer_id TEXT NULL,
    human_review_notes TEXT NULL,
    reviewed_at TIMESTAMPTZ NULL,
    retention_expires_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_online_eval_tenant_tier_review
    ON online_eval_samples (tenant_id, risk_tier, human_review_status, created_at DESC);

CREATE INDEX IF NOT EXISTS ix_online_eval_run
    ON online_eval_samples (run_id);

CREATE INDEX IF NOT EXISTS ix_online_eval_profile_created
    ON online_eval_samples (tenant_id, agent_profile_id, created_at DESC);

CREATE TABLE IF NOT EXISTS agent_assessment_reports (
    report_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    agent_profile_id TEXT NOT NULL,
    agent_profile_version INTEGER NOT NULL,
    asset_id TEXT NULL,
    risk_tier TEXT NOT NULL,
    risk_rule_version TEXT NOT NULL,
    eval_run_id TEXT NULL,
    dataset_catalog_version TEXT NOT NULL,
    summary_payload JSONB NOT NULL,
    report_markdown TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_agent_assessment_reports_profile
    ON agent_assessment_reports (tenant_id, agent_profile_id, created_at DESC);
