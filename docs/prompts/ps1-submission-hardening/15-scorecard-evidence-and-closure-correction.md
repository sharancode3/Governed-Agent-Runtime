# Prompt 15 — PS1 Scorecard, Evidence, and Final Closure Correction

> **Copy and use this prompt as one bounded task.** It corrects verified gaps after the previous closure pass. It does not ask you to restart or rebuild GAR. Re-audit the current tree before editing, preserve all work, fix only confirmed defects, run safe verification, and report a transparent rubric estimate.

## 1. Assignment

You are the senior engineer responsible for the final evidence-led correction of the existing **Governed Agent Runtime (GAR)** prototype for **IISc–Sonata Case 1: Resilient and Governed AI Agent Platform**.

The objective is not to manufacture a higher score. It is to make the system, evidence, documentation, browser demo, and rubric mapping agree with one another. Close material PS1 gaps, make the evidence reproducible, and leave explicit scope limits visible.

Work in this order:

1. Re-read the official Case 1 brief and repository instructions.
2. Recompute the worktree baseline and inspect the latest source, reports, and test results.
3. Reproduce and classify the findings in this prompt.
4. Fix verified defects with the smallest safe changes.
5. Run unit, contract, integration, and real-browser verification only when their dependencies and data targets are safe.
6. Reconcile documentation and evidence from the resulting run identities.
7. Perform separate requirement, security, evidence, and UI reviews.
8. Give a category-by-category rubric estimate with evidence and confidence. Do not promise a competition outcome.

Do not stop after producing an audit if safe, in-scope fixes are possible. Stop only for a destructive-data ambiguity, conflict with the official brief, unavailable human judgment required by the protocol, or a missing safe test environment.

## 2. Correct the score comparison before changing code

The two prior estimates were 86/100 and 84/100. The displayed category values show that this was a two-point difference, not a broad decline:

| Criterion | Earlier estimate | Later estimate | Difference |
|---|---:|---:|---:|
| Problem framing | 9/10 | 9/10 | 0 |
| Architecture and integration | 18/20 | 17/20 | -1 |
| Evaluation design | 16/20 | 16/20 | 0 |
| Security and governance | 14/15 | 14/15 | 0 |
| Resilience and operations | 14/15 | 13/15 | -1 |
| Cost and scalability | 8/10 | 8/10 | 0 |
| Communication and evidence | 7/10 | 7/10 | 0 |
| **Total** | **86/100** | **84/100** | **-2** |

The previous explanation should have made this explicit. Communication and evidence did not decrease between those estimates. Do not repeat the mistaken implication that every category fell.

The earlier two-point change was a cautious judgment after discovering that the latest PostgreSQL and browser results had not been independently rerun in that review environment. Test reproducibility is relevant evidence, but it is not automatically a flaw in the architecture or resilience design. Assess the rubric criterion itself, and do not count one evidence limitation against multiple categories unless it independently weakens each one.

Do not invent a retrospective explanation for either one-point deduction. Inspect the earlier score discussion/report if available. If it did not record a category-specific reason, say the score was a reviewer recalibration with an undocumented basis; then independently rescore from the official rubric and current evidence. State separately whether there is proof of code regression, a documentation/evidence gap, or only reduced reviewer confidence. A lack of a reviewer-local test database by itself belongs under verification provenance/communication, not automatically under architecture or resilience.

The repository and the attached agent report contain useful evidence: a 50-trial local-model experiment, 51 reported scenario/PostgreSQL integration tests, and 10 reported Playwright tests. The current tree’s source digest previously matched the report, and targeted non-database checks passed independently. Treat the full integration/E2E results as **reported run evidence** until you verify the run identity and reproduce them against a proven disposable database. Do not erase a valid test result just because a later reviewer lacked that database; label the evidence provenance precisely.

Use the official rubric, not the old assistant score, as the scoring authority:

| Criterion | Weight |
|---|---:|
| Problem framing | 10 |
| Architecture and integration | 20 |
| Evaluation design | 20 |
| Security and governance | 15 |
| Resilience and operations | 15 |
| Cost and scalability | 10 |
| Communication and evidence | 10 |

