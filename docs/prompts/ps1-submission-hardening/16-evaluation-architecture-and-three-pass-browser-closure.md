# Prompt 16 — Evaluation Design, Architecture Integration, and Three-Pass Browser Closure

> **Use this as one end-to-end coding-agent task for the current PS1 prototype.** It is grounded in the checked-in product, evaluation, and UI specifications. First audit the current state, then fix only confirmed gaps, and finish with three complete, visible-browser verification passes. Do not treat an earlier score, agent summary, test file, diagram, or screenshot as proof.

## 1. Objective

Improve the **measured quality and demonstrability** of the existing Governed Agent Runtime (GAR) for Case 1, **Resilient and Governed AI Agent Platform**, with special attention to:

1. **Evaluation design (20 points):** representative cases and datasets, credible baselines, well-defined metrics and thresholds, grader limits, sampling/repeats, regression controls, and human review.
2. **Architecture and integration (20 points):** a clear, code-accurate control plane, explicit trust/data boundaries, complete local vertical slices, truthful integration maturity, and visible failure semantics.
3. **Browser verification:** inspect every current route, every visible interactive control, and the end-to-end workflows through the running application in a visible browser, then repeat the same complete matrix three times with fixes between passes.

The goal is a stronger working prototype and evidence package, not a higher number written into a scorecard. Do not hard-code a score, manufacture measurements, relax a threshold after seeing results, or add unrelated features to make the application look larger.

## 2. Requirements authority and mandatory reading

Before changing implementation, read AGENTS.md and follow its required order exactly:

1. docs/README.md and docs/PRD.md
2. docs/TRD.md and docs/architecture/SYSTEM_ARCHITECTURE.md
3. docs/backend/BACKEND_SPEC.md and docs/backend/API_AND_DATA_CONTRACTS.md
4. docs/workflows/WORKFLOWS.md and docs/quality/SECURITY_AND_EVALUATION.md
5. docs/architecture/PIPELINE_ARCHITECTURE.md
6. docs/ui-ux/DESIGN_SYSTEM.md and docs/ui-ux/UI_UX_SPEC.md before any UI work

Also inspect:

- The official Case 1 statement and scoring rubric in C:\Users\tms10\Downloads\Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf (especially pages 1–3 and 7).
- docs/CODING_AGENT_GUIDE.md, docs/RESEARCH_BASIS.md, docs/papers/PAPER_SUMMARIES.md, the current submission runbook and generated assessment reports.
- The current source, migrations, API schema, frontend routes/components, existing test suites, and any current dirty-worktree changes relevant to the work.
- Existing hardening prompts only as navigation; current repository state and the official brief take precedence.

If the official PDF is unavailable, record that and use the repository’s mapped requirements only as a navigation aid. Do not invent missing official requirements. If the brief conflicts with a spec or invariant, stop implementation of the conflicting item and report the exact conflict.

## 3. Product boundaries and non-negotiable invariants

GAR is a governed agent operations platform, not a dashboard-only product. The intended control path is inventory and risk context → explicitly authorized profile → bounded model proposal → registered-capability check → policy decision → exact human approval when required → scoped adapter → durable result/audit → evaluation, incident handling, and recovery.

Preserve all AGENTS.md invariants, including:

- Model output is untrusted and cannot set principal, role, tenant, capability, or profile version.
- Resolve the caller-selected profile against the authorized registry and pin its immutable version at run creation.
- Every tool call passes schema validation, independent registered-agent capability validation, policy enforcement, and an allowlisted adapter.
- Capability mismatch is an audited AGENT_REGISTRY deny with CAPABILITY_NOT_REGISTERED; it skips OPA and tool dispatch.
- OPA errors, undefined/malformed results, and unsupported obligations never authorize protected actions.
- Human approval is bound to the exact action and revalidated before dispatch.
- Use idempotency where supported; reconcile uncertain results before retrying a write.
- Keep synthetic fixtures distinguishable from genuine runtime samples and human review.
- Use deterministic final-state oracles for authorization and state correctness; a model grader is advisory and never authorizes.
- Do not claim universal safety from finite tests.

Keep the prototype’s real scope explicit throughout UI, reports, diagrams, and demo language:

- The approximately 500 inventory records are synthetic catalog entries, not live integrations or 500 concurrent agents.
- Only explicitly onboarded synthetic profiles execute through GAR.
- PostgreSQL, OPA, the API, and the synthetic expense adapter are local prototype components. Ollama/Gemini behavior is optional and must be identified by its actual active configuration.
- Production SSO, cloud discovery, real payment/ERP execution, live vendor billing, and multi-region operations are not implemented unless current code proves otherwise.
- Unknown values remain UNKNOWN, null, or NOT_MEASURED; they are never fabricated or silently converted to zero.
- Do not build the out-of-scope standalone /policies page or broad P2 analytics in this task.

## 4. Phase 0 — Read-only baseline and gap ledger

Before edits:

1. Record the current branch/commit, dirty state, source digest, and relevant report/artifact IDs. Do not clean, stash, revert, overwrite, commit, or push user work.
2. Map each requested improvement to current code, API contract, migration, UI, test, and report evidence. Label every finding CONFIRMED, ALREADY_COVERED, NOT_REPRODUCED, or BLOCKED.
3. Compare the current architecture and evaluation documents against the actual code and official rubric. Search for stale migration counts, old test totals, stale model/repeat identifiers, contradictory diagrams, and mismatched evidence digests. Do not bulk-replace counts; identify the run each number belongs to.
4. Build a route/control inventory from the actual router and rendered UI. The expected route set is listed in §8; reconcile it with the current source rather than assuming it has not changed.
5. Make a prioritized issue ledger with severity, evidence, proposed smallest correction, acceptance condition, and the rubric item it improves. Do not implement speculative redesigns.

## 5. Phase 1 — Improve evaluation design with defensible evidence

Use docs/quality/SECURITY_AND_EVALUATION.md, docs/architecture/PIPELINE_ARCHITECTURE.md, the assessment report, and docs/RESEARCH_BASIS.md as the design baseline. Extend the canonical documents and code paths rather than creating a second, disconnected evaluation subsystem.

### 5.1 Keep evaluation lanes separate

Verify and preserve explicit separation between:

1. **Deterministic checks:** schema, authorization, capability, policy, approval, final database state, idempotency, and safety invariants. These are authoritative for safety outcomes.
2. **Advisory quality grading:** rule-based or model-based relevance, groundedness, and answer quality. Record grader name/version, rubric, inputs, and uncertainty. Graders cannot waive deterministic failures or allow actions.
3. **Human review:** qualified annotation against a versioned rubric, with reviewer identity separation and adjudication history. Synthetic test annotations are test fixtures and never count as human-quality evidence.
4. **Bounded response/remediation:** incident/containment or human takeover governed by explicit policy and auditable state transitions.

If the current code already implements a lane, verify its provenance and end-to-end use; do not rebuild it just to rename it.

### 5.2 Make the benchmark reproducible and representative

Audit current scenario families, S01–S25, RT01–RT06, stochastic repeats, local-model experiments, online samples, and semantic annotations. Close only evidenced coverage gaps. The evaluation manifest or canonical report must identify, at minimum:

- Dataset/case-set version and content hash; case ID; task family; risk tier; synthetic/runtime/human provenance; expected state or rubric; and any exclusions.
- Model/provider identity and version when used, prompt/config version where available, policy/profile/build versions, random seed, and run timestamp.
- Number of unique task cases n, repeats k per case when applicable, total attempts, pass denominator, missing/invalid cases, and failure reasons.
- The baseline being compared, the change under evaluation, and whether the result is a regression, improvement, or inconclusive.
- How samples were selected, what population they represent, and any selection bias.

Use the current deterministic scripted configuration as a repeatable control baseline. If a local model is available and already supported, run it as a separate behavioral experiment with the exact model tag/digest and quantization captured. Do not make local-model availability a safety bypass or a precondition to deterministic authorization checks. Do not install a large model or new dependency without a clear need and a small, reversible plan.

Apply the research concepts only within their evidence limits:

- Use final-state task oracles and repeated stochastic trials as motivated by τ-bench; report GAR’s own cases and results, never copy benchmark scores.
- Cover direct/indirect injection and unsafe tool paths informed by Agent Security Bench; mapped controls are not proof of prevention.
- Use a lifecycle risk process consistent with NIST AI RMF’s Govern/Map/Measure/Manage framing without claiming NIST certification.
- Keep telemetry attributes allowlisted and redacted; do not persist raw prompts, secrets, or sensitive arguments for evaluation convenience.

