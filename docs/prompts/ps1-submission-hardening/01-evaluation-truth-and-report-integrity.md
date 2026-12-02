# Stage 01 Prompt — Evaluation Truth, Metric Semantics, and Report Integrity

Paste the shared context and Stage 00 findings before this prompt. Implement only issues confirmed by the audit.

## Goal

Make every evaluation metric mean exactly what its implementation measures. Preserve deterministic release gates and human review. Remove unsupported quality claims, correct suite accounting, and make generated reports auditable.

## Required concepts

- **Deterministic oracle:** checks an exact policy decision, authorization boundary, or final synthetic database state. This is authoritative for those properties only.
- **Advisory semantic quality:** response quality that requires a defined task reference/rubric and an appropriate evaluator. It cannot replace deterministic policy/state checks.
- **Human-reviewed label:** an adjudicated assessment with rubric/version, reviewer count, disagreement handling, and sample denominator.
- **Unknown/unmeasured:** missing model usage, unavailable grader, no reference answer, or insufficient labels must remain `null`/`NOT_MEASURED`, not an invented zero or a default pass.
- **Hallucination:** do not use this label for a simple run-state inconsistency. If only state-vs-summary mismatch is checked, call it `claim_state_mismatch` or equivalent and state the limited detection scope.

## Procedure loop

1. Trace the whole measurement path: evaluator → persistence/schema → API → aggregation → report → UI consumers. Identify migration/API compatibility requirements before editing.
2. Capture current tests and exact current report output. Do not use its existing percentages as a baseline of semantic quality.
3. For `ReferenceRuleTextGrader`, either (a) remove unsupported groundedness/relevance scores and expose a narrow rule-consistency result, or (b) implement a genuinely reference-grounded evaluator backed by explicit evidence and a validated rubric. Prefer option (a) unless the repository contains suitable labeled reference data. The grader must remain advisory and unable to influence authorization.
4. Make the schema/report represent unavailable/not-measured metrics honestly. Preserve older stored rows safely; do not silently reinterpret historical 94/92 scores as calibrated values. If a migration is required, make it additive, reversible where possible, and tested from the supported starting schema.
5. Derive suite denominators from the actual selected scenario IDs and persist/report included, excluded, skipped, passed, failed, and errored counts. `S21` is handled through a separate repeat path in the current runner; show its `k` and outcomes separately from the deterministic case denominator. State whether `S25` was included in each run (the current code default is `True`, but callers may override it). A label such as `S01–S25: 24/24` is insufficient unless the exact deterministic ID set and separate `S21` result are listed.
6. Recompute confidence intervals from the actual Bernoulli trial count only where appropriate; clearly label them descriptive for small samples. Do not attach confidence bounds to a non-random or deterministic suite as if it estimated external-agent performance.
7. Add regression tests for: fixed fabricated score removal; no evaluator available; deterministic oracle fail plus high advisory score; exact suite denominator with and without S25; report/API serialization; historical data handling; no score can authorize or dispatch.
8. Update PRD, evaluation spec, API/data contract, workflow, report and sample artifacts in the same change. Mark generated artifacts with the generator/version and source evaluation ID.
9. Self-review every metric label and sample count against its data source. Repeat steps 3–8 for any mismatch.

## Acceptance gates

- No fixed constant is presented as observed model quality.
- No semantic claim is made without a reference, rubric, evaluator/version, and enough disclosed evidence to interpret it.
- Missing/unavailable metrics stay explicitly unknown.
- Scenario IDs and counts reconcile exactly from raw evaluation records through the report.
- Deterministic authorization and final-state gates remain independent and strict.
- Focused tests pass; skipped/blocked integration tests are named, not implied to pass.
- The sample report is regenerated from real current data or explicitly labeled illustrative and excluded from measured evidence.

## Stop conditions

Stop if historical data cannot be distinguished from new semantics without a risky destructive migration, or if the report generator's source records are unavailable. Propose an additive compatibility plan; do not fabricate backfilled measurements.
