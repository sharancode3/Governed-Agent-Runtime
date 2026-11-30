# PS1 Frontend Implementation Prompt Pack

**Scope:** First backend-connected PS1 workspace UI, following the selected UI/UX system  
**Status:** Phases 0–8 executed and verified in `web/`; historical prompt pack preserved for traceability

This pack contains ten gated stages, from API/UI contract readiness through final demo verification. The frontend is a thin client for the existing Governed Agent Runtime (GAR) backend. It does not replace or bypass server-side identity, profile capability checks, policy, approvals, action execution, persistence, or recovery.

## How to use these prompts

1. Paste **00-project-context.md** first. It is read-only orientation: the agent inspects the repository and reports its baseline without editing files.
2. Review that report. Confirm the selected UI scope and any API contract changes before implementation.
3. Run one numbered phase prompt at a time, in order. Review its evidence and completion report before starting the next phase.
4. Stop when a phase fails its gate. Fix the failure and rerun that phase before starting the next one.
5. Never use a PostgreSQL integration-test database that contains valuable or shared data. Existing test fixtures call the local reset routine, which truncates application tables.

The prompts deliberately separate four test stages from final system verification. They require exact commands, results, skipped checks, and environment limits. A passing finite test set is not proof of universal safety or a guaranteed competition win.

## Phase map

| Prompt | Stage | Scope |
|---|---|---|
| [00](00-project-context.md) | Shared project context | Read-only orientation, source-of-truth rules, architecture, research concepts, safety boundaries |
| [01](01-phase-0-contract-and-api-readiness.md) | Phase 0 — Contract and API readiness | Reconcile UI documentation with implemented API; add the minimum run-list contract; defer unsupported pages honestly |
| [02](02-phase-1-frontend-foundation.md) | Phase 1 — Frontend foundation | React/TypeScript/Vite workspace, shared UI system, routing, typed API client, local-demo identity |
| [03](03-phase-2-requester-run-workspace.md) | Phase 2 — Requester run workspace | Create, list, inspect, and follow runs using real backend state |
| [04](04-phase-3-approval-workflow.md) | Phase 3 — Approval workflow | Approver queue and exact-action review/decision flow |
| [05](05-phase-4-operator-workspace.md) | Phase 4 — Operator workspace | Profile lifecycle, recovery, manual resolution, and operational scorecard |
| [06](06-phase-5-frontend-unit-tests.md) | Phase 5 — Frontend unit tests | Component, state, form, role-visibility, and API-client tests |
| [07](07-phase-6-api-contract-integration-tests.md) | Phase 6 — API contract and integration tests | Verify the browser client against real FastAPI contracts and backend behavior |
| [08](08-phase-7-playwright-e2e.md) | Phase 7 — Browser end-to-end tests | Test requester, approver, and operator journeys with Playwright |
| [09](09-phase-8-accessibility-responsive-visual-tests.md) | Phase 8 — Accessibility and visual tests | Keyboard, assistive technology, responsive widths, zoom, reduced motion, and visual review |
| [10](10-phase-9-final-verification-and-demo-freeze.md) | Phase 9 — Final verification | Clean setup, complete test gates, demo rehearsal, evidence and scope freeze |

## Scope decisions encoded in this pack

- The initial UI is the documented P0 run list/detail and approval list/detail, followed by selected P1 operator screens for profile lifecycle, recovery, and scorecard.
- Before Phase 0, the API had no run collection/list endpoint. Phase 0 added a properly scoped and paginated read endpoint before the run-list screen was built.
- The current API has no evaluation-report or policy-catalog endpoint. The initial UI does not invent those data sources or show fake evaluation/policy pages. The evaluation CLI remains the evaluation surface for this prototype.
- An aggregate overview is deferred until an API provides real summary data. The root route should open the run workspace or redirect there.
- Local development authentication is a synthetic fixture, not production authentication. Any persona switcher is clearly labeled as demo-only and never turns browser input into trusted identity in the request body.
- The selected UI/UX tokens are authoritative. LearnNova visual tokens and layout rules are adopted through the PS1 design-system documents; LearnNova student routes and learning behavior are excluded.

## Source documents

- [Repository instructions](../../../AGENTS.md)
- [Documentation index and source-of-truth rules](../../README.md)
- [PRD](../../PRD.md), [TRD](../../TRD.md), [system architecture](../../architecture/SYSTEM_ARCHITECTURE.md), and [pipeline architecture](../../architecture/PIPELINE_ARCHITECTURE.md)
- [Backend specification](../../backend/BACKEND_SPEC.md), [API/data contracts](../../backend/API_AND_DATA_CONTRACTS.md), and [workflows](../../workflows/WORKFLOWS.md)
- [UI/UX specification](../../ui-ux/UI_UX_SPEC.md) and [design system](../../ui-ux/DESIGN_SYSTEM.md)
- [Security and evaluation plan](../../quality/SECURITY_AND_EVALUATION.md), [research basis](../../RESEARCH_BASIS.md), and [paper compendium](../../papers/PAPER_SUMMARIES.md)
- Implemented routes and schemas under **app/api/**, runtime wiring in **app/main.py**, persistence under **app/persistence/**, and current tests under **tests/**

