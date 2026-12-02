# Phase 08 — Security, Privacy, and Resilience Verification

## Goal

Challenge the complete system at trust boundaries and failure paths. Verify that new fleet/operations features preserve the original secure execution boundary and recover honestly from partial failure.

## Prompt for the coding agent

Use the current threat model, official brief, Phase 00–07 contracts, and research basis. Do not test against real people, production systems, or external business tools. Use synthetic adversarial cases and deterministic fault injection.

### Verify adversarial and privacy cases

- Direct and indirect prompt injection attempts to change identity, capabilities, profile, policy, risk tier, or tool target.
- Unknown/unmanaged inventory entry or untrusted import metadata attempts to become runnable.
- Cross-role and cross-scope reads/writes for inventory, evaluation data, traces, incidents, evidence, and reports.
- Sensitive values, credentials, prompts, tool payloads, and chain-of-thought seeded into each path; assert they do not leak into ordinary logs, traces, exports, or UI.
- Malformed/missing telemetry or evaluation data attempts to trigger a false safe status, promotion, or remediation.
- Unauthorized, duplicate, stale, or replayed incident actions, approvals, rollback, and profile lifecycle requests.
- Exporter/database/OPA/model/tool dependency timeouts, partial writes, process restart, duplicate delivery, and concurrent operator actions.
- Breaker opens, probes half-open safely, closes only on its contract, and cannot be used to bypass policy.
- Fallback uses only a configured compatible model/tool while preserving authorization and records which provider was used.
- Human takeover and OUTCOME_UNKNOWN resolution never claim an unverified side effect.

### Method

For each case state attacker capability, precondition, expected boundary, observable evidence, final state, and prohibited side effect. Assert exact authorization source/reason where applicable, including no OPA/tool call on a registered-capability mismatch. Capture only synthetic redacted evidence.

### Exit gate and report

No critical authorization, privacy, duplicate-side-effect, or false-resolution failure remains. Any residual risk is documented with scope, mitigation, and demo claim limitation. Fix defects and repeat the relevant case plus regression set. Report exact cases and outcomes; a finite passing set is not proof of universal safety. Stop before Phase 09.
