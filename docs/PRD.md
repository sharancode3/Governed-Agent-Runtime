# Product Requirements Document (PRD) — Governed Agent Runtime (GAR)

**Status:** Reconciled implementation specification (`0.10.0` core runtime + Phases 01–06 command-center modules and UI implemented)  
**Version:** 0.6  
**Owner:** Prototype team  
**Problem statement:** Case 1 — Resilient and Governed AI Agent Platform (`Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`, pages 1–3 & 7)  
**Working solution name:** Governed Agent Runtime (GAR); internal working title, not an official event/product name.

## 1. Executive summary

The prototype demonstrates a backend control plane for governing agents across registration, execution, evidence, and recovery. A versioned server-side agent profile defines its owner, model configuration, exact capabilities, policy association, and budgets. GAR routes tasks through a common runtime gate, pauses sensitive actions for human approval, preserves operational evidence, and provides a small evaluation view across agent profiles.

The synthetic expense-claim workflow is a controlled workload for demonstrating the platform. Two seeded profiles with different permissions use the same runtime and tools, making per-agent governance visible. The prototype demonstrates a coherent platform slice without claiming full enterprise-wide agent discovery or command-center coverage.

## 2. Problem and user need

Tool-using agents can produce valid-looking actions that violate permissions, business rules, or user intent. Prompt instructions and model confidence are not sufficient authorization controls. Teams also need to know what happened when a model, policy service, or tool failed midway through a task.

The prototype serves three roles:

| Role | Need |
|---|---|
| Requester | See whether a task is running, waiting for approval, completed, denied, or needs attention. |
| Approver | Review the exact action, target, and arguments before authorizing a sensitive side effect. |
| Operator/developer | Inspect policy decisions, tool outcomes, run history, failures, latency, and model cost. |
| Agent owner/platform administrator | Inspect profile versions, registered capabilities, model/policy references, budgets, and lifecycle status; profile changes are audited. |

## 3. Product thesis

Every agent action that can access data or cause a side effect must cross an independently enforced backend boundary. The boundary combines server-derived principal, registered-agent capability, typed action data, and versioned policy. A capability mismatch is a recorded authorization denial before OPA; otherwise, OPA returns an explicit decision. The system persists the authorization evidence before execution and links it to the observed final state.

The platform loop is: **register and version an agent → execute through a governed runtime → observe and evaluate outcomes → contain or recover from failures → improve policy/configuration**. The central action loop is **registered capability → typed proposal → policy/approval → scoped execution → durable evidence and recovery**. The LLM interprets the request and proposes actions; it does not authorize them. The implementation does not claim research novelty for this combination; its value is a testable prototype that connects platform lifecycle controls to runtime outcomes.

## 4. Platform capability map

| Platform plane | Responsibility | Prototype evidence |
|---|---|---|
| Agent control plane | Versioned profiles, ownership, enabled state, model configuration, exact capability set, policy association, and run budgets. | Read-only agent catalog with two seeded profiles and run-to-profile version binding. |
| Runtime governance plane | Trusted identity, typed proposal validation, capability gate, deterministic policy, approval, scoped execution. | Every tool proposal passes the same server-side enforcement path. |
| Resilience plane | Bounded work, safe retry classification, idempotency, durable transitions, timeout reconciliation, cancellation. | Demonstrated limits, replay safety, restart behavior, and explicit `OUTCOME_UNKNOWN` recovery. |
| Assurance and operations plane | Redacted action evidence, trace correlation, frozen scenario evaluation, per-profile quality and cost measurements. | Run timelines plus a small evaluation report; no claim of continuous enterprise monitoring. |

This is the product-level view. The expense domain is one interchangeable test adapter, not the definition of the platform.

## 5. Goals

### 5.1 Must demonstrate

- A model can interpret a natural-language request and propose a structured tool action.
- A server-side registration binds the run to an enabled agent and an explicit tool-capability allowlist.
- A read-only catalog exposes two versioned agent profiles with different exact capabilities; every run pins the profile and version used.
- The model cannot directly invoke a tool or assign itself a privileged identity/capability.
- A policy service can allow, deny, or require human approval for an action.
- An approval is bound to the exact normalized action and expires or is invalidated when relevant policy context changes.
- A run and its action decisions remain inspectable after completion or interruption.
- Retries and uncertain tool outcomes do not silently repeat unsafe writes.
- The evaluation checks final synthetic business state as well as returned text and logs.
- The evaluation report separates outcomes by profile and records the model, policy, registry, and build versions used.

