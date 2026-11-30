# Phase 1 Prompt — Frontend Foundation

Use this after Phase 0 has passed. Build only the shared frontend foundation; do not implement the requester, approval, or operator business flows yet.

## Read and inspect

Read the shared project context and source-of-truth documents listed there. Inspect the Phase 0 API contract, backend OpenAPI schema, current Node/package-manager availability, repository ignore rules, and all current user changes before adding files.

## Build

1. Create **web/** as the React + TypeScript + Vite workspace required by **docs/TRD.md**. Enable strict TypeScript. Choose one package manager, pin dependencies in its lockfile, and document the required Node version.
2. Add a small typed API layer with one base URL setting and consistent typed success/error handling. Generate request/response types from OpenAPI if practical; otherwise keep types in one API module and add contract tests in Phase 6. Never use **any** to bypass schema uncertainty.
3. Set up a minimal route system for the agreed paths: **/runs**, **/runs/:runId**, **/approvals**, **/approvals/:approvalId**, **/agents**, **/agents/:profileId**, **/recovery**, and **/operations/scorecard**. **/** redirects to **/runs**. Unsupported policy/evaluation routes are not linked.
4. Create the shared shell: persistent desktop sidebar, accessible mobile drawer, page title/content region, focus handling, and shared navigation states.
5. Define design tokens once from **docs/ui-ux/DESIGN_SYSTEM.md**. Use its specified colors, typography, spacing, panel, border, motion, Lucide icon, responsive, and accessibility contracts. Self-host the specified fonts if the chosen package method supports it. Do not create local competing buttons, cards, or fields.
6. Add shared Button, TextField, Select, Panel, StatusNotice, EmptyState, DataTable, and Disclosure primitives only as needed. Implement reusable state messages for loading, empty, ready, stale, degraded, and error.
7. Add a clearly visible **Demo identity** control only when local synthetic-fixture mode is enabled. Source its allowed principals from the backend fixture contract. Send the selected fixture through the existing development identity mechanism, never as trusted request-body data. Hide or disable the switcher outside local demo mode.
8. Use a Vite development proxy for the API where appropriate. Do not put API keys, database credentials, or provider secrets in frontend environment variables or build output.

## Concepts and references

Use the design system as the visual authority, not paper-derived colors or invented product patterns. Apply semantic HTML, keyboard-first navigation, visible focus, reduced motion, truthful state vocabulary, and progressive states. NIST/OWASP entries in **docs/RESEARCH_BASIS.md** inform safe disclosure and trust boundaries; neither is a visual specification.

## Acceptance gate

- Fresh frontend install/build works from the lockfile.
- Strict type checking and linting are configured.
- Route shell, responsive navigation, shared tokens, and shared states exist.
- The browser has no direct model, OPA, database, or tool integration.
- No business flow is implemented yet; no mocked metrics or fake run history is shown.
- Report exact package choices and any reason they differ from **docs/TRD.md**.

