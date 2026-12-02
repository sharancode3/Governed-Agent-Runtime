# Stage 02 Prompt — Risk Rubric Alignment and Guardrail Posture Evidence

Paste the shared context and reviewed Stage 00/01 findings before this prompt.

## Goal

Make fleet risk classification explainable and consistent with the code, while representing **guardrail posture** as evidence rather than assuming it from a risk tier. The classification is a prioritization and governance signal; it is never permission to execute.

## Procedure loop

1. Trace the actual risk formula, input enums, defaults, persistence, seed/import path, API, UI serialization, and tests. Compare every factor to the PRD and official brief. Do not design from old prose alone.
2. Correct documentation to name the real inputs, weights/bands, unknown handling, and rationale, or change implementation only when the official brief/audit shows a real functional gap. Never add fictional fields to docs as if implemented.
3. Separately audit guardrail/posture information: capability restrictions, prompt-injection controls, data handling/redaction, human review, audit/trace coverage, monitoring, fallback constraints, and last evaluation/evidence provenance. Identify which are already evidenced and which are unknown.
4. If posture evidence is absent and the official PS1 requirement merits it, design the smallest additive record/API change. Use explicit status such as `VERIFIED`, `NOT_VERIFIED`, `UNKNOWN`, `STALE`, `NOT_APPLICABLE`; attach evidence source/reference, assessment time, assessor or test version, and scope. Do not store secrets, raw prompts, or sensitive evidence payloads in the catalog.
5. Keep synthetic seeded posture clearly labeled synthetic. Do not treat an imported declaration as verified unless linked evidence was checked. Expired/stale/unknown evidence cannot silently improve a tier or remove human review.
6. Keep posture separate from action authorization. The `AGENT_REGISTRY` capability check and OPA PEP remain independent. Do not allow a numeric trust score, model confidence, or high “posture score” to bypass either.
7. Add deterministic tests for each tier boundary, explainable rationale, unknown/stale data, synthetic provenance, attempted tier manipulation, and proof that catalog/posture status cannot authorize a tool action. If persistence/API changes, include migration, rollback/upgrade path, and OpenAPI contract tests.
8. Update PRD, TRD, backend contracts, workflows, threat model, architecture, and evaluation cases together. Run the loop again until code, docs, and tests describe one model.

## Acceptance gates

- The written risk factors exactly match runtime formula and persisted fields.
- Risk tier is reproducible and carries visible factors/rationale/version.
- Guardrail status has provenance and freshness semantics, or is explicitly called out as still unmeasured.
- Unknown/stale data is conservative and does not create an authorization path.
- No production discovery or enterprise control integration is falsely claimed.
- Schema changes are additive and tested against fresh and existing supported databases.
