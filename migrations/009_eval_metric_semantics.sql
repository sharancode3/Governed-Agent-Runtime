-- Stage 01 additive schema evolution: honest evaluation metric semantics & report snapshot provenance.
-- Existing historical rows in online_eval_samples keep NULL in the new columns so legacy
-- pre-Stage-01 heuristic constants are preserved safely without silent reinterpretation.

ALTER TABLE online_eval_samples
    ADD COLUMN IF NOT EXISTS grader_kind TEXT NULL,
    ADD COLUMN IF NOT EXISTS rule_consistency_passed BOOLEAN NULL,
    ADD COLUMN IF NOT EXISTS claim_state_mismatch BOOLEAN NULL,
    ADD COLUMN IF NOT EXISTS measurement_status TEXT NULL,
    ADD COLUMN IF NOT EXISTS human_review_rubric_version TEXT NULL;

ALTER TABLE agent_assessment_reports
    ADD COLUMN IF NOT EXISTS generator_version TEXT NULL,
    ADD COLUMN IF NOT EXISTS source_git_sha TEXT NULL,
    ADD COLUMN IF NOT EXISTS source_git_dirty BOOLEAN NULL;
