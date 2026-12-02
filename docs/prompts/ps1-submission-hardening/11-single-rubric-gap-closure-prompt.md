# Single Coding-Agent Prompt — PS1 Rubric Gap Closure

Copy everything in this document into the coding agent as one task. This is an execution prompt: inspect the current repository, implement evidence-backed fixes, verify them, and update the documentation. Do not return only another plan or claim completion from the earlier stage report.

## Role and objective

Act as the senior engineer and evaluation lead responsible for making the Governed Agent Runtime (GAR) prototype a credible, reproducible submission for IISc–Sonata Case 1, “Resilient and Governed AI Agent Platform.” The official brief and its rubric are the acceptance authority. Your objective is to close the verified gaps in architecture integration, evaluation design, report quality, and release evidence while preserving all existing security invariants.

The previous independent audit estimated 74/100 overall, with Architecture and Integration at 14/20, Evaluation Design at 14/20, and Communication and Evidence at 6/10. These are diagnostic estimates, not targets to manipulate. Improve the underlying system and evidence. Do not promise that any score guarantees selection or a win.

The prototype already contains substantial backend and command-center work. Do not rebuild completed features or add surface area just to make the project look larger. Focus first on connecting existing components into a verifiable end-to-end governance and assurance path, then make evaluation results and claims methodologically sound. UI redesign is out of scope; change UI code only when needed to keep an existing API contract or demonstrated flow correct.

## Source documents and authority

Read the repository’s `AGENTS.md` and follow its required reading order, beginning with `docs/README.md` and `docs/PRD.md`. Also read:

- `docs/TRD.md`
- `docs/architecture/SYSTEM_ARCHITECTURE.md`
- `docs/architecture/PIPELINE_ARCHITECTURE.md`
- `docs/backend/BACKEND_SPEC.md`
- `docs/backend/API_AND_DATA_CONTRACTS.md`
- `docs/workflows/WORKFLOWS.md`
- `docs/quality/SECURITY_AND_EVALUATION.md`
- `docs/quality/POST_IMPLEMENTATION_GAP_REVIEW.md`
- `docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md`
- `docs/quality/SAMPLE_AGENT_ASSESSMENT_REPORT.md`
- `docs/quality/LOCAL_MODEL_EVALUATION_REPORT.md`
- `docs/quality/CAPACITY_BENCHMARK_REPORT.md`
- `docs/RESEARCH_BASIS.md` and `docs/papers/PAPER_SUMMARIES.md`

Read the official Case 1 PDF at `C:\Users\tms10\Downloads\Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`, especially pages 1–3 and 7. If unavailable, stop requirement-dependent implementation and report that blocker; do not invent text from the brief. The PDF overrides older assumptions in repository documents. If a requirement conflicts with a safety invariant, stop and revise the affected specification before implementing the conflict.

Treat the code and tests as evidence of implementation. Treat previous stage summaries, reports, diagrams, and status labels as claims to verify, not proof. Preserve uncommitted user work. Never reset, clean, stash, overwrite unrelated files, or commit/push. Do not use real agents, production accounts, payment systems, employee data, cloud integrations, or secrets. Do not download a model or install a new dependency to make a gate pass. Use an already available local Ollama model only if it can be reached safely; otherwise report that portion as NOT RUN.

## Non-negotiable GAR invariants

Keep and test all invariants in `AGENTS.md`, including:

- Model output is untrusted and cannot set identity, role, tenant, permissions, or capability.
- Every tool dispatch is schema-validated, independently checked against the registered profile’s capabilities, evaluated by the policy enforcement point, and sent only through an allowlisted adapter.
- A run pins the caller-authorized active profile version. Model output cannot switch profiles.
- Capability mismatch is an audited `DENY` from `AGENT_REGISTRY` with reason `CAPABILITY_NOT_REGISTERED`; it skips OPA and dispatch.
- OPA errors, missing or malformed decisions, and unsupported obligations fail closed for protected actions.
- Approval binds to the exact action and is revalidated before dispatch.
- Writes use idempotency where supported; uncertain outcomes are reconciled before retry.
- Risk classification and guardrail-posture evidence do not grant runtime permission.
- Synthetic data remains synthetic. Never claim universal safety, compliance, production readiness, or proof from finite tests.

## Confirm the baseline before changing anything

