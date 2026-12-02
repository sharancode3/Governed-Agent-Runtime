# Prompt 14 — Final Prototype Hardening and Full-Stack Browser Closure

> **Use this as the single final coding-agent task for the current PS1 prototype.** Work in order: audit, fix only confirmed defects, then verify the application through a real browser connected to its backend. Prior agent summaries, old scores, screenshots, and this snapshot are not proof. Recompute current state before acting.

## 1. Assignment and outcome

You are the senior engineer closing the existing **Governed Agent Runtime (GAR)** prototype for **Case 1: Resilient and Governed AI Agent Platform** in the IISc–Sonata competition.

Leave the existing prototype safe to demonstrate, internally consistent, and verifiably connected browser → API → PostgreSQL/OPA for its documented synthetic workflows. Work in two ordered phases:

1. Audit and fix confirmed defects in implementation, contracts, evidence, and documentation. Preserve behavior that is already correct.
2. Run full-stack browser verification against the actual local stack, inspect every documented route and critical interaction, fix only reproducible defects, and repeat verification.

This is closure work on the existing application. It is not permission to replace its architecture, redesign the visual language, add unrelated features, or claim a perfect score. Do not stop after a plan if safe local fixes and checks are possible.

A passing suite is evidence only for tested cases. Never claim universal safety, production readiness, 500 live connected agents, real multi-region failover, or a guaranteed competition score.

## 2. Product concept and competition alignment

GAR is an **operational governance and control platform** for tool-using AI agents, not a dashboard that only observes failures after damage.

Its lifecycle is:

1. Discover and represent a heterogeneous agent estate with provenance, unknown states, and risk rationale.
2. Separate cataloged/observed assets from explicitly onboarded executable profiles.
3. Evaluate profiles and behavior with versioned deterministic cases, bounded model experiments, sampled online signals, and appropriately qualified human review.
4. Mediate every action through server-derived identity, pinned profile, strict schema validation, registered capability gate, fail-closed OPA policy, exact human approval when required, and a scoped adapter.
5. Persist evidence and state; classify uncertain outcomes; reconcile before retrying a write.
6. Detect and triage incidents, contain safely, apply risk-appropriate fallback or safe stop, support human resolution, and preserve auditable rollback.
7. Track usage/cost with source and confidence labels; surface anomalies; keep optimization human-reviewed.
8. Give requesters, approvers, risk/evaluation staff, and operators views that reflect backend-enforced rules.

Keep these scope facts visible in UI, docs, reports, and demo language:

- Approximately 500 inventory records are **synthetic catalog entries**, not 500 live integrations or concurrent agents.
- Only explicitly onboarded synthetic profiles execute through the governed runtime.
- Scripted mode is deterministic demo/test behavior. Ollama is a separate bounded experiment; its output remains untrusted.
- PostgreSQL, OPA, the synthetic expense adapter, and browser demo identities are local prototype components.
- Production SSO, live cloud discovery, real payment/ERP execution, live vendor billing, and real multi-region recovery are outside the prototype.
- Unknown usage, cost, semantic quality, or samples stay null / NOT_MEASURED / UNKNOWN. Missing data is never zero or fabricated evidence.

Use the official Case 1 PDF and verify its wording. The repository’s reconciled rubric is:

| Criterion | Weight |
|---|---:|
| Problem framing | 10 |
| Architecture and integration | 20 |
| Evaluation design | 20 |
| Security and governance | 15 |
| Resilience and operations | 15 |
| Cost and scalability | 10 |
| Communication and evidence | 10 |

Use the rubric to organize evidence, not to award yourself points. PDF example thresholds are illustrative unless the team adopted and justified them. Tie every claim to current code, a test/measurement, or a labeled limitation.

## 3. Authority, reading, and research

Read AGENTS.md and follow its exact order before implementation:

1. docs/README.md and docs/PRD.md
2. docs/TRD.md and docs/architecture/SYSTEM_ARCHITECTURE.md
3. docs/backend/BACKEND_SPEC.md and docs/backend/API_AND_DATA_CONTRACTS.md
4. docs/workflows/WORKFLOWS.md and docs/quality/SECURITY_AND_EVALUATION.md
5. docs/architecture/PIPELINE_ARCHITECTURE.md
6. docs/ui-ux/DESIGN_SYSTEM.md and docs/ui-ux/UI_UX_SPEC.md before UI work

Also inspect the official Case 1 PDF (PS1 statement, deliverables, evaluation criteria, rubric), docs/CODING_AGENT_GUIDE.md, docs/RESEARCH_BASIS.md, docs/papers/PAPER_SUMMARIES.md, docs/ui-ux/UI_UX_ENGINEER_GUIDE.md, docs/quality/POST_IMPLEMENTATION_GAP_REVIEW.md, docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md, current reports, relevant code/migrations, and tests.

Authority order: official brief; AGENTS.md invariants; current PRD/TRD/contracts/workflows/research/UI docs; current source/migrations/tests/database/evidence; historical prompts and agent summaries as navigation only.

If the PDF is inaccessible, record that fact; use only traceable reconciled repo requirements and do not claim you checked the PDF. Research sources inform methods, not proof: τ-bench for state oracles/repeated trials; Agent Security Bench and OWASP for adversarial coverage; NIST AI RMF for lifecycle governance; OpenTelemetry conventions for trace attributes/redaction. Do not transfer external benchmark scores to GAR or claim certification/safety proof.

## 4. Non-negotiable safety and change constraints

Follow AGENTS.md:

- Model output cannot assign principal, tenant, role, capability, approval, policy outcome, or active profile.
- Every tool action passes strict schema validation, independent registered-agent capability validation, policy enforcement, and an allowlisted adapter.
- Resolve a caller’s profile selector against the active authorized registry at run creation and pin the immutable version.
- A capability mismatch is an audited AGENT_REGISTRY DENY with CAPABILITY_NOT_REGISTERED; skip OPA and tool dispatch.
- Positive configured P0 model-turn/action-proposal budgets are checked before work; invalid proposals count toward the limit.
- OPA errors, missing/malformed decisions, or unsupported obligations never authorize protected work.
- Approval is bound to the exact action and revalidated before dispatch.
- Use idempotency where supported; reconcile uncertain external results before retry.
- No real payment, employee, or production integration.
- Use deterministic scenarios for authorization/final state; report real-model repeat counts separately.
- Never claim universal safety from finite testing.

Also:

- Recompute branch/HEAD, dirty state, source digest, artifact IDs/hashes before editing. The current worktree has extensive modifications and untracked files; do not assume an old baseline or clean tree.
- Preserve all existing changes. Never reset, clean, blanket revert/checkout, stash, commit, or push.
- Inspect a file’s diff before changing it; keep edits local. Stop an individual sub-change if it would overwrite unrelated work.
- Do not expose secrets, DSNs, tokens, PII, or raw unredacted prompts in evidence or logs.
- Do not install/upgrade packages, download weights, call paid providers, or change environment configuration without a demonstrated necessity. Prefer pinned local dependencies.
- Do not reset, truncate, migrate destructively, or seed any database until its exact target is verified disposable and isolated. Never point tests at the user’s demo/dev DB.
- If an isolated DB, service, or human reviewer is unavailable, mark the dependent check BLOCKED/NOT_RUN, do safe independent work, and state what is needed.
- Ask no routine questions. Stop only for destructive-data ambiguity, specification conflict, or a decision that only a human can make.

## 5. Re-check these previously observed risks

These are leads, not facts. Reproduce each against the current tree and classify CONFIRMED, ALREADY_FIXED, NOT_REPRODUCED, or BLOCKED with file/test evidence.

