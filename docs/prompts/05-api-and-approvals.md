# Phase 5 Prompt — Backend API and Approval Workflow

Copy this prompt after Phase 4 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 5: Backend APIs, Requester Context, and Durable Approvals**. This phase exposes the already-defined domain, registry, PEP, and persistence behavior through a documented API. The backend—not a future UI—owns all identity, approval, and authorization decisions.

## Required source reading

`AGENTS.md`; PRD requirements PR-F01 through PR-F09 and acceptance criteria 4–7, 9, 11; `docs/TRD.md`; `docs/backend/API_AND_DATA_CONTRACTS.md`; `docs/backend/BACKEND_SPEC.md`; `docs/workflows/WORKFLOWS.md`; `docs/quality/SECURITY_AND_EVALUATION.md`.

## In scope

1. Implement the documented versioned API for safe agent catalog list/detail, run create/read/status/events, pending approval list, approval/rejection, cancellation, and health/readiness. Follow the current contract's route names, field names, response vocabulary, and error semantics; generate OpenAPI from typed schemas.
2. Derive principal/role/scope only from trusted server auth context. For this local synthetic demo, use an explicitly labeled, controlled identity fixture or development mechanism defined by the specifications; never treat a caller-supplied role/principal field as authentication. Clearly prevent a dev identity shortcut from masquerading as production authentication.
3. On run creation, authorize the profile selector, resolve and pin immutable profile version, policy version, build/configuration identifier, and budget profile. Reject unknown/disabled/unauthorized profiles before model invocation or creation of a runnable run.
4. Enforce request size/schema validation, safe error responses, correlation IDs, and idempotency for run creation according to the contracts. Keep correlation IDs distinct from idempotency keys.
5. Persist an approval request against the exact normalized action digest and relevant requester/profile/context/policy/expiry. Expose the exact action details needed to decide; do not leak secrets or unrelated data. Make approve/reject a one-time, concurrency-safe transition with actor identity and audit evidence.
6. Before approved execution, revalidate action digest, expiry, current policy, obligations, requester scope, and profile/revocation state according to P0 contracts. Mismatch, expiry, denial, or dependency failure blocks execution. Reject/cancel requests do not cause side effects.
7. Distinguish API liveness from readiness for dependencies actually required to serve protected requests. Do not leak database/OPA internals or return ready when required services are unavailable.

## Concepts and method

An API is an enforcement boundary, not a thin pass-through. Use typed Pydantic contracts and explicit application services; routes should not contain business policy. Approval is a narrow, single-action authorization with digest binding and revalidation, not a blanket permission for the agent or run.

## Exit gate

- API contract and generated OpenAPI agree; invalid/extra security-sensitive fields are rejected.
- Caller identity cannot be forged through request JSON or model response.
- Run/profile resolution happens before any model call; unavailable profile response reveals no private profile configuration.
- Approval survives restart and is bound to one exact action and valid context.
- Replayed/conflicting approvals cannot produce more than one authorized transition or side effect.
- Health/readiness reports are accurate and do not expose secrets.
- API and integration checks cover success, error, authorization, concurrency, and persistence cases.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Re-read the exact API/data contracts and avoid adding unreviewed endpoints. Implement only this phase; no UI, browser test suite, or model orchestration. Exercise direct HTTP requests, malformed inputs, replay, concurrent approval, and dependency failure. Fix and rerun checks, then stop. Report routes implemented, identity-fixture limitations, OpenAPI/check evidence, deviations and doc updates, and whether Phase 6 is unblocked. Do not start Phase 6.

---

End of Phase 5 prompt.
