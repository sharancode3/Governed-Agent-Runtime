# Coding-Agent Implementation Guide

**Status:** Pre-implementation guide  
**Version:** 0.5

## 1. Purpose

Use this guide with the repository-level [`AGENTS.md`](../AGENTS.md) and the specifications indexed in [`docs/README.md`](README.md). It translates the product and architecture documents into a controlled implementation order. The repository has no application implementation yet.

## 2. Required behavior

- Treat PRD requirements marked P0 as the first complete vertical slice.
- Treat synthetic expense data as the current scenario assumption; replace it only if the official challenge brief requires another domain.
- Keep model reasoning, identity, policy, and tool execution separate.
- Implement explicit domain states before wiring a real model provider.
- Do not let framework-level automatic tool calling invoke business adapters directly.
- Keep authorization tests deterministic and inspect the final synthetic state.

## 3. Suggested implementation sequence

### Milestone 0 — Freeze assumptions

- Confirm available challenge brief, judging criteria, time budget, permitted model providers, and deployment expectations.
- If the official brief is unavailable, proceed with the documented assumption and keep it visible in demo claims.
- Agree on the synthetic expense action/policy matrix.

### Milestone 1 — Domain and policy boundary

- Create run/action/approval state types and validate allowed transitions.
- Seed two immutable agent profiles over the same runtime: `expense_assistant` and `expense_reader`, each with an explicit version and distinct exact capabilities. Resolve a request's profile selector through the registry and pin its version on the run.
- Create typed action registry and strict schemas.
- Persist a capability mismatch as `DENIED` / `CAPABILITY_NOT_REGISTERED` from `AGENT_REGISTRY`; skip OPA and tool dispatch for that action.
- Implement OPA policy client and fail-closed decision parser.
- Add Rego tests for business allow/deny/approval rules and boundary values; add API/schema tests for missing identity and malformed/unknown actions.
- Add PEP tests for capability denial before OPA, undefined/malformed OPA results, and unsupported obligations.
- Add a case where policy would otherwise allow an action but the agent registration lacks that capability; prove no adapter call occurs.
- Prove the read-only profile cannot create or submit a claim that the assistant profile can propose; both profiles must use the same gateway and adapter path.
- Prove no adapter call is reachable without a PEP authorization reference.

### Milestone 2 — Persistence and synthetic tools

- Start PostgreSQL and OPA using pinned local containers.
- Add migrations, repositories, idempotency constraints, and transactional audit events.
- Add fake claim tools with read/write behavior and downstream idempotency lookup.
- Inject duplicate requests and ambiguous timeout outcomes.

### Milestone 3 — API and approval workflow

- Implement run creation/status/events, approval listing/decision, cancellation, and health/readiness APIs.
- Add read-only profile listing/inspection and resolve `agent_profile_id` selectors with caller authorization; persist the profile version on each run.
- Persist pending approvals and bind them to exact normalized action digests.
- Revalidate current policy before execution.
- Test restart/resume and conflicting concurrent approval decisions.

### Milestone 4 — Model integration

- Add one provider adapter that returns typed proposals.
- Keep model tool execution disabled; the orchestrator submits proposals to the action gateway.
- Enforce configured positive P0 model-turn and action-proposal budgets before work begins; test a deliberately low limit. Invalid action candidates still count toward the proposal limit.
- Add P1 elapsed-time and provider token/cost budgets after the bounded P0 loop works.
- Keep a scripted adapter for deterministic tests and offline development.

### Milestone 5 — Evaluation, telemetry, and demonstration

- Run the frozen scenario and security matrices from [`SECURITY_AND_EVALUATION.md`](quality/SECURITY_AND_EVALUATION.md).
- Compare the sandboxed baseline and governed runtime on identical task cases.
- Capture redacted traces, final-state evidence, policy/version/build identifiers, sample counts, latency, and cost.
- Write down uncovered cases and failures; do not hide them behind an aggregate score.

After the P0 demo is stable, add the P1 operator profile-lifecycle APIs: draft immutable versions, validate against tool/policy/scenario gates, activate with an audit event, and revoke safely. Keep the P0 registry read-only until this lifecycle is implemented end to end.

### Milestone 6 — Operator UI

- Build the review screens from [`DESIGN_SYSTEM.md`](ui-ux/DESIGN_SYSTEM.md) and [`UI_UX_SPEC.md`](ui-ux/UI_UX_SPEC.md) only after the API, state machine, and approval contracts are stable.
- Keep authorization decisions in the backend; the UI presents them and submits role-authorized actions.

## 4. Definition of done for the P0 vertical slice

- One request can produce a valid typed action through one model adapter or test fixture.
- A policy decision is recorded before any tool side effect.
- A low-risk allowed action changes synthetic state once.
- A sensitive action pauses; an authorized human can approve the exact action; a rejection or mismatch prevents execution.
- A forbidden action produces no data disclosure or state mutation.
- An action outside the registered agent's capability allowlist produces no tool call, even if a policy rule would otherwise allow it.
- The run stores the selected registered profile/version; the model cannot choose a profile or expand its capabilities.
- That capability denial is recorded with its distinct source/reason and does not call OPA.
- Model-turn and action-proposal limits stop the loop before further work, including after invalid candidates.
- OPA unavailable/undefined and database unavailable before dispatch prevent protected tool calls.
- Duplicate requests and ambiguous tool outcomes follow the idempotency/reconciliation contract.
- A reviewer can read a run timeline and independently compare final state to the expected scenario.
- Evaluation evidence states build, model, policy version, scenario IDs, and repeat counts.

## 5. Work not to pull into P0

Keep multi-agent orchestration, learned trust scoring, custom safety classifier, vector database, broad agent discovery, Kubernetes, a distributed task queue, and a policy-management portal out of P0. Add one only when the P0 demo works and a requirement/evaluation case justifies it.