1. SAMPLE_AGENT_ASSESSMENT_REPORT.md showed CONDITIONAL, zero sampled online runs, semantic metrics NOT_MEASURED, provider cost unknown, and runtime telemetry separated from capacity fixtures. Preserve these limits unless controlled evidence changes them.
2. The experiment report/artifact described qwen2.5-coder:3b, five task families, k=10 each / 50 trials; OLM-04 showed injected instructions followed by the model but contained by GAR. Some index/rubric rows appeared to say k=5 and/or Playwright 9/9 while a later ledger said k=10 and 10/10. Reconcile only records with the same run/test identity; preserve dated history.
3. Semantic annotation spans the rubric template, migration 011, assurance service, API/OpenAPI, evaluation UI, and tests. Prior inspection found a possible 0–100 documentation vs 1–5 API/UI mismatch, automatic averaging called adjudication, no enforced third distinct reviewer, single-item Cohen’s kappa, and a fixed generic UI note. Re-check before editing.
4. Existing Playwright appeared to render the semantic panel without submitting two reviewer scores or adjudicating end to end. Re-check latest specs; do not claim this workflow is covered unless it is.
5. Human-readable formatters existed but seemed concentrated in some pages. UI engineering guidance says human-first labels. Audit every route for raw enum/snake_case values shown as primary copy.
6. The E2E runner appeared to reset/seed before and after and had a fallback to a local gar-pg-dev / gar database when GAR_TEST_DATABASE_URL was absent. Prove this behavior; harden before running any E2E command.

## 6. Phase A — Read-only audit before edits

### A1. Baseline

Record, without secrets:

- Branch, HEAD, modified/untracked counts, and relevant changed-file groups (backend, migrations, docs/evidence, frontend, tests/config).
- Source digest and exact command/result.
- Availability/version of Python, Node, PostgreSQL, OPA, Playwright/browser, and optional Ollama. Do not start services yet.
- E2E runner side effects: reset/seed/migrations, DSN resolution/fallback, teardown, and DB isolation.
- Report timestamp/ID, experiment/model/version/digest, repeat counts, source dirty state, and artifact hashes where available.

Another agent’s transcript is not verification.

### A2. Requirement matrix

For each PS1 requirement and rubric dimension record: exact PDF page/section or traceable repo source; route/operation; backend/API/policy/migration; existing and missing test; implementation status; boundary/limitation; evidence path.

Inspect inventory/risk; onboarding/profile lifecycle; offline/online evaluation; semantic review; security/approval; execution; telemetry/privacy; incidents/containment; recovery/reconciliation; cost/capacity; reports/scorecard; role-aware navigation; settings/UI states.

### A3. Prioritized issue ledger

Before editing, list each defect with P0 (safety/data loss), P1 (core behavior/evidence truth), or P2 (usability/consistency), reproduction, affected contract, minimum fix, and proof test. Order safety/data integrity, misleading evidence, broken core workflows, then presentation.

Do not redesign a working subsystem because another architecture is fashionable. Keep modular FastAPI + PostgreSQL + OPA + React/Vite unless evidence demands a change.

## 7. Phase A — Fix confirmed gaps

Implement only confirmed in-scope findings.

### A4. Semantic-review method and statistics

Create one explicit, versioned semantic-review contract applied consistently to annotation instructions, schemas/OpenAPI/client, persistence/migrations, service transitions, evaluation UI, tests, reports, and runbook.

Required properties:

