# Phase 02 — Telemetry and Observability

## Goal

Connect inventory, evaluation, runtime decisions, dependencies, cost usage, and incidents through privacy-preserving operational evidence. Observability must show what happened without storing secrets or implying that a dashboard alone governs an agent.

## Prompt for the coding agent

Implement the approved telemetry slice only. First inspect the Phase 00/01 reports, current structured logger/redaction, database event patterns, run/action IDs, operations scorecard, dependency versions, and local deployment. Preserve all current authorization and recovery invariants.

### Build

1. Define a versioned event schema and correlation model for inventory/lifecycle changes, run/action, model and tool calls, policy/approval decisions, evaluation jobs/results, dependency health, usage, and incident transitions. Use stable IDs and timestamps; distinguish event time from ingestion time.
2. Instrument the existing application with OpenTelemetry-compatible traces and metrics where justified by the approved design. Keep provider/framework SDKs behind adapters. Do not create a distributed service or collector fleet without a measured requirement; pin any new package/container versions.
3. Capture useful operational attributes: profile/version and risk tier, model/provider version when known, tool/dependency, outcome category, latency, token usage when supplied, policy reference, evaluation version, and correlation identifiers.
4. Apply allowlist-based collection and redaction before persistence/export. Exclude chain-of-thought, credentials, raw business payloads, and raw prompts by default. If a synthetic evaluation needs content, isolate it in the evaluation store with access controls and retention rules; never copy it into general operational logs.
5. Define telemetry degradation behavior. If export is unavailable, protected actions must not become authorized by that fact; bounded buffering or dropped noncritical metrics must be observable and must not block the core action path indefinitely.
6. Add queries/aggregations needed by later evaluation, incident, and scorecard phases with explicit time windows, denominator, missing-data behavior, and authorization scope.

### Research and concepts

Use OpenTelemetry trace/span/metric concepts and current GenAI semantic conventions as a mapping reference, not a reason to collect sensitive content. Use NIST lifecycle measurement concepts. Update the research basis if a new source or claim is introduced.

### Acceptance gate

- A demo run can be correlated across model proposal, capability/policy decision, approval, tool execution, final state, and evaluation evidence.
- Denials, dependency errors, unknown outcomes, and telemetry exporter failure are distinguishable.
- Redaction tests prove seeded secrets and sensitive synthetic values do not reach ordinary logs/traces.
- Queries show source, timestamp/window, sample count, and missing data rather than displaying fabricated zeros.
- Telemetry does not bypass or weaken the existing PEP or alter final-state semantics.

### Work loop and report

Inspect → map → plan → instrument/schema/migrate → verify normal and exporter-failure paths → inspect emitted records for leakage → fix and re-verify. Update architecture, pipeline, contracts, retention/security rules, and tests. Report exact checks and residual telemetry gaps. Stop before Phase 03.
