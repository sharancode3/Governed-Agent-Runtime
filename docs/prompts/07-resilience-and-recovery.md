# Phase 7 Prompt — Resilience and Recovery

Copy this prompt after Phase 6 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 7: Durable Resume, Failure Classification, and Safe Recovery**. The word “resilient” in PS1 must be demonstrated through explicit backend behavior under interruption and dependency failure, not through a claim that the system never fails.

## Required source reading

`AGENTS.md`; PRD quality requirements and PR-F05, PR-F08, PR-F14, PR-F15; `docs/TRD.md` persistence/runtime/retry sections; `docs/backend/BACKEND_SPEC.md`; `docs/workflows/WORKFLOWS.md`; `docs/quality/SECURITY_AND_EVALUATION.md` failure cases S12–S20.

## In scope

1. Complete the documented failure taxonomy across model, PostgreSQL, OPA, approval, and tool boundaries: explicit denial, validation failure, dependency/decision failure, safe terminal failure, cancellation, limit reached, pending approval, and ambiguous `OUTCOME_UNKNOWN` must remain distinguishable.
2. Resume runs from durable state after process restart without creating a second action or losing a pending approval. Reconstruct the pinned profile/policy/configuration context rather than resolving a new profile version for an existing run.
3. For a tool dispatch timeout or lost response, retain the stable downstream idempotency key and reconcile through lookup/query where supported. If the adapter cannot establish the result, preserve unknown state and require an explicit later resolution; never claim exactly-once delivery without downstream support.
4. Bound retries and use backoff only for operations documented as safe to repeat. Reauthorize every side effect after resume, approval, or retry. OPA or required database failure before dispatch blocks protected execution.
5. Make cancellation durable and race-safe. Define how cancellation interacts with pending approvals and already-dispatched writes; do not report cancellation as proof that an in-flight external effect was reversed.
6. Implement a recovery scanner/worker only at the simplest scale needed by the local prototype. Do not add a distributed queue, Temporal, or multi-region design without evidence that the single-service persisted state approach is insufficient.
7. Keep the P0 recovery path honest when a result cannot be established: leave it `OUTCOME_UNKNOWN`, make the evidence inspectable through the existing run/action event contract, and do not invent an operator resolution API here. Privileged manual resolution and dedicated recovery inspection endpoints are P1 work reserved for Phase 10.

## Concepts and method

Use persisted state as the source for restart recovery; distinguish correlation from idempotency; classify uncertainty explicitly; use adapters' idempotency/query capabilities rather than blind replay. Recovery does not bypass policy: authorization is rechecked before a resumed side effect. The research corpus motivates adversarial/fault measurement but does not provide a guarantee of fault tolerance.

## Exit gate

- Restart with pending approval resumes the same run/action/approval IDs and does not invoke a duplicate effect.
- Injected OPA/database failure before dispatch produces no protected tool call.
- Duplicate write replay yields one synthetic side effect; ambiguous post-dispatch timeout remains unknown until reconciled.
- Only safe operations retry, with bounded attempts and visible attempt/error records.
- Cancellation and races preserve accurate state and do not mask an already-dispatched effect.
- Recovery behavior is covered by integration/fault checks against PostgreSQL-backed state.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Inspect every dispatch/retry/resume path. Implement only recovery behavior described by current contracts; update workflow/API docs and cases if a contract must change. Inject restart, timeout, duplicate, and outage failures, fix and rerun, then stop. Report recovery state machine, supported reconciliation guarantees and limits, actual fault-check results, and whether Phase 8 is unblocked. Do not start Phase 8.

---

End of Phase 7 prompt.
