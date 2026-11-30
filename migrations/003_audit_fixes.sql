-- Audit fix migration: persist the effective runtime model reference used on runs
-- and stay backwards-compatible with pre-existing rows (nullable column).

ALTER TABLE runs
    ADD COLUMN IF NOT EXISTS effective_model_ref TEXT NULL;