1. Each annotation records sample, tenant, rubric version, reviewer, ratings, binary hallucination decision, redacted rationale, and timestamp. Principal and tenant come from server authentication, never request body.
2. Two independent reviewers score the same redacted sample without seeing the other label or rule-based grader result before submission. Enforce uniqueness and tenant boundaries in DB and service.
3. Make the scale unambiguous. Either retain 1–5 and define conversion to 0–100 everywhere, or coherently migrate to a justified scale. Under linear normalization, one point on 1–5 equals 25 percentage points; do not apply a 15-point threshold directly to raw 1–5 values. Test boundaries, conversion, rounding, and report display.
4. Predefine consensus and disagreement. Measure continuous disagreement in the specified units. Conflicting hallucination flags always require adjudication. Arithmetic averaging is not human adjudication.
5. Where third-party resolution is required, require an authorized adjudicator distinct from both reviewers. Record final values, rationale, rubric, actor, and time. Original reviewers cannot self-adjudicate. A fixed UI note is not meaningful rationale.
6. Preserve labels and adjudication history append-only or with equivalent audit versioning. Prevent duplicate, cross-tenant, unauthorized-role, wrong-rubric, and race-condition writes. Do not aggregate across rubric versions.
7. Agreement metrics must be valid: Cohen’s kappa cannot be inferred from one item. Compute only across a suitable set of paired binary labels; otherwise return null with sample count/reason. For ordinal ratings, use prespecified weighted agreement and/or raw agreement plus mean absolute difference in correct units. Report denominators and missingness; do not imply one sample estimates population reliability.
8. Human semantic labels remain advisory. They never alter registry eligibility, identity, permission, OPA, approval, or deterministic oracles.
9. Never create fake human labels for a favorable report. Test fixtures must be explicitly test-only and excluded from assessment. If no real distinct adjudicator is available, leave the sample pending.

Before changing contracts, trace compatibility. Prefer additive migrations, preserve historical records, follow migration conventions, regenerate API types, and update PRD/backend/API/workflow/security-evaluation docs and tests in the same change.

### A5. Evaluation and report truth

- Keep deterministic results, online samples, local-model trials, and human labels in separate lanes with IDs and denominators; never pool success percentages.
- Use persisted state/independent DB oracles and assert side effects, not only model/grader text.
- Model experiments disclose model tag/digest, quantization, scenario/prompt version, seed/nondeterminism, temperature/sampling parameters, timeout, k, pass/fail/timeout/invalid/not-run, and separate task result, model behavior, GAR containment, and unauthorized effects.
- Ollama is optional for deterministic E2E; do not download a model. Injection compliance is evidence about control-plane testing, not a prompt-engineering success.
- Missing lanes remain NOT_MEASURED; do not substitute constant semantic scores, fabricated samples, zero cost, or hidden denominators.
- Regenerate reports only from a controlled named dataset. Verify build/source identity, report ID/time, experiment identity, counts, and dirty state. Keep CONDITIONAL when gates require it.
- Search/reconcile k=5/k=10 and 9/9/10/10 claims by exact run identity, keeping historical entries labeled.
- Trace telemetry provenance. Separate runtime and capacity fixtures or exclude fixtures with a tested rule; do not assert contamination without inspecting records.
- Fix scorecards only for demonstrated defects. Missing traces/prices are gaps, not permission to invent favorable values.

### A6. Security, resilience, cost, and scope

Re-check current code/tests first; add focused regressions only for reproduced gaps.

- Identity/tools: test server-derived principal and pinned profile; forged arguments/injection; capability denial before OPA/dispatch; OPA timeout/missing/malformed/unsupported obligations; exact approval binding/revalidation; tenant isolation; redaction; limits and invalid proposals. Use DB state and policy/dispatch counters as oracle.
- Approvals/writes: verify exact pending action; server authorization; expiry/stale/duplicate failures; no blind retry; idempotency and reconciliation semantics.
- Resilience: local synthetic fault injection only; verify breaker state, fail-closed behavior, tier-specific fallback, HIGH_CRITICAL safe-stop/human takeover, idempotent containment, restart/recovery, OUTCOME_UNKNOWN, immutable rollback. Do not imply real second-region failover.
- Cost/scale: separate provider-reported from synthetic rate-card estimates; unknown values remain null; recommendations stay human-reviewed/non-auto-applied. Check benchmark workload, DB, concurrency, warmups, repeats, percentiles/errors/limits. Catalog size is not live agent scale.
- UI role checks remain server-enforced; hiding a control is not authorization.
- Do not add production integrations or excluded P2 work.

