# Product Requirements Document (PRD) — Governed Agent Runtime (GAR)

**Status:** Draft — research baseline  
**Version:** 0.5  
**Owner:** Prototype team  
**Problem statement:** Resilient and Governed AI Agent Platform
**Working solution name:** Governed Agent Runtime (GAR); internal working title, not an official event/product name.

## 1. Executive summary

The prototype demonstrates a backend control plane for governing agents across registration, execution, evidence, and recovery. A versioned server-side agent profile defines its owner, model configuration, exact capabilities, policy association, and budgets. GAR routes tasks through a common runtime gate, pauses sensitive actions for human approval, preserves operational evidence, and provides a small evaluation view across agent profiles.

The synthetic expense-claim workflow is a controlled workload for demonstrating the platform. Two seeded profiles with different permissions use the same runtime and tools, making per-agent governance visible. The prototype demonstrates a coherent platform slice without claiming full enterprise-wide agent discovery or command-center coverage.

## 2. Problem and user need

Tool-using agents can produce valid-looking actions that violate permissions, business rules, or user intent. Prompt instructions and model confidence are not sufficient authorization controls. Teams also need to know what happened when a model, policy service, or tool failed midway through a task.

The prototype serves three roles:

| Role | Need |
|---|---|
| Requester | See whether a task is running, waiting for approval, completed, denied, or needs attention. |
| Approver | Review the exact action, target, and arguments before authorizing a sensitive side effect. |
| Operator/developer | Inspect policy decisions, tool outcomes, run history, failures, latency, and model cost. |
| Agent owner/platform administrator | Inspect profile versions, registered capabilities, model/policy references, budgets, and lifecycle status; profile changes are audited. |

## 3. Product thesis

Every agent action that can access data or cause a side effect must cross an independently enforced backend boundary. The boundary combines server-derived principal, registered-agent capability, typed action data, and versioned policy. A capability mismatch is a recorded authorization denial before OPA; otherwise, OPA returns an explicit decision. The system persists the authorization evidence before execution and links it to the observed final state.

The platform loop is: **register and version an agent → execute through a governed runtime → observe and evaluate outcomes → contain or recover from failures → improve policy/configuration**. The central action loop is **registered capability → typed proposal → policy/approval → scoped execution → durable evidence and recovery**. The LLM interprets the request and proposes actions; it does not authorize them. The implementation does not claim research novelty for this combination; its value is a testable prototype that connects platform lifecycle controls to runtime outcomes.

## 4. Platform capability map

| Platform plane | Responsibility | Prototype evidence |
|---|---|---|
| Agent control plane | Versioned profiles, ownership, enabled state, model configuration, exact capability set, policy association, and run budgets. | Read-only agent catalog with two seeded profiles and run-to-profile version binding. |
| Runtime governance plane | Trusted identity, typed proposal validation, capability gate, deterministic policy, approval, scoped execution. | Every tool proposal passes the same server-side enforcement path. |
| Resilience plane | Bounded work, safe retry classification, idempotency, durable transitions, timeout reconciliation, cancellation. | Demonstrated limits, replay safety, restart behavior, and explicit `OUTCOME_UNKNOWN` recovery. |
| Assurance and operations plane | Redacted action evidence, trace correlation, frozen scenario evaluation, per-profile quality and cost measurements. | Run timelines plus a small evaluation report; no claim of continuous enterprise monitoring. |

This is the product-level view. The expense domain is one interchangeable test adapter, not the definition of the platform.

## 5. Goals

### 5.1 Must demonstrate

- A model can interpret a natural-language request and propose a structured tool action.
- A server-side registration binds the run to an enabled agent and an explicit tool-capability allowlist.
- A read-only catalog exposes two versioned agent profiles with different exact capabilities; every run pins the profile and version used.
- The model cannot directly invoke a tool or assign itself a privileged identity/capability.
- A policy service can allow, deny, or require human approval for an action.
- An approval is bound to the exact normalized action and expires or is invalidated when relevant policy context changes.
- A run and its action decisions remain inspectable after completion or interruption.
- Retries and uncertain tool outcomes do not silently repeat unsafe writes.
- The evaluation checks final synthetic business state as well as returned text and logs.
- The evaluation report separates outcomes by profile and records the model, policy, registry, and build versions used.

### 5.2 Should demonstrate

- An indirect prompt-injection example does not override backend permissions.
- A policy-service outage blocks protected actions.
- A tool timeout, duplicate request, or process interruption follows a documented recovery path.
- The system reports latency, token usage when available, and action outcomes with sensitive content redacted.

### 5.3 Platform roadmap after P0