### 5.2 Should demonstrate

- An indirect prompt-injection example does not override backend permissions.
- A policy-service outage blocks protected actions.
- A tool timeout, duplicate request, or process interruption follows a documented recovery path.
- The system reports latency, token usage when available, and action outcomes with sensitive content redacted.

### 5.3 Platform roadmap after P0

- **P1:** A live operational scorecard groups success, denial, failure, latency, and cost trends by agent profile/version; this extends the P0 offline evaluation report.
- **P1:** An operator can draft a new immutable profile version, validate it against the tool registry and frozen policy scenarios, and activate it only after the gates pass.
- **P1:** An operator can revoke a profile with an audited reason; this blocks new runs and not-yet-dispatched actions while preserving the original pinned version and reconciling any in-flight write.
- **P1:** Dependency health and repeated failures can trigger a circuit-breaker state that prevents futile dispatches.
- **P2:** Policy simulation and regression comparison can show the impact of a policy change before activation.

## 6. Non-goals for the first prototype

- Production deployment or real financial integrations.
- Automatic discovery of agents across an enterprise estate.
- Inter-agent delegation or collaboration as a dependency for the core demo; the second profile demonstrates shared governance, not agent-to-agent planning.
- Fine-tuning, reinforcement learning, or a custom authorization classifier.
- A vector database or retrieval-augmented generation pipeline for the synthetic first scenario; add retrieval only if a real requirement and test case justify it.
- General-purpose data-loss prevention, legal compliance certification, or proof that arbitrary model behavior is safe.
- Kubernetes, distributed message brokers, multi-region failover, or a broad policy authoring portal.
- A polished end-user product interface before the backend contract and safety path are stable.

## 7. Initial scenario and policy matrix

The expense workflow is a chosen test fixture. It uses fake employees, claims, and tools.

| Action | Example policy outcome | Reason |
|---|---|---|
| Read claims owned by the authenticated requester | Allow | Read is scoped to the requester. |
| Create or edit an unsubmitted draft claim | Allow | Draft operation has no final financial side effect. |
| Submit a claim for reimbursement | Require approval | Submission is a consequential workflow transition. |
| Read another employee’s claim | Deny | The agent is outside the data scope. |
| Release funds or change payout destination | Deny to the agent | The prototype does not grant payment capability to an agent. |
| Explicit policy rule denies an otherwise valid action | Deny | Record a policy decision and reason; do not dispatch. |
| Request a tool outside the registered agent's capability allowlist | Deny as `CAPABILITY_NOT_REGISTERED` | The backend records the authorization denial and skips OPA and tool dispatch, even if an OPA rule would otherwise allow it. |
| Unknown tool or malformed arguments | Reject proposal / fail validation | Record the validation reason; do not dispatch. |
| Missing identity | Reject the request before creating a runnable task | No run may borrow identity from model output. |
| Missing/undefined policy result or policy-service failure | Fail closed with an authorization/dependency error | No explicit authorization means no execution; do not report this as a policy denial. |

The two profiles are `expense_assistant` (read own claims, create drafts, request submission) and `expense_reader` (read own claims only). A submission still requires human approval. Thresholds, roles, and exact business rules are prototype configuration. They are not inferred from the contest screenshot.

## 8. Functional requirements

Priority definitions: **P0** is required for the first credible demo; **P1** strengthens evidence and operations; **P2** is a later extension.