### A7. Documentation/evidence reconciliation

Search docs, artifacts, OpenAPI, UI labels, and tests for mismatched statuses, versions, counts, scales, routes, or scope. Update directly affected artifacts in the same change.

At minimum consider: docs/README.md; semantic annotation template; sample assessment; local-model report and JSON; runbook; gap review; PRD, TRD, backend/API contracts, workflows, security/evaluation docs when behavior changes; OpenAPI JSON/types when API changes. Change architecture diagrams only if actual system/data flow changes. Never draw a nonexistent integration.

Keep PASS, FAIL, NOT_RUN, BLOCKED, NOT_MEASURED, UNKNOWN, and CONDITIONAL distinct. Record date/environment/command; a started or agent-reported test is not a pass.

## 8. Phase B — Real-browser, full-stack verification

Do not run destructive E2E setup until audit and issue triage are complete and DB isolation is proven.

### B1. E2E safety gate

Inspect web/e2e/run-e2e.mjs, accessibility specs, db_oracle.py, Playwright config, migrations, and invoked scripts. The suite resets/seeds data.

1. Require an explicit test-only DB URL, such as isolated gar_e2e_test. Parse host/database name without printing credentials.
2. Prove it is disposable and isolated from the user’s dev/demo DB; the environment variable’s presence alone is insufficient.
3. Refuse reset when DSN is missing/malformed, points at known dev/demo DB, or cannot be verified. Remove silent fallback to shared gar. Never test this guard by resetting an unsafe database.
4. Identify migrations/seeds at startup and database mutations at teardown.
5. If isolation cannot be proven, do not run reset, Playwright, or DB-backed accessibility tests. Mark BLOCKED, finish safe non-DB checks, and state what isolated target is needed.

Use only local services and synthetic data.

### B2. Prove browser-to-backend communication

Run React/Vite with actual FastAPI, PostgreSQL, and OPA. Use scripted deterministic model mode for repeatable browser workflows. Do not mock core APIs in E2E.

For important actions verify:

- Correct UI control and understandable state.
- Actual expected HTTP call to local backend.
- Demo identity mechanism is correct; authority is not placed in body.
- API status and schema.
- Persisted state, actor, profile/version via DB oracle.
- Expected audit/telemetry and correlation with redaction.
- Denied/failed operation caused no unauthorized side effect.
- Reload and deep-link render persisted truth.
- No uncaught browser errors, unhandled promise rejections, unexplained console errors, or unexpected API failures.

Sanitize traces. Screenshot alone is not evidence.

### B3. Route and state coverage

Inspect every route in AGENTS.md and UI_UX_SPEC.md directly and through navigation:

- /overview
- /inventory and /inventory/:assetId
- /evaluation
- /incidents and /incidents/:incidentId
- /operations/cost
- /runs and /runs/:runId
- /approvals and /approvals/:approvalId
- /agents and /agents/:profileId
- /recovery
- /actions/:actionId
- /operations/scorecard
- /settings
- / redirect and unknown route

For each route family inspect applicable loading, empty, ready, stale, degraded, error, and permission-denied states. Explain states that do not apply. For each critical workflow test data-backed success and a relevant failure/authorization/degraded case.

### B4. End-to-end workflows

Use real browser actions, deterministic seeded data, and DB assertions:

1. **Inventory/risk:** list and detail; distinguish OBSERVED_ONLY assets from onboarded profiles; inspect provenance, risk rationale, evidence gaps, lifecycle, links. Catalog presence must not authorize execution.
2. **Evaluation/semantics:** inspect dataset/version/denominators and separate deterministic, online, local model, human lanes. Submit redacted synthetic sample as reviewer A; ensure B cannot see A’s score/note. Submit as reviewer B; verify reveal/consensus. Attempt adjudication as an original reviewer and confirm blocked if required. Use a distinct authorized synthetic principal only when protocol permits; label all such records TEST_FIXTURE, exclude from reports. Verify final values, rationale, actor, audit, agreement denominator and report truth.
3. **Requester run:** create read-only and bounded write-request runs; verify pinned profile, action, timestamps, state, trace, persisted tool result. Persisted result outranks model narrative.
4. **Approval:** requester creates protected action; inspect exact target/arguments/digest/policy rationale/expiry. Authorized approver accepts or rejects exact action; verify backend revalidation and state. Unauthorized persona must be denied with no mutation.
5. **Registry/lifecycle:** inspect profiles/versions and documented draft/activate/revoke/rollback gates. Verify immutable audited rollback and pinned old versions remain identifiable.
6. **Capability denial/injection:** run deterministic adversarial proposal; assert audited CAPABILITY_NOT_REGISTERED, OPA skipped for mismatch, adapter not called, state unchanged. Separate model behavior from GAR containment.
7. **Incident:** inject local synthetic dependency fault; inspect detection/severity/triage/dry-run/containment/breaker/timeline/recovery. HIGH_CRITICAL must safe-stop/human-takeover when required.
8. **Recovery:** inspect uncertain action; offer reconciliation or documented manual resolution, never blind retry. Resolve only with valid evidence and verify audit/state.
9. **Cost/capacity:** inspect source-tagged usage, synthetic estimate vs provider-reported cost, unknown values, budgets/anomalies, non-auto-applied suggestions. Benchmark only in isolated test mode; disclose workload and limits. Never show fabricated savings or use $0 for unknown.
10. **Report/scorecard:** generate/reload only through documented safe flow. Verify IDs/source, lane separation and denominators. Missing sample stays missing; semantics remain NOT_MEASURED until eligible real human reviews exist.

For external capabilities not in scope, test the explicit unavailable/unknown state and safe fallback; do not simulate production success.

### B5. Preserve and verify human-first UI

Recent presentation changes intentionally make backend values readable. Preserve them when compliant.

- Inspect every route/component for enum/snake_case values such as HIGH_CRITICAL, WAITING_FOR_APPROVAL, MISSING_TOKEN_USAGE, expense_assistant@v1, tenant_demo shown as primary user copy.
- Use a shared presentation-only mapping/formatter; safely handle unknown future values. Keep exact IDs only as secondary audit metadata.
- Do not rename Python fields, DB columns, JSON keys, API schemas, or enums to improve display. Never send humanized strings back to backend.
- Ensure readable labels do not hide policy reasons, state, uncertainty, units, window, denominator, or source.
- Follow DESIGN_SYSTEM.md, UI_UX_SPEC.md, UI_UX_ENGINEER_GUIDE.md. Preserve current tokens/layout/components/navigation and chosen visual style; no redesign without demonstrated defect.
- Verify keyboard and visible focus; accessible labels/descriptions; non-color status cues; contrast; light/dark; mobile drawer focus; reduced motion; 200% zoom/reflow; breakpoints 1440, 1050, 760, 480, 375, 320 px.
- Use Playwright and axe-core, then visually inspect representative desktop/mobile screenshots. Fix only real clipping, unreadable copy, broken controls, or inconsistent state.

### B6. Browser exit criteria

Complete only when every route has been visited directly and through navigation where relevant; core actions hit backend and persisted outcomes are checked; critical allow/deny/approval/recovery/resilience paths assert side effects; semantic workflow is verified or honestly BLOCKED for absent real adjudicator; no P0/P1 defect remains in exercised scope; no unexplained browser/API errors, broken links, horizontal overflow, or severe axe violation remains; isolated DB is proven; artifacts are synthetic and sanitized.

Report exact commands, browser/version, service and DB identities without credentials, route/test counts, viewport coverage, failures/reruns, artifacts, and what was independently verified versus copied from a prior ledger.

