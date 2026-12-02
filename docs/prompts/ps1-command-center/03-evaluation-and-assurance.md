# Phase 03 — Evaluation and Assurance

## Goal

Turn the existing scenario harness into a risk-aware assurance lifecycle with clear metrics, baselines, thresholds, frequency, sampled online checks, human review, and a useful Sample Agent Assessment Report.

## Prompt for the coding agent

Implement only the approved evaluation/assurance requirements. Inspect current evaluation scenarios, runner, scorecard, telemetry contracts, profile lifecycle gates, and Phase 00–02 reports before deciding whether to extend or replace any evaluator. Preserve existing deterministic scenario evidence.

### Build

1. Define an evaluation catalog with immutable versioned datasets/cases, owner, scope, risk tier, intended metric, expected state/oracle, grader type, and known limitations. Separate frozen regression cases from a growing red-team set.
2. Separate evaluation methods:
   - Deterministic checks for policy decisions, schema validity, side effects, final synthetic state, approval integrity, and recovery.
   - Model-based graders for qualitative properties such as groundedness/relevance only where a reference and validation method exist.
   - Human review for ambiguous/high-impact outcomes and grader disagreement.
   - Never let an LLM grader authorize actions or replace exact state/policy oracles.
3. Specify metric formulas, denominator, exclusions, data source, and failure meaning for task success, groundedness, relevance, hallucination indicators, safety/policy violations, latency, reliability/repeat consistency, and missing evidence. Distinguish “not measured” from zero.
4. Define baseline comparisons and threshold calibration protocol. Use historical/synthetic reference runs or a deliberately scoped baseline; record sample sizes and confidence/uncertainty. Do not invent universal thresholds or optimize against only the visible demo cases.
5. Implement offline evaluation gates for profile/policy version promotion and a sampled online evaluation path for opted-in, redacted, eligible telemetry. Define sampling, retention, human escalation, and degradation behavior; preserve user privacy and deterministic authorization.
6. Apply the risk-tier matrix: higher tiers receive stronger/more frequent offline evidence, tighter promotion gates, and review of sampled online results. State exact frequencies as configurable prototype defaults only after Phase 00 approves them.
7. Generate a Sample Agent Assessment Report with agent metadata, tier/rationale, evaluation version/data, metrics and thresholds, sample counts, evidence links, telemetry coverage, risk/incident history, usage/cost availability, findings, recommendations, and explicit unknowns.

### Research and concepts

Use τ-bench for state-based and repeated-run evaluation, ASB/OWASP for threat cases, and NIST AI RMF/GenAI Profile for lifecycle measurement and governance. Treat published results as context, not GAR results. Document grader limitations and human escalation.

### Acceptance gate

- Deterministic safety/state assertions remain independent from probabilistic graders.
- Evaluation output is reproducible for pinned code, profile, policy, model, dataset, and grader versions.
- Risk tiers change the documented evaluation schedule/gates.
- Online evaluation can be sampled and audited without exposing raw prompt/business data in general telemetry.
- The sample report shows evidence, missing measurements, denominators, sample size, and limitations.
- No promotion occurs on undefined, missing, invalid, or undersized critical evidence.

### Work loop and report

Inspect → map → define metric contracts → implement versioned offline/online path → run deterministic and representative model evaluation with explicit repeats → inspect disagreements/missing data → correct and re-run. Update specs and cases. Report measured results separately from expected targets. Stop.
