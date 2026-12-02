# Stage 08 Prompt — Full Contract, Database, OPA, and Regression Verification

Paste the shared context and Stages 00–07 results before this prompt. This is the integrated verification stage; fix only defects exposed by the evidence.

## Goal

Verify the repository as one working system, including API/data contracts and all earlier stage changes. Establish which tests actually ran in a realistic development environment and preserve clear results for anything blocked by infrastructure.

## Verification ladder

Run in the repository's documented environment and in dependency order:

1. Formatting, lint, static/type checks, import/config checks, OpenAPI/API schema checks.
2. OPA/Rego policy tests and fail-closed policy integration cases.
3. Focused unit tests for evaluation metrics, risk/posture, Ollama adapter fakes, breaker/fallback/recovery, privacy/redaction.
4. PostgreSQL migration tests from a clean supported schema and from the previous supported schema; repository/service/API integration tests; transaction/concurrency/idempotency tests.
5. Deterministic scenario suite and red-team suite against real OPA plus synthetic tools, with final-state checks.
6. Frontend API-contract/type/lint/unit tests only where backend schema changes can affect it; a route smoke test if the environment supports it. Do not spend this stage redesigning the UI.
7. Opt-in Ollama smoke and model experiment only if a running local model is available. Keep these separate from ordinary CI.
8. Full documented backend/browser suite in the project environment if available.

## Loop

1. Inspect documented setup, required services and exact existing test markers. Record environment/version information and worktree baseline.
2. Run each applicable check; preserve stdout/exit code and count. Mark pass/fail/skip/not-run with reason. Do not rerun forever on infrastructure restrictions.
3. For each code failure, reproduce the narrow test, inspect the underlying defect, fix minimally, then rerun its focused test and all directly affected contract tests.
4. If migration/API semantics change, regenerate OpenAPI, inspect the diff, run compatibility tests, and update examples/consumers.
5. Run the complete supported suite once after focused fixes. Capture final results without silently omitting flaky or failed tests.
6. Review logs/artifacts for secrets or raw synthetic user data; redact before committing/storing.
7. Repeat the review if any mismatch exists between the implementation, docs, expected response schema, migration, and frontend client.

## Acceptance gates

- Every mandatory deterministic invariant has at least one test with a meaningful state/dispatch oracle.
- Fresh-install and supported-upgrade migrations pass, if a migration was introduced.
- OpenAPI and client contracts agree; prior clients are not broken without explicit versioning.
- Tests unavailable due Docker/OPA/network/model are clearly `NOT RUN`, never counted green.
- Final report gives exact commands, counts, duration if available, platform/service versions, skips, and failures.
- No unrelated working-tree changes are modified or discarded.
