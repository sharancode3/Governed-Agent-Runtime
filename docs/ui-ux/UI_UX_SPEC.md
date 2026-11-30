# PS1 UI/UX Specification

**Status:** User-selected visual direction; PS1-specific interaction contract reconciled with implemented backend APIs  
**Version:** 0.10.0  
**Priority:** Implement thin client after backend API contracts and evaluation gates pass

## 1. Design reference and adaptation boundary

This specification adopts the visual and interaction direction from the user-provided LearnNova document `C:\SHARAN PROJECTS\LearnNova\docs\12-ui-ux-design-system.md`. Its near-white workspace, dark ink, electric-blue action color, typography, spacing, components, responsiveness, and accessibility rules are the chosen baseline for PS1.

The source document also contains LearnNova-specific student routes and learning flows. PS1 uses the visual system and a persistent workspace navigation pattern, while route names, content, and interactions below are specific to a governed-agent operations console. Student identity, curriculum, study plans, progress, and learning claims do not carry into this product.

The detailed visual tokens and component rules live in the [PS1 design system](DESIGN_SYSTEM.md). This file defines the PS1 user journeys and UI states. Backend decisions remain authoritative; the UI presents them and sends authorized requests.

## 2. Product experience goals

- Let a requester see what the agent proposed, whether it was allowed, and what actually happened.
- Let an approver inspect the exact proposed action and decide without relying on the model’s summary.
- Let an operator trace a run and resolve a genuinely ambiguous tool outcome using evidence.
- Keep status language honest: pending is not executed; denied is not failed; unknown is not safe to retry.
- Show real backend evidence only. Never invent agent risk scores, reliability percentages, audit counts, cost savings, or success metrics.

## 3. Application shell and navigation

Use a persistent left sidebar on desktop and an accessible navigation drawer on mobile. Main navigation is a workspace, not a horizontal marketing header. The sidebar remains visually quiet against the near-white ground, with the electric-blue accent reserved for active/primary meaning. Provide a clear page title and a compact content toolbar.

| Route | Purpose | Status / Priority |
|---|---|---|
| `/` | Redirect cleanly to `/runs` (`/` aggregate overview deferred until summary endpoint exists). | P0 UI |
| `/runs` | Scoped, paginated run list (`GET /v1/runs`), state/profile/date filters, and task submission (`POST /v1/runs`). | P0 UI |
| `/runs/:runId` | Run timeline (`GET /v1/runs/{run_id}/events`), status, pending approval link, and safe cancellation. | P0 UI |
| `/approvals` | Pending/scoped approvals (`GET /v1/approvals`) in the signed-in approver's tenant scope. | P0 UI |
| `/approvals/:approvalId` | Exact action review (`GET /v1/approvals/{approval_id}`) and one-time approve/reject (`POST .../decision`). | P0 UI |
| `/agents`, `/agents/:profileId` | Registered profile catalog (`GET /v1/agents`), version history, and operator version lifecycle (`draft`, gated `activate`, `revoke` via `/v1/admin/agents/*`). | Selected P1 UI |
| `/recovery`, `/actions/:actionId` | Operator recovery queue (`GET /v1/admin/actions`), read-only reconciliation, and evidence-backed resolution (`/v1/actions/{action_id}/*`). | Selected P1 UI |
| `/operations/scorecard` | Operator operational scorecard and separated stored evaluation summaries (`GET /v1/admin/scorecard`). | Selected P1 UI |
| `/overview`, `/policies`, `/evaluation` | Aggregate summary dashboard, standalone policy catalog, and interactive evaluation page. | Deferred (no backend read APIs yet; evaluation runs via `python -m app.evaluation`) |

Local browser identity switching (when enabled in local demo mode) is explicitly labeled as a **local-demo-only synthetic fixture** (`X-GAR-Dev-Principal` / demo token mapped server-side in `app/api/auth.py`), never production authentication, and never sent inside normal request bodies. Development browser requests use Vite's same-origin proxy to FastAPI without wildcard credentialed CORS.

## 4. Core task flows

### 4.1 Requester starts and follows a run

1. Requester submits a task through an authenticated UI session.
2. UI displays the returned run ID and current server-owned state.
3. If the run is waiting for approval, the page links to the pending approval where the requester is authorized to see it.
4. The timeline separates agent proposal, validation, policy decision, approval, tool dispatch, and result.
5. A final result is phrased from backend state and tool evidence, not from the model’s claim of success.

### 4.2 Approver reviews an action

