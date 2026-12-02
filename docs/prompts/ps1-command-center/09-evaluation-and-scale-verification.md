# Phase 09 — Evaluation Validity and Scale Verification

## Goal

Establish that the displayed quality and operations results are measured honestly and that the prototype handles its declared synthetic fleet/event scale with reproducible evidence.

## Prompt for the coding agent

Use only the approved metric/data contracts and pinned builds/models/policies. Review the frozen evaluation set, red-team set, grader validation, synthetic fleet generator, telemetry volume assumptions, and Phase 07–08 reports before running experiments.

### Evaluate

1. Run deterministic policy and final-state cases separately from model-based qualitative graders. Report exact repeat counts and model/provider/version/configuration for stochastic cases.
2. Validate model graders against a human-reviewed sample, record disagreement and limitations, and route high-impact or ambiguous outcomes to human review. Do not treat grader confidence as authorization.
3. Check baselines and thresholds against documented reference data. Report sample size, confidence/uncertainty where suitable, exclusions, missing measurements, and whether the threshold is calibrated, provisional, or unvalidated.
4. Run the same representative synthetic tasks through the approved baseline and governed path when available; compare final-state success, unauthorized effects, approval integrity, recovery, latency, and known cost. Do not infer statistical significance from a small sample.
5. Exercise risk-tier frequencies and promotion gates, including undersized, missing, stale, and contradictory evidence.
6. Measure inventory listing/filtering at the agreed catalog size (approximately 500 synthetic assets) and event/report queries at the agreed synthetic volume. Record hardware, database/container versions, dataset, request mix, warm-up, repeats, percentiles, error rate, and query/index behavior.
7. Test behavior when a collector, model grader, price catalog, or online evaluation service is unavailable. Missing measurements must remain visible and must not become zero or pass.

### Exit gate and report

All published numbers can be reproduced from a named configuration and dataset. Thresholds have a rationale and clear maturity label. Scale claims name the tested load and environment; do not extrapolate to unlimited or real enterprise fleet scale. Update the assessment report and evaluation documentation. Stop before Phase 10.
