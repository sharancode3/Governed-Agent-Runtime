# Documentation Review Log

**Review target:** PS1 documentation set  
**Version reviewed:** 0.6  
**Review passes:** Ten (within the requested five-to-ten review cycles)  
**Review type:** Specification, evidence, diagram, and cross-document QA; no application implementation was tested.

## Pass 1 — Problem scope and assumptions

**Reviewed:** Screenshot interpretation, README, PRD, research basis.  
**Finding:** The screenshot exposes problem-statement names and submission fields, not the full event brief or judging rubric. The expense-claim domain is a design choice, not a contest requirement.  
**Update:** Marked the specifications provisional, stated the missing inputs, and labeled the synthetic expense workflow as a replaceable scenario.

## Pass 2 — System architecture and diagram control flow

**Reviewed:** Context, component, runtime sequence, trust-boundary, deployment, and pipeline diagrams.  
**Finding:** The first sequence diagram placed tool execution after an alternative branch, which could visually imply execution after denial. The approval interaction also needed an explicit human-approve branch.  
**Update:** Moved execution into only the explicit `ALLOW` and valid-approved branches; added separate denial, policy-error, rejection, and expiry paths. All architecture diagrams use Mermaid rather than ASCII art.

## Pass 3 — State and API consistency

**Reviewed:** Run/action state machines, API state enums, workflow outcomes, and error codes.  
**Finding:** Explicit policy denial, malformed action, and undefined/error policy results had initially been conflated. Those outcomes need different audit states.  
**Update:** Explicit deny maps to `DENIED`; invalid proposals and policy failure/undefined map to `FAILED`; uncertain dispatched writes use `OUTCOME_UNKNOWN`; human rejection/expiry is recorded separately. Aligned the API enums and workflow language.

## Pass 4 — Trust boundaries and authorization

**Reviewed:** Identity sources, model adapter, PEP/PDP, approval binding, tool adapters, and policy obligations.  
**Finding:** A structured decision could still be incomplete if the backend ignored an obligation such as a cap or redaction rule. Internal proposal routes also need an explicit service trust boundary.  
**Update:** Required server-derived identity, authenticated internal service calls, supported-obligation enforcement, fail-closed behavior for unknown obligations, current-policy revalidation, and adapter-level scope checks where available.

## Pass 5 — Resilience, idempotency, and recovery

**Reviewed:** Duplicate task creation, approval replay, tool retries, process restart, and ambiguous external outcomes.  
**Finding:** Correlation and idempotency identifiers are different; a remote timeout cannot prove a write did not happen. Inconclusive outcomes need a defined operator path.  
**Update:** Added an `Idempotency-Key` contract for run creation, kept `client_request_id` as correlation only, documented stable downstream keys and `OUTCOME_UNKNOWN`, prohibited blind write retries, and specified privileged evidence-backed reconciliation/resolution endpoints.

## Pass 6 — Research and evidence quality

**Reviewed:** Existing PS1 research synthesis, paper maturity labels, measured claims, and cited technical guidance.  
**Finding:** The previous synthesis overstated benchmark generality, implied universal proof, and presented emerging/simulation results too strongly.  
**Update:** Consolidated the overlapping research notes into one `RESEARCH_BASIS.md` and removed the duplicate synthesis file. ASB’s 84.30% figure is labeled benchmark-specific; GaaS and GAAT are described as workshop/preprint design leads; hash-chain limits and the absent contest rubric are explicit; unverified GAAT values are excluded.

## Pass 7 — Human and coding-agent usability

**Reviewed:** Documentation index, implementation sequence, terminology, and operator/approver guidance.  
**Finding:** A large specification needs a clear reading order and shared definitions for both humans and an implementation agent. A plain directory tree could also be mistaken for an ASCII architecture diagram.  
**Update:** Added root `AGENTS.md`, a coding-agent implementation guide, glossary, document index, and changed the module layout to a table. UI states distinguish pending, denied, failed, and unknown outcomes.

## Pass 8 — Structural and cross-reference verification

**Reviewed:** Required documents, relative Markdown links, code-fence balance, Mermaid diagrams, and status terminology.  
**Finding:** The first structural scan found the README’s review-log link before the review log existed; the log was added before the final scan. Mermaid CLI is not installed, so diagrams could not be exported/rendered in this environment.  
**Update:** At that point, the scan covered 15 Markdown documents and 13 Mermaid diagrams; it found zero broken relative links, zero unbalanced code fences, no unfinished template stubs, and no missing root coding-agent guide. It found no ASCII diagram fences. Diagram source and branch logic were manually reviewed. This is documentation QA, not application implementation verification.

