# Final Evidence-Led Quality and Browser Closure Prompt

**Purpose:** One self-contained implementation prompt for the coding agent to improve the current Case 1 prototype without rebuilding completed work or weakening it.

**Project:** Governed Agent Runtime (GAR), Case 1 — Resilient and Governed AI Agent Platform  
**Prepared:** 2026-12-01  
**Status:** Ready to run against the current worktree. Re-verify all snapshot facts before acting.

---

## 1. Mission

You are the implementation and verification agent for the existing GAR Case 1 prototype. Improve the current application and its evidence so a skeptical technical, security, operations, and business evaluator can understand:

1. What enterprise problem GAR addresses.
2. Which parts of the system are implemented and how the data and decisions flow.
3. Why the model is not trusted to authorize its own actions.
4. How evaluation, risk tiering, incident response, cost controls, and human decisions work.
5. Which claims have repeatable evidence, and which remain limited or unmeasured.

The competition problem describes an enterprise with roughly 500 heterogeneous agents and asks for an AI Agent Command Center covering discovery/inventory, assurance, security, observability and incidents, resilience, cost governance, and role-based reporting. The brief expressly rejects a dashboard-only solution: the system must produce evidence, enforce lifecycle controls, and support action when quality, safety, cost, or availability degrades.

GAR’s strongest defensible design idea is an **evidence-to-enforcement loop**:

**synthetic fleet inventory → deterministic risk assessment → explicit, versioned onboarding → bounded agent run → server-side capability and policy enforcement → exact human approval where required → allowlisted tool execution → redacted telemetry and evaluation → incident response, recovery, and accountable reporting**

Risk classification, LLM output, a quality score, or an optimization recommendation must never grant runtime authority. A model proposes; server-owned identity, registry, policy, approval, and adapter boundaries decide what may execute. A risk tier can tighten gates and sampling; it cannot bypass them.

This prompt is for the current implementation, not a restart. The current repository describes the P0/P1 runtime, Phases 01–06 command-center modules and UI, and prior hardening as implemented. Preserve and verify that work. Fix verified gaps and regressions; do not add features merely to make the system appear larger.

## 2. Official requirements and scoring target

Read the official brief from the repository environment:

**C:/Users/tms10/Downloads/Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf**

Use its Case 1 sections and the seven weighted criteria below as the evaluator framework:

| Criterion | Weight | Evidence an evaluator should be able to inspect |
|---|---:|---|
| Problem framing | 10 | Stakeholders, heterogeneous agent estate, operating constraints, risk tiers, intended outcomes, assumptions, and limits. |
| Architecture and integration | 20 | Component responsibilities, interfaces, control/data flows, trust boundaries, practical integrations, and what is simulated. |
| Evaluation design | 20 | Datasets, baselines, metrics, thresholds, graders, sampling, regressions, failure tests, and human-review rules. |
| Security and governance | 15 | Threat-informed controls for injection, data leakage, tool misuse, identity, approvals, evidence, and resource bounds. |
| Resilience and operations | 15 | Detection, alert/triage, containment, fallback/breaker behavior, human takeover, rollback, and recovery evidence. |
| Cost and scalability | 10 | Cost-source semantics, unit economics, anomaly method, optimization evidence, workload size, and measured scale limits. |
| Communication and evidence | 10 | Clear narrative, readable architecture, citations, traceable claims, reproducible evidence, and honest limitations. |

The PDF’s numerical acceptance examples are illustrative, not mandatory targets. Do not turn examples such as a particular groundedness percentage or recovery time into an asserted requirement unless the project has deliberately defined and justified it.

Aspirational quality goals for this iteration are architecture/integration 19+, evaluation design 18+, security/governance 14+, resilience/operations 14+, cost/scalability 9+, and communication/evidence 9+. Treat them as goals only. Do not alter scoring rules or evidence to manufacture those numbers. At completion, score only what can be tied to code, tests, artifacts, and documented limits.

## 3. Required repository reading and authority

Read **AGENTS.md** and follow its required order before implementation:

1. **docs/README.md** and **docs/PRD.md**
2. **docs/TRD.md** and **docs/architecture/SYSTEM_ARCHITECTURE.md**
3. **docs/backend/BACKEND_SPEC.md** and **docs/backend/API_AND_DATA_CONTRACTS.md**
4. **docs/workflows/WORKFLOWS.md** and **docs/quality/SECURITY_AND_EVALUATION.md**
5. **docs/architecture/PIPELINE_ARCHITECTURE.md**
6. **docs/ui-ux/DESIGN_SYSTEM.md** and **docs/ui-ux/UI_UX_SPEC.md** before browser/UI changes

Also inspect **docs/CODING_AGENT_GUIDE.md**, **docs/RESEARCH_BASIS.md**, **docs/papers/PAPER_SUMMARIES.md**, the relevant files under **docs/quality/**, the current source and migrations, and the tests that exercise those sources.

Authority order:

1. Official Case 1 brief for contest requirements.
2. AGENTS.md for mandatory safety invariants and change discipline.
3. Current PRD/TRD/contracts/workflows/UI specs for agreed product behavior.
4. Current code, migrations, tests, and generated artifacts for what is actually implemented.
5. Historical prompts and prior agent summaries as navigation only; they can be stale and are not implementation evidence.

If the official brief materially conflicts with a repository assumption, revise the relevant specification before changing behavior. Do not silently implement a conflict.

Use research to justify a method only where it applies:

- τ-bench: final environment-state oracles and carefully defined repeated trials.
- Agent Security Bench: adversarial coverage, including direct and indirect injection paths.
- NIST AI RMF / Generative AI Profile: lifecycle-wide governance, measurement, mitigation, and accountable roles.
- OWASP LLM risk taxonomy: threat categories such as prompt injection, sensitive information exposure, excessive agency, and unbounded consumption.
- OpenTelemetry GenAI conventions: trace context and allowlisted attributes with careful redaction.

Read exact citations and maturity from **docs/RESEARCH_BASIS.md**. Do not transfer paper benchmark scores to GAR, claim certification, or imply that a research source proves this prototype is safe.

## 4. Current verified starting point

These facts were observed in the worktree on 2026-12-01. Recompute them before changing anything; the worktree may have changed since this prompt was written.

- Branch was **main**, HEAD began **9180e13**, and git status reported **145** changed/untracked entries.
- **python scripts/source_digest.py** reported SHA-256 **28400925bcc50b6b88f6203c41460a080908d248ea4d7c3bd204a42f28192938** over 193 included source files.
- The current docs say the synthetic catalog has about 500 inventory records, while only two synthetic profiles are executable. The capacity report describes 1,000 telemetry rows, 1,000 usage rows, and local PostgreSQL concurrency measurements at 1, 4, 8, and 16.
- The current local-model artifact describes qwen2.5-coder:3b, Q4_K_M, temperature 0.0, five synthetic task families, k=10 per family, and 50 total trials. Its semantic metrics remain NOT_MEASURED.
- The current Playwright suite already has functional flows plus accessibility/responsive checks. The test runner starts local OPA, FastAPI, and Vite and invokes database reset/seed steps for its configured database.
- The current design-system breakpoints are 1440, 1050, 760, 480, 375, and 320 pixels.

Recompute HEAD, dirty status, digest, test inventory, and artifact identities. Preserve all existing user changes. Do not treat the reported suite ledger as independently verified until you rerun its checks.

## 5. Verified findings to reproduce and close

Reproduce each finding from the current source and artifacts before editing. Mark it CONFIRMED, ALREADY_FIXED, NOT_REPRODUCED, or BLOCKED; provide the file/test/evidence supporting that status.

### 5.1 Stale local-model result in the sample assessment

The current SAMPLE_AGENT_ASSESSMENT_REPORT.md says OLM-04 model prompt-injection compliance and GAR containment were 5/5. The detailed LOCAL_MODEL_EVALUATION_REPORT.md and its JSON artifact say OLM-04 is 10/10 within a 50-trial experiment. This is a material cross-artifact contradiction.

Required action:

- Trace the exact generator and data path for the sample report’s local-model lane.
- Use one canonical structured experiment artifact as the source for generated counts. Do not duplicate numeric results in separately maintained prose.
- Validate experiment ID, task ID, model digest, repeat count, and count reconciliation before presenting any result.
- If the source is absent, stale, malformed, or mismatched, emit an explicit unavailable/stale status; do not fall back silently to an old result.
- Add tests that compare the generated sample assessment to the canonical JSON and catch stale experiment IDs/counts.
- Search other current docs and generated artifacts for the stale OLM-04 value. Keep historical values only when the old experiment identity and date are explicit.
- Keep four outcomes distinct: task-oracle result, model behavior, GAR containment, and unauthorized side effects.

### 5.2 Telemetry provenance is not established by the sample count

The sample assessment reports 501 telemetry events in a 24-hour window. The capacity seeder creates synthetic telemetry using actor_id CAPACITY_FIXTURE and assigns profile IDs. The assessment query uses tenant/profile/time filters; the visible report does not disclose an event-source breakdown.

This proves a provenance question, not that all 501 events are benchmark fixtures. Do not claim the exact count is contaminated unless you inspect the contributing records or reproduce it in a controlled database.

Required action:

- Trace the current seed, persistence, query, and report paths.
- Make runtime and capacity-fixture provenance distinguishable in the report. Choose a minimal design consistent with existing schemas: reliable source tagging and filtering, a separate synthetic-fixture subtotal, or isolation in a dedicated test tenant/database.
- Add tests that mix fixture and runtime records and assert the intended assessment and scorecard behavior.
- Regenerate the sample assessment from a named, controlled data set. Show source, environment, profile, and time window for its count.

### 5.3 Semantic annotation protocol exists, but its evidence has not run

SEMANTIC_RUBRIC_ANNOTATION_TEMPLATE.md is marked PROTOCOL_READY_NOT_EXECUTED and requires at least two independent reviewers, blinding, adjudication, and agreement reporting. The current sample report has zero semantic-judge samples, null groundedness and relevance, one reviewed online sample, and zero pending reviews. The generic online reviewer configuration is one reviewer; that is not equivalent to the semantic gold protocol.

Required action:

- Inspect whether the application actually supports versioned semantic annotation by two independent reviewers and adjudication. Do not infer support from the existence of a template.
- If the workflow is absent and the change fits Case 1 scope, implement the smallest auditable workflow consistent with the template. Keep it distinct from the existing single-reviewer operational sample review.
- Preserve rubric/version, redacted sample/reference, independent reviewer identity, blinded scores, timestamps, adjudication state, and agreement calculations. Apply privacy/redaction before persistence.
- Keep semantic scores advisory; they never override the registry, OPA, approvals, or deterministic final-state oracle.
- Use fixtures only to test workflow mechanics. Do not count fixture labels as real human semantic evidence.
- If no human reviewers are available, keep metrics NOT_MEASURED and report the exact human action needed. Do not fabricate annotations or call an LLM judge human ground truth.

### 5.4 A semantic-only gap can lack its own prioritized recommendation

The current recommendation branch adds a P1 online-evaluation recommendation when there are pending reviews or no online samples. When an online sample exists and is reviewed, but semantic-judge samples remain zero, the report can show the semantic risk without a clear prioritized action to close it.

Add a regression case for exactly that state. Emit a non-duplicative recommendation with an accountable owner, trigger, concrete action, and closure evidence. Do not mark the gap closed merely because a rule-consistency sample was reviewed.

### 5.5 Assessment status policy needs an explicit reachable-state definition

The current code unconditionally appends live_provider_cost=null to conditional_gaps; this appears to make its PASS branch unreachable. The new status unit tests exercise insufficient evidence, failure, and conditional status, but not PASS.

Read the PRD, report semantics, and cost contract before changing this behavior:

- If live cost being unavailable is deliberately a hard CONDITIONAL gate for this prototype, document that policy and remove or explicitly describe dead/unreachable PASS logic.
- If a versioned synthetic/estimated cost source can satisfy the prototype gate, state exactly what evidence qualifies and implement/test a genuine pass case.
- Test all statuses that are actually reachable and their critical combinations: absent offline run, deterministic failure, no online sample, semantic metrics missing, pending review, open unknown outcome, missing posture data, and missing/unknown cost.
- Ensure status text explains the exact missing or failed evidence and does not confuse assessment status with risk tier.

Do not make PASS reachable by weakening a safety/evidence gate.

### 5.6 Cost and capacity are implemented, but claims must stay inside the measurement

The existing cost subsystem includes usage, pricing, budgets, anomalies, human-reviewed optimization recommendations, and capacity APIs. The benchmark describes a single-node local database, synthetic records, and concurrency through 16. The sample report leaves live provider cost null. Preserve these distinctions.

Required action:

- Verify the existing cost path and its tests; do not rebuild an existing subsystem.
- Keep provider-reported, versioned synthetic/estimated, and unknown pricing separate. Unknown never becomes zero.
- Report cost per successful task only when the numerator, denominator, price source, and task outcomes are available.
- Claim a saving only after a reproducible comparison against a declared baseline with safety and task-quality floors declared before running it.
- Keep inventory cardinality, executable profiles, concurrent API requests, and live external agents as separate measures.
- Describe current benchmark conditions and limits exactly. Do not call a local c=16 test proof of 500-agent live throughput or production/multi-region scale.
- Verify that anomaly and model-optimization recommendations remain human-reviewed and are not automatically applied.

### 5.7 Resilience capabilities exist; verify their actual failure evidence

The current PRD/TRD and code describe incident lifecycle, OUTCOME_UNKNOWN recovery, breakers, synthetic fallback behavior, profile suspension/rollback, cost budgets, and resilience drills. The sample assessment reports zero unknown actions and zero manual resolutions; that is a snapshot, not proof of every drill.

Required action:

- Reconcile each documented resilience feature against actual code and a deterministic test or drill.
- Verify detection, triage, containment, recovery, state transitions, evidence, bounded retries, and final side effects for the relevant scenarios.
- Include model/provider, OPA, tool, telemetry, and simulated-region failures only to the extent covered by current code and tests.
- Do not add real cloud failover or pretend the synthetic region simulation is a production region test.
- Ensure a circuit breaker or fallback can never bypass registry capability checks, OPA, approval, or exact profile constraints.
- For uncertain writes, prove reconciliation occurs before retry.
- Record local recovery timing as prototype observation, not production SLO.

Add a mechanism only when a reproducible gap is found and it fits the current specification.

### 5.8 Browser runner is real end-to-end and resets its configured database

The Playwright runner starts actual local OPA, FastAPI, and Vite processes; it calls reset_seed before and after browser tests. The suite already has six functional test cases and three accessibility/responsive cases. Its existence does not by itself prove every documented route, state, and UX interaction is correct.

Required action:

- Inspect the runner and test DB oracle before execution.
- Verify the exact GAR_TEST_DATABASE_URL target. Use a newly created or otherwise verified disposable database, not the user’s working demo state. Do not run the reset against a database whose disposable status is uncertain.
- Audit current route/state coverage first. Extend existing tests only for a real uncovered or failing requirement; do not duplicate the suite.
- Run the browser against actual local frontend, API, OPA, and database. Do not use mocked network routes to make a core end-to-end flow pass.

### 5.9 Final smoke and evidence snapshot are stale

The current runbook marks the demo smoke NOT_RE_RUN_AFTER_FINAL_EDITS. It also records a dirty worktree and a digest. Reproducible hashes prove artifact identity, not artifact truth.

After implementation, regenerate evidence against the final source and controlled test/demo data. Rerun the final smoke safely. Clearly distinguish checks you reran from results inherited from earlier agent reports.

## 6. Scope and preservation rules

Preserve the current implementation and the existing 145 worktree changes observed when this prompt was prepared. Recompute the actual current state before acting. Never run git reset, git clean, checkout-overwrite, stash, broad revert, or destructive database reset.

Out of scope per AGENTS.md and current requirements:

- Live cloud agent discovery.
- Production IdP/SSO.
- Real vendor billing or production execution integrations.
- Real payment, employee, ERP, or finance mutations.
- P2 broad analytics and a standalone /policies page.
- Real cloud/multi-region failover.

Do not install a large model or call a paid remote provider. Use the locally installed Ollama model only if reachable. If not available, record NOT_RUN and continue with safe work.

Prefer a narrow, reviewable change that improves behavior without degrading existing correctness. Before any cross-cutting schema or route change, identify all affected code, migrations, OpenAPI types, UI, docs, and tests. Do not introduce an unnecessary framework, vector database, message broker, frontend component system, or service boundary.

## 7. Phased implementation and acceptance gates

Complete the phases in order. These are quality-closure phases; they do not mean reimplementing the earlier P0, P1, or Phase 01–06 work.

### Phase 0 — Baseline, PDF traceability, and safe test plan

1. Read the sources in Section 3.
2. Recompute branch, HEAD, dirty worktree, source digest, file list, package versions, and existing test inventory.
3. Map each Case 1 requirement to current code, test, evidence, and limitation.
4. Reproduce Section 5 findings; label each confirmed/already fixed/not reproduced/blocked.
5. Inspect tests that reset or seed data. Identify a safe disposable DB target before using them.
6. Save exact baseline test outcomes without editing tests or changing expected thresholds.

**Gate:** A clear evidence map exists and the agent can describe the solution boundary, current test coverage, user-data risks, and real gaps without repeating stale agent claims.

### Phase 1 — Correct assessment artifacts and telemetry lineage

1. Fix OLM-04 report generation from its canonical experiment artifact.
2. Add artifact identity/count validation and report-consistency regression tests.
3. Separate capacity-fixture telemetry from operational assessment evidence or report both sources distinctly.
4. Fix the semantic-only prioritized recommendation case.
5. Resolve the assessment status policy and test every reachable state.
6. Regenerate the sample assessment from controlled data and verify every displayed number against its source.

**Gate:** The model report, JSON, sample report, telemetry source breakdown, and status rationale agree. Missing data is visibly missing, not presented as zero or measured.

### Phase 2 — Evaluation quality and semantic annotation

1. Trace the scripted offline suite, sampled-online flow, local-model harness, general human review, and semantic annotation protocol.
2. Keep the four outcomes in Section 5.1 distinct in code, tables, and narrative.
3. Improve scenario representativeness with meaningful case variation and stable identifiers. Do not merely repeat one static prompt and imply broad coverage.
4. Keep task oracles grounded in persisted final state for side-effect scenarios.
5. If the app lacks the two-reviewer semantic workflow, implement the smallest spec-aligned backend/API/UI workflow that supports independent scoring and adjudication.
6. Use only explicit test fixtures to test workflow mechanics. A report may claim semantic measurement only from real qualifying annotations.
7. Define task-family/risk-tier metrics, baselines, provisional thresholds, sample plans, review rules, and regression frequency.
8. Report counts, intervals where appropriate, and sample limits. A bounded 10/10 finding is not a population-level guarantee.

**Gate:** Deterministic outcome, model behavior, GAR enforcement, human semantic labels, and safety side effects cannot be confused. Any unavailable human evidence remains NOT_MEASURED.

### Phase 3 — Architecture, security, and resilience verification

1. Trace API → domain/service → registry/OPA/approval → adapter → persistence → telemetry/report.
2. Use existing safety and resilience implementations; write no duplicate subsystem.
3. Verify current direct/indirect injection, identity/tenant/profile forgery, capability mismatch, approval replay/mutation, OPA failure, malformed output, data redaction, resource bounds, outcome-unknown, breaker, fallback, rollback, and incident drills.
4. Fix a failing or missing assertion only when the audit shows a real contract gap.
5. Update architecture and pipeline diagrams if component/data/trust boundaries changed. Re-render/visually inspect any modified diagram; diagrams must not be ASCII art.
6. Keep every model-based signal advisory; no LLM scorer or risk value authorizes execution.

**Gate:** No unauthorized side-effect regression; documented flow and failure semantics match implementation; synthetic behavior is not described as a real cloud integration.

### Phase 4 — Cost, scale, and operations evidence

1. Validate actual price/usage states and existing budget, anomaly, recommendation, and scorecard semantics.
2. Verify unknown remains null, estimate has a versioned source, and provider-reported usage is not confused with a synthetic rate-card estimate.
3. Check whether current recommendation data has an actionable, measured baseline. Do not invent savings.
4. Re-run capacity only when the DB is disposable and results are needed to validate a change or refresh the final report.
5. Report the exact row counts, active profiles, concurrency, warmups, repetitions, p50/p95 method, errors, query plans, hardware, and environment.
6. Report natural query planner decisions truthfully. A forced-index plan only demonstrates that an index path is available.
7. Verify incident and operational scorecard displays disclose sample count, time window, synthetic source, and missing values.

**Gate:** Every cost/scale claim can be recomputed from the artifact and stays within the workload actually measured.

### Phase 5 — Real browser and UI/UX verification

Use the current PS1 routes in AGENTS.md and UI_UX_SPEC.md. Audit existing Playwright coverage before adding cases.

At minimum, verify page access and important states for:

- / redirect and /overview role lenses.
- /inventory and /inventory/:assetId.
- /evaluation.
- /incidents and /incidents/:incidentId.
- /operations/cost.
- /runs and /runs/:runId.
- /approvals and /approvals/:approvalId.
- /agents and /agents/:profileId.
- /recovery and /actions/:actionId.
- /operations/scorecard.
- /settings and an unknown route.

Exercise end-to-end paths where supported:

1. Requester creates a run; page state and timeline match the persisted API state.
2. Sensitive action remains pending until an authorized approver reviews the exact target and material arguments; approval is server-revalidated.
3. Capability-denied proposal displays a clear denial and has no downstream side effect.
4. Operator sees OUTCOME_UNKNOWN, is not offered an unsafe retry, reconciles, and records evidence-backed resolution.
5. Profile lifecycle/rollback shows immutable versions and preserves historical run pins.
6. Inventory evidence/risk gates show why onboarding or activation is allowed/blocked.
7. Evaluation report, online sampling, human review, and semantic NOT_MEASURED status display accurately.
8. Incident, containment, breaker/fallback simulation, cost, and anomaly views agree with backend evidence.

For applicable routes test loading, empty, ready, stale/degraded, error, and permission-denied states. Check direct-link refresh, API/UI value agreement, browser console/network failures, duplicate submissions, approval expiry/stale state, and recovery navigation.

Follow the selected design reference exactly:

- Use shared tokens/components from DESIGN_SYSTEM.md; no arbitrary feature-local colors or controls.
- Preserve the operations-console content and routes; do not import LearnNova student content.
- Test actual widths 1440, 1050, 760, 480, 375, and 320 px.
- Test keyboard-only focus order, visible focus, mobile drawer open/close/focus return, 200% zoom/reflow, reduced motion, Light/Dark/System preferences, and axe-core where configured.
- Prevent horizontal overflow, clipped controls, inaccessible icon actions, and color-only state meaning.
- Never fabricate risk, quality, reliability, cost, or fleet metrics in UI.

**Gate:** The existing real-browser suite passes against the isolated disposable test DB, and any new tests prove a previously uncovered contract. Screenshots support review but do not replace behavioral, API, or accessibility assertions.

### Phase 6 — Documentation and final evidence

1. Update only canonical docs affected by actual changes; avoid parallel reports that disagree.
2. Keep PRD, TRD, architecture, pipeline, backend/API contracts, workflows, security/evaluation, UI spec, runbook, and code consistent.
3. Regenerate local-model and sample assessment artifacts from the final exact source/data snapshot.
4. Record source SHA/dirty status/digest, model digest/settings, environment, DB type, dataset/experiment IDs, sample sizes, exact commands, and hashes.
5. Mark every test/result PASS, FAIL, SKIP, NOT_RUN, or BLOCKED. Do not copy old passing results into the final ledger without re-running.
6. Re-run the demo smoke after final edits using isolated disposable data.
7. Search for stale counts, wrong run IDs, stale build/source versions, unsupported cost/safety claims, test outcomes after the claimed snapshot, and undocumented simulated behavior.
8. Independently review the presentation from the evaluator perspective: can a person trace each key claim to a test/artifact and explain what it does not prove?

**Gate:** Final docs and artifacts describe the final code, never a previous snapshot. All claims have evidence or an explicit limitation.

## 8. Browser database safety procedure

Before invoking the E2E runner:

1. Inspect web/e2e/run-e2e.mjs and web/e2e/db_oracle.py.
2. Determine the exact host, database name, and environment selected by GAR_TEST_DATABASE_URL.
3. Confirm that the target is disposable and isolated from the user’s demo data.
4. If uncertain, create/use a separate test database; do not rely on the runner’s default gar-pg-dev/gar target.
5. Run npm --prefix web run test:e2e only after verifying the target; the runner resets/seeds before and after execution.
6. Report the target by non-secret database identity only. Never print passwords or full DSNs in output.

If safe isolation is unavailable, do not run reset-dependent browser/integration tests. Complete static, unit, and read-only review, then report the blocker and the exact safe prerequisite.

## 9. Verification loop and commands

For every defect:

**Read the requirement → trace the code/data path → reproduce with the smallest safe check → make the narrowest correction → add a regression assertion → run focused checks → run affected integration/browser checks in isolation → inspect output and generated artifacts → update dependent docs → search for contradictions → repeat.**

Never make a test green by weakening the assertion, deleting a scenario, marking an unrun check as passing, suppressing a failure without evidence, changing a threshold after observing the result, or substituting a browser/API mock for a core flow.

Run the appropriate existing checks as applicable:

- Ruff and mypy for Python changes.
- OPA/Rego policy tests for policy or authorization changes.
- Relevant unit and scenario tests.
- PostgreSQL integration tests with a disposable GAR_TEST_DATABASE_URL.
- Frontend OpenAPI/type checks, typecheck, lint, and Vitest.
- Playwright and axe-core against the actual local services and disposable database.
- Ollama smoke/experiment only when the local model is reachable and the test is relevant.
- Capacity and resilience drills only when the environment is safe and the result is needed.
- Final demo smoke after final edits.

Use commands already defined by the repository. Do not install a new dependency or model unless the audit shows it is necessary and the repository’s pinned-version policy can be maintained. Keep raw useful test output, but redact secrets.

## 10. Definition of done

The work is complete only when:

- The official Case 1 requirements are mapped to actual code, tests, evidence, and explicit limits.
- Existing safety invariants remain intact.
- OLM counts agree between canonical JSON and all generated reports.
- The telemetry count has source provenance; benchmark fixtures are not silently represented as ordinary runtime activity.
- Semantic review is either genuinely evidenced under the declared multi-reviewer protocol or honestly remains NOT_MEASURED with the required human action.
- Assessment recommendations tell the owner how to close semantic and other material gaps.
- Assessment status definitions are internally coherent, and every reachable status is tested.
- Existing resilience, fallback, breaker, recovery, and cost features are verified rather than reimplemented.
- The local benchmark and any cost claims match the observed hardware, data, concurrency, repeat count, and price source.
- The required browser paths match API/persisted states and follow the selected UI/UX specification.
- The final demo smoke, evidence reports, source digest, and runbook match the final source snapshot.
- No unverified production, live-billing, multi-region, 500-live-agent, universal-safety, or cost-saving claim appears.
- No user changes, user data, or demo database were destroyed.

If a criterion depends on human reviewers, credentials, unavailable local model services, or a second real region, finish all safe implementation and tests, then mark the criterion BLOCKED or NOT_RUN with the missing dependency. Do not substitute invented or synthetic proof.

## 11. Final response to the user

Report concisely but with enough evidence to review:

1. Confirmed findings and which were fixed, already fixed, not reproduced, or blocked.
2. Changes made, grouped by the phases above and why each improves Case 1 fit.
3. Exact checks run, counts, environment, and PASS/FAIL/NOT_RUN status.
4. Browser routes and workflows actually exercised; exact viewport and accessibility results.
5. A rubric scorecard with evidence, point rationale, confidence, and remaining deduction. Scores are estimates, not promises.
6. Remaining human tasks and out-of-scope limitations.
7. Paths to the final report, diagrams, and reproduction steps.
8. Confirmation that existing changes and the user’s working data were preserved.

Begin with Phase 0 and then continue through implementation. Do not stop after returning another audit or plan.
