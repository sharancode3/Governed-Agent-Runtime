# Phase 7 Prompt — Playwright End-to-End Tests

Use this after unit and API integration tests pass. Build browser-level acceptance evidence for the complete local prototype.

## Read and inspect

Read **docs/ui-ux/UI_UX_SPEC.md**, **docs/ui-ux/DESIGN_SYSTEM.md**, **docs/workflows/WORKFLOWS.md**, **docs/quality/SECURITY_AND_EVALUATION.md**, **docs/architecture/SYSTEM_ARCHITECTURE.md**, and current scripts/Compose environment.

## Configure Playwright

- Pin Playwright and browser versions through the package lock/configuration.
- Use a deterministic scripted backend and synthetic seed data by default. Keep credentials out of test code and browser fixtures.
- Start API, PostgreSQL, OPA, and Vite/web server through a documented test harness or existing Compose services.
- Use only a disposable test database because integration setup may truncate application tables.
- Model requester, approver, and operator personas only through the explicitly local-demo identity fixture. Make test setup visible and never imply production login.
- Capture browser console/network failures and useful traces on failed tests without saving secrets or sensitive task contents.

## End-to-end scenarios

1. Requester opens the app, selects an available profile, creates a task, and follows its run timeline to an honest final state.
2. Requester/agent encounters a sensitive action; the UI shows waiting for review without claiming execution.
3. Approver opens the queue, inspects exact action details, decides once, and sees the backend's later execution/revalidation result.
4. A forbidden/capability-denied path shows a denial with no unauthorized side effect.
5. Operator inspects an ambiguous outcome, reconciles it, and completes manual resolution only with evidence and reason where required.
6. Operator reviews profile version/activation evidence and the operational scorecard's actual sample disclosures.
7. Unauthorized persona cannot perform direct admin/approval operations even if a control is invoked by script.

Use final backend state and audit/event evidence as the oracle, not just visible text. Do not assert Gemini network behavior in this stage; a mock provider contract is covered elsewhere, and the deterministic scripted path keeps E2E repeatable.

## Research concepts

τ-bench's state-based evaluation and repeated-attempt reporting motivate observable outcome assertions. ASB/OWASP motivate adversarial authorization cases. Do not generalize a handful of browser tests into a universal safety claim.

## Acceptance gate

- Critical requester, approver, and operator journeys pass against the real local stack.
- At least one denial and one recovery path prove no prohibited side effect.
- Tests are repeatable from documented setup and clean only their disposable data.
- Failure artifacts are useful and redacted.
- Report browser, environment, seed/model configuration, results, and flakiness.

