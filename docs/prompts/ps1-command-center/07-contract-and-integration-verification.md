# Phase 07 — Contract and Integration Verification

## Goal

Verify that the expanded command-center domains work together across migrations, API contracts, authorization, persistent state, and frontend consumption. This is a dedicated verification phase, not an excuse to add unscoped features.

## Prompt for the coding agent

Inspect all Phase 01–06 changes and their acceptance gates. Freeze the contract versions under test. Run focused tests first, then the integration suite against the pinned local PostgreSQL/OPA stack. Do not silently loosen an assertion to make a failure pass.

### Verify at minimum

1. Migration from an empty database and an existing prototype database; rollback/restart behavior where supported.
2. Inventory import, provenance, risk classification, tenant/role filtering, pagination, and proof that unmanaged records cannot run.
3. Runtime invariants: server-derived identity, pinned immutable profile, independent capability denial before OPA, fail-closed OPA behavior, exact approval, idempotency, and OUTCOME_UNKNOWN reconciliation.
4. Telemetry correlation across a run, policy decision, tool result, evaluation, and incident; redaction before ordinary persistence/export.
5. Evaluation job contracts, reproducible report versions, threshold gate behavior, sampled online path, and human-review transitions.
6. Incident creation/dedup/authorization/containment/resolution, breaker state transitions, compatible fallback, rollback, and audit records.
7. Usage/cost unknown handling and aggregate API correctness; ensure null is not rendered or serialized as false zero.
8. Frontend API contract compatibility for new routes and retained existing workflows.

### Method

Use deterministic fixtures and assert both API result and final database/business state. Exercise role boundaries, duplicate requests/events, concurrent updates, stale versions, invalid schemas, and partial failures. Record exact command, environment, test count, and result. If a dependency is unavailable, mark the check blocked rather than passing.

### Exit gate and report

All critical contracts and invariants pass on the pinned stack, or each failure has a reproducible defect and owner. No unexplained skips, xfails, or false-green tests. Update contracts/evaluation cases for any corrected behavior. Report evidence, failures, and next blockers. Stop before Phase 08.