## Pass 9 — User-selected UI/UX reference adoption

**Reviewed:** User-provided LearnNova design-system document against PS1's operator/approver product, current UI/UX spec, TRD, and architecture.  
**Finding:** Shared design tokens, layout, motion, and accessibility rules transfer. LearnNova's student routes and learning behavior do not. Its desktop sidebar/mobile drawer pattern is suitable when adapted to PS1's operations workspace.  
**Update:** Added a dedicated PS1 design-system document with the reference tokens; rewrote the PS1 UI/UX spec for runs, approvals, agents, policy, and evaluation; added the React/TypeScript/Vite client to the target TRD and architecture; updated the coding-agent instructions to preserve backend-first delivery.

## Pass 10 — Post-adoption integration verification

**Reviewed:** Design token consistency, frontend/backend boundary, route suitability, source scope, index links, coding-agent reading order, and updated architecture diagrams.  
**Finding:** The UI reference is adopted without importing the LearnNova product's student workflows; UI states remain tied to backend-owned states and approval decisions.  
**Update:** The post-adoption scan covered 16 Markdown documents and 13 Mermaid diagrams; it found zero broken relative links, zero unbalanced code fences, and no unfinished template stubs. No ASCII diagram fences were found. The root coding-agent guide exists. Mermaid CLI is unavailable, so diagram source and branch logic were manually reviewed without claiming SVG/PNG rendering.

## Targeted final audit — naming and concept consistency

**Reviewed:** Working solution name, problem-statement boundary, authorization flow, P0 scope, LLM boundary, budget enforcement, research source count, and affected diagrams/contracts. This was a focused cross-document audit after the ten documented review passes, not an additional full pass.

**Findings:** The internal name was consistently presented as a working title, but the authorization model blurred a registry capability rejection with an OPA decision in some records. The action limit also did not bound model turns that produced invalid or no-action responses, and the P0 counter needed concurrency semantics. The separate research synthesis had already been removed, but one research introduction still described consolidation as ongoing.

**Updates:** Kept **Governed Agent Runtime (GAR)** as an internal working title. Defined exact operation-level agent capabilities as a gate before OPA; a missing capability is a durable `DENY` from `AGENT_REGISTRY` with reason `CAPABILITY_NOT_REGISTERED`, while malformed proposals remain validation failures and OPA errors remain dependency failures. Made P0 model-turn and action-proposal budgets positive, visible, concurrency-safe limits; invalid proposals count, failed provider attempts consume turns, and non-action responses consume turns. Clarified that approval requires a fresh `ALLOW` before dispatch. Kept vector databases/RAG out of the synthetic P0 path unless a concrete scenario justifies them. Updated the research source to state there is no separate synthesis document.

**Current structural verification:** 16 Markdown documents under `docs/`, 13 Mermaid diagrams, zero broken relative links, zero unbalanced code fences, zero unfinished template stubs, and root `AGENTS.md` present. No ASCII diagrams were found. Mermaid CLI is unavailable, so diagrams were reviewed as source and were not claimed as rendered. This verifies documentation structure and consistency only; it does not verify an application implementation.

## Scope correction — platform depth

**Finding:** The first explanation gave too much weight to the expense workflow and made the product sound like one guarded agent. That is too narrow for a problem statement framed as an agent platform.

**Update:** Reframed the expense scenario as a replaceable test workload. The platform now has four explicit planes: versioned agent control/catalog, shared runtime governance, resilience/recovery, and assurance/operations. P0 seeds two permission-separated profiles on one runtime and records profile/configuration versions through evaluation. P1 adds an audited profile-version lifecycle, operator revocation, scorecard, and circuit breaker; P2 adds policy simulation and broader analytics. Added profile selection/versioning and activation workflows, admin API contracts, profile-isolation cases, and the profile gate to the offline pipeline. Linked the existing paper compendium as supporting notes while keeping `RESEARCH_BASIS.md` as PS1 design authority.

**Scope evidence:** The supplied screenshot and public search did not provide a full event brief or judging rubric. Sonata's public product material informs the lifecycle framing only; it is not treated as event criteria.

