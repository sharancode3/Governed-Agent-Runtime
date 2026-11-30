# Governed Agent Runtime (GAR) — PS1 Documentation

**Status:** Backend prototype baseline (P0 + selected P1 extensions) and thin React/TypeScript frontend (`web/` Phases 0–8) implemented alongside target-state P1/P2 specifications  
**Version:** 0.10.0
**Selected problem statement:** Resilient and Governed AI Agent Platform
**Working solution name:** Governed Agent Runtime (GAR); internal working title, not an official event/product name.

This documentation covers both the **implemented local prototype** (P0 domain, registry/capability enforcement, OPA policy gateway, PostgreSQL/synthetic-tool persistence, FastAPI `/v1/*` routes, bounded orchestration, restart recovery, evaluation harness, redacted telemetry, selected P1 extensions for profile lifecycle, operational scorecard, and recovery inspection/manual resolution, plus the `web/` React/TypeScript/Vite frontend and its Vitest/OpenAPI/Playwright/axe-core verification suites) and **out-of-scope or unimplemented target specifications** (P1 time/token/cost budgets, dependency circuit breaker, P2 analytics, and deferred `/overview`, `/policies`, `/evaluation` UI pages). Treat unimplemented items as target specifications only, and reconcile all assumptions with the official challenge brief before treating them as contest requirements.

## Product direction

Build a provider-neutral agent governance and resilience control plane. It maintains versioned agent profiles, routes each run through identity and capability enforcement, applies deterministic policy and approval, scopes tool execution, preserves recoverable state, and evaluates outcomes across profiles. The prototype uses two seeded profiles over one synthetic workload to prove the shared platform boundary.

The first demonstration uses a synthetic expense-claim service. It is a representative example selected for the prototype, not a requirement shown in the registration screenshot.

## Documents

| Document | Purpose |
|---|---|
| [PRD](PRD.md) | Users, problem, product goals, scope, requirements, and acceptance criteria |
| [TRD](TRD.md) | Recommended technology, quality attributes, deployment, and technical constraints |
| [System architecture](architecture/SYSTEM_ARCHITECTURE.md) | Context, components, trust boundaries, runtime sequence, and deployment view |
| [Pipeline architecture](architecture/PIPELINE_ARCHITECTURE.md) | Runtime action pipeline and offline build/evaluation/release pipeline |
| [Backend specification](backend/BACKEND_SPEC.md) | Domain model, action lifecycle, authorization, durability, and failure semantics |
| [API and data contracts](backend/API_AND_DATA_CONTRACTS.md) | Proposed endpoints, request/response shapes, data records, and invariants |
| [Workflows](workflows/WORKFLOWS.md) | User task, approval, denial, outage, retry, and recovery paths |
| [UI/UX specification](ui-ux/UI_UX_SPEC.md) | PS1 operator/approver routes, flows, accessibility, and product states |
| [Design system](ui-ux/DESIGN_SYSTEM.md) | User-selected visual tokens, components, responsive behavior, and accessibility rules |
| [Security and evaluation](quality/SECURITY_AND_EVALUATION.md) | Threat model, controls, attack cases, metrics, and evaluation method |
| [Research basis](RESEARCH_BASIS.md) | Single source of truth for evidence, research maturity, and design decisions |
| [Paper compendium](papers/PAPER_SUMMARIES.md) | Supporting paper-by-paper notes for PS1 and PS2; useful background, not the PS1 design authority |
| [Glossary](GLOSSARY.md) | Shared terminology for people and implementation agents |
| [Coding-agent guide](CODING_AGENT_GUIDE.md) | Required reading order, invariants, and implementation sequence |
| [Backend implementation prompt pack](prompts/README.md) | Start-of-project context prompt and one gated, backend-only prompt per implementation phase |
| [Frontend implementation prompt pack](prompts/frontend/README.md) | Shared coding-agent context and one gated prompt for each PS1 UI implementation and verification phase |
| [Review log](REVIEW_LOG.md) | Iterative documentation reviews and verification results |

## Source-of-truth rules

1. The official hackathon brief and rubric, once obtained, override assumptions in these documents.
2. PRD states what the prototype should demonstrate; TRD and architecture state how it should be built; backend/API documents define implementation contracts.
3. The UI/UX document is a future interface contract. Backend correctness and evaluation do not depend on a polished UI.
4. The user-selected LearnNova reference supplies PS1's visual system; LearnNova-specific student routes and workflows are excluded. The PS1 design system and console routes are documented separately.
5. Research results are scoped to their published experiments. A paper result is not a guaranteed property of this prototype.
6. Any change to an invariant, action permission, approval rule, or state transition must update the PRD, backend/API contract, workflow, and evaluation cases together.

## Working assumptions

- The exact PS1 narrative, time limit, team constraints, judging rubric, and required deployment environment were not visible in the supplied screenshot.
- First release is a local demonstration with synthetic records and no real-world side effects.
- Two seeded agent profiles with different capabilities are required to show per-agent governance on one runtime. They do not coordinate or delegate tasks to each other.
- A model proposes actions. Authenticated application context identifies the caller; the registered profile sets the capability boundary, and deterministic policy decides eligible actions.
- The system will make claims only about the named test matrix and configuration it actually evaluated.

