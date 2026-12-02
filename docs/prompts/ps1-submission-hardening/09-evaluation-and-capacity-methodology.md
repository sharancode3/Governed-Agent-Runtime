# Stage 09 Prompt — Evaluation and Capacity Methodology Review

Paste the shared context, Stage 01/04 raw results, and Stage 08 verification ledger before this prompt.

## Goal

Make evaluation and scale claims interpretable and repeatable. Improve the methodology, not the score. Preserve failures and show whether the prototype meets a threshold; do not tune a threshold after seeing a result without documenting the change.

## Evaluation evidence

1. List task/scenario source, version, selection method, expected oracle, task count, repetitions, model/profile/policy version, and exclusions.
2. Separate exact deterministic outcomes (policy, capability, final state, unauthorized effects) from stochastic/model outcomes (task success, invalid proposal, clarification, latency, semantic quality) and human outcomes (review/overrule/disagreement).
3. For stochastic trials, provide per-scenario `successes/trials`, `pass^k`, and uncertainty caveat. Do not treat `pass^k` as a calibrated production success probability. Preserve failed/timeout/invalid results in denominators.
4. For semantic metrics, publish rubric examples, gold/reference provenance, evaluator identity/version, human sample count, adjudication and disagreement. If that evidence does not exist, leave the metric unavailable and propose a collection plan.
5. Keep offline evaluation and online sampled monitoring distinct. Show sampling probability, observed count, missingness, risk-tier schedule, and selection bias. Do not imply one online sample represents fleet-wide performance.

## Capacity evidence

1. Inspect the current benchmark: data volumes, query mix, concurrency, warm-up, number of measured requests, repetitions, hardware, Python/database versions, cache state, and transaction semantics.
2. Distinguish inventory cardinality (500 synthetic records), event/usage rows, request throughput, concurrent requests, active agents, and external providers. These are different quantities.
3. P95 requires enough raw measured observations to be meaningful. Prefer at least 30 measured requests per operation/concurrency point after warm-up; if the environment/time budget cannot support it, remove the p95 headline or clearly call the result a five-repeat smoke sample. Never create precision through interpolation.
4. Include p50/p95 only with sample count and method; preserve raw observations or a safe reproducible artifact. Report error rate/timeouts and throughput as well as latency. Avoid measuring developer laptop behavior as a service-level guarantee.
5. Run safe local PostgreSQL only. Do not add cloud infrastructure or claim distributed/multi-region performance without a separately scoped requirement.

## Loop and acceptance

1. Pre-register workload, metrics, thresholds, exclusions, and repetition counts before running.
2. Run the workload; capture environment and raw safe measurements.
3. Independently recompute aggregates from raw samples and compare to the report.
4. If an outcome fails, investigate and document it; do not adjust the workload or threshold to hide it. Any methodology change requires a new versioned run.
5. Update capacity report, evaluation report, runbook, and rubric mapping. Repeat until numerators, denominators, raw records, and headline claims reconcile.

The final evidence must say exactly what was measured and what was not. A 500-row synthetic query benchmark does not prove the system can govern 500 live agents or production traffic.