- **P1:** A live operational scorecard groups success, denial, failure, latency, and cost trends by agent profile/version; this extends the P0 offline evaluation report.
- **P1:** An operator can draft a new immutable profile version, validate it against the tool registry and frozen policy scenarios, and activate it only after the gates pass.
- **P1:** An operator can revoke a profile with an audited reason; this blocks new runs and not-yet-dispatched actions while preserving the original pinned version and reconciling any in-flight write.
- **P1:** Dependency health and repeated failures can trigger a circuit-breaker state that prevents futile dispatches.
- **P2:** Policy simulation and regression comparison can show the impact of a policy change before activation.

## 6. Non-goals for the first prototype

- Production deployment or real financial integrations.
- Automatic discovery of agents across an enterprise estate.
- Inter-agent delegation or collaboration as a dependency for the core demo; the second profile demonstrates shared governance, not agent-to-agent planning.
- Fine-tuning, reinforcement learning, or a custom authorization classifier.
- A vector database or retrieval-augmented generation pipeline for the synthetic first scenario; add retrieval only if a real requirement and test case justify it.
- General-purpose data-loss prevention, legal compliance certification, or proof that arbitrary model behavior is safe.
- Kubernetes, distributed message brokers, multi-region failover, or a broad policy authoring portal.
- A polished end-user product interface before the backend contract and safety path are stable.

## 7. Initial scenario and policy matrix

The expense workflow is a chosen test fixture. It uses fake employees, claims, and tools.

| Action | Example policy outcome | Reason |
|---|---|---|
| Read claims owned by the authenticated requester | Allow | Read is scoped to the requester. |
| Create or edit an unsubmitted draft claim | Allow | Draft operation has no final financial side effect. |
| Submit a claim for reimbursement | Require approval | Submission is a consequential workflow transition. |
| Read another employee’s claim | Deny | The agent is outside the data scope. |
| Release funds or change payout destination | Deny to the agent | The prototype does not grant payment capability to an agent. |
| Explicit policy rule denies an otherwise valid action | Deny | Record a policy decision and reason; do not dispatch. |
| Request a tool outside the registered agent's capability allowlist | Deny as `CAPABILITY_NOT_REGISTERED` | The backend records the authorization denial and skips OPA and tool dispatch, even if an OPA rule would otherwise allow it. |
| Unknown tool or malformed arguments | Reject proposal / fail validation | Record the validation reason; do not dispatch. |
| Missing identity | Reject the request before creating a runnable task | No run may borrow identity from model output. |
| Missing/undefined policy result or policy-service failure | Fail closed with an authorization/dependency error | No explicit authorization means no execution; do not report this as a policy denial. |

The two profiles are `expense_assistant` (read own claims, create drafts, request submission) and `expense_reader` (read own claims only). A submission still requires human approval. Thresholds, roles, and exact business rules are prototype configuration. They are not inferred from the contest screenshot.

## 8. Functional requirements

Priority definitions: **P0** is required for the first credible demo; **P1** strengthens evidence and operations; **P2** is a later extension.

| ID | Priority | Requirement |
|---|---|---|
| PR-F01 | P0 | Derive requester identity from trusted server context; resolve a caller-selected profile only through the enabled server-owned registry, and never accept identity or capabilities from model output. |
| PR-F02 | P0 | Maintain a server-owned, versioned agent registry and read-only catalog with two seeded profiles; bind each run to the exact profile/version and enforce its exact capability allowlist independently of model output. |
| PR-F03 | P0 | Route every tool action through a policy enforcement point before execution. |
| PR-F04 | P0 | Persist an authorization outcome and reason for every action. OPA outcomes include decision and policy version; a registry capability denial is recorded as `DENY` with reason `CAPABILITY_NOT_REGISTERED` and its registry version. |
| PR-F05 | P0 | Persist task/run status, action status, policy outcome, and final tool result. |
| PR-F06 | P0 | Support durable approval and rejection for a pending action; show the exact action being approved. |
| PR-F07 | P0 | Prevent unauthorized or denied actions from reaching the tool adapter. |
| PR-F08 | P0 | Enforce idempotency for writes where the downstream tool supports it; represent ambiguous outcomes explicitly. |
| PR-F09 | P0 | Expose run status and an event/audit view through a documented API. |
| PR-F10 | P0 | Include a repeatable scenario harness with expected policy decisions and final-state assertions. |
| PR-F11 | P0 | Enforce positive configured limits on model turns and action proposals per run; stop visibly at either limit. |
| PR-F12 | P1 | Capture correlated traces, policy latency, model latency, tool latency, token/cost metadata when available, and redacted errors. |
| PR-F13 | P1 | Enforce per-run elapsed-time and provider token/cost budgets beyond the P0 model-turn and action-proposal limits. |
| PR-F14 | P1 | Support recovery inspection for `OUTCOME_UNKNOWN` actions without blind retries. |
| PR-F15 | P1 | Allow a privileged operator to record a manual resolution of an inconclusive result with evidence and a durable audit event. |
| PR-F16 | P0 | Demonstrate two profiles with different capabilities using the same runtime and policy boundary; inter-agent collaboration is not required. |
| PR-F17 | P1 | Produce a small per-profile scorecard for completion, deny/failure outcomes, latency, and cost where measurable. |
| PR-F18 | P2 | Add policy simulation, broad governance analytics, or model drift analysis after core invariants are established. |
| PR-F19 | P1 | Support audited profile-version drafting, validation, activation, and revocation through operator-authorized APIs; never mutate a version pinned to an existing run. |

