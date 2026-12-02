# Stage 06 Prompt — Current Architecture and Integration Evidence

Paste the shared context and Stage 00–05 findings before this prompt. This is primarily a documentation/diagram stage; change code only if the audit identifies a small missing contract needed to make an existing integration truthful.

## Goal

Replace stale architecture claims with a professional, accurate description of the current system and its trust boundaries. Make it easy for judges and engineers to see the whole lifecycle from fleet metadata to enforcement, evaluation, incident action, and evidence.

## Required views

Create or reconcile diagrams as editable Mermaid sources in repository docs (no ASCII diagrams):

1. **System context/container:** React workspace, FastAPI API/application services, PostgreSQL, OPA, model-provider adapters (scripted, Gemini, Ollama only if implemented), synthetic allowlisted business tools, telemetry/evaluation, operators/approvers, and external trust boundaries.
2. **Runtime enforcement sequence:** request identity/profile pinning → bounded model proposal → schema validation → capability registry → OPA PEP → optional exact-action approval → allowlisted tool → durable result/unknown recovery → telemetry/evaluation.
3. **Assurance/data pipeline:** offline deterministic evaluation vs. sampled online evaluation; advisory model grader; human review; remediation/incident loop; telemetry and report lineage.
4. **Failure/recovery sequence:** OPA/model/tool failure, breaker/fallback, unknown write reconciliation, and manual resolution. Show fail-closed paths.

If the repo has a supported Mermaid renderer, render diagrams to SVG/PNG and visually inspect them. If not, keep syntactically valid Mermaid and do not claim rendered verification. Do not create a hand-coded SVG with incorrect flow. Avoid duplicated diagrams that drift; identify one source of truth per view.

## Integration matrix

For each dependency/interface record: purpose, code adapter/module, protocol/contract, data exchanged, trust boundary, state (`IMPLEMENTED_LOCAL`, `SYNTHETIC`, `OPTIONAL_LIVE`, `PLANNED`, `ABSENT`), test evidence, security/failure semantics, and explicit limitations. Include identity/authentication, model provider, OPA, database, tool adapters, telemetry, evaluation/human review, frontend API, and container/local orchestration.

## Loop

1. Inspect imports, dependency wiring, routes, environment variables, Docker/compose, migrations, UI API client and tests. Do not infer a connection from a package being installed.
2. Cross-check each node and arrow against code and evidence. Mark a connector live only if a real connection was exercised; otherwise label it synthetic/optional/untested.
3. Reconcile status headers, names, version numbers, scope, and labels in `SYSTEM_ARCHITECTURE.md`, `PIPELINE_ARCHITECTURE.md`, `TRD.md`, backend/API docs, PRD, runbook, image/diagram sources, and docs index. Remove stale “planned” labels only when source proves implementation; retain `planned` for absent behavior.
4. Add a requirement-to-component-to-evidence table keyed to official PDF sections and rubric dimensions. Cite research only for the concept it supports; do not say a paper validates GAR.
5. Validate Mermaid syntax/renderability, links, component names, and arrows against current code. Ask a second reviewer/agent only if the user or repository workflow authorizes that; otherwise conduct a separate self-review pass.
6. Reconcile every diagram label against the integration matrix and current source. Repeat until no stale status or ambiguous trust boundary remains.

## Acceptance gates

- Diagrams cover the whole backend lifecycle, not only UI boxes or model calls.
- Model output is visually outside the trusted authorization boundary.
- Actual vs. simulated vs. optional vs. planned interfaces are unambiguous.
- No architecture image says “500 integrated agents” when only a 500-row synthetic catalog exists.
- Every rubric-facing architecture claim links to a code path and evidence artifact or is explicitly marked as a target.
