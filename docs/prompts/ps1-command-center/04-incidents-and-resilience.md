# Phase 04 — Incidents and Resilience Operations

## Goal

Make failure operations explicit across agent, model, policy, tool, telemetry, and regional/service dependencies. Detection, containment, recovery, human takeover, fallback, and rollback must have auditable semantics.

## Prompt for the coding agent

Implement only the Phase 00-approved incident/resilience slice. Inspect the existing recovery service, outcome-unknown reconciliation, profile lifecycle, scorecard, policy gateway, idempotency, telemetry, and current failure tests. Do not replace working recovery mechanisms with a new framework.

### Build

1. Define an incident lifecycle and schema: stable incident ID, trigger/source, affected assets/profiles/runs, severity rationale, first/last seen, evidence references, owner, acknowledgement, containment, resolution, and closure reason. Deduplicate repeated signals without discarding event evidence.
2. Define deterministic detection rules for the agreed high-impact conditions: repeated dependency failures, evaluation threshold breach, elevated safety/quality signals, latency/reliability degradation, cost/budget breach, and unknown external outcomes. Keep thresholds versioned and configurable with explicit windows/sample minimums.
3. Implement role-gated triage and containment actions with dry-run/preview, idempotency, reason, audit event, and scope. Examples may include suspend new runs for one profile, revoke a profile version, pause a dependency, request human takeover, or open a recovery task.
4. Implement dependency circuit breakers only for named, measurable dependencies, with explicit closed/open/half-open states, bounded probe behavior, timers, and operator visibility. A breaker does not make a policy decision or skip safety checks.
5. Represent a regional outage in the approved synthetic failure model. Verify the configured alternate route or safe degraded/human-takeover behavior. Do not add multi-region deployment infrastructure unless Phase 00 confirms it is required and the team can demonstrate it.
6. Implement approved fallback/degraded-mode behavior only where model/tool contracts are compatible and explicitly configured. Every fallback run still uses the same registered profile/capability gate, OPA, approval, audit, and evaluation controls. Never fall back around authorization or convert an unknown write outcome into a retry.
7. Support rollback by activating a previously validated immutable profile/configuration version with an audited reason and post-change evaluation. Do not rewrite history or mutate the old version.
8. Preserve human takeover and current OUTCOME_UNKNOWN inspection/manual resolution; incident resolution must not silently claim a side effect happened.

### Research and concepts

Apply fail-closed authorization, idempotent operations, bounded retries, bulkhead/circuit-breaker concepts, and NIST lifecycle/incident risk management. Research informs design; it does not establish thresholds or guarantee recovery.

### Acceptance gate

- Detection creates a traceable incident with evidence and a meaningful severity reason.
- Duplicate signals are correlated; unauthorized users cannot inspect restricted evidence or execute containment.
- Breaker transitions and recovery probes are deterministic and tested under concurrency.
- Fallback preserves the exact governance path and is unavailable when no approved compatible target exists.
- Unknown write outcomes are reconciled, never blindly retried; human resolution requires evidence and audit.
- Profile rollback selects a prior validated version without mutating pinned historical runs.

### Work loop and report

Inspect → map failure modes → design state transitions → implement → inject dependency/model/tool failures and concurrent operator actions → inspect final state/audit/side effects → correct and re-verify. Update state diagrams, workflows, APIs, threat cases, and runbooks. Report exact fault scenarios and outcomes. Stop.
