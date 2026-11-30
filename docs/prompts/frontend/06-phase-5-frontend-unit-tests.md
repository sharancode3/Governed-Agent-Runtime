# Phase 5 Prompt — Frontend Unit and Component Tests

Use this after Phases 1–4 are implemented. This is the first dedicated frontend test stage. Do not change backend contracts to make a UI test pass.

## Read and inspect

Read **docs/ui-ux/UI_UX_SPEC.md**, **docs/ui-ux/DESIGN_SYSTEM.md**, current frontend source, API client, route guards, and existing test tooling.

## Build test coverage

Use Vitest and React Testing Library unless the workspace already established an equivalent. Add MSW only where it simplifies controlled UI responses. Test:

- Shared state/status rendering for every backend state used by the UI; text and icon must communicate meaning without color.
- API client serialization, error mapping, correlation IDs, authorization errors, and idempotency key reuse for the same submission.
- Run list filters/pagination, loading/empty/stale/error states, polling stop behavior, and no automatic resubmission.
- Approval review content, expiry/conflict outcomes, disabled duplicate decision submission, and “approved is not executed” wording.
- Operator role visibility, profile lifecycle confirmation/rejection states, no blind recovery retry, evidence/reason validation, and scorecard null/small-sample disclosure.
- Accessible labels, error associations, status announcements, and mobile drawer focus behavior.
- Untrusted model/task/action strings are rendered as text, never executable HTML.

Avoid snapshots that encode large incidental markup. Prefer behavior and accessibility assertions. Use deterministic fixtures with clearly synthetic data.

## Research and method

The test design follows the UI spec's state contract and the security plan's authorization/recovery invariants. Paper results are not component-test assertions. ASB/OWASP motivate hostile-string and trust-boundary tests; they do not certify the renderer.

## Acceptance gate

- Tests are deterministic and run offline.
- Critical state and action semantics have explicit assertions.
- Tests fail when pending/unknown states are presented as completed or when a client action bypasses the API.
- Report test totals and any uncovered UI behaviors.

