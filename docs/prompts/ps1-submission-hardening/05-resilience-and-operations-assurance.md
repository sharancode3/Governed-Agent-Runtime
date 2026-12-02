# Stage 05 Prompt — Resilience and Operations Assurance

Paste the shared context and reviewed audit findings before this prompt. Validate existing capabilities first; do not build a duplicate incident or breaker subsystem.

## Goal

Prove that degradation, containment, failover, and recovery preserve authorization and produce useful operator evidence. Align the implementation and runbooks to actual failure behavior.

## Failure matrix to inspect and exercise

- Model: unavailable, timeout, malformed/empty response, rate limit, overload, unsupported model, slow response.
- OPA: timeout, connection failure, undefined result, malformed response, unsupported obligation. Every protected action must fail closed.
- Database: connection loss, transaction rollback, unique/idempotency conflict, process restart during a run.
- Tool adapter: validation rejection, explicit failure, timeout after possible side effect (`OUTCOME_UNKNOWN`), duplicate request, reconciliation result unknown.
- Telemetry/export: exporter failure or saturation; governance outcome must remain correct and sensitive data must remain redacted. State whether events are dropped, buffered, or persisted; do not imply durable delivery unless tested.
- Breaker/fallback: CLOSED → OPEN → HALF_OPEN → CLOSED; threshold/window/cooldown; fallback exhaustion; recovery after dependency health returns.
- Operator paths: incident detect/triage/contain/resolve, profile suspension/rollback, recovery inspection/manual resolution with actor/evidence/audit trail.

## Loop

1. Trace state machines, timeout/retry/budget rules, circuit-breaker storage, incident correlation, fallback profile validation, rollback, and operator API permissions.
2. For each matrix cell, define expected safe state, evidence event, metric, and manual action before writing the test. No failure injection may call a real production system.
3. Add deterministic fault-injection tests using fake transports/adapters and the existing PostgreSQL/OPA test fixtures. Keep tests repeatable and isolated. Exercise crash/restart only where the harness supports it.
4. Verify uncertain side effects are reconciled before any retry, human resolution is audited, fallback never broadens registered capabilities, and profile downgrade/rollback cannot mutate a version pinned to a run.
5. Verify breaker transitions under concurrency and reset behavior, not only a happy-path unit test. Verify unrelated dependencies/actions are not globally disabled unless policy explicitly says so.
6. Check incident thresholds and SLOs: use configured prototype values or label them provisional. Do not invent real production targets from the brief's illustrative examples.
7. Fix demonstrated defects only; update failure semantics, runbooks, API/state contracts, evaluation cases and observability. Repeat the affected fault case after each fix.
8. Produce a drill table with case, injection, expected state, actual state, event/trace evidence, duration/attempts, result, and limitations.

## Acceptance gates

- OPA uncertainty never authorizes an action.
- Tool uncertainty never triggers a blind duplicate write.
- Fallback is an availability strategy inside the same security boundary, not a policy bypass.
- Breaker and incident state transitions are tested and explainable.
- Telemetry failure does not silently change authorization; loss/retention semantics are stated accurately.
- The runbook gives concrete operator actions and recovery verification, with no claim of multi-region or external notification unless implemented and exercised.
- Tests and docs identify unavailable dependencies and distinguish simulated fault injection from a real outage drill.