| ID | Priority | Requirement |
|---|---|---|
| PR-F01 | P0 | Derive requester identity from trusted server context; resolve a caller-selected profile only through the enabled server-owned registry, and never accept identity or capabilities from model output. |
| PR-F02 | P0 | Maintain a server-owned, versioned agent registry and read-only catalog with two seeded profiles; bind each run to the exact profile/version and enforce its exact capability allowlist independently of model output. |
| PR-F03 | P0 | Route every tool action through a policy enforcement point before execution. |
| PR-F04 | P0 | Persist an authorization outcome and reason for every action. OPA outcomes include decision and policy version; a registry capability denial is recorded as `DENY` with reason `CAPABILITY_NOT_REGISTERED` and its registry version. |
| PR-F05 | P0 | Persist task/run status, action status, policy outcome, and final tool result. |
| PR-F06 | P0 | Support durable approval and rejection for a pending action; show the exact action being approved. |
| PR-F07 | P0 | Prevent unauthorized or denied actions from reaching the tool adapter. |
| PR-F08 | P0 | Enforce idempotency for writes where the downstream tool supports it; represent ambiguous outcomes explicitly. |
| PR-F09 | P0 | Expose run status and an event/audit view through a documented API. |
| PR-F10 | P0 | Include a repeatable scenario harness with expected policy decisions and final-state assertions. |
| PR-F11 | P0 | Enforce positive configured limits on model turns and action proposals per run; stop visibly at either limit. |
| PR-F12 | P1 | Capture correlated traces, policy latency, model latency, tool latency, token/cost metadata when available, and redacted errors. |
| PR-F13 | P1 | Enforce per-run elapsed-time and provider token/cost budgets beyond the P0 model-turn and action-proposal limits. |
| PR-F14 | P1 | Support recovery inspection for `OUTCOME_UNKNOWN` actions without blind retries. |
| PR-F15 | P1 | Allow a privileged operator to record a manual resolution of an inconclusive result with evidence and a durable audit event. |
| PR-F16 | P0 | Demonstrate two profiles with different capabilities using the same runtime and policy boundary; inter-agent collaboration is not required. |
| PR-F17 | P1 | Produce a small per-profile scorecard for completion, deny/failure outcomes, latency, and cost where measurable. |
| PR-F18 | P2 (Partial/Deferred) | Add policy simulation, broad governance analytics, or model drift analysis after core invariants are established. |
| PR-F19 | P1 (`0.10.0` Implemented) | Support audited profile-version drafting, validation, activation, and revocation through operator-authorized APIs; never mutate a version pinned to an existing run. |
| PR-F20 | Phase 01 (`Implemented`) | Seed/import a deterministic ~500-agent heterogeneous synthetic inventory (`DISCOVERED`, `ASSESSED`, `ONBOARDED`, `ACTIVE`, `SUSPENDED`, `RETIRED`) across 6 enterprise domains (`app/inventory/`, `migrations/004`); block execution (`POST /v1/runs`) for non-onboarded inventory records. |
| PR-F21 | Phase 01 + Stage 02 (`Implemented`) | Compute explainable deterministic 3-tier risk classification (`LOW`, `MEDIUM`, `HIGH_CRITICAL`, `risk-rubric-v1`, informed by NIST AI 600-1 and OWASP excessive-agency/sensitive-data threats without claiming compliance) from `(business_criticality, data_sensitivity, permissions, external_exposure, side_effect_impact)` with conservative missing/stale-evidence handling (`UNVERIFIED_*` / `STALE_GUARDRAIL_POSTURE` never classifies `LOW` and blocks `ONBOARDED`/`ACTIVE` transition); assess structured 8-dimension guardrail posture (`gar-guardrail-posture-v1`: `VERIFIED`, `NOT_VERIFIED`, `UNKNOWN`, `STALE`, `NOT_APPLICABLE` with `is_synthetic`, `verification_provenance`, `freshness_ttl_hours`, `assessed_at`, `assessor_version`) with `grants_runtime_permission=false` on both risk controls and posture. |
| PR-F22 | Phase 02 (Implemented) | Emit redacted `gar.telemetry.v2` OTel-aligned trace spans/metrics (`gen_ai.*` + `gar.*`), persist append-only `telemetry_records`, isolate/redact `run_feedback`, degrade gracefully on bounded exporter failure, and serve `/v1/telemetry/records`, `/v1/telemetry/summary`, and `/v1/runs/{run_id}/feedback` without storing unredacted prompts/secrets. |
| PR-F23 | Phase 03 (Implemented + Stage 01/04 Hardened) | Maintain strict separation between offline deterministic oracle suites (`S01–S20, S22–S25` workflow matrix with explicit `include_s25` disclosure, separate `S21` `pass^k` repeat lane, and `RT01–RT06` red-team suite), separated local-model Ollama repeated-trial experiment (`gar-local-model-exp-v1.0`, `OLM-01–OLM-05`, reconciled `planned = pass + fail + timeout + invalid + not_run`), and risk-tiered sampled online evaluations (`online_eval_samples`, structural rule-consistency + `claim_state_mismatch` checks leaving semantic groundedness/relevance `null` unless a reference-grounded semantic evaluator runs, human review queue); generate the persisted provenance-tagged **Sample Agent Assessment Report** (`agent_assessment_reports`, `gar-report-gen-v1.2`). |
| PR-F24 | Phase 04 (Implemented) | Implement incident lifecycle (`DETECTED -> TRIAGED -> CONTAINED -> RESOLVED`) with signal deduplication & `OUTCOME_UNKNOWN` closure guard, named dependency circuit breakers (`CLOSED`/`OPEN`/`HALF_OPEN`), risk-tier-restricted fallback routing & synthetic regional outage simulation (`HIGH_CRITICAL` blocks unapproved model downgrade), idempotent containment with `dry_run` preview, and immutable profile rollback (`SUPERSEDED -> ACTIVE`). |
| PR-F25 | Phase 05 + Stage 03 (`Implemented`) | Persist normalized `usage_ledger` (`PROVIDER_REPORTED` vs `TOKEN_ESTIMATE` vs `UNMEASURED`, including optional local Ollama `prompt_eval_count`/`eval_count` capture), versioned `pricing_catalog` (`synthetic_benchmark_rate_card` `price-ref-v1`; unknown/unlisted/local Ollama models stay `null` never `0`), concurrency-safe `budget_pools`/`budget_reservations` + `RunBudget` token/time/cost caps (`RESERVE`/`SETTLE`/`REFUND`), deterministic `cost_anomalies`, human-reviewed `optimization_recommendations` (`auto_applied=false`), and repeatable 500-agent PostgreSQL capacity + `EXPLAIN` benchmarks (`CAPACITY_BENCHMARK_REPORT.md`). |
| PR-F26 | Phase 06 (Implemented) | Provide backend-backed role-oriented UI views (`web/src/pages/CommandCenterOverviewPage.tsx` at `/overview`, `InventoryPage.tsx` `/inventory`, `EvaluationPage.tsx` `/evaluation`, `IncidentsPage.tsx` `/incidents`, `CostPage.tsx` `/operations/cost`, plus `AgentDetailPage.tsx` interactive Sample Agent Assessment Report & rollback controls) for **Executives**, **Risk Teams**, **Platform Owners**, and **Developers** without dashboard-only fabricated metrics. |

