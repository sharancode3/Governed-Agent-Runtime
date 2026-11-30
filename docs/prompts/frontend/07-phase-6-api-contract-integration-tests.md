# Phase 6 Prompt — API Contract and Integration Tests

Use this after frontend unit/component tests pass. Verify that the web client and backend agree on the real contract and that authorization behavior is enforced server-side.

## Read and inspect

Read **docs/backend/API_AND_DATA_CONTRACTS.md**, **docs/backend/BACKEND_SPEC.md**, **docs/workflows/WORKFLOWS.md**, **docs/quality/SECURITY_AND_EVALUATION.md**, generated FastAPI OpenAPI, frontend API modules, route handlers, and backend API tests.

## Test approach

- Validate frontend request/response types against the actual OpenAPI document. Regenerate types or fail clearly when the schema changes.
- Run focused API integration tests against the real FastAPI app and, where required, real OPA/PostgreSQL using a dedicated disposable database.
- Test run creation/list/detail/event scoping, filters, pagination, idempotency, and unauthorized cross-user/tenant access.
- Test approval list/detail/decision, expired/conflicting decision behavior, and the fact that decision acceptance does not imply tool completion.
- Test profile catalog/version lifecycle access, recovery queue/reconcile/manual resolution permissions, and scorecard disclosures.
- Verify API errors map to meaningful UI states without exposing stack traces, SQL, credentials, or raw provider errors.
- Confirm the browser never supplies principal, role, tenant, policy decision, capability set, or action digest as authority.
- Use mock responses only for network failure and deterministic UI fault cases. Do not mock backend authorization behavior when claiming integration coverage.

Database safety is mandatory: existing integration fixtures can reset/truncate application tables. Use only a database confirmed disposable for tests. Do not use a personal, shared, or production database.

## Research and method

Use contract testing and threat-based cases from **SECURITY_AND_EVALUATION.md**. The τ-bench principle is to compare actual resulting state; the frontend's displayed success text is not the oracle. NIST and OWASP entries frame risk cases, not guarantees.

## Acceptance gate

- OpenAPI/client types and documentation agree.
- All critical UI operations have at least one permitted and one forbidden/error integration case.
- The backend enforces permissions when requests are sent directly, without UI guards.
- State and side-effect assertions use backend/database outcomes where appropriate.
- Report exact services, test database identifier class (disposable only; no credentials), commands, pass/fail/skip counts, and unverified cases.

