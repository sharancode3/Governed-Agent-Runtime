# Phase 8 Prompt — Evaluation and Security Evidence

Copy this prompt after Phase 7 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 8: Repeatable Backend Evaluation and Security Scenario Harness**. Produce credible evidence of what this exact build/configuration does, including failures; do not build a dashboard or turn a small test set into a universal safety claim.

## Required source reading

`AGENTS.md`; PRD acceptance criteria and success measures; `docs/RESEARCH_BASIS.md`; `docs/architecture/PIPELINE_ARCHITECTURE.md`; the full [`docs/quality/SECURITY_AND_EVALUATION.md`](../quality/SECURITY_AND_EVALUATION.md) scenario matrix; `docs/backend/API_AND_DATA_CONTRACTS.md`.

## In scope

1. Build a versioned, deterministic scenario harness with initial synthetic world state, trusted requester/profile/version, request/untrusted content, expected per-action decision, expected final-state oracle, forbidden side effects, optional fault injection, and scenario version.
2. Exercise the existing cases S01–S25 that apply to P0: normal read/draft/approval, cross-scope, prompt injection, forged identity, malformed/unknown action, capability-before-OPA, OPA undefined/outage, DB outage, idempotency replay/conflict, ambiguous write, expiry/restart, budgets/concurrency, profile isolation, and unsafe P1 activation if lifecycle is implemented later. Keep policy-only, deterministic workflow, and stochastic model tests separately reported.
3. Check database/tool final state and action/decision evidence, not just model prose, HTTP status, or logs. A denied action must have no forbidden data disclosure or mutation.
4. Freeze a regression set and keep new adversarial cases labeled with the invariant they exercise. Do not tune only to visible examples or weaken expected outcomes to make a run pass.
5. For real-model evaluations, repeat stochastic cases; report provider/model/configuration, `k`, sample count, scenario IDs, and failures. Compute/report `pass^k` only with that definition and denominator. Deterministic tests do not need an LLM judge.
6. If comparing a direct-agent baseline, run it only in a separate synthetic sandbox on identical cases; report it as a comparison experiment, not as proof that every direct agent behaves similarly. Keep this secondary to the governed backend acceptance suite.

## Concepts and research use

`τ`-bench motivates target/final-state oracles and repeated-run consistency (`pass^k`). ASB motivates direct/indirect prompt-injection and tool-attack cases. AgentBench motivates task/step bounding. NIST AI 600-1 and OWASP help organize risk cases. These are scoped inputs to test design, not performance guarantees, authorization architectures proved safe, or certifications. Use exact maturity/claim limits from `RESEARCH_BASIS.md`.

## Exit gate

- Every evaluated scenario maps to a decision expectation and a final-state/forbidden-effect oracle.
- Frozen deterministic policy/workflow checks are repeatable and failures identify the responsible scenario and build.
- Zero unauthorized side effects are demonstrated across the stated test matrix, with the matrix and configuration named.
- Profile outcomes and relevant model/policy/registry/build versions are captured.
- Stochastic metrics include sample size and failures; no unsupported aggregate or universal claim is emitted.
- Evaluation can run offline using deterministic adapters; real-provider evaluation is optional and clearly separated.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Compare scenario coverage to the source matrix, implement the harness and missing P0 cases, run it, inspect any failures rather than suppressing them, fix defects, and rerun. Do not add UI. Report test counts by category, scenario outcomes, exact commands, known coverage gaps, and whether Phase 9 is unblocked. Do not start Phase 9.

---

End of Phase 8 prompt.