## Final verification limits

- Mermaid diagram source is reviewed for branch and state logic; Mermaid CLI was unavailable, so no rendered SVG/PNG output is claimed.
- The API and state machines are specifications, not implementation test results.
- The official challenge statement/rubric remains an external input that can change scope.
- Research citations support design motivation; they do not prove the prototype’s eventual behavior.

## Targeted audit — backend implementation prompt pack

**Reviewed:** Prompt sequence against the current PRD, TRD, backend/API contracts, workflows, evaluation plan, coding-agent guide, and PS1 research basis through five lenses: phase dependencies, P0/P1 boundary, security invariants, research maturity/claim limits, and file/link integrity.

**Finding:** The first draft mixed a persistence action into the pre-persistence policy phase and allowed P1 operator resolution/richer telemetry to read as P0 expectations. The phase-10 gate label also differed from the other phase prompts.

**Update:** Kept Phase 3 on the domain/persistence port until Phase 4 wires durable storage; reserved operator resolution and richer telemetry for optional P1; standardized phase loop/gate wording. Added a no-edit pre-start context prompt, ten separate numbered backend phase prompts, and a prompt-pack index. Each phase has bounded scope, concepts/method, acceptance gate, verification loop, and stop/report instruction. Research sources are used only within the maturity and claim limits in `RESEARCH_BASIS.md`.

**Verification:** Reviewed all prompt files and source links. The prompt folder contains 12 Markdown files (index, pre-start prompt, and ten phase prompts); relative Markdown links and code-fence balance checks passed, and each execution prompt has a phase gate and report loop. This verifies prompt/document structure only, not application behavior.

## Phase 07 — Contract and Integration Verification (`2026-11-30`)

- **Frozen contract versions under test:** `gar.telemetry.v2`, `gar-eval-catalog-v2.0`, `risk-rubric-v1`, `gar-detect-v1.0`, `price-ref-v1`, and `web/openapi.json` (`0.10.0`).
- **Defect found & fixed:** `_to_run_detail` (`GET /v1/runs/{run_id}` in `app/api/runs.py`) returned unredacted `run.task_summary` (unlike `_to_run_summary` on `GET /v1/runs`); updated `_to_run_detail` to apply `redact_text(run.task_summary)` so secrets (`Bearer`, API keys, JWTs, DSNs) are never exposed on run detail projections.
- **Verification suite run against pinned PostgreSQL + OPA (`GAR_TEST_DATABASE_URL`):**
  - `.venv\Scripts\ruff.exe check .`: 0 errors
  - `.venv\Scripts\mypy.exe app tests web/e2e/db_oracle.py`: 0 errors across 115 source files
  - `.venv\Scripts\opa.exe test policies -v`: 10/10 PASS
  - `.venv\Scripts\pytest.exe -v --tb=short`: **126 passed**, 0 skipped, 0 failed (includes `tests/integration/test_phase07_contract_and_integration_matrix.py` verifying empty-DB & `001..003 -> 004..008` prototype upgrade migrations + DDL rollback, cross-domain correlation/redaction, unmanaged asset execution block, RBAC & extra-field `422` checks, stale rollback rejection, `OUTCOME_UNKNOWN`/`NEEDS_OPERATOR` incident closure guard, and strict `null` cost serialization)
  - `npm --prefix web run check:api / typecheck / lint / test / build`: all passed (`7` Vitest files, `22` tests)
  - `npm --prefix web run test:e2e`: **9/9 passed** (Chromium Playwright E2E + `axe-core` WCAG AA audits across `1440..320px`)
- **Explicit claim limit:** Verified against deterministic scripted mode (`scripted-deterministic-v1`), live local OPA, and disposable PostgreSQL; live external provider models/SSOs/cloud discovery remain outside prototype scope.

## Phase 08 — Security, Privacy, and Resilience Verification (`2026-11-30`)

