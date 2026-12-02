# Phase 06 — Command-Center UI

## Goal

Extend the existing thin React/TypeScript workspace into a clear demonstration surface for the verified backend capabilities. The backend remains the source of truth; no screen may imply data or controls that do not exist.

## Prompt for the coding agent

Begin this phase only after Phases 01–05 contracts and backend gates are accepted. Read AGENTS.md, docs/ui-ux/DESIGN_SYSTEM.md, docs/ui-ux/UI_UX_SPEC.md, current routes/components, OpenAPI types, and Phase 01–05 reports. Preserve the user-selected design system exactly.

### Build

Extend the existing app rather than replacing it. Implement only the agreed views, likely:

- Fleet inventory list with filters, provenance, management state, risk tier, and honest unknown/stale states.
- Agent assessment/detail view showing risk rationale, evaluation history, evidence coverage, incidents, usage/cost availability, and next action.
- Evaluation view with dataset/model/policy version, metric definition, thresholds, sample count, time window, human-review status, and limitations.
- Incident queue/detail with timeline, evidence, authorized triage and safe containment actions.
- Role-oriented overview for executive, risk, platform, and developer needs, using backend-backed summaries and permissions.
- Policy/approval visibility only if its read API exposes safe, auditable decisions; do not add a client-side policy engine.

Keep the existing run, approval, profile, recovery, and scorecard workflows intact. Use the shared design tokens/components, accessible keyboard operation, responsive behavior, loading/empty/stale/degraded/error states, and text-plus-icon status. Never fabricate risk, success, cost, incident counts, or agent totals. Clearly label synthetic fleet data.

### Acceptance gate

- Every displayed measure maps to a typed API field and states source/window/sample size or unknown.
- UI permissions are backed by server authorization; hiding a control is not access control.
- No route enables unsupported or unsafe state transitions.
- Existing workflows stay usable; all newly added views follow the chosen design system and responsive/accessibility contract.
- API errors and degraded telemetry are represented truthfully.

### Work loop and report

Inspect → map route/data requirements → build shared typed API integration → implement one view at a time → run unit/API/E2E/accessibility checks → inspect all loading/error/empty/unauthorized states and responsive widths → correct and re-run. Update UI spec and route map. Report screenshots only if safe and synthetic. Stop.