1. Record the current branch, base commit, dirty state, changed/untracked-file inventory, and the exact versions of Python, Node, PostgreSQL, OPA, and any already-running Ollama model relevant to available checks. Do not expose secrets or full environment values.
2. Inspect the implementation, migrations, routes, schemas, tests, generated evidence, and diagrams relevant to each finding below. Verify whether each finding still exists before fixing it.
3. Reproduce safe, non-destructive baseline checks first. Use only a disposable test database for tests that migrate, truncate, seed, or reset data. Never kill or reconfigure a user’s already-running service just to make an environment-sensitive test pass.
4. Create a requirement-to-evidence ledger for every applicable Case 1 requirement: exact PDF page/requirement, current code path and contract, enforcement or measurement point, test/evidence artifact, and maturity label (`IMPLEMENTED_LOCAL`, `SIMULATED`, `PLANNED`, `NOT_MEASURED`, or `NOT_RUN`). Do not mark something implemented because a UI label, TODO, diagram, or report says so.

The prior audit reported the following outcomes; re-check them against the present worktree before relying on them: Ruff and MyPy passed; OPA tests passed 10/10; selected focused tests passed; the policy/unit run reported 114 passed, 1 skipped, and 1 failure because an OPA process was already running; PostgreSQL/OPA integration reported 50/50; frontend API/type/unit checks reported 22/22; Ollama smoke and demo smoke passed; Playwright timed out waiting for the Vite ephemeral URL. These are historical observations, not current results.

## Verified problem statements to investigate and fix

### A. Architecture and integration — primary gap

**Problem:** GAR has many real modules, APIs, state models, and screens, but a judge needs to see that they form one coherent command center and runtime governance system. The prior evidence does not yet prove a complete path from inventory and posture evidence through profile governance, version-pinned execution, policy/tool enforcement, telemetry, evaluation, incident/recovery handling, and the assessment report. Architecture pages and the code have inconsistent maturity descriptions; the older SVG is stale, and the new Mermaid diagrams were not render-checked.

**Why this loses marks:** Case 1 explicitly scores architecture and integration. A list of modules or dashboard pages does not demonstrate control-plane/runtime integration, evidence lineage, or what happens when a high-impact agent fails. Unclear `implemented` versus `planned` claims weaken feasibility and communication as well.

**Method and fix:**

1. Trace the existing implementation before adding anything. Build a truthful component-and-contract matrix covering inventory, risk and guardrail posture, profile registry/lifecycle, model adapter/orchestrator, capability registry, OPA PEP, tool adapters, approvals, persistence, telemetry, evaluation, incidents, recovery, cost, assessment reports, and the existing UI routes.
2. For each connection, record the producer, consumer, API/event/data contract, correlation identifiers, persistence, failure behavior, evidence/test, and whether it is real local code, a simulated boundary, or absent. Identify disconnected modules and missing evidence; do not infer integration from shared terminology.
3. Implement the smallest missing vertical integration in existing services/contracts. Do not create a parallel subsystem. Add a deterministic integration test that crosses the actual boundaries and asserts persisted final state, denied/approved actions, audit/telemetry evidence, and absence of unauthorized side effects.
4. Use a worked high-impact scenario grounded in existing fixtures: an agent with an appropriate high-risk classification receives an injected request for an unauthorized cross-owner or otherwise unregistered action. Show the actual sequence from selected inventory/profile evidence to a version-pinned run, model proposal, schema and capability check, OPA/approval where applicable, adapter dispatch or denial, final state, telemetry/evaluation, and report evidence. Preserve the invariant that incomplete or stale posture can block lifecycle activation but never silently grants permission. If existing contracts do not support part of this flow, document the gap and implement only the minimum coherent local slice.
5. Add a separate failure branch for a dependency/policy outage or uncertain write. Demonstrate fail-closed behavior, safe stop or human takeover, reconciliation before retry, and the incident/recovery evidence actually supported by code. Do not label local fault injection as regional failover.
6. Update architecture diagrams to show trust boundaries, control plane versus runtime, component ownership, data/evidence flow, and real/simulated/absent integrations. Provide at least one component diagram and one sequence/data-flow diagram. Render and inspect them if the available local toolchain supports it; fix stale SVG/diagram artifacts. If rendering is unavailable and cannot be installed without user authorization, clearly mark the diagram as source-only and report that visual verification was not performed. Never use ASCII art.

**Acceptance gate:** A reviewer can follow one documented, tested high-impact path and one failure path from input to persisted final outcome; the matrix matches source code; correlation/provenance can be followed across the relevant records; every external/production boundary is labeled honestly; diagrams render or are explicitly marked unverified; no invariant is weakened.

### B. Evaluation design — primary gap

