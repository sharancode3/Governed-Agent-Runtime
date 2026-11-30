# Phase 4 Prompt — Persistence and Synthetic Tools

Copy this prompt after Phase 3 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 4: Durable PostgreSQL State and Synthetic Expense Tools**. This phase makes the previously defined domain, profile, and authorization decisions durable and adds a safe business environment where side effects can be tested. Do not connect to real systems.

## Required source reading

`AGENTS.md`; PRD requirements PR-F04, PR-F05, PR-F08; `docs/TRD.md` persistence, budgets, and deployment sections; `docs/backend/BACKEND_SPEC.md`; `docs/backend/API_AND_DATA_CONTRACTS.md`; `docs/workflows/WORKFLOWS.md`; `docs/quality/SECURITY_AND_EVALUATION.md` persistence/replay/recovery scenarios.

## In scope

1. Add PostgreSQL schema/migrations and repository/transaction abstractions for runs, immutable agent profile versions, actions, authorization decisions, approvals, tool executions, and audit events. Follow canonical fields and state vocabulary in the contracts; do not store provider SDK objects or unrestricted chain-of-thought.
2. Persist the run/action and required authorization intent/evidence before dispatching a side effect. Persist state transitions and corresponding audit events transactionally where practical; define behavior if a database operation fails.
3. Enforce uniqueness/idempotency constraints. Same scoped idempotency key plus same normalized payload reuses the action/result; the same key with different payload returns a conflict. Correlation/request IDs must not be confused with idempotency keys.
4. Implement deterministic synthetic claim data and scoped read/draft/submit-request tools. Enforce requester/resource scope again inside adapters where possible. No funds release, payout change, live email, real employee access, or arbitrary SQL/shell/URL execution.
5. Pass a stable downstream idempotency key where a tool supports it. Record dispatch attempts and explicit outcome classification. Preserve ambiguous post-dispatch outcome as `OUTCOME_UNKNOWN`; do not falsely report failure or retry a new write.
6. Add Compose or local service configuration for PostgreSQL and OPA only where consistent with the repository's dependency decisions. Pin images; do not expose database/policy service publicly. Include migration/seed commands and safe local data reset semantics.
7. Make P0 model-turn/proposal counters and profile versions persistable now; concurrency-safe reservation/enforcement is completed when the orchestrator is connected in Phase 6.

## Concepts and method

Use database constraints as part of correctness, not just application-level prechecks. Use transactions for state-plus-audit consistency, stable idempotency keys for repeatable writes, and explicit ambiguity rather than assuming a timeout means no effect. The architecture explicitly avoids a claim of remote exactly-once execution unless the adapter's downstream key/lookup contract supports it.

## Exit gate

- Migrations apply from a clean database and repositories round-trip required domain state.
- Audit and domain transitions are linked and cannot claim success before durable outcome recording.
- Idempotency duplicate/same-payload and key-conflict/different-payload cases behave as specified.
- Synthetic tools cannot access another requester's records or perform out-of-scope actions.
- A simulated post-dispatch timeout can be represented as `OUTCOME_UNKNOWN`; no blind retry occurs.
- PostgreSQL-backed integration checks exercise actual constraints/transactions, not only an in-memory substitute.
- Secrets are absent from committed config, logs, fixtures, and container definitions.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Inspect and reconcile the data contract before migrations; do not silently rename/change fields. Implement this phase only; no public API or model integration yet. Run migrations and database/tool integration checks, review crash windows and idempotency races, fix and rerun, then stop. Report schema/migration files, transaction/idempotency decisions, actual checks/results, unresolved recovery work reserved for Phase 7, and whether Phase 5 is unblocked. Do not start Phase 5.

---

End of Phase 4 prompt.
