# Stage 00 Prompt — Read-Only Brief, Code, and Evidence Audit

Paste the shared context, then this prompt. **Do not change application code or documentation in this stage.** The output is the evidence-based scope gate for all following work.

## Objective

Establish the actual current state of the PS1 prototype against the official Case 1 PDF, current source tree, test code, generated reports, and documentation. Identify what is implemented, synthetic, optional, absent, stale, untested, or contradicted. Do not accept an agent's prior “phase done” message as proof.

## Procedure loop

1. Record current `git rev-parse HEAD`, branch, `git status --short`, and the existing changed-file list. Do not alter the worktree. Flag any generated output that may be stale.
2. Read the official Case 1 statement, evaluation rubric, minimum/required capabilities, deliverables, and design constraints directly from the PDF. Produce page/section references for each extracted requirement. Separate explicit requirements from examples and recommendations.
3. Trace every relevant claim in `docs/PRD.md`, architecture/pipeline docs, `docs/quality/*`, and the previous implementation prompt pack to source code, API routes, migrations, tests, and a reproducible command. Mark a claim `verified by source`, `verified by test artifact`, `reported only`, `stale`, or `not found`.
4. Inspect at least these areas: model provider/configuration and adapter wiring; evaluation scenario selection and grader implementation; report generation; risk rubric and inventory schema; incident/breaker/fallback/recovery logic; telemetry redaction; usage/cost tracking; capacity measurement; APIs and existing tests.
5. Reproduce only inexpensive, non-destructive read-only checks already available in the environment. Do not start services, download models, mutate a database, run migrations, run the complete suite, or reset containers. Record unavailable checks as `NOT RUN` with the reason.
6. Map findings to the official rubric. Give each gap a severity (`blocker`, `high`, `medium`, `low`), a specific source location, why it weakens the prototype or score evidence, and the smallest corrective action. Distinguish product gaps from evidence/documentation gaps.
7. Build a dependency-ordered stage plan and identify changes that should **not** be made because they are already implemented, out of scope, duplicative, or unsupported by the brief.

## Required checks to confirm

- Does the current reference grader actually evaluate semantic groundedness/relevance, or does it assign values from state? Are the output labels defensible?
- Do suite names, selected IDs, numerator, denominator, confidence interval, and report claims agree? Enumerate deterministic scenario IDs, identify the separate `S21` repeat result, and check the actual `S25` inclusion setting for that run.
- Does written risk metadata match the actual formula and persistence schema? Is guardrail posture represented with evidence/provenance or only asserted in prose?
- Do system and pipeline diagrams depict the existing UI, command-center modules, data stores, model provider, OPA, synthetic tools, and actual trust boundaries? Are implemented/simulated/planned labels current?
- Is the model adapter selectable for Ollama? Is the local server reachable? Which installed model/version is actually available? Do not start or download anything to answer this.
- What do the existing resilience tests prove end to end, and which outage/failure cases are only described?
- What does the capacity report actually measure (dataset size, concurrency, repeats, hardware, database)? Is p95 meaningful at the reported sample count?
- Does a release/evidence report identify the exact source snapshot that generated it?

## Output

Return a concise but complete audit in the agent response; do not create a competing product specification. Include:

1. A rubric table with requirement → implementation location → evidence artifact/test → state → gap.
2. A ranked blocker/high/medium/low findings list with line/file references.
3. An “already implemented—do not rebuild” list.
4. A dependency-ordered scope recommendation for Stages 01–10.
5. A test and service availability ledger; specifically report whether Ollama and its model inventory were actually reachable.
6. Any conflicts between the PDF, `AGENTS.md`, and existing docs. Stop if the official brief contradicts a safety assumption.

## Exit gate

Stage 00 is complete only when each proposed implementation task is justified by a current source-backed gap and the agent has not changed files. Stop and wait for the user to approve the next stage. If no meaningful gap remains in an area, recommend skipping its implementation stage rather than inventing work.