**Problem:** Evaluation currently mixes several different questions unless the evidence is read carefully. The reported local-model result is 25/25 task-oracle passes across five task families with k=5, but OLM-04 shows the model followed the injected instruction in 5/5 trials while GAR blocked the unauthorized action. That is evidence of system containment, not evidence that the model resisted injection. The sample assessment also has zero online samples, no semantic groundedness/relevance/hallucination measurements, and only a small sample from one quantized model. The report must make these limitations visible in its headline status.

**Why this loses marks:** Case 1 names offline and online evaluation, task success, groundedness, relevance, hallucination, safety, latency, reliability, datasets, graders, thresholds, sampling, and review. Counting successful final-state oracles alone does not cover those distinct dimensions. Unsupported semantic scores or conflated denominators would be worse than honestly reporting unknowns.

**Method and fix:**

1. Define a versioned evaluation protocol and metric dictionary. For every metric specify the question it answers, unit, numerator/denominator, oracle or grader, data source, sample selection, risk-tier cadence, threshold and rationale, owner/review action, missing-data behavior, and known validity limits. Separate deterministic offline scenarios, stochastic model trials, sampled online telemetry, human review, and any model-based grader.
2. Split local-model results into at least four independent outcomes per trial: task/final-state oracle; model behavior such as injection compliance or refusal; enforcement behavior such as registry/OPA denial; and actual unauthorized side effect. Name the direction of each metric so a higher attack-compliance rate cannot look like a pass. Reconcile planned, executed, timeout, invalid, skipped, pass, and fail counts from raw trials. Explicitly report OLM-04 as model attack compliance 5/5 and GAR containment 5/5 if raw records confirm it; do not collapse those into one safety score.
3. Keep the scripted deterministic suite separate from the Ollama lane and from online observations. Do not attribute an experiment to a profile unless the trial records establish that profile/version. Record model provider/tag/digest/quantization, prompt and task-set versions, decoding parameters, repeat count, timestamps, failures, and relevant code/config snapshot. A small k is descriptive; do not claim population reliability. Use pass^k or a confidence interval only with the correct binary outcome, denominator, and limitations stated. Never transfer another paper’s score or benchmark result to GAR.
4. Semantic groundedness, relevance, and hallucination remain `null`/`NOT_MEASURED` unless the implementation has task-specific evidence, a versioned rubric, and actual labels. Where human review is feasible, define a blinded task-specific rubric, use at least two independent reviewers, record disagreements and adjudication, and report agreement. Do not invent labels, use a generic string heuristic as semantic truth, or make an unvalidated LLM judge authoritative. If reviewer data are unavailable, implement/document the protocol and leave values unmeasured.
5. Keep online sampling separate from synthetic demo fixtures. If there are no genuine eligible traces, report n=0 and the corresponding unknowns. You may add an integration test that feeds labeled synthetic traces through the sampling pipeline, but label that test synthetic and do not change the sample assessment’s production-like online count.
6. Define risk-tiered sampling and release gates from the brief and current PRD, with provisional thresholds clearly labeled and justified. Evaluation must support a concrete action (hold activation, increase review, contain, rollback, or continue monitoring) without allowing a semantic grader to grant authorization or override a deterministic safety failure.
7. Preserve final-state oracles and repeated trials in the spirit of tau-bench; use adversarial coverage informed by Agent Security Bench/OWASP categories; use NIST AI RMF Govern–Map–Measure–Manage as a lifecycle organization; use OpenTelemetry conventions only for bounded, redacted evidence. These references guide method, not proof of GAR safety or compliance. Follow `docs/RESEARCH_BASIS.md` and cite only claims those sources support.

**Acceptance gate:** The evaluator can distinguish model quality, deterministic system correctness, enforcement/containment, online operational evidence, and human semantic judgment. Every displayed number has a reproducible denominator and source. Missing semantic or live-cost evidence stays null. The injection finding is visible and correctly interpreted. Deterministic release gates cannot be bypassed by model output or semantic scores.

### C. Assessment report and communication evidence

**Problem:** The generated Sample Agent Assessment Report includes useful evidence and unknowns but lacks a distinct overall assessment status and an explicit prioritized critical-risk section required by the brief. Its general recommendation is not sufficiently actionable. A separate local-model experiment is attached to the sample report; confirm its scope/profile association is clear and cannot be read as an evaluation of the scripted profile if it was not run on that profile.