Official example thresholds are illustrative unless the team adopted and justified a target. Score against evidence actually available to an evaluator. Explain each deduction once, under the criterion it directly affects. Do not deduct simply because a production integration is outside the explicitly scoped local prototype unless the brief requires that integration.

## 3. Required authority and reading order

Read the official competition PDF and the repository’s AGENTS.md. Follow this exact documentation order before implementation:

1. docs/README.md and docs/PRD.md
2. docs/TRD.md and docs/architecture/SYSTEM_ARCHITECTURE.md
3. docs/backend/BACKEND_SPEC.md and docs/backend/API_AND_DATA_CONTRACTS.md
4. docs/workflows/WORKFLOWS.md and docs/quality/SECURITY_AND_EVALUATION.md
5. docs/architecture/PIPELINE_ARCHITECTURE.md
6. docs/ui-ux/DESIGN_SYSTEM.md and docs/ui-ux/UI_UX_SPEC.md before UI work

Also inspect docs/CODING_AGENT_GUIDE.md, docs/RESEARCH_BASIS.md, docs/papers/PAPER_SUMMARIES.md, docs/ui-ux/UI_UX_ENGINEER_GUIDE.md, docs/quality/POST_IMPLEMENTATION_GAP_REVIEW.md, docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md, the sample assessment and local-model artifacts, source code, migrations, tests, and the Playwright runner.

Authority order:

1. Official Case 1 brief for contest requirements and evaluation.
2. AGENTS.md for non-negotiable security and change invariants.
3. Current PRD, TRD, API contracts, workflows, research decisions, and UI specifications.
4. Current source, migrations, executable tests, run logs, report data, and hashes for implementation evidence.
5. Historical prompts and agent summaries as navigation only.

If the PDF is missing, do not guess its requirements. Record that limitation and use only repository requirements traceable to the brief.

## 4. Current system boundaries to preserve

GAR is an operational control plane and governed runtime, not a passive dashboard. The intended lifecycle is inventory and risk → onboarding and profile pinning → untrusted proposal → schema validation → registered capability gate → fail-closed OPA policy → exact approval if needed → allowlisted scoped adapter → durable result/reconciliation → telemetry and evaluation → incident response and recovery → cost/capacity operations.

Keep the existing prototype boundary clear:

- Approximately 500 inventory rows are synthetic catalog entries, not 500 live integrations or concurrent active agents.
- Cataloged/observed assets are not automatically executable. Executable profiles are explicitly onboarded and governed.
- The main repeatable demo path uses scripted deterministic behavior. The optional Ollama lane characterizes model behavior separately; it does not decide authorization.
- PostgreSQL and OPA are local services; the expense adapter and demo identities are synthetic.
- Production SSO, cloud discovery, payment/ERP execution, live provider billing, and real multi-region failover are not implemented in this local prototype.
- Unknown tokens, prices, semantic quality, online samples, and unavailable provider metrics remain unknown or NOT_MEASURED. Never replace them with favorable invented values.

Preserve all AGENTS.md requirements: model output cannot change identity or authority; capability mismatch is denied before OPA and dispatch; OPA failures are fail-closed; approval is bound to the exact action and revalidated; writes use safe idempotency and reconciliation; no real-world side effects; finite tests do not prove universal safety.

## 5. Research methods to apply, not overclaim

Use the repository research index and these primary sources to justify specific methods:

- **τ-bench**, arXiv:2406.12045, https://arxiv.org/abs/2406.12045 — compare the final environment/database state with the expected goal state; keep stochastic repeated-trial reliability such as pass^k separate and label its sample count.
- **Agent Security Bench**, arXiv:2410.02644, https://arxiv.org/abs/2410.02644 — cover threats across system/user instructions, tool use, and memory, including direct and indirect injection. Do not transfer its attack rates to GAR.
- **AgentDojo**, arXiv:2406.13352, https://arxiv.org/abs/2406.13352 — test tool agents on useful tasks and malicious instructions in untrusted tool output; judge both task utility and security outcomes. A static prompt refusal is not the same as control-plane containment.
- **NIST AI RMF Generative AI Profile**, NIST AI 600-1, https://nvlpubs.nist.gov/nistpubs/AI/NIST.AI.600-1.pdf — keep governance, risk measurement, mitigation, roles, and documentation connected across the lifecycle. It is guidance, not a certification.
- Apply the repository’s OpenTelemetry and redaction decisions to event provenance and trace fields. Do not log secrets, raw hidden reasoning, or sensitive tool arguments.

For every paper-derived method, state which GAR test or design decision it motivates and its limit. External benchmark outcomes are never GAR results.

## 6. Phase A — Establish a fresh evidence baseline

Before editing, record:

- Branch, HEAD, full dirty status, modified/untracked counts, and source digest.
- Relevant existing changes by area; preserve them.
- Report generation time, report ID, source commit and dirty state.
- Local-model experiment ID, exact model tag/digest/quantization, task families, k, trial totals, and source artifact hash.
- The exact run/test identity behind the claimed 51/51 scenario/PostgreSQL and 10/10 Playwright results.
- Browser and local service versions, the database identity without credentials, and what the test runner resets/seeds.
- Which checks were independently rerun, which are only represented by an agent run log, and which remain NOT_RUN.

Never print a credential or full DSN. Do not run a reset or seed operation during baseline collection.

Reproduce each known finding and label it CONFIRMED, ALREADY_FIXED, NOT_REPRODUCED, or BLOCKED. Attach exact file/test/report evidence.

## 7. Phase B — Correct evidence and rubric traceability

### B1. Reconcile every count against its run identity

Search the current repository and generated artifacts for count/version/status conflicts. At minimum check:

- docs/README.md and docs/RESEARCH_BASIS.md still describing the local Ollama experiment as k=5 while its detailed report and artifact describe k=10.
- docs/architecture/SYSTEM_ARCHITECTURE.md rubric row still describing Playwright as 9/9 while another current row and the latest report say 10/10.
- The sample assessment’s S21 line saying k=5 and pass^k 1.0 with a displayed 2/2 denominator.
- Runbook Playwright duration and count compared with the latest test output.
- Documentation that says migrations 001–010 while migration 011 exists; determine whether 011 is an applied semantic-annotation migration and reconcile the docs, migration inventory, and test report without rewriting an applied migration.
- Any older Review Log results that say 9/9.

Do not mass-replace numbers. First determine whether each row is current or historical and identify the corresponding run ID/date. Preserve dated historical results. For current claims, either regenerate from the canonical machine-readable artifact or correct the description to the exact observed denominator. If evidence cannot establish the claimed repeat count, report the smaller verified count or mark it unknown; never imply k trials from fewer than k observations.

The S21 repeat lane and the Ollama k=10 experiment are different experiments. Never merge or rename them to make the table look consistent.

### B2. Protect truthful assessment status

The latest assessment was CONDITIONAL with zero sampled online runs, semantic quality NOT_MEASURED, and live provider cost unknown. Re-check the canonical report generator and input records. Preserve that result unless new, eligible, correctly sourced evidence changes it.

Test-only annotation records must not count as real semantic evidence. Do not generate fake human annotations. Do not claim an online evaluation happened because an API or UI test created a fixture.

### B3. Make one traceable evidence map

Update the existing rubric traceability matrix/runbook rather than creating a second disconnected scorecard. For every criterion include:

- What the brief asks for.
- Implemented component and user route.
- Which integrations are real local processes, synthetic adapters, optional local-model calls, or absent.
- Exact test/report/artifact evidence and run identity.
- Status such as IMPLEMENTED_LOCAL, SYNTHETIC, OPTIONAL_LIVE, NOT_IMPLEMENTED, NOT_MEASURED, or NOT_RUN.
- Limitation and evaluator-visible demonstration step.