### 5.3 Define metrics, thresholds, and decision rules before running

For each metric, document: numerator, denominator, eligible population, exclusions, source, owner, evaluation lane, threshold, threshold rationale, and action if it fails. Include relevant metrics from the brief, such as:

- Task success based on exact final-state oracle, not the model’s self-report.
- Unauthorized side effects / policy violations, with a zero-tolerance deterministic gate for protected actions.
- Safety and injection behavior with attack-family and risk-tier denominators.
- Groundedness, relevance, hallucination/unsupported-claim rate only when the corresponding reference/rubric and qualified grading data exist.
- Latency percentiles with sample count and measurement window.
- Token/provider cost only when actual usage and a source-backed price basis exist; otherwise report null/unknown.
- Reliability, failure recovery, and evaluation coverage with explicit case and attempt denominators.

Choose and justify acceptance thresholds before viewing the candidate results. Use separate gates by risk tier where the current requirements warrant them. Never tune a threshold simply to pass the current build. Report confidence/uncertainty appropriate to the sample size; do not imply broad reliability from a handful of cases. Clarify that pass^k means the exact chosen probability/repeat calculation over the stated task set and repeats. Do not conflate “2 task samples, each repeated 5 times” with “10 unique tasks.”

Human review requirements:

- Keep the annotation rubric versioned and examples/rules understandable to reviewers.
- Preserve independent reviewer records and explicit adjudication/supersession history.
- Use agreement statistics only for a suitable batch with sufficient examples; never report a per-single-sample kappa.
- State reviewer count, sample count, disagreement handling, and known subjectivity.
- If there is no real eligible reviewer batch, leave semantic quality NOT_MEASURED. Do not make one up to increase the score.

### 5.4 Validate the evaluation pipeline end to end

Verify that one eligible, correctly sourced sample can be traced from its source event through the selected grader/reviewer lane, persisted result, report aggregation, and UI. Verify that test fixtures stay excluded from runtime semantic counts and that report status becomes more positive only when the underlying acceptance requirements are actually met.

Add or repair regression cases for:

- A deterministic pass and a deterministic failure with final-state proof.
- A risk-tier or attack-family case that would expose a missing control.
- Missing data, empty sets, unsupported metrics, invalid provenance, and undersized samples.
- Conflicting human annotations, third-party adjudication, and immutable supersession.
- Report aggregation that preserves unknowns and denominators.
- A model grader disagreement with the deterministic oracle; deterministic safety outcome must remain authoritative.

## 6. Phase 2 — Strengthen architecture and integration evidence

Do not use generic architecture labels as a substitute for interfaces. Trace the actual code and produce/update the canonical system architecture, pipeline architecture, API/data contracts, integration matrix, and evaluation cases together when behavior changes.

### 6.1 Trace the actual vertical paths

For at least these flows, map browser request → HTTP route/schema → identity/dependency → application service → domain/policy decision → repository/database → OPA/tool adapter as applicable → audit/telemetry → response/UI state:

- Run creation through a governed tool action and persisted final state.
- Capability mismatch denied before OPA and before tool dispatch.
- Policy deny and approval-required paths, including approval/rejection and pre-dispatch revalidation.
- Uncertain write outcome through reconciliation, with no blind retry.
- Inventory observation versus explicit profile onboarding/activation.
- Evaluation run/sample/provenance/review/adjudication through truthful report aggregation.
- Incident detection/containment/resolution and operational recovery.
- Cost/budget data with source, window, and unknown-value behavior.

For each arrow, cite the concrete module, endpoint, event/table, contract, or test. Mark anything absent as absent or planned; do not draw planned functionality as a connected implementation.

### 6.2 Produce an integration and trust-boundary matrix

For each real local, synthetic, optional, or absent integration record:

- Component and owner; real maturity (IMPLEMENTED_LOCAL, SYNTHETIC, OPTIONAL_LIVE, NOT_IMPLEMENTED).
- Interface/protocol and canonical request/response or persisted entity.
- Identity and trust boundary; who can call it and how authorization is enforced.
- Timeout, failure, retry/idempotency, reconciliation, and transaction semantics.
- Telemetry/evidence emitted and its redaction/provenance.
- Contract/vertical test proving the exact behavior and its last result/run identity.