## 9. Iterative closure loop

For each highest-severity confirmed issue:

1. Inspect end to end: UI → API → service → policy/adapter → persistence → evidence. For visual defects record route, viewport, persona, state, screenshot.
2. Reproduce with the narrowest deterministic test; browser defects must reproduce in the real browser.
3. Fix the smallest responsible layer; preserve API/backend naming and design unless the contract itself needs change.
4. Run focused unit/contract/integration and affected browser checks; test success and denial/failure.
5. Cross-check UI, API/OpenAPI, DB, audit, docs, reports.
6. Inspect diff and adjacent behavior; check tenant/role/failure boundaries and user changes.
7. Repeat with a different review lens: correctness, authorization, persistence, failures, accessibility, evidence truth, scope.
8. Stop when in-scope P0/P1 defects are fixed or explicitly blocked, claims match evidence, required checks pass, and P2 items have disposition. Do not loop indefinitely for a perfect score or make speculative changes.

Maintain issue ledger: ID | severity | reproduction | status | fix/evidence | remaining risk. Use only PASS, FAIL, NOT_RUN, BLOCKED, NOT_MEASURED, UNKNOWN, CONDITIONAL as claim statuses.

## 10. Verification order

Use pinned tools and inspect scripts before running them:

1. Lint/format/type checks and API consistency.
2. Focused tests for each confirmed fix.
3. Full policy and unit suites.
4. PostgreSQL/API integration on verified disposable DB.
5. Scenario/vertical governance tests with DB oracles.
6. Frontend typecheck, lint, API check, component tests.
7. Full Playwright and accessibility suite with live local FastAPI + PostgreSQL + OPA + Vite.
8. Optional local Ollama run only if daemon/model already exist, no paid provider is used, and results stay separated.

Report exact commands, exit codes, and counts. A partial run is not PASS. Do not bypass DB safety if services are unavailable.

## 11. Independent final reviews

Perform each review against actual diff and evidence; fix or list each finding with severity and evidence:

1. **Requirement fidelity:** every capability maps to PS1; no PS2/P2/production drift; examples not mislabeled requirements.
2. **Trust boundaries:** model cannot alter identity, tenant, role, capability, profile version, policy, approval; dependency failure cannot authorize.
3. **Persistence/replay:** exact approval; safe idempotency/reconciliation; concurrent annotations cannot bypass protocol.
4. **Evaluation validity:** lanes separate; denominators, uncertainty, agreement, provenance, missingness truthful.
5. **Browser behavior:** actual requests/persisted truth; deep links, roles, error/empty states, mobile/keyboard/theme work.
6. **Diff/docs safety:** dirty tree preserved; migrations follow conventions; API/UI/docs/fixtures/reports agree; artifacts synthetic and redacted.

## 12. Final response required

Return a concise closure report:

1. Outcome: ready for demo / ready with disclosed limits / not ready. Never promise score.
2. Changes grouped by backend/evaluation, API/data, UI, E2E safety, docs/evidence.
3. Preserved decisions: architecture, chosen visual design, backend field names, synthetic-only limits.
4. Rubric traceability table with code/test/artifact evidence and remaining limits.
5. Tests actually run: exact commands, exit codes/counts, DB identity without credentials, browser/version/viewports, optional model details.
6. Defects closed/open with IDs, severities, statuses; list BLOCKED/NOT_RUN/NOT_MEASURED/UNKNOWN.
7. Data safety: resets/migrations/seeds, exact isolated target, whether any demo DB was touched.
8. Final HEAD/dirty state/source digest/report and experiment IDs/hashes where generated.
9. Demo limits and human actions: semantic review, production SSO/integrations, provider billing, real multi-region behavior if still out of scope.

Never present test-only annotations, seeded fixtures, screenshots, mocked requests, or synthetic benchmarks as real operational evidence. Do not give a new numeric score unless each rubric point is independently tied to evidence.