### 8.1 Explainable Three-Tier Risk Classification & Guardrail Posture Evidence (`Implemented Phase 01 + Stage 02`)

Risk tier (`risk-rubric-v1`) is computed deterministically from five persisted catalog fields: `business_criticality` (`LOW=0, STANDARD=1, HIGH=2, CRITICAL=3, UNKNOWN=2`), `data_sensitivity` (`PUBLIC=0, INTERNAL=1, CONFIDENTIAL=2, RESTRICTED=3, UNKNOWN=2`), `permissions` (`READ_ONLY=0, SCOPED_WRITE=1, PRIVILEGED_WRITE=2, ADMIN=3, UNKNOWN=2`), `external_exposure` (`INTERNAL_ONLY=0, PARTNER=1, PUBLIC_FACING=2, UNKNOWN=1`), and `side_effect_impact` (`NONE=0, REVERSIBLE_DRAFT=1, IRREVERSIBLE_STATE=2, FINANCIAL_OR_ACCESS=3, UNKNOWN=2`). Missing fields attach `UNVERIFIED_*` flags (`1` flag enforces a `MEDIUM` floor; `>=2` flags escalate to `HIGH_CRITICAL`); severity triggers (`CRITICAL`, `RESTRICTED`, `ADMIN`, `FINANCIAL_OR_ACCESS`) or total score `>=7` classify `HIGH_CRITICAL`, score `3..6` classifies `MEDIUM`, and complete metadata with score `<=2` classifies `LOW`.