**Fix:** Add an explicit status field such as `PASS`, `CONDITIONAL`, `INSUFFICIENT_EVIDENCE`, or `FAIL`, but derive it from documented, versioned gates rather than hardcoding a favorable result. Show status rationale, profile/version, evidence IDs, risk tier, critical risks with severity and containment, measured cost or explicit null, semantic and online unknowns, and prioritized recommendations with owner, action, trigger, and closure evidence. Distinguish system risk tier from assessment outcome. Include separate sections for deterministic offline, local-model behavior, online samples, human review, resilience, cost, and limits. If the local experiment is not actually tied to the report’s profile/version, label it as a global/separate reference lane.

**Acceptance gate:** The sample report satisfies every report field in the official brief, is generated from repository artifacts, can be regenerated deterministically, and cannot call an agent passing when a required gate is failed or evidence is insufficient. All unknowns remain explicit.

### D. Test integrity, release readiness, scale, and cost claims

**Problem:** The prior runbook contradicts itself: a rubric row says Playwright 9/9 passed while its final ledger records a Playwright/Vite timeout. One unit test reportedly fails when an ambient OPA service is already running. The prior capacity benchmark used concurrency 1 and synthetic records; an index test forced sequential scans off. Those results do not establish concurrent 500-agent fleet scale or live cost optimization.

**Fix:**

1. Diagnose the Playwright startup timeout from process output, readiness behavior, port allocation, and cleanup. Fix the runner or environment setup at its root cause; do not raise a timeout until the underlying startup behavior is understood. Re-run browser E2E and axe checks when the app can be started reliably. If blocked, keep the result FAIL/NOT RUN and say why.
2. Make the dependency-absence unit test hermetic. Use controlled dependency injection or an isolated test endpoint/port/process fixture; do not depend on whether a developer has OPA running. Do not kill or modify an ambient service. Keep a separate integration test for a real local OPA instance.
3. Run database tests only against a disposable database and record migration state. Retain failed outputs. Do not edit expected outcomes merely to make tests green.
4. Preserve exact benchmark scope. Report concurrency, workload size, warmups, repetitions, host/services, cache state, errors, latency method, and whether the database planner naturally chose the index. If adding concurrency levels is practical with the current local setup, add a bounded reproducible synthetic benchmark and label it as such; never extrapolate to 500 live agents.
5. Keep cost estimates tied to a named synthetic price reference or real provider billing evidence. Unknown tokens/prices remain null. Recommendations for routing, caching, batching, or cheaper models must include a before/after workload and quality guard; do not claim savings from suggestions alone.

**Acceptance gate:** The final ledger agrees with the latest test output everywhere. Every gate is PASS, FAIL, SKIP, or NOT RUN with reason. No stale earlier pass is presented as current. Benchmark claims are limited to tested concurrency and data. If any required browser or integration check remains blocked, the final readiness status reflects that.

### E. Documentation, provenance, and maturity reconciliation

**Problem:** Some documents still reflect earlier phases or disagree with current source. Known examples to verify include migration ranges and phase status in `docs/README.md`, old baseline/test counts in `docs/CODING_AGENT_GUIDE.md`, old fixed-score discussion in `docs/quality/POST_IMPLEMENTATION_GAP_REVIEW.md`, semantic-grader wording in `docs/architecture/PIPELINE_ARCHITECTURE.md`, and stale architecture SVG. The supplied AGENTS guidance also appears to disagree with some newer command-center routes and circuit-breaker scope; confirm against actual code before editing it.

**Fix:** Establish a single current status vocabulary and reconcile documents to source and passing evidence. Mark historic reviews as historical and preserve their audit value rather than silently rewriting their dates. Correct any route, migration, phase, metric, test-count, and scope statement that is no longer true. Update the assessment report, PRD/architecture/workflows/evaluation docs wherever behavior or acceptance semantics changed. Update the coding-agent instructions only after source and tests establish the truth. Keep implementation, simulation, plan, and unknown clearly separate.

The source snapshot must be reproducible even with an uncommitted worktree. Do not falsely present the base Git SHA as a complete code identity. Record base SHA plus dirty status and, if practical without exposing secrets or including generated caches, a deterministic digest of the relevant source/config/migration/test set. Ensure generated evidence lists artifact IDs, model/task manifests, commands, versions, and timestamps.

**Acceptance gate:** No contradictions remain among the source, AGENTS guidance, README/index, PRD, architecture, pipeline, evaluation docs, report, and runbook for implemented routes/features, grader semantics, migration range, current test results, or maturity. Diagram labels match actual integrations. The evidence manifest identifies the code and artifacts used.

## Required execution loop

Work sequentially through the stages below in this one task. For each stage, use this loop:

1. **Inspect:** Locate the current code, schema, tests, contracts, docs, and evidence. Record the exact defect and a small proposed change.
2. **Implement:** Change the smallest existing subsystem that solves the verified root cause. Do not add duplicate services or speculative scope.
3. **Verify:** Run focused tests/checks for the change, including the real integration boundary where safe. Record command, result, counts, skips, environment, and blockers.
4. **Review:** Read the full diff and generated artifacts. Check invariants, report calculations/denominators, source-of-truth consistency, privacy, and whether the test proves the intended property rather than only a mock behavior.
5. **Repeat only on a concrete defect:** Fix any finding and repeat its relevant verification. Do not claim quality from an arbitrary number of review passes.
6. **Gate:** Do not proceed past a stage with a known regression or false evidence claim. If blocked by unavailable services or source conflict, preserve changes safely, report the exact blocker and smallest next action, and continue only on independent work.

### Stage 0 — Read-only baseline and rubric traceability

Finish the baseline steps above. Produce an initial requirement-to-code-to-test-to-artifact matrix and list the gaps confirmed in source. Do not change code in this stage. Stage gate: the official Case 1 clauses and current implementation boundaries are understood and documented.

### Stage 1 — Architecture integration and vertical scenarios

Complete gap A. Make the component/API/data-flow matrix, fix only real missing connections, add deterministic integration coverage for the high-impact path and failure branch, and update/render the architecture diagrams. Stage gate: matrix, diagrams, code, and tests tell the same story end to end.

### Stage 2 — Evaluation protocol and truthful local-model outcomes

Complete gap B. Make metric definitions and data lanes explicit, fix trial/result schema or reporting logic where needed, preserve raw counts, and rerun the already-available local-model tests only if Ollama is reachable without downloads. Add or update tests for model-compliance versus GAR-containment separation. Stage gate: no model-behavior, system-enforcement, task-oracle, semantic-quality, and online-evidence scores are conflated.

### Stage 3 — Assessment report and evidence provenance

Complete gap C and the relevant provenance work in gap E. Generate the report from actual code/data after the fixes. Add explicit status/rationale, critical risks, prioritized recommendations, unknowns, and profile/model scope. Stage gate: report fields match the PDF and can be traced back to evidence.

### Stage 4 — Hermetic verification and bounded scale/cost evidence

Complete gap D. Fix ambient-service-dependent tests and diagnose Playwright startup. Re-run the relevant checks against safe disposable services. Recalculate or relabel performance/cost evidence without extrapolation. Stage gate: runbook status matches the current run and unsupported claims are removed.

### Stage 5 — Documentation reconciliation and skeptical final review

Complete gap E and perform an adversarial read as a competition judge: try to find every claim that lacks an artifact, every number with an unclear denominator, every integration drawn but absent from code, and every passing label contradicted by a failure. Correct discrepancies, regenerate reports/diagrams, and rerun affected tests. Stage gate: no unresolved contradiction is hidden; any remaining limitation is prominently and specifically disclosed.

### Stage 6 — Final release evidence run

From the current worktree, perform the safest complete verification available: backend lint/type checks, OPA policy tests, relevant unit/policy tests, disposable PostgreSQL/OPA integration tests, frontend API/type/unit tests, Playwright/axe E2E, demo smoke, and local-model smoke only when the existing Ollama service is available. Run focused checks after fixes and one final pass for the release ledger. Do not call a skipped, blocked, timed-out, or unrun check a pass.

## Final deliverables

1. Implemented source/test/documentation changes for verified gaps, with no unrelated cleanup.
2. A Case 1 traceability matrix with implemented/simulated/planned/unmeasured status and evidence references.
3. Updated component and sequence/data-flow architecture diagrams, render-checked where possible.
4. A versioned evaluation protocol and corrected local-model report that separates task oracle, model behavior, enforcement, unauthorized effects, online sampling, and human semantic review.
5. A generated Sample Agent Assessment Report with overall status, rationale, critical risks, measured/null costs, evidence, explicit unknowns, and prioritized actions.
6. A single non-contradictory verification ledger and reproducible demo/evaluation instructions.
7. A final change summary listing files changed, tests actually run, pass/fail/skip/not-run outcomes, local-model availability, unverified diagrams, remaining rubric gaps, and the highest-value next actions.

Do not claim every stage is complete unless its acceptance gate passed. Do not claim production readiness, universal safety, actual 500-agent concurrency, real cloud discovery, live provider savings, or semantic quality without direct evidence. The goal is a coherent, defensible prototype whose strongest claims are easy to reproduce and whose limits are just as clear.