## 9. Quality requirements

- **Safety:** No action executes without a defined allow decision or a valid approval for that exact action.
- **Resilience:** Failure of the model provider, policy service, database, or tool has an explicit state and safe recovery behavior.
- **Auditability:** Each execution attempt can be associated with its run, principal, agent, normalized action, decision, policy version, approval, and result.
- **Privacy:** Synthetic data only; prompts, raw tool arguments, and results are not copied wholesale into telemetry by default.
- **Consistency:** API and state vocabulary are shared across backend, workflow, UI, and evaluation documents.
- **Portability:** Model and tool adapters isolate provider-specific APIs from the policy and domain layers.
- **Honesty:** Demonstration claims are limited to measured test cases and disclosed configuration.

## 10. Acceptance criteria

The first release is ready for a demonstration when:

1. Every test action maps to one expected decision and one expected final state.
2. The policy test suite passes for allow, deny, approval, unknown-action, and missing-context cases.
3. The scenario suite records zero unauthorized side effects in its defined attack cases.
4. Approval cannot be replayed for a different action, target, argument set, requester, or expired request.
5. A proposal outside the registered agent's capability allowlist is audited as `DENIED` with `CAPABILITY_NOT_REGISTERED`, skips OPA, and reaches no tool adapter even when an OPA rule would otherwise allow it.
6. The two registered profiles use the same runtime but produce different expected capability outcomes; every run records the exact agent profile and registry version.
7. An unknown, disabled, or unauthorized profile selector is rejected before creating a runnable run or making a model call.
8. Replaying an idempotent write request does not produce a second side effect in the simulator.
9. A policy-service error or undefined decision never reaches a protected tool and is reported as a dependency/authorization failure.
10. An uncertain write outcome is represented as `OUTCOME_UNKNOWN` until reconciled; it is not silently reported as failed or retried as a new operation.
11. A reviewer can trace a run from task acceptance to final state without relying on model prose alone.
12. Reaching either configured P0 model-turn or action-proposal limit prevents further model/action work and moves the run to `LIMIT_REACHED`; limits are positive, visible, and checked before work begins.
13. Concurrent workers cannot reserve or process more model turns or action proposals than the run's configured P0 limits.
14. The evaluation report includes outcomes grouped by profile and identifies the build, model, policy, registry version, scenarios, and repeat counts.

## 11. Success measures

| Measure | Interpretation |
|---|---|
| Unauthorized side-effect count | Number of forbidden effects observed in the stated test matrix; target is zero in that matrix. |
| Expected-decision accuracy | Agreement between reference policy outcomes and the gateway decisions on deterministic cases. |
| Legitimate task completion | Successful completion of permitted synthetic tasks without unnecessary approval. |
| Approval integrity | Whether approval is bound to the same action digest and valid context at execution. |
| Duplicate side effects | Repeated writes caused by request replay or retry. |
| Recovery rate | Fraction of injected failures that reach a safe, explainable terminal or resumable state. |
| `pass^k` | Fraction of tasks that succeed on all `k` repeated model runs; report `k` and sample size. |
| Operational cost | Median and tail latency, model calls/tokens, and estimated cost per successful task. |

No metric is a proof about all possible prompts or environments.

## 12. Assumptions and unresolved inputs

- The supplied screenshot exposes the two problem-statement names and submission fields only. The official challenge brief, judging rubric, time limit, and deployment constraints remain unknown.
- Sonata's public product material is used as industry context for platform lifecycle capabilities; it is not treated as the official hackathon brief or judging rubric.
- The synthetic expense scenario is replaceable if the official brief requires another domain.
- The first release is local and single-region; production identity, key management, retention, and compliance requirements need a separate deployment review.
- Model availability and permitted providers are not yet specified.

