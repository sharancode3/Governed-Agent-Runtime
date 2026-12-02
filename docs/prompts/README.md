# Backend Implementation Prompt Pack

**Status:** Implementation instructions for the coding agent  
**Scope:** Backend only; no frontend implementation

Use this pack with the repository specifications. It is a sequence of bounded prompts, not permission to skip gates or implement everything in one pass.

## How to use the pack

1. Paste [`00-project-context.md`](00-project-context.md) into the coding agent first. It is an orientation and repository-inspection prompt; it explicitly tells the agent not to change files.
2. Review its baseline report. Resolve any conflict with the official challenge brief or the current repository before implementation.
3. Invoke one numbered phase prompt at a time, in order. Review the coding agent's evidence and acceptance-gate report before invoking the next one.
4. Treat [`10-p1-operations-extensions.md`](10-p1-operations-extensions.md) as optional follow-on work. Do not begin it until the P0 backend slice passes its documented gates and the user asks to proceed.

This prompt pack remains backend-only. Its prompts intentionally do not ask the agent to build a UI. The separate [frontend prompt pack](frontend/README.md) covers the UI phases and Playwright/browser testing after the backend contracts are stable.

## Official PS1 brief follow-on

The official Case 1 brief and rubric are now available for this project. They ask for a broader agent-fleet governance command center than the original two-profile synthetic runtime slice. Do not restart or rebuild the completed P0 backend or existing thin UI. Use the separate [PS1 command-center expansion prompt pack](ps1-command-center/README.md) to reconcile the current specifications, implement only the missing capabilities in dependency order, and verify them in gated phases. That pack treats the existing runtime as a foundation and the official brief as the requirements authority.

## Source of truth

The current requirements and contracts live in:

- [`AGENTS.md`](../../AGENTS.md) — non-negotiable implementation invariants and change discipline.
- [`docs/README.md`](../README.md) — scope, source-of-truth rules, and document index.
- [`PRD.md`](../PRD.md) — product scope, P0/P1/P2 requirements, acceptance criteria.
- [`TRD.md`](../TRD.md) — technology direction, trust boundaries, persistence, budgets, deployment constraints.
- [`architecture/SYSTEM_ARCHITECTURE.md`](../architecture/SYSTEM_ARCHITECTURE.md) and [`architecture/PIPELINE_ARCHITECTURE.md`](../architecture/PIPELINE_ARCHITECTURE.md) — component boundaries and runtime/offline pipelines.
- [`backend/BACKEND_SPEC.md`](../backend/BACKEND_SPEC.md) and [`backend/API_AND_DATA_CONTRACTS.md`](../backend/API_AND_DATA_CONTRACTS.md) — domain, endpoints, records, state and error contracts.
- [`workflows/WORKFLOWS.md`](../workflows/WORKFLOWS.md) and [`quality/SECURITY_AND_EVALUATION.md`](../quality/SECURITY_AND_EVALUATION.md) — required user/system paths, threats, scenarios, and metrics.
- [`RESEARCH_BASIS.md`](../RESEARCH_BASIS.md) — research evidence, maturity, design implications, and claim limits. The local PDFs under `docs/papers/ps1/` support it.
- [`CODING_AGENT_GUIDE.md`](../CODING_AGENT_GUIDE.md) — implementation order and P0 definition of done.

If implementation discovers a necessary contract change, update all affected specifications and evaluation cases in the same phase. Do not silently replace a requirement with a convenient implementation.

## Phase order

| Prompt | Phase | Scope |
|---|---|---|
| [00](00-project-context.md) | Pre-start orientation | Inspect and report; no code edits. |
| [01](01-backend-foundation-and-domain.md) | Backend foundation and domain | Project setup, configuration, core types, state transitions. |
| [02](02-agent-registry-and-capabilities.md) | Agent registry and capabilities | Two immutable seeded profiles and independent capability boundary. |
| [03](03-policy-enforcement-gateway.md) | Policy enforcement | OPA/Rego client, policy contract, sole action gateway. |
| [04](04-persistence-and-synthetic-tools.md) | Persistence and tools | PostgreSQL, migrations, repositories, audit, synthetic tools, idempotency foundation. |
| [05](05-api-and-approvals.md) | Backend APIs and approvals | Identity context, profile/run APIs, approval workflow, cancellation, health/readiness. |
| [06](06-orchestration-model-and-budgets.md) | Orchestration and model | Bounded state-machine loop, provider adapter, typed proposals, P0 budgets. |
| [07](07-resilience-and-recovery.md) | Resilience and recovery | Restart/resume, ambiguous outcomes, reconciliation, safe retry behavior. |
| [08](08-evaluation-and-security.md) | Evaluation and security | Deterministic scenario oracles, adversarial cases, fault and concurrency checks. |
| [09](09-telemetry-and-demo-packaging.md) | Telemetry and demo packaging | Redacted evidence, local reproducibility, pinned backend dependencies and smoke flow. |
| [10](10-p1-operations-extensions.md) | Optional P1 backend extensions | Profile lifecycle, operational scorecard, advanced budgets, operator recovery, circuit breaker. |

Each execution prompt is self-contained about its goal and exit gate, and asks the coding agent to follow the same inspect → plan → implement → verify → adversarial review → report loop. A phase is complete only when its gate is evidenced; a compiling stub is not completion.
