# Phase 10 — Final Verification and Demo Freeze

## Goal

Produce one clean, reproducible submission demonstration and evidence bundle that maps directly to the Case 1 rubric while stating exactly what is implemented, simulated, measured, and still absent.

## Prompt for the coding agent

Treat this as the final release gate for the prototype. Read the official case PDF/rubric, current canonical specs, all phase reports, current git status, and reproducibility instructions. Do not implement new features during this phase. If a release-blocking defect is found, report it and return to the relevant phase prompt; do not hide it with a demo workaround.

### Freeze and verify

1. Start from a clean checkout/environment using pinned dependencies and the documented setup. Confirm migrations, services, health checks, and seed/import steps.
2. Run the complete relevant backend, policy, integration, scenario, frontend, Playwright, accessibility, security/fault, evaluation, and capacity checks. Report exact commands, counts, failures, skips, and environment; never infer a pass from existing test files.
3. Freeze the build/configuration, policy, profile, dataset, evaluation grader, pricing catalog, and synthetic fleet generator versions used for evidence.
4. Execute one coherent demo scenario: show a diverse synthetic fleet and a high-impact agent's provenance/risk rationale; run a representative governed task; show its exact policy/approval path and final state; surface one evaluation result with sample/threshold/limitations; inject one dependency or quality incident; demonstrate safe containment and recovery; finish with usage/cost evidence or an explicit unknown-price state.
5. Generate a Sample Agent Assessment Report and a rubric traceability matrix. Map every claim to a screen, API record, test/evaluation result, or architecture decision. Mark unsupported or planned items clearly.
6. Document a short demo runbook, reset/reseed behavior, expected outputs, known failure recovery, and a fallback plan if an optional external model is unavailable.
7. Check for secrets, personal data, real business records, unsupported safety claims, fabricated savings/agent counts, and unredacted screenshots/logs. Remove unsafe artifacts from the evidence bundle.

### Exit gate and report

The demo starts from documented steps and produces the same synthetic evidence on repeat. Critical checks are green or explicitly block release. The submission narrative distinguishes synthetic scale testing from live integrations and empirical results from design targets. Report remaining gaps and do not call the result production-ready or universally safe. Stop.