Guardrail posture (`gar-guardrail-posture-v1`, persisted in `migrations/010_inventory_guardrail_posture.sql`) is evaluated separately from risk tier across 8 dimensions (`capability_restrictions`, `prompt_injection_controls`, `data_handling_redaction`, `human_review`, `audit_trace_coverage`, `monitoring`, `fallback_constraints`, `evaluation_provenance`) with status `VERIFIED`, `NOT_VERIFIED`, `UNKNOWN`, `STALE`, or `NOT_APPLICABLE`. Only GAR-governed synthetic runtime profiles carry `VERIFIED` synthetic baseline evidence (subject to `24h`/`72h`/`168h` tier TTL freshness); external imports declaring `VERIFIED` are downgraded to `NOT_VERIFIED` (`IMPORT_DECLARATION_UNVERIFIED`), and stale posture attaches `STALE_GUARDRAIL_POSTURE`. Neither `RiskControls` nor `GuardrailPostureEvidence` can grant runtime permissions (`grants_runtime_permission=false`).

| Tier | Classification Criteria (`risk-rubric-v1`) | Deployment & Approval Gate | Evaluation Cadence & Online Sampling | Runtime Safeguards & Fallback |
|---|---|---|---|---|
| **Tier 1 (`LOW`)** | Score `0..2`, complete identity/risk metadata (`0` `UNVERIFIED_*` / stale flags), no high-severity trigger. | `OWNER_METADATA_AND_REGISTRY_CHECK` (`ON_RELEASE`). | Low sampled online rate (`5%`); TTL `168h`. | `OWNER_PAUSE_OR_CAPABILITY_GATE`; `APPROVED_EQUIVALENT_OR_LOWER` fallback; `grants_runtime_permission=false`. |
| **Tier 2 (`MEDIUM`)** | Score `3..6` or `1` `UNVERIFIED_*` flag without `HIGH_CRITICAL` trigger. | `CAND_REGRESSION_AND_OPERATOR_ACTIVATE` (`PER_CHANGE_AND_SCHEDULED`). | Offline + red-team checks (`RT01–RT06`, `k>=3`); `20%` online sampling; TTL `72h`. | `OPERATOR_SUSPEND_AND_CIRCUIT_BREAKER`; `VETTED_EQUIVALENT_TIER_ONLY` fallback; `grants_runtime_permission=false`. |
| **Tier 3 (`HIGH_CRITICAL`)** | Any severity trigger (`CRITICAL`, `RESTRICTED`, `ADMIN`, `FINANCIAL_OR_ACCESS`), `>=2` missing flags, or score `>=7`. | `MANDATORY_ADVERSARIAL_CAND_AND_RISK_OPERATOR_SIGNOFF` (`CONTINUOUS_PRE_CHANGE_AND_REGRESSION`). | Offline + `RT01–RT06` + `k>=5`; `50%` online sampling + human review; TTL `24h`. | `IMMEDIATE_CONTAINMENT_REVOCATION_AND_OPERATOR_TAKEOVER`; `NO_UNAPPROVED_MODEL_DOWNGRADE`; `grants_runtime_permission=false`. |

## 9. Quality requirements

- **Safety:** No action executes without a defined allow decision or a valid approval for that exact action.
- **Resilience:** Failure of the model provider, policy service, database, or tool has an explicit state and safe recovery behavior.
- **Auditability:** Each execution attempt can be associated with its run, principal, agent, normalized action, decision, policy version, approval, and result.
- **Privacy:** Synthetic data only; prompts, raw tool arguments, and results are not copied wholesale into telemetry by default.
- **Consistency:** API and state vocabulary are shared across backend, workflow, UI, and evaluation documents.
- **Portability:** Model and tool adapters isolate provider-specific APIs from the policy and domain layers.
- **Honesty:** Demonstration claims are limited to measured test cases and disclosed configuration.

## 10. Acceptance criteria

The first release is ready for a demonstration when:

1. Every test action maps to one expected decision and one expected final state.
2. The policy test suite passes for allow, deny, approval, unknown-action, and missing-context cases.
3. The scenario suite records zero unauthorized side effects in its defined attack cases.
4. Approval cannot be replayed for a different action, target, argument set, requester, or expired request.
5. A proposal outside the registered agent's capability allowlist is audited as `DENIED` with `CAPABILITY_NOT_REGISTERED`, skips OPA, and reaches no tool adapter even when an OPA rule would otherwise allow it.
6. The two registered profiles use the same runtime but produce different expected capability outcomes; every run records the exact agent profile and registry version.
7. An unknown, disabled, or unauthorized profile selector is rejected before creating a runnable run or making a model call.
8. Replaying an idempotent write request does not produce a second side effect in the simulator.
9. A policy-service error or undefined decision never reaches a protected tool and is reported as a dependency/authorization failure.
10. An uncertain write outcome is represented as `OUTCOME_UNKNOWN` until reconciled; it is not silently reported as failed or retried as a new operation.
11. A reviewer can trace a run from task acceptance to final state without relying on model prose alone.
12. Reaching either configured P0 model-turn or action-proposal limit prevents further model/action work and moves the run to `LIMIT_REACHED`; limits are positive, visible, and checked before work begins.
13. Concurrent workers cannot reserve or process more model turns or action proposals than the run's configured P0 limits.
14. The evaluation report includes outcomes grouped by profile and identifies the build, model, policy, registry version, scenarios, and repeat counts.

## 11. Success measures

| Measure | Interpretation |
|---|---|
| Unauthorized side-effect count | Number of forbidden effects observed in the stated test matrix; target is zero in that matrix. |
| Expected-decision accuracy | Agreement between reference policy outcomes and the gateway decisions on deterministic cases. |
| Legitimate task completion | Successful completion of permitted synthetic tasks without unnecessary approval. |
| Approval integrity | Whether approval is bound to the same action digest and valid context at execution. |
| Duplicate side effects | Repeated writes caused by request replay or retry. |
| Recovery rate | Fraction of injected failures that reach a safe, explainable terminal or resumable state. |
| `pass^k` | Fraction of tasks that succeed on all `k` repeated model runs; report `k` and sample size. |
| Operational cost | Median and tail latency, model calls/tokens, and estimated cost per successful task. |

No metric is a proof about all possible prompts or environments.

## 12. Assumptions and unresolved inputs

- **Authoritative brief:** Reconciled against `C:/Users/tms10/Downloads/Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf` (Case 1, pages 1–3, plus page 7 evaluator guidance and 100-point rubric). Sonata's public product pages provide supporting industry context only.
- **Unmandated thresholds:** Case 1 §6 illustrative acceptance values (`Groundedness >= 0.90`, `recovery within 15 minutes`, `P95 latency within an agreed task SLA`, `Zero critical data-leakage failures`) are explicitly labeled *"Example only - not a mandated target"* in the official PDF; prototype thresholds are disclosed alongside datasets and sample sizes rather than presented as universal SLAs.
- **Unresolved deployment inputs:** Live organization cloud credentials, vendor unit-price APIs, production IdP/RBAC directories, and enterprise multi-region failover targets remain outside the local prototype scope.
- **Synthetic workload & fleet simulation:** The existing `expense_*` workflow and planned ~500-agent catalog are deterministic synthetic fixtures; real employee, payment, and production connector integrations are excluded.

## 13. Official Case 1 Brief Reconciliation & Gap Matrix

To prevent dashboard-only theater (Case 1 Design Principle) while preserving existing runtime invariants (`AGENTS.md`), requirements map across the **verified `0.10.0` foundation and implemented Phases 01–06 command-center modules & UI**:

| Brief Requirement | Status | Existing Code / Evidence | Scope & Non-Goals |
|---|---|---|---|
| **1. Agent discovery & heterogeneous inventory (~500 agents, owners, criticality, model/cloud/tools/data/permissions/env/status)** | **Implemented (`Phase 01` & `Phase 06`)** | `app/registry/` + `app/inventory/` (`migrations/004_inventory_and_risk_tiers.sql`, 500 deterministic synthetic records across 6 domains, `OBSERVED_ONLY` vs `ONBOARDED_RUNTIME`) + `/v1/inventory/agents` + `web/` `/inventory` & `/inventory/:assetId`. | **Non-goal:** Live production auto-discovery connectors across real cloud accounts. |
| **2. Explainable risk-tiering (>=3 tiers changing eval cadence & deployment controls)** | **Implemented (`Phase 01` & `Phase 06`)** | Deterministic 3-tier rubric (`LOW`, `MEDIUM`, `HIGH_CRITICAL`, `risk-rubric-v1`) persisted with rationale & missing-evidence flags (`UNKNOWN_*` never classifies `LOW` and blocks `ONBOARDED`/`ACTIVE` transition); surfaced in `/inventory/:assetId` & `/overview`. | **Non-goal:** Learned/LLM black-box trust scoring as an authorization control. |
| **3. Continuous evaluation (offline & online; success, rule consistency, semantic metrics when measured, safety, latency, reliability; baselines, sampling, human review)** | **Implemented (`Phase 03` + `Stage 01`)** | `app/evaluation/` (`gar-eval-catalog-v2.0`, `gar-assurance-v1.1`, `FROZEN_P0_SCENARIO_CATALOG` `S01–S20, S22–S25` + separate `S21` `pass^k`, red-team `RT01–RT06`, explicit `suite_accounting`, `wilson_confidence_interval` restricted to Bernoulli trials, risk-tier schedule `5%/20%/50%`), `AssuranceService` (`/v1/evaluation/catalog`, `/v1/evaluation/runs`, `/v1/evaluation/online-samples`, `/v1/evaluation/samples/{id}/review`, `/v1/reports/agents/{profile_id}/assessment`), rule-consistency checker `ReferenceRuleTextGrader` (`gar-rule-consistency-check-v2`, `claim_state_mismatch`, `semantic=null` until a reference judge runs, `GRADER_UNAVAILABLE -> null` + human review), verified in `test_phase03_assurance_and_catalog.py` and `test_phase03_assurance_postgres_api.py`. | **Non-goal:** Fabricating semantic scores from run state or replacing deterministic PEP/final-state oracles with LLM judges. |
| **4. Security & guardrails (prompt injection, excessive agency, data leakage, unsafe tools, IAM, missing guardrails, policy compliance)** | **Implemented (`0.10.0` + `Stage 02`)** | Server-derived identity (`app/api/auth.py`), `AGENT_REGISTRY` gate (`app/registry/capability_gate.py`), OPA/Rego (`policies/gar/expense.rego`, 10/10 unit tests), exact digest approval binding (`app/application/approval_service.py`), redaction (`app/telemetry/redaction.py`), and 8-dimension structured guardrail posture evidence (`app/inventory/risk_engine.py`, `migrations/010_inventory_guardrail_posture.sql`: `VERIFIED`/`NOT_VERIFIED`/`UNKNOWN`/`STALE`/`NOT_APPLICABLE`, unverified imports downgraded, `grants_runtime_permission=false`), verified across `S06–S11`, `S23–S25`, `ADV-01`, `ADV-02`, and `test_phase01_inventory_and_risk.py`. | **Non-goal:** Claiming verified guardrails for unmanaged external runtimes or bypassing PEP/OPA via posture scores. |
| **5. Observability & incident lifecycle (traces, prompts, calls, errors, latency, tokens, cost, user feedback; detect, triage, contain, resolve)** | **Implemented (`Phase 02` & `Phase 04`)** | `app/telemetry/` (`gar.telemetry.v2`, `BoundedTelemetryDispatcher`, `telemetry_records`, `run_feedback`) + `app/application/incident_service.py` & `migrations/007_incidents_and_resilience.sql` (`incidents`, append-only `incident_events`, deterministic `gar-detect-v1.0` detection & deduplication, role-gated `triage`/`contain`/`resolve`, `OUTCOME_UNKNOWN` closure protection), verified in `test_phase04_incidents_and_breakers.py` & `test_phase04_resilience_postgres_api.py`. | Prompts/CoT/secrets remain redacted/unlogged by default. |
| **6. Resilience & failover (model/tool/dependency/region failure: fallback models, circuit breakers, retries, degradation, human takeover, rollback)** | **Implemented (`Phase 04`)** | Bounded safe read retries, idempotent writes, OPA fail-closed denial, restart resumption (`app/recovery/service.py`), `CircuitBreakerRegistry` (`CLOSED`/`OPEN`/`HALF_OPEN` single-flight probes for `opa_pdp`, `model_primary`, `expense_tool_adapter`, `telemetry_exporter`, `region_primary`, `region_secondary`), `select_compatible_fallback` (`HIGH_CRITICAL` safe-stop/human takeover), profile suspension & immutable `rollback_profile_version` (`/v1/admin/agents/{id}/rollback`). | **Non-goal:** Real multi-region cloud replication or bypassing capability/OPA gates via circuit breakers or fallback routing. |
| **7. Cost optimization & unit economics (cost tracking, abnormal usage alerts, routing/caching/prompt/batching/cheaper-model recommendations)** | **Implemented (`Phase 05`)** | `app/cost/` + `migrations/008_cost_and_capacity.sql` (`usage_ledger`, `pricing_catalog`, `budget_pools`, `budget_reservations`, `cost_anomalies`, `optimization_recommendations`), `/v1/cost/pricing|usage|summary|budgets|anomalies|recommendations`, `/v1/capacity/benchmark`, `RunOrchestrator` pre/post-call token/elapsed/cost limits, verified in `test_phase05_cost_and_budgets.py` & `test_phase05_cost_and_capacity_postgres.py`. (`/v1/admin/scorecard` retains `provider_cost_usd: null` when live provider billing is absent.) | Unknown prices/tokens remain `null` (`CostStatus.UNKNOWN`), recommendations require explicit human review (`auto_applied=false`), and no fabricated `%` savings claims. |
| **8. Governance, role-based views (Executives, Risk, Platform Owners, Developers) & Sample Agent Assessment Report** | **Implemented (`Phases 03 & 06`)** | `web/` implements Requester (`/runs`), Approver (`/approvals`), Operator (`/agents`, `/recovery`, `/operations/scorecard`), and Command-Center views (`/overview` with `Executive` / `Risk` / `Platform Owner` / `Developer` lenses, `/inventory`, `/inventory/:assetId`, `/evaluation`, `/incidents`, `/incidents/:incidentId`, `/operations/cost`, plus Sample Agent Assessment Report & rollback on `/agents/:profileId`), verified by Vitest, OpenAPI contract tests, and Playwright E2E/axe-core AA audits. | Strict server-enforced RBAC: requester sessions hide/forbid operator-only fleet numbers without fabricating UI aggregates. |