At minimum distinguish browser, API, Postgres, OPA, model adapters, synthetic business adapters, telemetry/evaluation, and any absent enterprise connector. Never imply the 500 catalog rows are integrated agents. Add no microservice, message broker, vector store, or external connector unless a demonstrated requirement needs it and the system can support it.

### 6.3 Reconcile architecture diagrams and contracts

Update the system-context and pipeline diagrams so they match current source, migrations, and testable flows. If a diagram uses Mermaid, ensure the syntax is valid and report whether it was actually rendered. If a professional SVG is present, update it only when its contents can be checked against the source. Reconcile migration ranges, module names, route names, statuses, and integration maturity across architecture, API, workflow, runbook, and report docs.

The architecture must communicate the control plane and execution boundary clearly: model output remains untrusted; server identity/profile/capability are authoritative; OPA does not replace the independent registry gate; approval is action-bound; tool execution is allowlisted; unknown outcomes are reconciled; telemetry is redacted; and evaluation lanes stay separate.

### 6.4 Prove the integrations

Where a vertical integration is claimed, verify an actual cross-layer path with deterministic state assertions and appropriate contract tests. Include both success and negative/failure paths. Prefer focused integration tests over broad test counts. OpenAPI schemas must match frontend API types; migrations and repository contracts must match current entities; OPA contract behavior must match the PEP’s fail-closed handling.

Do not claim the full browser-to-PostgreSQL/OPA path if only mocked frontend tests or isolated unit tests were run. Label test evidence as unit, contract, integration, or browser/system and tie each report to the current source snapshot and exact run.

## 7. Phase 3 — Safe visible-browser setup

The main browser verification requested here must happen in a **visible, headed browser UI** connected to the running local application and its actual local backend. Use the available browser-control/UI interaction facility (for example, the connected browser or computer-use tool) and observe the rendered page after each meaningful action.

**Do not use npx playwright test, npm run test:e2e, a Playwright terminal report, or a headless screenshot as a substitute for this browser examination.** Existing Playwright suites may be run as supplementary regression checks after manual browser verification, but they do not count as one of the three visible-browser passes. Record any supplementary automation separately.

Before interacting:

1. Start only the documented local prototype services. Record browser, app, API, OPA, and database versions/status without exposing credentials.
2. Confirm the exact database is disposable and test-only. Before any reset/seed, use the repository’s guard and verify the database name is the intended *_test database with a read-only identity check. If that cannot be established, do not reset or mutate it; report the blocker and continue only with safe read-only inspection.
3. Confirm all external model/tool integrations are disabled or clearly synthetic for this run. Do not send real requests, credentials, payments, employee data, or production changes.
4. Use synthetic demo identities provided by the current application. Do not assume a role or authorization from a screen label; verify server outcomes.
5. Use unique test records or a verified test-only reseed between passes so one pass does not accidentally hide defects in the next.

If a required service or visible-browser control is unavailable, do not claim browser verification. Complete the safe audits, record BLOCKED/NOT_RUN with the exact missing dependency, and state the smallest step needed to resume.

## 8. Phase 4 — Route, control, workflow, and state matrix

Discover and record every visible interactive element on every current route, including sidebar links, mobile drawer controls, buttons, icon buttons, tabs, filters, sort controls, pagination, menus, dialogs, form inputs, refresh controls, and links embedded in cards/tables. For each, record its accessible name, precondition, action, expected API/state effect, observed result, and status (PASS, FAIL, BLOCKED, NOT_APPLICABLE). A disabled control must visibly and accessibly explain why; do not force-click it.

Verify the current route set from web/src/App.tsx; at minimum it currently includes:

| Route | Required coverage |
|---|---|
| /overview | Summary values, data window/provenance, all cards/links, navigation to relevant work areas; no invented success or cost numbers. |
| /inventory | Search/filter/sort/pagination/refresh controls; risk/provenance labels; open an asset; verify observed-only assets do not execute. |
| /inventory/:assetId | Valid and unknown IDs; details, assessment, lifecycle/onboarding controls only when available and authorized; verify resulting server state. |
| /evaluation | Catalog selection, offline run controls, online sample/review/adjudication controls as available; verify provenance, reviewer permissions, fixture exclusion, denominators, and honest NOT_MEASURED states. |
| /incidents | List/filter/refresh/detect controls; no incident is fabricated as a successful production event. |
| /incidents/:incidentId | Valid and invalid IDs; triage, contain, resolve and audit paths; verify role gates and state transition restrictions. |
| /operations/cost | Date/window/profile filters, cost and capacity views, unknown values, budget/anomaly actions; no fabricated USD or savings. |
| /runs | Create/run-list filters, pagination, refresh, open details; verify owner scoping and idempotency behavior. |
| /runs/:runId | Timeline, approval navigation, cancellation only when allowed, failures/denials/limits; verify user-facing state matches backend. |
| /approvals | List/filter/refresh and navigation; verify role and ownership scope. |
| /approvals/:approvalId | Exact action/target/arguments, approve/reject, duplicate/stale/expired/self-approval denial where supported; verify actual final state. |
| /agents | Profile list/search/filter and lifecycle controls; distinguish synthetic inventory from executable profiles. |
| /agents/:profileId | Profile details/version/capabilities/risk; lifecycle changes only if documented and authorized; verify version pinning and audit. |
| /recovery | Recovery queue/status/inspection/reconcile/manual resolution as supported; no retry before reconciliation; evidence required for resolution. |
| /actions/:actionId | Valid and invalid IDs; exact action state, executions, reconciliation and resolution evidence; no unsafe retry control. |
| /operations/scorecard | Criteria, counts, statuses, windows, and source traceability; empty/unknown values remain explicit. |
| /settings | Theme, density, reduced motion, and auto-refresh preferences; verify persistence is presentation-only and does not alter server role or policy. |
| / and unknown route | Root redirect and not-found navigation/recovery behavior. |

For list/detail routes, test a valid seeded record and an invalid or unavailable identifier. Test empty, loading, stale/degraded, and error states where safely reproducible. Do not create fake success data to force a state.

Across screens, test these connected workflows:

1. Requester creates a run → opens the run → sees correct status and timeline.
2. A governed action requiring approval → a different authorized approver inspects the exact payload → approve and reject branches → verify server decision, audit, and final synthetic state.
3. Denied/unauthorized or injected proposal → verify no protected state changed and the visible reason is safe and understandable.
4. Inventory discovery → risk assessment → explicit onboarding/activation if supported → verify observation itself grants no execution capability.
5. Evaluation task → eligible sample → review/adjudication by distinct reviewers → verify test fixtures do not become runtime semantic evidence.
6. Incident detection → triage → containment → resolution or documented safe terminal state.
7. Uncertain tool outcome → read-only reconciliation → evidence-backed manual resolution if needed; verify no duplicate write.
8. Cost/budget/scorecard path → verify source, units, sample size, and UNKNOWN/null presentation.
9. Settings and responsive navigation → verify local preferences only, drawer open/close, keyboard navigation, and browser back/forward.

For every interaction, observe the resulting rendered state and, where useful, the browser’s network/console panels. Confirm that expected API requests reach the local backend and that rejected requests produce the documented error state. Do not infer success from a button click or toast alone.

## 9. Three complete browser passes — mandatory loop

Complete **at least three full passes** over the same route, control, and workflow matrix in §8. Do not count a partial smoke test as a pass. Maintain a pass ledger with route/control/workflow counts and unresolved findings.

### Pass 1 — Baseline discovery and confirmed fixes

- Use a clean, visible browser session at desktop width.
- Visit every route; inventory and exercise every visible control and all workflows in §8.
- Capture exact failures, console/network errors, unexpected state transitions, inaccessible/dead controls, and visual/layout defects.
- Reproduce issues before changing code. Fix only confirmed defects using the smallest appropriate change.
- For each fix, add/update focused regression coverage and affected contracts/docs. Do not change expected results merely to silence a failure.
- Complete the pass ledger; do not mark a route passed if an interactive control there remains untested.

### Pass 2 — Full repeat after first fixes

- Start from a fresh browser session and a verified safe test state.
- Repeat the entire §8 route/control/workflow matrix, not only the previously failing items.
- Recheck every Pass 1 fix and look for regressions in adjacent routes, permissions, persistence, API behavior, and responsive navigation.
- Fix newly confirmed defects and update the issue ledger and targeted regression checks.