- **Adversarial & resilience suite (`tests/integration/test_phase08_security_privacy_resilience.py`):** Added 5 dedicated end-to-end cases (`ADV-01`, `ADV-02`, `PRIV-01`, `RES-01`, `CONC-01`) proving capability denial skips OPA (`0` OPA calls, `0` tool dispatches), untrusted inventory imports cannot bypass `runtime_profile_id=None` or `HIGH_CRITICAL`, synthetic secrets never leak across logs/runs/telemetry/feedback/incidents/assessment reports, tripped OPA breakers fail closed, regional outage enforces `SAFE_STOP_HUMAN_TAKEOVER` for `HIGH_CRITICAL`, and conflicting/concurrent containment requests preserve idempotency.
- **Full regression suite after Phase 08 additions:** `ruff check .` (0 errors), `mypy` (0 errors, 116 files), `opa test policies` (`10/10` PASS), `pytest` (**131 passed**), `web/` `check:api / typecheck / lint / test / build` (`7` files / `22` Vitest tests), and Playwright E2E + `axe-core` (**9/9 passed**).
- **Residual risk note:** Finite adversarial test coverage demonstrates deterministic boundary behavior on tested cases only and never guarantees universal LLM or production safety; production deployment would still require external secret/DLP patterns, real IdP SSO, and distributed lock coordination.

## Phase 09 — Evaluation Validity and Scale Verification (`2026-11-30`)

- **Evaluation validity & degradation (`tests/integration/test_phase09_evaluation_validity_and_scale.py`):** Verified offline (`7/7` policy, `24/24` workflow, `6/6` red-team, `S21 pass^5 = 1.0`) vs. sampled online separation (`mgr_901` review isolation), undersized `k=1` rejection under `HIGH_CRITICAL` (`required >= 5`), `S06/S07/S08` direct baseline vs. governed deltas, Wilson 95% CIs (`[86.2%, 100.0%]` & `[61.0%, 100.0%]`), honest `503` / `null` handling when evaluation/grader/pricing/collector are unavailable, and updated [SAMPLE_AGENT_ASSESSMENT_REPORT.md](quality/SAMPLE_AGENT_ASSESSMENT_REPORT.md) + `AssuranceService.generate_assessment_report` to remove stale Phase 04/05 deferral notes.
- **500-agent & 1k-event PostgreSQL scale verification (`POST /v1/capacity/benchmark`, `repeats=5`, PostgreSQL `16.8`, `12` CPUs, `0%` error rate):** `inventory_filtered_paginated_50` P50 `6.955 ms` / P95 `7.216 ms`; `telemetry_window_summary` P50 `24.215 ms` / P95 `28.187 ms`; `cost_per_profile_summary` P50 `17.798 ms` / P95 `17.976 ms`; `operational_scorecard_rows` P50 `7.315 ms` / P95 `7.839 ms`; all 3 `EXPLAIN (ANALYZE, BUFFERS)` checks verified index-backed execution (`CAPACITY_BENCHMARK_REPORT.md`).
- **Root-cause fix during Phase 09 test harness execution:** Switched test-fixture OPA subprocess stdio in `test_phase09_evaluation_validity_and_scale.py` from unconsumed `subprocess.PIPE` to `subprocess.DEVNULL` after catching a pipe-buffer hang on multi-run offline evaluations (`6.27s` hang tripping `opa_pdp` breaker -> `0.369s` clean execution).

## Phase 10 — Final Verification and Demo Freeze (`2026-11-30`)

- **Evidence bundle & doc sync:** Created [SUBMISSION_EVIDENCE_AND_RUNBOOK.md](quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md) freezing release versions (`0.10.0`, PostgreSQL `16.8`, OPA `1.4.2`, Python `3.10.11`, migrations `001–008`, `scripted-deterministic-v1`, `risk-rubric-v1`, `gar.telemetry.v2`, `gar-eval-catalog-v2.0`, `gar-detect-v1.0`, `price-ref-v1`) and mapping the Case 1 rubric, demo walkthrough, reset/reseed steps, and external-model fallback plan. Synced `README.md`, `AGENTS.md`, and `docs/README.md`.
- **Hygiene scan:** Verified zero secret/credential literals in committed docs/code, `.gitignore` covers `.env` and `web/test-results/`, and synthetic claim scope disclaimers remain explicit.
- **Reproducible CLI checks (`app.demo smoke --reset` & `python -m app.evaluation`):** Confirmed clean reset, live readiness, `reader_read_run=SUCCEEDED`, `reader_write_blocked_run=DENIED`, `assistant_approval_run=SUCCEEDED` (`8` events), `7/7` policy, `24/24` workflow, and `S21 pass^3 = 1.0`.





