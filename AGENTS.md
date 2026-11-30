# Coding Agent Instructions

Read [the documentation index](docs/README.md) before making implementation changes. This repository implements the P0 backend and selected Phase 10 P1 operations extensions (`profile lifecycle API`, `operational scorecard`, `recovery inspection & manual resolution`) against synthetic PostgreSQL/OPA workloads, plus the thin React/TypeScript frontend under `web/` (`/runs`, `/runs/:runId`, `/approvals`, `/approvals/:approvalId`, `/agents`, `/agents/:profileId`, `/recovery`, `/actions/:actionId`, `/operations/scorecard`) and its Vitest/OpenAPI/Playwright/axe-core test suites; additional P1 extensions (`elapsed-time/token/cost budgets`, `dependency circuit breaker`), P2 analytics (`PR-F18`), and deferred UI pages (`/overview`, `/policies`, `/evaluation`) remain unimplemented target specifications. Never describe proposed, unverified, or out-of-scope behavior as implemented or proven.

## Required reading order

1. `docs/README.md` and `docs/PRD.md`
2. `docs/TRD.md` and `docs/architecture/SYSTEM_ARCHITECTURE.md`
3. `docs/backend/BACKEND_SPEC.md` and `docs/backend/API_AND_DATA_CONTRACTS.md`
4. `docs/workflows/WORKFLOWS.md` and `docs/quality/SECURITY_AND_EVALUATION.md`
5. `docs/architecture/PIPELINE_ARCHITECTURE.md`
6. `docs/ui-ux/DESIGN_SYSTEM.md` and `docs/ui-ux/UI_UX_SPEC.md` when interface work is reached

## Non-negotiable implementation invariants

- Model output is untrusted; it cannot assign principal, role, tenant, or capability.
- Every tool invocation goes through schema validation, an independent registered-agent capability check, the policy enforcement point, and an allowlisted adapter.
- Run creation resolves a caller's profile selector against the active, authorized registry and pins that immutable profile version; model output cannot select or switch profiles.
- A capability mismatch is an audited `DENY` from `AGENT_REGISTRY` with reason `CAPABILITY_NOT_REGISTERED`; it skips OPA and tool dispatch.
- Positive configured P0 model-turn and action-proposal budgets are checked before work; invalid proposals count toward the proposal limit.
- OPA errors, missing results, malformed decisions, and unsupported obligations do not authorize protected actions.
- Human approval is bound to the exact action and revalidated before dispatch.
- Writes use idempotency where supported. An uncertain external result is reconciled before retry.
- No real payment, employee, or production integration is part of the initial prototype.
- Use deterministic scenario tests for authorization and final state; use a real model for representative behavior and report repeat counts.
- Do not claim universal safety or proof from a finite test set.

## Change discipline

- Implement the P0 slice before P1/P2 items. Preserve backend correctness as the first milestone; defer polished UI work until core contracts and evidence work.
- Keep provider SDK details behind adapters and pin dependency/container versions.
- When a requirement, state, route, policy outcome, or failure semantic changes, update every affected document and its evaluation case in the same change.
- If the official event brief conflicts with these assumptions, stop and revise the relevant specifications before coding the conflict.
- Keep synthetic data and secrets out of committed logs, fixtures, and screenshots.
- When UI work begins, follow `docs/ui-ux/DESIGN_SYSTEM.md` exactly for tokens, type, shared components, accessibility, and responsive behavior; use `docs/ui-ux/UI_UX_SPEC.md` for PS1-specific routes and states. Do not import LearnNova student flows.
- Report what was implemented, which documented invariants are not yet met, and what was actually verified.