### Pass 3 — Final independent regression pass

- Start again from a fresh browser session and the same verified safe test setup.
- Repeat the complete §8 matrix a third time after all fixes.
- Verify all routes, visible controls, workflows, server effects, console/network state, and documented limitations.
- If Pass 3 finds a defect, fix it, rerun all affected workflows and routes, then repeat the complete final matrix until one clean final pass is obtained. Report the actual number of runs; never hide the additional rerun.

### Responsive and accessibility coverage in every pass

On each pass, check every route at the desktop target and inspect the complete route set at 1050, 760, 480, and 320 CSS-pixel widths. At each width verify no clipped content, unintended horizontal overflow, inaccessible actions, or broken tables/cards. Exercise mobile drawer open/close/navigation at the narrow breakpoints. Also verify keyboard-only navigation, visible focus, accessible names/labels, status/error announcements, 200% zoom/reflow, reduced-motion behavior, and both supported themes. Follow docs/ui-ux/DESIGN_SYSTEM.md and docs/ui-ux/UI_UX_SPEC.md; do not redesign the visual language.

## 10. Fix discipline

For every confirmed defect:

1. Record the route, user identity/role, precondition, steps, expected result, actual result, and evidence.
2. Identify the owning layer. Fix the root cause at the authoritative layer; do not patch a backend authorization flaw only in the UI.
3. Keep changes bounded, preserve existing behavior and user edits, and avoid unrelated dependency or framework changes.
4. Add or update a regression case appropriate to the defect. Automated tests support the manual browser result but never replace it.
5. Update every affected API contract, workflow, architecture/evaluation document, and evidence artifact in the same change.
6. Review the diff for data loss, secret leakage, scope creep, and contradictions.

Never reset or migrate a non-test database. Never use real credentials, production integrations, external payments, or real employee/business data. Do not weaken authorization or safety invariants to make a demo click succeed.

## 11. Required deliverables

Update the existing canonical docs where possible; avoid duplicate sources of truth. Deliver:

1. A concise evaluation-design update with dataset/manifest versioning, lanes, baseline, metric formulas/denominators, predeclared thresholds and rationale, sampling/repeat methodology, grader/human-review limits, regression policy, actual result, and remaining NOT_MEASURED items.
2. An architecture/integration update with code-accurate diagrams, vertical traceability, integration maturity matrix, trust boundaries, failure semantics, and test evidence.
3. A docs/quality/BROWSER_VERIFICATION_REPORT.md (or the existing canonical browser report if one exists) containing:
   - Browser/app/backend/OPA/database versions and run dates; test database identity only, never credentials/DSNs.
   - Three-pass ledger with exact route, control, workflow, responsive-width, and accessibility denominators.
   - Findings, reproductions, fixes, regression tests, and final status.
   - Console/network errors and whether each was expected, fixed, or blocked.
   - Sanitized screenshots or other browser evidence for the final pass, if safely capturable.
   - Checks run through a visible browser separated from supplementary terminal/automated suites.
4. Refreshed submission evidence/runbook and source/report/artifact hashes so the evidence matches the exact final source snapshot. Preserve dated historical results but label them historical.
5. A final rubric table with evidence and limitations. Re-score only after verification; do not promise a particular score or call the prototype production-ready.

## 12. Definition of done and final response

Done means:

- Confirmed high-priority evaluation and architecture/integration gaps are fixed or explicitly blocked with evidence.
- No false semantic, integration, capacity, security, or production claim was introduced.
- The complete visible-browser matrix has at least three completed passes; the final pass is clean after the last code change.
- No unexplained broken route, dead interactive control, unauthorized side effect, stale document claim, or critical console/API error remains.
- Relevant backend, API, migration, policy, frontend, and accessibility checks pass, or are truthfully marked NOT_RUN/BLOCKED with reason.
- All changes and reports correspond to one final source digest.

In the final response, summarize what changed, why it improves the rubric, what was actually verified, the exact three-pass totals, any blocked checks, remaining limitations, and the final evidence-backed score estimate. Clearly separate your own reruns from earlier agent logs. Never say “perfect,” “all tests pass,” “100% safe,” or “ready to win” unless the evidence exactly supports the narrower claim.