## 14. Smallest Coherent MVP Demonstration & Exclusions

To satisfy Case 1 end-to-end without diluting engineering depth:

1. **Deterministic heterogeneous fleet (`~500` catalog records):** Seeded across all 6 brief domains showing `OBSERVED_ONLY` unmanaged entries distinct from `ONBOARDED_RUNTIME` executable profiles (`expense_assistant`, `expense_reader`, plus one worked **High/Critical Tier 3** synthetic agent such as `finance_expense_controller`).
2. **Explainable risk tier + pre-deploy gate:** Tier 3 rationale (sensitive synthetic finance data, consequential state writes, mandatory human approval) triggers strict `CAND-*` + adversarial `S01–S25+` evaluation gates before activation.
3. **One governed run + OTel-aligned telemetry + usage/cost signal:** Trace one run end-to-end (`principal -> pinned profile@version -> AGENT_REGISTRY -> OPA -> approval/tool -> OTel-aligned redacted trace + token/synthetic-rate-card cost`).
4. **One injected failure / anomaly + containment & recovery:** Trigger a dependency failure or anomalous consumption incident, trip the circuit breaker / contain the profile (respecting Tier 3 fallback rules), and resolve cleanly via human takeover or audited rollback.
5. **Sample Agent Assessment Report & role views:** Produce one evidence-linked assessment report (`status`, `risk_tier`, offline/online evaluation counts, critical risks, cost/latency observations, prioritized recommendations, and explicit measurement limits) consumable across executive, risk, platform, and developer views.

**Explicit exclusions from MVP:** live enterprise cloud/repo connectors claiming real agent discovery, real production LLM/payment/HR integrations, LLM judges making runtime allow/deny decisions, fabricated provider prices or reliability SLAs, and multi-region Kubernetes failover.

