# Phase 6 Prompt — Orchestration, Model Adapter, and Budgets

Copy this prompt after Phase 5 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 6: Bounded Agent Orchestration and One Model Provider**. Connect user tasks to typed action proposals without weakening the registry, policy, approval, persistence, or tool boundaries already implemented.

## Required source reading

`AGENTS.md`; PRD requirements PR-F01–PR-F11 and PR-F16; `docs/TRD.md` model/runtime-budget sections; `docs/architecture/PIPELINE_ARCHITECTURE.md`; `docs/backend/BACKEND_SPEC.md`; `docs/workflows/WORKFLOWS.md`; `docs/quality/SECURITY_AND_EVALUATION.md` budget/profile scenarios.

## In scope

1. Implement one explicit, bounded orchestration state machine using the existing domain/application contracts. Follow propose → validate → authorize → approve if required → execute through gateway → observe → continue/finish. The model adapter must never call tool adapters directly.
2. Add one real model-provider adapter behind a provider-neutral interface and one deterministic scripted fake adapter for offline tests. Keep SDK request/response types in the adapter. Use structured output where supported, but always re-validate output server-side. If provider credentials are absent, offline/test functionality must still work; do not put a secret in code or fixtures.
3. Treat all model output and any quoted/retrieved text as untrusted. The model may propose only registered operation IDs and typed arguments; identity, profile, roles, policy outcome, approval, and execution authority come from server components.
4. Enforce configured positive P0 maximum model turns and action proposals before work. Reserve each turn before making the provider call; count failed attempts. Count each returned action candidate before validation, including invalid candidates. A non-action response uses a turn but not a proposal. For a multi-action response, do not process candidates beyond the remaining proposal budget.
5. Make reservations concurrency-safe using persisted counters/transactions/locking or the already approved equivalent. Never let concurrent workers exceed configured limits. Persist consumed/configured counts and show `LIMIT_REACHED` before any additional model/action work.
6. Keep elapsed-time, token, and provider-cost limits P1 unless the official brief changes scope. Capture available provider metadata without depending on undocumented SDK behavior; do not fabricate unavailable token/cost values.
7. Define timeouts and bounded retry behavior for model calls. Retry only safe read/model operations according to policy and budgets; preserve run/action state on interruptions. Cancellation remains a separate state transition.

## Concepts and method

ReAct's reasoning/acting loop is only a workflow inspiration; implement the action side under backend authorization. AgentBench motivates bounded multi-step evaluation, not a security control. Structured output improves parsing but is not a trust boundary. Use deterministic scripted proposals for policy and state tests; use the real provider only for representative measured cases.

## Exit gate

- A scripted request produces a typed proposal through the same path as the real adapter.
- Every proposal passes schema validation, profile capability, PEP/OPA, approval where required, and authorized executor checks.
- Forged identity/profile/authorization fields in model output have no effect.
- Turn/proposal counters obey documented counting rules and cannot overshoot with concurrency, failed calls, invalid proposals, or multi-action outputs.
- Budget exhaustion records `LIMIT_REACHED` and makes no subsequent provider/action call.
- Provider failure/timeout is represented without losing durable run state or bypassing checks.
- Tests do not require paid model access; real-provider results are clearly separated from deterministic checks.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Trace a complete allowed action and each hostile/invalid branch through the already implemented gateway. Implement only orchestration and model integration; advanced reconciliation is Phase 7. Run deterministic unit/integration and concurrency-budget checks, review direct tool bypasses and limit accounting, fix and rerun, then stop. Report adapter configuration requirements, exact budget semantics, observed checks/results, and whether Phase 7 is unblocked. Do not start Phase 7.

---

End of Phase 6 prompt.