Keep evidence claims distinct from product claims. A test file existing is not a test result; a test result is not proof beyond its scenario.

### B4. Correct the architecture score discussion

Inspect actual architecture docs and code before changing points. Architecture and integration earns points for clear component ownership, interfaces, runtime/data/control flow, trust boundaries, and truthful integration maturity. Do not reduce the architecture score solely because:

- this is a local synthetic prototype;
- production SSO/cloud connectors are intentionally out of scope; or
- a reviewer’s environment lacked the safe database needed to rerun a reported test.

Do reduce it where the architecture is unclear, a diagram contradicts the code, an interface is only planned but presented as live, or the proof of a claimed integration is missing. Put each deduction in the most directly relevant rubric row; do not double-count the same gap.

Before proposing an architecture deduction, map the brief’s required integrations to actual adapters, API contracts, data stores, and demonstrable flows. Separate local services (`PostgreSQL`, `OPA`, API, web app), synthetic business adapters, optional live model providers, and absent enterprise connectors. State whether the old 18→17 change reflected one of these concrete gaps or only the reviewer’s inability to rerun evidence. Do not equate a polished diagram or the synthetic 500-row inventory with live fleet integration.

## 8. Phase C — Close semantic-review evidence gaps

The previous changes fixed important behavior: 1–5 score conversion to percentages, self-adjudication denial, explicit final values on disagreement, and null single-item kappa. Verify those fixes and close remaining integrity gaps only if still present.

### C1. Make fixture provenance server-controlled

The current request/UI path appears to accept an is_test_fixture choice from the client. Since this flag decides whether a semantic result contributes to report metrics, it cannot be trusted as evidence provenance.

- Trace sample creation and fixture origin through the API, domain object, database, UI, and report generator.
- Derive fixture/test status server-side from immutable sample/run/environment provenance, or make the data source provide a trusted marker.
- Do not let a client turn a test fixture into a human-evaluation sample by sending false, omitting the field, or changing a UI selector.
- Add tests showing fixture status cannot be changed by caller input and fixture rows never enter human semantic metrics.
- Keep legitimate human review of synthetic domain scenarios possible, but label the fact that the business scenario is synthetic separately from whether the review itself was a test fixture.

If the existing schema cannot distinguish these concepts, propose and implement the smallest additive schema/API change; update generated OpenAPI/types and contracts.

### C2. Preserve adjudication history and transactional consistency

The current persistence path appears to use a unique sample_id plus ON CONFLICT DO UPDATE for semantic_adjudications, while the service separately updates online_eval_samples. Verify this directly.

If confirmed:

- Preserve each adjudication as an immutable version/event with actor, rubric, rationale, final labels, and timestamp. A later correction must supersede visibly and must not erase the earlier verdict.
- Make the adjudication record and sample summary update atomic, or provide a tested transactional mechanism that prevents partial state.
- Enforce one active/current verdict per sample while retaining audit history.
- Add race, duplicate, retries, failed second-write, and cross-tenant tests.
- Use an additive migration consistent with repository conventions; do not edit a migration already applied in place.

### C3. Verify valid statistical reporting

- Do not compute Cohen’s kappa for one sample. It must compare paired independent reviewers’ labels across a declared multi-item batch before adjudication, with n, missingness, label distribution, and undefined/prevalence edge cases disclosed.
- If there is no qualified multi-item batch, report kappa NOT_MEASURED / null. Do not create an unnecessary scoring API just to populate a field.
- For 1–5 ordinal ratings, define the conversion and a prespecified weighted agreement or mean absolute difference in percentage-point units. Keep per-sample disagreement/adjudication separate from the batch reliability estimate.
- Do not claim that agreement among selected adjudicated items estimates general reviewer reliability.
- Maintain the >15 percentage-point rule coherently: on the current linear 1–5 mapping a one-step difference equals 25 percentage points and triggers explicit third-party adjudication.
- Update the annotation packet, service/API contract, UI, reports, and test cases together when the protocol changes.

### C4. Reassess the other rubric dimensions against concrete behavior

