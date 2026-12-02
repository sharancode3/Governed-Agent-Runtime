# Phase 05 — Cost and Capacity Operations

## Goal

Show defensible per-agent usage and cost visibility, measurable budget controls, and evidence that the local prototype supports the stated inventory scale. Do not manufacture prices or imply 500 live integrations.

## Prompt for the coding agent

Implement the approved usage/cost/capacity slice after the telemetry and evaluation contracts are stable. Inspect current token capture, operational scorecard, model adapter, settings, migrations, inventory seed, and Phase 00–04 decisions first.

### Build

1. Persist normalized usage per run/model call/profile/version: input/output tokens where the provider actually returns them, request count, latency, provider/model, measurement source, and timestamps. Label estimates versus provider-reported usage.
2. Add a versioned pricing catalog with currency, provider/model, unit, effective dates, source, and provenance. Compute cost only when the required usage and matching price are known. Missing price/usage remains null with a reason; never show it as zero or claim savings.
3. Add per-profile and time-window aggregates with denominators, filters, pagination, and explicit missing-data coverage. Separate token totals, provider-reported cost, estimated cost, and unknown cost.
4. Implement budgets only where measurements and official requirements justify them: existing model-turn/proposal limits remain authoritative; new token/time/cost limits must be checked at defined pre-call or post-measurement boundaries and have correct reservation/refund/concurrency semantics. A cost limit cannot authorize an action or interrupt data durability.
5. Generate optimization recommendations only from observed data (model choice, repeated calls, idle/failed work, cacheable synthetic reads, or risk-tier mismatch). Each recommendation shows evidence, expected effect, confidence/uncertainty, and human approval requirement. Do not auto-change a model or policy.
6. Measure catalog/API query behavior and telemetry aggregation for the agreed synthetic scale and event volume. Use pagination, indexes, bounded query windows, and reproducible load fixtures. Keep architecture modular; do not add Kafka/Kubernetes/microservices for a 500-record prototype without evidence.

### Acceptance gate

- Provider-reported and estimated values are distinguishable and reproducible from pinned price versions.
- Unknown prices are null/unknown, never fabricated zero.
- Budgets have deterministic concurrency tests and cannot be exceeded by parallel workers where the contract promises a hard limit.
- Scale results report hardware/environment, dataset/event size, request mix, repeats, latency percentiles, and known limits.
- Optimization suggestions are evidence-linked and require human approval before configuration change.

### Work loop and report

Inspect → define measurement/pricing contracts → implement → test missing usage/prices and concurrent budget use → run repeatable capacity checks → review query plans and misleading display cases → correct/re-verify. Update TRD, data contracts, scorecard/UI spec, and evaluation cases. Stop.
