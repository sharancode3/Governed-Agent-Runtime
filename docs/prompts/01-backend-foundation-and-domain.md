# Phase 1 Prompt — Backend Foundation and Domain

Copy this prompt after the pre-start context prompt has been reviewed. Implement this phase only.

---

Implement **Phase 1: Backend Foundation and Domain** for GAR. This phase creates the minimal maintainable backend foundation and explicit domain model on which later security controls depend. It does not build the UI, registry, OPA integration, database repositories, real model integration, or later-phase workflows.

## Why this phase exists

Security and recovery behavior must be expressed as backend state and contracts, not prompt text or frontend conventions. The implementation guide puts explicit domain states before a real model provider. Keep infrastructure thin and domain behavior testable without network services.

## Required source reading

`AGENTS.md`; `docs/PRD.md`; `docs/TRD.md`; `docs/architecture/SYSTEM_ARCHITECTURE.md`; `docs/backend/BACKEND_SPEC.md`; `docs/backend/API_AND_DATA_CONTRACTS.md`; `docs/CODING_AGENT_GUIDE.md`.

## In scope

1. Inspect actual repository state and preserve unrelated user work. Initialize the Python backend project using the documented FastAPI/Pydantic direction and a conventional, understandable package layout. Pin compatible dependencies with the repository's supported lock mechanism; do not use floating versions.
2. Add validated configuration handling with safe defaults for local development, explicit environment-based secrets, and no committed credentials. Keep provider/database/OPA settings configurable without importing provider SDK types into domain code.
3. Establish domain types and pure transition rules for `Run`, `Action`, `Approval`, and authorization/execution references. Use the state vocabulary and transition constraints from the API/backend/workflow documents. Model terminal, waiting, denied, failed, cancelled, budget-limited, and uncertain outcomes distinctly; do not collapse `OUTCOME_UNKNOWN` into failure.
4. Define typed interfaces/ports for persistence, profile resolution, policy, model, and tools where needed to preserve dependency direction. Domain modules must not import FastAPI, OPA transport models, database ORM models, or provider SDK classes.
5. Add a small application bootstrap and a health/liveness endpoint that accurately reports only what is implemented. Dependency readiness may be wired in the phase that introduces those services; do not return “ready” by pretending unavailable dependencies passed.
6. Establish test/lint/type-check configuration only to the extent it is used by this backend repository. Keep the initial checks fast and reproducible.

## Concepts and method

Use typed contracts, explicit state machines, dependency inversion at external boundaries, and small application services. Prefer exhaustive transition validation over scattered status assignments. Configuration and schemas should reject invalid/ambiguous security-sensitive values. Keep this phase deterministic and model-free.

## Exit gate

- A clean environment can install the pinned backend dependencies and start the service using documented commands.
- Domain transition rules accept valid transitions and reject invalid transitions, including attempts to execute a denied/cancelled/unknown action as if it were approved.
- Domain imports stay independent from HTTP, database, OPA, and model provider implementations.
- Configuration validation fails safely for missing/invalid required settings without exposing secrets.
- Relevant unit and static checks run and their exact results are reported.
- No frontend code, fake business behavior, or later-phase feature stubs have been added.

## Required loop and report

Follow all eight steps in `00-project-context.md`. Map the transitions to the current contracts before coding; if the contracts conflict, stop and report rather than inventing a new state vocabulary. Implement this phase completely, run relevant checks, review domain transitions adversarially, correct and rerun, then stop. Report changed files, start/install/check commands, actual check output, contract decisions, and whether Phase 2 is unblocked. Do not start Phase 2.

---

End of Phase 1 prompt.