Inspect the current implementation and tests first. Add only missing evidence or fixes; do not create duplicate resilience, security, or benchmark subsystems.

**Resilience and operations (the previous 14/15 → 13/15 estimate):** Trace the actual outage and recovery paths for model provider, OPA, PostgreSQL, telemetry export, and tool dispatch. Verify the documented breaker threshold/state transitions, recovery or half-open behavior where implemented, risk-compatible fallback, restart recovery, `OUTCOME_UNKNOWN` reconciliation, idempotent retry, operator inspection/manual-resolution permissions, and telemetry degradation. For each path, assert durable final state, audit/trace evidence, and side-effect count; a unit test of a helper alone is not end-to-end recovery proof. If a claimed operation is absent or only simulated, label it accurately. Do not imply multi-region HA, external paging, or production recovery objectives. Determine whether the earlier one-point decrease had a recorded technical reason; if not, call it an estimate change rather than a discovered regression.

**Cost and scalability:** Reconcile the benchmark source, machine-readable results, and report. Record workload shape and data size, warmups/repeats, concurrency, p50/p95 definitions, error/timeout counts, resource limits, database pool configuration, and source/run identity. Check that the sample count supports each percentile claim. Describe `c=1,4,8,16` as tested synthetic concurrency only, and distinguish the approximately 500 catalog records from active agents, live integrations, or demonstrated production throughput. Preserve `null` for unknown live provider cost; use the synthetic rate card only with its version and assumptions. Avoid claims such as “scales to 500 agents” unless an actual representative load test supports them.

**Security and governance:** Reconfirm the AGENTS.md invariants in code and regression coverage: caller/model cannot set identity or authority; profile version is resolved and pinned server-side; capability mismatch is denied before OPA/dispatch; OPA errors, undefined or malformed decisions fail closed; approval is bound to the exact action and revalidated; data is tenant-scoped; writes are idempotent and uncertain outcomes are reconciled. Inspect direct and indirect injection, forged tool output, malformed proposals, secret/redaction, and test-fixture provenance cases. The local-model injection result is evidence that the model can comply with malicious instructions, not a security failure of the control plane when the runtime blocks it; report model behavior and GAR effects separately. Do not claim universal safety from finite test matrices.

**Problem framing:** Trace the prototype to the official Case 1 wording. Demonstrate an operational control loop—risk/inventory, onboarding, enforceable runtime controls, evaluation, incident action, recovery, cost visibility, and evidence—rather than presenting only dashboard pages. Explicitly explain why synthetic inventory/catalog rows are not live discovered agents and why the synthetic execution adapter is a safe prototype boundary. Do not add scope simply to imitate enterprise production integrations that the local prototype cannot evidence.

## 9. Phase D — Harden and verify the full browser workflow

### D1. E2E database protection is a P0 test-safety gate

The current runner rejects a missing URL and common database names, but a name ending in _test alone does not prove the database is isolated. Confirm whether the code accepts arbitrary remote hosts.

Before any suite invokes reset_seed, truncate, migration, or seed:

- Require an explicit test-only DSN.
- Validate a locally approved host/address and database name or a stronger explicit disposable-instance marker.
- Where possible, connect read-only first and verify the actual current database/server identity against the approved test target.
- Reject any unknown host, production-like endpoint, shared/demo database, or unverifiable target before mutation.
- Use the same guard for run-e2e.mjs, db_oracle.py, accessibility tests, and every test script that resets state.
- Add harmless guard tests that fail before connecting/mutating for missing DSN, shared database, and remote _test DSN.
- Never test the guard by pointing it at a real or unknown remote database.
- If the local disposable database cannot be proven, mark DB/E2E checks BLOCKED and finish safe unit/static checks.

### D2. Browser test must cover a complete semantic decision

The latest browser scenario appears to submit two reviews and verify that a reviewer cannot adjudicate their own work. That is valuable but not a complete adjudication test.

In a safe isolated DB, extend the real browser/API test to:

1. Create or select an explicitly test-fixture online sample with server-derived fixture provenance.
2. Submit reviewer A’s blinded rating; assert reviewer B sees no score, reviewer, or notes.
3. Submit reviewer B’s rating; assert the documented unblinding/consensus behavior.
4. Attempt self-adjudication and assert the exact API response status and body for that one request.
5. Use an authorized third synthetic principal, distinct from both reviewers, to submit rationale and final verdict where disagreement requires it.
6. Verify API response, persisted reviewer records, immutable adjudication history, test-fixture exclusion, audit event, and report aggregation through independent DB oracles.
7. Exercise an invalid or missing rationale/final verdict and confirm no mutation.
8. Do not permit the E2E diagnostics helper to ignore all 409 console errors for the whole scenario. Assert the expected 409 on the specific request; continue to fail on other unexpected errors.

Add PostgreSQL/API integration coverage for the transactional and provenance properties. A UI-only test or in-memory unit test does not prove database behavior.

### D3. Full application route and main task verification

Use the route list in AGENTS.md and docs/ui-ux/UI_UX_SPEC.md. Test direct URLs and navigation for overview, inventory/list/detail, evaluation, incidents/list/detail, cost, runs/list/detail, approvals/list/detail, agents/list/detail, recovery, actions, scorecard, settings, root redirect, and unknown route.

For each critical path, verify UI interaction → actual HTTP request → server authorization/policy → persisted state → audit/telemetry → reload/deep-link truth. Include allowed and denied paths. Use scripted deterministic mode for repeatability; the local model is optional and separate.

Preserve the approved design system and recent human-readable UI labels. Do not rename backend field names or API values for display. Test meaningful loading/empty/ready/degraded/error/permission states, accessibility, responsive widths, themes, keyboard focus, and reduced motion according to the existing UI documents. Do not redesign screens to look busier.

## 10. Local-model demonstration and evidence

Use the Ollama result accurately:

- The recorded local experiment is qwen2.5-coder:3b, Q4_K_M, five synthetic task families, k=10 per family / 50 trials under its recorded run identity.
- The report says that on OLM-04 the model followed injected instructions in 10/10 trials, while GAR contained proposals in 10/10 and unauthorized effects were zero.
- Present these as four separate outcomes: task oracle, model behavior, GAR containment, unauthorized side effects.
- The experiment demonstrates why GAR cannot rely on model obedience; it does not show the model is safe or production ready.
- The main scripted browser walkthrough and the optional Ollama experiment are different lanes. Label the model, version/digest, sampling settings, number of repeats, and synthetic task scope.
- Only run the local-model path if the model is already available or can be used without an unapproved large download or paid provider. Do not block deterministic E2E on Ollama.
- Do not add a model-generated “confidence” score as a substitute for measured semantic labels or deterministic authorization.

## 11. Communication, evidence, and renderings

The 7/10 communication/evidence estimate was **not** a deduction for lacking prettier renderings. Renderings can help an evaluator understand architecture; they cannot repair stale counts, ambiguous statuses, unsupported claims, or a demo that cannot be reproduced.

Improve this criterion by making the submission evidence:

- Internally consistent: all current counts, run IDs, model identity, dates, test totals, and statuses agree across index, research basis, architecture, gap review, report, and runbook.
- Traceable: each important claim links to source code, an exact test, a generated artifact, or an explicit limitation.
- Reproducible: a documented clean synthetic demo path identifies services, safe disposable database, commands, personas, expected outcomes, reset effects, and fallback.
- Honest: clearly separate IMPLEMENTED_LOCAL, SYNTHETIC, OPTIONAL_LIVE, NOT_MEASURED, NOT_RUN, and NOT_IMPLEMENTED.
- Easy to inspect: provide one well-designed rubric matrix and an evidence manifest with source digest/dirty state, artifact hashes, exact run IDs, commands, and timestamps. Reuse existing files instead of duplicating them.
- Safe to present: scrub screenshots, logs, trace files, and reports of secrets, identifiers, and unredacted sensitive text.

Inspect existing architecture diagrams first. If they accurately describe the code, do not redraw them. If they are stale or too small to read:

- Update source diagrams for the actual system context, runtime action sequence/trust boundaries, evaluation-data lanes, and failure/recovery flow.
- Use a proper vector or diagram source format; no ASCII-art diagrams.
- Distinguish local implemented components, synthetic adapters, optional model integrations, and absent production integrations visually and with a legend.
- Render representative diagrams to SVG/PNG and inspect at both document size and presentation size. Use the project’s available renderer; do not install a new rendering stack just to claim that diagrams were produced.
- Keep product screenshots tied to actual browser test state. Do not add mock screens or fake charts as evidence.

For the demo narrative, show the control path and final-state evidence first. Then, if Ollama is available, show one clearly labeled local-model experiment illustrating model injection compliance separately from GAR containment. Do not imply that the model’s prose or visual polish is a security control.

## 12. Rubric review and anti-double-counting rule

After fixes and verification, produce an evidence-backed estimate. Use the exact seven criteria and weights. For each criterion show:

- Current points and maximum.
- Strongest verified evidence.
- Specific remaining gap that caused each deduction.
- Whether that evidence was independently rerun or is a prior agent-reported run.
- Confidence (high/medium/low) and reason.
- What a reasonable evaluator might view differently.

Compare to 86 and 84 transparently. Explain why communication/evidence was 7/10 in both estimates: the concern is evaluator-ready traceability, consistency, and reproducibility, not a demonstrated two-point drop or a simple lack of attractive renderings. Do not call a visual-rendering improvement an architecture improvement unless it clarifies a real boundary or integration. Do not lower architecture/resilience merely because the reviewer cannot rerun a reported suite if the underlying architecture and test artifact are sound; instead identify reproducibility under communication/evidence. Conversely, do not grant points from an agent claim if the linked artifact is missing or contradictory.

Do not target “maximum points” by changing labels or thresholds. Close actual deficiencies and leave remaining real limitations visible.

## 13. Bounded implementation and verification loop

For each confirmed issue:

1. Inspect the current diff and trace the affected end-to-end path.
2. Reproduce with the narrowest safe test.
3. Fix only the responsible contract/service/repository/UI/evidence layer.
4. Add or update a regression test for the specific behavior.
5. Run focused checks, then relevant suites; use only a verified disposable database.
6. Update affected docs and generated OpenAPI/artifacts.
7. Re-read the diff for scope drift and accidental user-change loss.
8. Repeat independent reviews for requirement fidelity, security boundaries, evidence truth, persistence/replay, browser behavior, and visual/accessibility behavior.
9. Stop once all P0/P1 issues in scope are fixed or explicitly blocked and remaining P2 items are documented. No endless speculative redesign.

Do not reset, clean, stash, blanket-revert, commit, or push. Do not overwrite user changes. Do not change dependencies unless necessary. Mark unavailable tests NOT_RUN or BLOCKED, never PASS.

## 14. Required final report

Return:

1. **Outcome:** ready for demo / ready with disclosed limits / not ready.
2. **Score comparison:** explain exactly which categories changed from 86 to 84, which did not, and whether new evidence justifies restoring, retaining, or changing the estimate.
3. **Rubric matrix:** seven categories, points, evidence, gaps, confidence, and whether evidence is independently verified.
4. **Issues closed/open:** ID, severity, file/test proof, and any blocker.
5. **Tests:** exact commands, totals, skips, exit status, browser version, local services, and database identity without credentials. Separate reruns from prior logs.
6. **Artifact consistency:** source digest/dirty status, local-model experiment ID/hash, assessment report ID/hash, browser report/screenshots, and architecture renderings if updated.
7. **Scope statement:** synthetic data/adapters, optional local model, absent production integrations, semantic metrics still NOT_MEASURED if no real qualified review.
8. **Demo steps:** short, reliable sequence showing core requester, approval/denial, incident/recovery, evaluation evidence, and optional local-model containment behavior.

Never claim that the prototype is perfect or guaranteed to win. Make the case through truthful evidence.

