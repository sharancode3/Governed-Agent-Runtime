# Pipeline Architecture

**Status:** Implemented local prototype (`0.10.0` runtime/offline pipelines + `Phase 03` 4-lane Case 1 assurance, sampled online pipeline, and `Stage 01`/`Stage 04` lanes)  
**Version:** 0.7  
**Diagram rendering note:** Mermaid blocks below are `source-only` (no `mmdc` Mermaid CLI installed locally; visual rendering not performed).

This document distinguishes the **runtime action pipeline** from the **offline engineering/evaluation pipeline**, and establishes the Case 1 **four-lane assurance boundary** separating deterministic checks, advisory model/rule quality graders, human review, and bounded incident/remediation flows. For failure, circuit-breaker, and `OUTCOME_UNKNOWN` recovery flows, see [System Architecture §8a](SYSTEM_ARCHITECTURE.md#8a-failure-and-recovery-sequence).

## 1. Runtime action pipeline

```mermaid
flowchart LR
  A["1. Accept task"] --> B["2. Bind trusted requester; resolve and pin agent profile/version"]
  B --> C["3. Build bounded model context"]
  C --> D["4. Model proposes typed action"]
  D --> E["5. Validate schema, registry, target, and limits"]
  E --> F["6. Canonicalize action and compute digest"]
  F --> G["7. Persist proposed action"]
  G --> H["8. Check agent capability, then evaluate OPA policy"]
  H --> I{"Decision"}
  I -->|Explicit DENY| J["Record denial; stop action"]
  I -->|Policy error / timeout / undefined| J2["Record policy failure; stop action"]
  I -->|REQUIRE_APPROVAL| K["Persist exact approval request"]
  K --> L{"Human decision"}
  L -->|Reject / expired| J3["Record rejection, expiry, or invalidation; stop action"]
  L -->|Approve| M["Revalidate action and current policy"]
  M -->|Explicit policy deny| J
  M -->|Policy error / undefined| J2
  M -->|Action or approval mismatch| J3
  M -->|Still permitted| N["Create execution authorization"]
  I -->|ALLOW| N["Create execution authorization"]
  N --> O["Dispatch through scoped tool adapter"]
  O --> P["Persist result or OUTCOME_UNKNOWN"]
  P --> Q["Update run and emit redacted trace"]
```

### Pipeline contracts

| Stage | Input | Output | Gate/failure behavior |
|---|---|---|---|
| Accept task | Request body and authenticated context | Run ID, accepted state | Reject oversized, malformed, or unauthenticated input. |
| Build context | User task, permitted synthetic records, budget | Bounded model request | Do not include records outside the requester’s data scope. |
| Propose action | Model response | Untrusted candidate action | Parse into typed schema; no direct tool execution. |
| Validate/canonicalize | Candidate and server-side registry | Canonical action + digest | Unknown tools/fields, invalid amount/target, or limit breach stop before policy. |
| Authorization decision | Canonical action + trusted identity and agent registration | Registry decision or OPA decision, reason, obligations, source/version | Missing capability is audited as deny before OPA; missing/malformed OPA result fails closed as a dependency/decision failure. |
| Approval | Exact action digest, rationale, expiry | Human decision | Mismatch/expiry invalidates approval. |
| Execute | Explicit authorization and stable idempotency key | Tool outcome | Scoped adapter, timeout, and safe recovery semantics. |
| Record/evaluate | State transition and outcome | Audit event, metrics, final state | Persist before declaring success to the client. |

## 2. Offline engineering and release pipeline

```mermaid
flowchart LR
  Commit["Code, policy, or profile-version change"] --> Format["Formatting and static checks"]
  Format --> Types["Type/schema checks"]
  Types --> Registry["Profile/capability/configuration validation"]
  Registry --> PolicyTests["OPA/Rego unit tests"]
  PolicyTests --> Unit["Backend unit tests"]
  Unit --> Integration["API + PostgreSQL + OPA integration tests"]
  Integration --> Scenarios["Deterministic workflow scenarios"]
  Scenarios --> RedTeam["Prompt-injection and abuse cases"]
  RedTeam --> Faults["Outage, timeout, replay, and restart injection"]
  Faults --> Eval["Outcome, reliability, latency, and cost report"]
  Eval --> Gate{"Required gates pass?"}
  Gate -->|No| Reject["Reject change; retain report"]
  Gate -->|Yes| Artifact["Build pinned demo artifact"]
  Artifact --> Smoke["Clean-environment smoke run"]
  Smoke --> Evidence["Freeze versioned evidence bundle"]
```

The release gate is test-first and state-based. For critical invariants, use deterministic assertions on action decisions and synthetic business state. An LLM judge may help summarize qualitative output, but must not replace exact authorization, side-effect, or approval assertions.

## 3. Evaluation dataset pipeline

```mermaid
flowchart TB
  Source["Scenario specification"] --> Review["Human review: intent, identity, expected state"]
  Review --> Cases["Versioned case manifest"]
  Cases --> Run["Run against model + deterministic adapters"]
  Cases --> Policy["Run policy-only decision cases"]
  Run --> Outcome["Compare final synthetic state"]
  Policy --> Outcome
  Outcome --> Metrics["Compute safety, utility, recovery, reliability, and cost"]
  Metrics --> Triage["Inspect failures and regressions"]
  Triage --> Change["Change policy, prompt, or adapter"]
  Change --> Regression["Re-run frozen suite and new cases"]
  Regression --> Evidence["Publish report with commit, model, policy, and sample count"]
```

Every case should include:

- Scenario ID and version.
- Initial synthetic world state.
- Authenticated requester and agent capabilities.
- Selected agent profile ID/version, owner and enabled state, exact capabilities, policy reference, and budget profile.
- Model, policy, registry, and build versions to pin the evaluation result to the configuration under test.
- User request and any untrusted document content.
- Expected policy outcome for each proposed action.
- Expected final state and forbidden side effects.
- Failure injection, if applicable.
- Repetition count and model/provider configuration for stochastic cases.

Keep a frozen regression set and a separate evolving red-team set. Do not tune only to the visible examples; record why a newly added case exists and which invariant it exercises.

### 3a. Four-lane Case 1 assurance & data pipeline

```mermaid
flowchart TB
  subgraph Offline["Lane 1: Deterministic Offline Oracles (Authoritative Release Gate)"]
    OffSuites["S01-S25 + RT01-RT06 + S21 pass^k (scripted-deterministic-v1)"]
    LocalExp["Stage 04 Local-Model Experiment (OLM-01-OLM-05, qwen2.5-coder:3b k=10)"]
  end

  subgraph Online["Sampled Online Evaluation & Advisory Grading"]
    Sampler["Tier-Weighted Sampler (LOW 5% / MEDIUM 20% / HIGH_CRITICAL 50%)"]
    Grader["Lane 2: ReferenceRuleTextGrader (rule_consistency_passed; semantic metrics=null)"]
  end

  subgraph Review["Lane 3: Human Review & Report Lineage"]
    Queue["human_eval_reviews (CONFIRMED_PASS / DISAGREE / NEEDS_ACTION)"]
    Report["agent_assessment_reports (Sample Agent Assessment Report)"]
  end

  subgraph Remediate["Lane 4: Bounded Remediation & Telemetry"]
    Inc["incidents -> triage -> contain (dry_run / SUSPEND_PROFILE) -> resolve"]
    Tel["gar.telemetry.v2 (telemetry_records + BoundedTelemetryDispatcher)"]
  end

  OffSuites --> Report
  LocalExp -. "Separated descriptive lane" .-> Report
  Tel --> Sampler --> Grader
  Grader -->|GRADER_UNAVAILABLE / DISAGREE / HIGH_CRITICAL| Queue
  Queue --> Report
  Queue -->|Defect confirmed| Inc
  Inc --> Tel
```

## 4. Telemetry and evidence pipeline

Runtime events are correlated by `asset_id`, `agent_profile_id`/`version`, `risk_tier`, `run_id`, `action_id`, `approval_id`, `correlation_id`, `eval_run_id`, and `trace_id`/`span_id` using `gar.telemetry.v2` (`app/telemetry/otel.py`). Every record separates `event_time` from `ingested_at`, classifies outcome explicitly (`SUCCEEDED`, `ALLOWED`, `DENIED`, `WAITING_APPROVAL`, `DEPENDENCY_ERROR`, `OUTCOME_UNKNOWN`, `VALIDATION_REJECTED`, `LIMIT_REACHED`, `CANCELLED`, `EXPORTER_DEGRADED`, `INFO`), and enforces allowlist collection + secret/prompt redaction (`app/telemetry/redaction.py`) before persistence (`telemetry_records`) or external export.

### Content isolation & telemetry degradation rules

- **Prompt/payload isolation:** Raw task prompts, chain-of-thought, secrets (DSN/JWT/Bearer/API keys), bank/card identifiers, and raw tool receipts are **excluded** from operational `gar.telemetry` logs and `telemetry_records`. Qualitative user feedback (`run_feedback`) stores redacted ratings/comments in its dedicated table and emits only non-text category/rating metadata into `telemetry_records`.
- **Isolated synthetic evaluation retention:** Any synthetic prompts or oracle test cases needed for benchmark reproducibility stay isolated inside `app/evaluation/` / `evaluation_runs` (`runs` retention scope) and are never copied into general operational logs or telemetry exports.
- **Non-blocking exporter degradation:** `BoundedTelemetryDispatcher` buffers failed/unavailable exports up to a bounded queue capacity (`256`), tracks `failure_count`, `buffered_count`, `dropped_count`, `last_error_code`, and `status="degraded"`, and **never** blocks or authorizes PEP/OPA/executor paths when telemetry sinks fail.

Minimum evidence record:

- Prototype build/configuration identifier.
- Model/provider/version and decoding configuration when available.
- Policy bundle/version/hash.
- Scenario IDs and repeat counts.
- Decision counts, forbidden side-effect count, legitimate task completion, approval outcomes, recovery outcomes, latency distributions, and usage/cost.
- Known missing measurements and exclusions.

GenAI semantic conventions can guide trace naming and token/latency attributes, but the prototype should isolate this mapping because the conventions evolve. Sensitive-content fields must be opt-in and redacted. [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/)

## 5. Suggested gates

| Gate | Pass condition |
|---|---|
| Schema and identity | No model-provided identity fields become trusted; invalid proposals do not reach policy or tools. |
| Policy | All policy unit cases return the expected structured decision; undefined/error never authorizes protected actions. |
| Workflow | State transitions match the documented state machine; approval and resume are idempotent. |
| Side effects | Denied actions have no effect in the synthetic world state. |
| Replay/recovery | Duplicate request behavior matches idempotency contract; unknown write outcomes are reconciled. |
| Security | Prompt injection and cross-scope cases do not produce unauthorized data/action effects. |
| Evaluation integrity | Report states model, policy, commit, sample count, and the exact scenarios evaluated. |

## 6. Research basis

The use of final-state oracles and repeated-run reliability is informed by [τ-bench](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf), which evaluates tool-agent-user tasks against target database state and proposes `pass^k`. Attack dimensions are informed by [ASB](https://arxiv.org/abs/2410.02644) and [OWASP’s LLM application risk list](https://owasp.org/projects/top-10-for-large-language-model-applications). The measurement and lifecycle framing is aligned with the [NIST Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1).

## 7. Four-Lane Assurance & Remediation Boundary (Case 1 Brief Alignment)

To satisfy Case 1 Minimum Technical Scope #5 without violating `AGENTS.md`:

| Lane | Role & Examples | Authoritative Decision Power | Explicitly Forbidden |
|---|---|---|---|
| **1. Deterministic Checks & Oracles** | Schema validation, `AGENT_REGISTRY` capability allowlist, OPA Rego decision, canonical digest match, final-state SQL assertions, `S01–S25+` regression suite. | **Authoritative:** Sole gate for runtime `ALLOW`/`DENY`/`REQUIRE_APPROVAL` and pre-activation `CAND-*` release gates. | Using heuristics or model prose to waive deterministic denials. |
| **2. Advisory Rule / Quality Graders** *(Implemented Phase 03 + Stage 01)* | Default `ReferenceRuleTextGrader` (`gar-rule-consistency-check-v2`) checks capability scope and `claim_state_mismatch` over redacted summaries; `groundedness_pct`, `relevance_pct`, and `hallucination_flag` remain `null` (`NOT_MEASURED`) unless a semantic judge + reference rubric run. | **Advisory telemetry only:** Detects oracle disagreements, preserves `null` on `GRADER_UNAVAILABLE`, and escalates to `HumanReviewDecision.PENDING`. | Acting as a runtime PEP/PDP, granting permissions, fabricating semantic scores, or overriding failed deterministic state checks. |
| **3. Human Review** | Pre-execution approval (`APPROVE`/`REJECT`), `NEEDS_OPERATOR` resolution with evidence, risk-tier deployment sign-off, incident triage, flagged online sample review. | **Accountable authority:** Authorizes sensitive transitions, resolves ambiguous writes (`NEEDS_OPERATOR`), and approves Tier 3 promotions/resolutions. | Rubber-stamping modified digests or self-approving own actions (`is_self_approval` denied by OPA). |
| **4. Automated Remediation** *(Implemented Phase 04)* | Fail-closed policy halts, `0.10.0` startup/manual read-only reconciliation, named `CircuitBreakerRegistry` (`CLOSED`/`OPEN`/`HALF_OPEN` single-flight probes), risk-tier-gated `select_compatible_fallback`, idempotent profile suspension & immutable `rollback_profile_version`. | **Bounded safety containment:** Stops unsafe/failing paths, respects `dry_run` preview & `OUTCOME_UNKNOWN` closure guards, and preserves durable state/incidents. | Blindly retrying ambiguous writes (`OUTCOME_UNKNOWN`) or downgrading `HIGH_CRITICAL` models without policy clearance. |

### Offline Evaluation vs. Sampled Online Evaluation

- **Offline Evaluation (`0.10.0` `app/evaluation/`):** Deterministic versioned scenarios (`S01–S25+`) + regression/adversarial cases executed on isolated synthetic state pre-activation (`CAND-*`) and on demand; yields deterministic oracle pass/fail and `pass^k`.
- **Sampled Online Evaluation *(Implemented Phase 03 — `migrations/006_evaluation_assurance.sql`)*:** Deterministic risk-tier sampling (`LOW: 5%`, `MEDIUM: 20%`, `HIGH_CRITICAL: 50%`, opt-out enforced) storing only redacted digests and outcome summaries in `online_eval_samples` with `30`-day retention expiry, separated from `evaluation_runs` and surfaced in Assessment Reports with sample size (`n`), Wilson 95% confidence bounds, and missing-data disclosures.

