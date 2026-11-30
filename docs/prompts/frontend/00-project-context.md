# Shared Context Prompt — PS1 Frontend

Paste this prompt into the coding agent before any phase prompt. This orientation is read-only. Inspect the repository and report what is present, what is missing, and any conflicts; do not edit files or start implementation during this step.

## Project objective

We are building the first user-facing workspace for problem statement 1, **Resilient and Governed AI Agent Platform**, under the working project name Governed Agent Runtime (GAR). The backend implements the runtime control plane. The frontend should make its actual governance, approvals, run evidence, and selected operator controls understandable and demonstrable.

The official event brief and judging rubric have not been supplied in this repository. Treat the stated problem name as the only confirmed event requirement. The synthetic expense workflow and local deployment are prototype assumptions documented in the PRD, not facts from the registration screenshot.

## Current repository state to verify

- The backend implementation is in **app/**, **migrations/**, **policies/**, **tests/**, and **docker-compose.yml**.
- There is no frontend package, browser app, or Playwright suite yet.
- The frontend direction is React + TypeScript + Vite in **docs/TRD.md**.
- The user-selected visual direction is documented in **docs/ui-ux/DESIGN_SYSTEM.md** and **docs/ui-ux/UI_UX_SPEC.md**. Treat those documents as the visual and interaction authority. Reuse their tokens, typography, shared components, responsive widths, and accessibility rules. Do not import LearnNova-specific student pages or learning flows.
- The selected backend scope is P0 plus the Phase 10 P1 profile lifecycle, scorecard, and recovery inspection/manual resolution extensions. Time/token/cost budgets, circuit breaker, and P2 analytics remain out of scope.

Inspect current source and FastAPI's generated OpenAPI schema rather than assuming documentation and code match. The route inventory at prompt creation showed:

- Agents: catalog and profile detail at **app/api/agents.py**.
- Runs: create, read one run, read events, and cancel at **app/api/runs.py**. There is no run collection/list endpoint yet.
- Approvals: list, detail, and decision at **app/api/approvals.py**.
- Actions: detail, reconciliation, and manual resolution at **app/api/actions.py**.
- Operator APIs: profile versions/drafts/activation/revocation, scorecard, and recovery action list at **app/api/admin.py**.
- Health endpoints: **app/api/health.py**.
- No policy-catalog endpoint or evaluation-report API is currently exposed to the web client. The evaluation harness runs through **app/evaluation/** and its CLI.

Recheck this inventory before implementing. Phase 0 is responsible for contract reconciliation and the minimum run-list API needed by the documented P0 run workspace.

## Architecture and trust boundaries

The browser is a presentation and request client. The FastAPI backend remains authoritative for authenticated principal, tenant, role, profile version, capability allowlist, policy decision, approval state, action dispatch, idempotency, audit, and recovery.

- The browser submits a task and profile selector; it does not submit trusted principal/role/tenant fields.
- Model output, generated summaries, task text, and action arguments are untrusted data. Escape them on display and never render model text as executable HTML.
- The browser never calls OPA, PostgreSQL, a business tool, or a model provider directly. Provider credentials stay on the backend.
- The browser never decides an action is authorized or completed. It presents the backend's returned state and evidence.
- Pending approval is not execution. **OUTCOME_UNKNOWN** is not a retry invitation. A manual resolution requires the backend's evidence and reason contract.
- UI role guards only improve navigation. The backend must reject unauthorized operations even if a user manually calls an endpoint.
- Local identity uses the synthetic fixture behavior. Any identity selector is an explicitly labeled, local-demo-only control based on the existing fixture principals. Do not present it as production login or accept identity in normal form bodies.
- Use the documented API idempotency contract for run creation. Do not automatically retry non-idempotent decisions or resolution mutations.
- Verify local browser/API origin behavior. Prefer the Vite development proxy for local development. If cross-origin access is required for a deployment, use an explicit allowed-origin configuration; do not enable wildcard credentialed CORS.

## Scope and stack

Use the smallest maintainable workspace consistent with **docs/TRD.md**:

- React + TypeScript + Vite under **web/**.
- Strict TypeScript and one lockfile/package manager.
- A small router and a typed API client; generate API types from FastAPI OpenAPI when practical, otherwise isolate handwritten types and test them against the real schema.
- Keep server state distinct from local interaction state. Use a query/cache library only if it materially simplifies refresh, invalidation, and bounded polling.
- Keep shared UI primitives in one design-system layer. Use the specified Lucide icon system and self-hosted font packages if supported by the selected package setup.
- Use Vitest + React Testing Library for component/unit tests and Playwright for browser end-to-end tests. Add dependencies only in the phase that needs them and pin them in the lockfile.
- Do not add a production identity provider, policy editor, live model console, invented analytics, multi-agent controls, or broad design-system rewrite.

## Phase method

Work one numbered prompt at a time. For each phase:

1. Read the phase's required files and inspect current implementation.
2. State the intended small change and affected contracts before editing.
3. Implement a complete vertical slice for that phase only.
4. Add the phase's regression tests and run requested checks.
5. Review access control, state wording, secret exposure, keyboard behavior where relevant, and documentation consistency.
6. Report files changed, tests run with exact results, skipped checks and why, known gaps, and whether the acceptance gate passed.
7. Stop. Do not begin the next phase automatically.

Preserve unrelated user changes. Never use a demo reset or PostgreSQL test fixture against valuable/shared data: the existing reset routine truncates application tables. Use only a confirmed disposable database for integration tests. Never invent test results.

## Research concepts and evidence boundaries

Use the repository's **docs/RESEARCH_BASIS.md** as the single source of truth and **docs/papers/PAPER_SUMMARIES.md** as supporting notes. Read the original paper or official reference if a claim needs to be repeated. Relevant concepts include:

- [Yao et al., τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf): evaluate task outcomes against target state and report repeated-run consistency. Apply this to evidence/scenario views; do not imply a small prototype result generalizes.
- [Zhang et al., Agent Security Bench (ASB), arXiv:2410.02644](https://arxiv.org/abs/2410.02644) and the [OWASP LLM Application risks](https://owasp.org/projects/top-10-for-large-language-model-applications): prompt injection and excessive-agency categories motivate clear trust boundaries and abuse tests. A UI control or test does not prove those risks eliminated.
- [NIST AI 600-1, Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1): risk-management and lifecycle guidance motivates transparent role, status, evidence, and limitation disclosure; it is not a certification.
- [OpenTelemetry GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/): use only for naming/metadata the backend actually returns. The conventions evolve and do not justify exposing raw prompts or sensitive content.
- [Governance-as-a-Service](https://openreview.net/pdf?id=hAT4kDOYj2) is workshop/simulation evidence; [GAAT](https://arxiv.org/abs/2604.05119) is a preprint/reference architecture. Treat both as optional inspiration, not required or proven P0 controls.
- [AgentBench](https://arxiv.org/abs/2308.03688) motivates bounded multi-step tests, not authorization design. [ReAct](https://arxiv.org/abs/2210.03629) motivates a propose/observe loop, not direct tool authority. The local [Trustworthy Agentic AI survey](../../papers/ps1/trustworthy_agentic_ai_survey_2605.23989.pdf) is secondary background; verify important claims against primary sources.
- The selected LearnNova visual reference is not a research paper. Its PS1-adopted design rules are already translated into **docs/ui-ux/DESIGN_SYSTEM.md**.

Do not create a research claim, safety score, reliability percentage, risk rating, token/cost figure, latency figure, policy summary, or run count unless an actual backend field supports it. Show null/missing measurements honestly.

## Required reading for every phase

Read **AGENTS.md**, **docs/README.md**, **docs/PRD.md**, **docs/TRD.md**, **docs/architecture/SYSTEM_ARCHITECTURE.md**, **docs/architecture/PIPELINE_ARCHITECTURE.md**, **docs/backend/BACKEND_SPEC.md**, **docs/backend/API_AND_DATA_CONTRACTS.md**, **docs/workflows/WORKFLOWS.md**, **docs/quality/SECURITY_AND_EVALUATION.md**, **docs/RESEARCH_BASIS.md**, **docs/ui-ux/UI_UX_SPEC.md**, and **docs/ui-ux/DESIGN_SYSTEM.md**. Read **docs/papers/PAPER_SUMMARIES.md** for the references relevant to the current phase.

