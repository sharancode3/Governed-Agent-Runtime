# Phase 0 Prompt — Contract and API Readiness

Use this after **00-project-context.md**. Inspect the current repository first. This phase establishes the actual first-release screen scope and implements the one required backend read contract; it does not create frontend pages.

## Objective

Make the UI plan truthful against implemented FastAPI routes and response schemas. The P0 UI specification requires run list/detail and approval list/detail. The backend currently has no run collection endpoint, so a run-list screen cannot be implemented correctly yet.

## Read and inspect

- **AGENTS.md**, **docs/README.md**, **docs/PRD.md**, **docs/TRD.md**.
- **docs/ui-ux/UI_UX_SPEC.md** and **docs/ui-ux/DESIGN_SYSTEM.md**.
- **docs/backend/API_AND_DATA_CONTRACTS.md**, **docs/backend/BACKEND_SPEC.md**, **docs/workflows/WORKFLOWS.md**.
- **docs/quality/SECURITY_AND_EVALUATION.md**, especially ownership, profile, idempotency, and recovery cases.
- Actual route/schema/service/repository files: **app/api/runs.py**, **app/api/schemas.py**, **app/application/run_service.py**, **app/domain/ports.py**, **app/persistence/repository.py**, **app/persistence/db.py**, **app/main.py**, and the run API tests.
- Generated OpenAPI schema and current CORS/auth behavior.

## Required decisions and changes

1. Confirm the first UI route set:
   - P0: run list/detail and approvals list/detail.
   - Selected P1: agent profile catalog/version lifecycle, recovery actions/manual resolution, and operational scorecard.
   - Defer policy-catalog and evaluation-report pages because there are no corresponding read APIs. The evaluation CLI remains the prototype's evaluation surface.
   - Defer an aggregate overview until the backend returns real summary data; **/** may redirect to **/runs**.
2. Add a read-only **GET /v1/runs** collection endpoint required by the run list. Use the existing run store and service boundaries. Define a stable paginated response and safe filters based on the UI spec, such as run state, profile, and time window. A requester filter may be available to an authorized operator but must never widen caller scope. Restrict records through the same principal/tenant/operator rules as single-run reads. Avoid leaking another requester's task, IDs, counts, or metadata. Do not create a global unscoped list.
3. Specify stable ordering, pagination limits, validation, empty results, invalid filters, and authorization errors. Choose cursor pagination if it fits existing repository conventions; do not expose unbounded queries.
4. Update the API contract document, route/schema tests, and any affected API documentation. Do not silently change run state semantics or loosen access rules.
5. Decide local browser/API origin handling. Prefer a Vite proxy during development. If backend CORS changes are required for the selected demo deployment, allow only explicit configured origins and headers; never use wildcard origins with credentials.
6. Confirm the demo identity boundary and document that the local fixture is not real authentication. No production login or identity storage is part of this phase.

## Method and concepts

Use contract-first development: the FastAPI schema and API contract define what the UI can consume. Apply least privilege and tenant scoping to list behavior. The pipeline architecture's evidence path means list summaries must be safe and minimized. Use τ-bench's target-state evaluation principle for the test oracle, not generated summary text.

Research references: **docs/RESEARCH_BASIS.md** and its τ-bench, ASB, OWASP, and NIST entries. Research motivates evaluation and threat modeling; it does not establish that an endpoint is secure without tests.

## Acceptance gate

- The run list endpoint exists, is bounded/paginated, has deterministic ordering, and respects requester/operator access.
- Tests prove own-run visibility, cross-principal/tenant denial, filter behavior, pagination behavior, and no unbounded query.
- OpenAPI reflects the contract, and docs no longer promise frontend data that has no API.
- No UI package or page is created in this phase.
- Report unresolved policy/evaluation/overview API gaps as deferred, not implemented.