The review page shows requester and agent, action/tool name, target, exact material arguments, policy reason/version, expiry, and relevant resource state. The model’s narrative summary is secondary and labeled as generated. Approve and reject controls require an authorized human role and an atomic backend decision. Approval never executes from the browser; the backend revalidates current policy and action binding.

### 4.3 Operator inspects an uncertain action

For `OUTCOME_UNKNOWN`, show that the tool may or may not have applied the action, indicate that automatic retry is paused, and show reconciliation progress/evidence. A retry button is not shown. Privileged resolution actions require a role-gated endpoint and evidence reference; the UI cannot set an action state directly.

## 5. State and content contract

Every page supports the relevant `loading`, `empty`, `ready`, `stale`, `degraded`, and `error` states. State labels include text and an icon; color is never the only signal.

| Backend state | Scope | UI language | Permitted interaction |
|---|---|---|---|
| `RECEIVED` | Run | "The request was accepted and queued for execution." | Inspect status or refresh timeline. |
| `RUNNING` | Run | "The task is in progress." | Refresh or inspect timeline; cancel only if backend allows. |
| `WAITING_FOR_APPROVAL` | Run / Action (`PENDING_APPROVAL`) | "A specific action is waiting for review." | Authorized approver opens exact action. |
| `NEEDS_RECONCILIATION` | Run | "Reconciliation is in progress for an uncertain tool outcome." | Wait for reconciliation or operator inspection; no retry control. |
| `DENIED` | Run / Action | "The requested action was not performed." | Inspect safe reason; a revised task is a new run. |
| `SUCCEEDED` | Run / Action | "The action completed." | Inspect outcome and final synthetic state. |
| `FAILED` | Run / Action | "The service could not authorize or complete this action." | Inspect safe failure code; submit a new run if desired. |
| `OUTCOME_UNKNOWN` | Action | "The system cannot yet confirm whether the action took effect." | Trigger read-only reconcile (operator) or wait; no retry control. |
| `NEEDS_OPERATOR` | Run / Action | "An operator must review the available evidence." | Authorized operator inspects and resolves with evidence. |
| `LIMIT_REACHED` | Run | "The run stopped at a configured limit." | Inspect actual usage and submit a new task if allowed. |
| `CANCELLED` | Run | "The run was cancelled; pending approvals were invalidated." | Inspect final state. |

In tables, use words for states such as `full`, `partial`, or `no capacity` only if the backend actually returns them. Numerical details include units, timestamp, data window, and sample size. Do not show success percentages for an empty or undersized evaluation set.

## 6. Design system requirements

All pages use the exact shared tokens in [`DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md): near-white reading surfaces, ink text, specified electric-blue action color, dark field treatment, Host Grotesk headings, Instrument Sans interface/body text, 24px base grid gap, 12px panel radius, 1px hairline, and 160ms `ease-out` interaction motion.

Do not add feature-local Button/Card/Input systems, substitute arbitrary theme colors, or use stock photography. Use the shared component set and real diagrams. A compact static illustration on the overview may show agent → policy → approval → tool → audit; adjacent text explains it and decorative connections are hidden from assistive technology.

## 7. Accessibility and responsive behavior

- Every action is keyboard reachable in logical order with a visible focus outline.
- Buttons and touch controls target at least 44px; icon-only controls have accessible names.
- Form fields have visible labels and programmatically associated help/error text.
- Error summaries use `role="alert"`; non-urgent saved/loading updates use `role="status"`.
- Status is conveyed through text/icon as well as any semantic styling.
- Respect `prefers-reduced-motion`; do not use entrance sequences, animated diagrams, or infinite motion.
- Text remains selectable and supports 200% zoom/reflow.
- At 1050px tighten layout gaps; at 760px stack content and replace sidebar with an accessible drawer; at 480px simplify tables/cards without losing required actions; avoid horizontal overflow at 320px.
- Test reading order, focus, drawer operation, and approval controls without a pointer.

## 8. UI/UX acceptance checks

- A pending action is not presented as completed or authorized for execution.
- Approvers see the exact target and material arguments before deciding.
- The UI cannot substitute action payload, requester identity, or policy decision.
- Modified/expired approval explains why it is no longer valid.
- An unknown tool outcome does not invite a new write attempt before reconciliation.
- Overview counts and evaluation measures come from actual backend responses with a timestamp/window.
- Loading, empty, error, stale, degraded, and ready states have useful content and recovery navigation.
- At 1440, 1050, 760, 480, 375, and 320px, content remains readable and all essential actions are available.

