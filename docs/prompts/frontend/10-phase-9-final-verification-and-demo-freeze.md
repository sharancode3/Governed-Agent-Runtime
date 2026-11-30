# Phase 9 Prompt — Final Verification and Demo Freeze

Use this only after Phases 0–8 pass. Perform the final integrated acceptance check, fix any release-blocking defect within the agreed scope, rerun the affected gates, and prepare the prototype for a repeatable demonstration.

## Read and inspect

Read **AGENTS.md**, **docs/README.md**, **docs/PRD.md**, **docs/TRD.md**, **docs/architecture/SYSTEM_ARCHITECTURE.md**, **docs/architecture/PIPELINE_ARCHITECTURE.md**, **docs/backend/API_AND_DATA_CONTRACTS.md**, **docs/workflows/WORKFLOWS.md**, **docs/quality/SECURITY_AND_EVALUATION.md**, **docs/RESEARCH_BASIS.md**, and both UI/UX documents. Compare the final UI routes, API schemas, setup instructions, and demo claims against current code.

## Final verification sequence

1. Start from a clean checkout/worktree or a clearly recorded clean state. Preserve unrelated user changes.
2. Install backend and web dependencies only from lockfiles.
3. Validate configuration/Compose and start the documented API, PostgreSQL, OPA, and web services.
4. Apply migrations and seed synthetic data. Use the reset command only when the target database is explicitly disposable.
5. Check live/readiness endpoints and the browser/API connection.
6. Run backend formatting, lint, type checks, policy tests, focused unit tests, database/OPA integration tests, and the evaluation CLI. Run web lint, type checks, unit/component tests, contract/integration tests, Playwright E2E, accessibility checks, and production build.
7. Rehearse the exact demo path: profile distinction, requester run, policy/capability outcome, human approval, audit timeline, and operator recovery/profile/scorecard evidence as configured.
8. Inspect browser console, service logs, screenshots, and exported artifacts for credentials, provider secrets, raw prompt data, or personal data.
9. Confirm every shown count, state, metric, policy/model/build version, and evaluation claim comes from actual responses and is labeled with scope/sample/time where applicable.
10. Compare against the official challenge brief and judging rubric if supplied. If the brief is still unavailable, keep that limitation explicit and do not claim rubric coverage or a guaranteed win.

Live Gemini calls are optional for this local prototype. The default scripted path should provide the repeatable demo. If choosing to demonstrate live Gemini, verify it separately with an explicitly configured credential and no credential in frontend bundles, logs, or screenshots.

## Research and claim discipline

Use **docs/RESEARCH_BASIS.md** to audit claims. τ-bench supports state-based/repeated evaluation concepts; ASB/OWASP inform adversarial tests; NIST AI 600-1 is risk-management guidance. GaaS and GAAT retain their documented maturity caveats. Do not claim certification, universal safety, or statistical significance from this prototype's finite scenarios.

## Final completion gate

- A fresh setup and demo are repeatable using documented commands.
- All required frontend and backend checks pass, or each unrun check is clearly marked unverified with its reason.
- The API/UI states, trust boundaries, and operator actions match documentation.
- No known critical issue permits cross-scope data display, approval confusion, unauthorized action, blind retry, fake metrics, or secret exposure.
- A concise evidence bundle identifies build, model mode, scenario/test counts, service versions, and known limitations.
- Update **README.md**, relevant docs, and prompt-pack indexes to reflect what is actually implemented. Stop after reporting readiness; do not add new product scope.

## Final report format

Give: implemented scope; exact start/stop/demo commands; service and model mode; test commands with pass/fail/skip totals; evidence/screenshots location; verified acceptance criteria; known gaps; and whether the prototype is demo-ready under the tested configuration. Do not say “everything is verified” if any required gate did not run.

