# System Architecture

**Status:** Implemented local prototype (`0.10.0` control plane + Phases 01–06 command-center backend/UI + Stages 01–05 hardening)  
**Version:** 0.7  
**Architecture style:** Routed React/Vite client over modular FastAPI services, external OPA policy decision point, and durable PostgreSQL state (`migrations/001–012`)  
**Diagram rendering note:** Mermaid blocks below are `source-only` (no `mmdc` Mermaid CLI installed locally; visual Mermaid rendering not performed). [`GAR-application-architecture.svg`](GAR-application-architecture.svg) is updated to reflect the implemented React + Vite workspace.

## 1. Architecture intent

The system separates platform control from agent reasoning and action execution. A versioned agent catalog configures model, capabilities, policy, and budgets, while a separate synthetic fleet inventory catalog (`500` simulated rows, `OBSERVED_ONLY` vs. `ONBOARDED_RUNTIME`) tracks domain risk and guardrail posture without granting runtime permission. All onboarded profiles share a runtime that validates typed proposals and enforces capability and policy decisions before scoped tool execution. Assurance components preserve redacted evidence, separate offline deterministic oracles from sampled online evaluations and human review, and support containment and recovery.

The executable runtime seeds two synthetic profiles (`expense_assistant@v1`, `expense_reader@v1`) in one synthetic expense domain (plus optional operator-registered profiles) to prove profile isolation through the shared control plane. It does not implement inter-agent delegation or live enterprise connectors. Components are separated by responsibility inside one modular service rather than split across network microservices without a measured need.

## 2. System context

```mermaid
flowchart LR
  Requester["Requester (emp_101 / emp_202)"] --> Workspace["React + Vite Workspace (web/)"]
  Approver["Human Approver (mgr_901)"] --> Workspace
  Operator["Operator / Evaluator (ops_001)"] --> Workspace

  Workspace -->|"Same-origin proxy /v1/* + X-GAR-Dev-Principal"| Platform["FastAPI Control Plane (GAR)"]

  subgraph UntrustedModels["Untrusted Reasoning Zone (Outside Authz Boundary)"]
    Scripted["ScriptedModelAdapter (IMPLEMENTED_LOCAL)"]
    Ollama["OllamaModelAdapter (OPTIONAL_LIVE, 127.0.0.1:11434)"]
    Gemini["GeminiModelAdapter (OPTIONAL_LIVE, HTTPS)"]
  end

  Platform -->|"Bounded context + allowed tool names"| UntrustedModels
  UntrustedModels -->|"Untrusted JSON proposals + usage"| Platform

  Platform -->|"Trusted policy input"| OPA["OPA / Rego PDP (127.0.0.1:8181)"]
  OPA -->|"ALLOW / DENY / REQUIRE_APPROVAL"| Platform

  Platform -->|"Authorized sealed call + idempotency key"| Tools["SyntheticExpenseToolAdapter (SYNTHETIC)"]
  Platform -->|"Runs, approvals, inventory, incidents, ledger"| DB[("PostgreSQL (migrations/001-010)")]
  Platform -->|"Redacted OTel-aligned spans (BoundedTelemetryDispatcher)"| Telemetry["Telemetry Store & Exporter (IMPLEMENTED_LOCAL)"]
  Platform -->|"Offline S01-S25/RT01-RT06 + Sampled Online Eval"| Eval["Evaluation & Assurance Services"]
```

The model providers (`ScriptedModelAdapter`, `OllamaModelAdapter`, `GeminiModelAdapter`) and business tools are outside the trusted authorization core. A model response is untrusted data, never permission. Only `500` synthetic inventory rows exist in the catalog (`fleet_inventory_assets`); `OBSERVED_ONLY` catalog records cannot execute until explicitly onboarded into `agent_registry`.

## 3. Logical components

```mermaid
flowchart TB
  subgraph Web["Implemented web workspace (Phase 06)"]
    SPA["React + TypeScript + Vite"]
  end

  subgraph API["API and identity boundary"]
    HTTP["FastAPI endpoints"]
    Auth["Principal and agent context"]
    Schemas["Pydantic request validation"]
  end

  subgraph Runtime["Execution and enforcement runtime"]
    Orchestrator["Run orchestrator"]
    ModelAdapter["Model adapter"]
    Normalizer["Action normalizer and registry"]
    PEP["Policy enforcement point"]
    Approval["Approval service"]
    Executor["Authorized action executor"]
    Recovery["Recovery and reconciliation"]
  end

  subgraph Governance["Control-plane governance"]
    Registry["Versioned agent profile registry"]
    PDP["OPA / Rego policy decision point"]
    Store[("PostgreSQL repositories")]
  end

  subgraph Assurance["Assurance and operations"]
    Telemetry["Redacted traces and audit views"]
    Evaluation["Scenario evaluator and profile scorecard"]
  end

  subgraph Boundary["Tool boundary"]
    Adapters["Allowlisted tool adapters"]
    Domain["Synthetic expense service"]
  end

  HTTP --> Auth --> Schemas --> Orchestrator
  SPA --> HTTP
  Orchestrator --> Registry
  Registry --> Store
  Orchestrator <--> ModelAdapter
  ModelAdapter --> Normalizer --> PEP
  PEP --> Registry
  PEP --> PDP
  PEP --> Approval
  Approval --> PEP
  PEP --> Executor --> Adapters --> Domain
  Orchestrator --> Store
  PEP --> Store
  Approval --> Store
  Executor --> Store
  Recovery --> Store
  Recovery --> Adapters
  Orchestrator --> Telemetry
  PEP --> Telemetry
  Executor --> Telemetry
  Evaluation --> Store
```

### Component responsibilities

| Component | Responsibility | Must not do |
|---|---|---|
| API and identity boundary | Authenticate the requester, validate the API envelope, resolve an authorized profile selector through the registry, and create the run. | Trust identity, capabilities, or profile version emitted by the model. |
| Agent profile registry | Resolve enabled, immutable profile versions containing owner, model configuration, capabilities, policy reference, and budgets. | Accept self-registration or mutate the profile version already pinned to a run. |
| Run orchestrator | Own run state, model calls, budgets, cancellation, and resumable transitions. | Invoke a business tool directly. |
| Model adapter | Translate provider API to internal messages/action proposals; expose usage and latency metadata. | Hold business-tool credentials or bypass policy. |
| Tool registry and action normalizer | Resolve known operation names, validate per-operation schemas, canonicalize arguments, compute stable action digest. | Execute the action or select agent identity. |
| Policy enforcement point (PEP) | Intercept every action; enforce the exact registered-agent capability allowlist before OPA; validate OPA decision shape; persist every authorization outcome before proceeding. | Treat an undefined/error decision as allow or call OPA/tool for an unregistered capability. |
| OPA policy decision point (PDP) | Evaluate declarative policies and return decision/reason/obligations. | Call model or business tools. |
| Approval service | Create, expire, approve/reject, and bind pending approval to exact action/context. | Let approval of one action authorize a modified action. |
| Executor | Execute only an explicit allow or valid approval through a registered adapter. | Retry uncertain non-idempotent operations blindly. |
| Tool adapter | Apply scoped downstream credentials, idempotency, timeouts, and result normalization. | Accept arbitrary model-supplied URLs, code, SQL, or tool names. |
| Persistence and event log | Store runs, actions, approvals, policy references, and transitions. | Store secrets or unnecessary raw prompt content. |
| Recovery service | Find stale in-flight actions and reconcile outcomes by downstream idempotency reference. | Mark an unknown result as failed merely because the client timed out. |
| Assurance and evaluation | Run frozen scenarios, compare final state, group results by agent/profile version, and produce a redacted scorecard. | Let an LLM judge replace exact safety or final-state assertions. |

## 4. Runtime action sequence

```mermaid
sequenceDiagram
  autonumber
  actor U as Requester
  participant API as API / Identity
  participant C as Agent Profile Catalog
  participant R as Run Orchestrator
  participant L as Model Adapter
  participant N as Action Normalizer
  participant P as PEP
  participant O as OPA PDP
  participant H as Approval Service
  participant X as Executor
  participant T as Tool Adapter
  participant D as PostgreSQL

  U->>API: Submit task + profile selector
  API->>C: Resolve enabled profile and verify requester access
  C-->>API: Profile ID/version, capability, policy, and budget references
  API->>D: Persist run with trusted principal and pinned profile version
  API->>R: Start or resume run
  R->>L: Request next action proposal
  L-->>R: Typed proposal (untrusted)
  R->>N: Validate tool and arguments
  N-->>P: Canonical action + server-derived identity
  P->>D: Persist action proposed/validated
  alt Registered capability absent
    P->>D: Persist DENY from AGENT_REGISTRY: CAPABILITY_NOT_REGISTERED
    P-->>R: Stop action; skip OPA and tool
  else Registered capability present
    P->>O: Evaluate policy input
    O-->>P: ALLOW / DENY / REQUIRE_APPROVAL / undefined/error
    alt Explicit DENY
      P->>D: Persist denial decision and reason
      P-->>R: Stop this action
    else Policy error, timeout, or undefined
      P->>D: Persist authorization dependency failure
      P-->>R: Stop protected action; surface safe failure
    else REQUIRE_APPROVAL
      P->>H: Create approval bound to action digest and expiry
      H->>D: Persist pending approval
      H-->>U: Await human decision
      U->>H: Approve or reject exact action
      alt Human approves
        H->>P: Resume with verified approval reference
        P->>O: Re-evaluate current context, policy, and approval binding
        O-->>P: Current authorization result
      alt Current decision is ALLOW and approval is valid
          P->>D: Persist authorization decision
          P->>X: Execute exact authorized action
          X->>T: Invoke scoped adapter with idempotency key
          T-->>X: Result or known/ambiguous failure
          X->>D: Persist outcome and audit event
          X-->>R: Normalized result/state
        else Rejected, expired, or no longer permitted
          P->>D: Persist denial/expiry/invalidation
          P-->>R: Stop this action
        end
      else Human rejects or approval expires
        H->>D: Persist rejection/expiry
        H-->>R: Stop this action
      end
    else ALLOW
      P->>D: Persist authorization decision
      P->>X: Authorize exact normalized action
      X->>T: Invoke scoped adapter with idempotency key
      T-->>X: Result or known/ambiguous failure
      X->>D: Persist outcome and audit event
      X-->>R: Normalized result/state
    end
  end
  R->>D: Persist run state, redacted telemetry (gar.telemetry.v2), and usage/eval sample
```

The diagram emphasizes the control order. Implementation must ensure the executor cannot be reached by another code path that omits the PEP.

## 5. Trust boundaries and data flows

```mermaid
flowchart LR
  subgraph Untrusted["Untrusted input zone"]
    UserText["User task"]
    Retrieved["Receipt / retrieved content"]
    ModelOut["Model action proposal"]
  end

  subgraph TrustedControl["Trusted application control zone"]
    Identity["Server-derived principal"]
    Validate["Schema and domain validation"]
  Policy["PEP capability gate + OPA decision"]
    Approval["Human approval bound to digest"]
  end

  subgraph Effect["Controlled side-effect zone"]
    Adapter["Scoped adapter"]
    SimTool["Synthetic tool and data"]
  end

  UserText --> ModelOut
  Retrieved --> ModelOut
  ModelOut --> Validate
  Identity --> Validate
  Validate --> Policy
  Policy -->|deny| Stop["No tool call"]
  Policy -->|approval| Approval
  Approval --> Policy
  Policy -->|allow| Adapter
  Adapter --> SimTool
```

**Trust rules:**

- User text, attachments, retrieved records, and model output are untrusted.
- The server supplies principal, agent registration, tenant, and capabilities.
- Validation establishes that an action is well-formed; policy establishes whether it is allowed.
- Human approval is an additional authorization event, not a way to skip validation or current policy checks.
- Tool adapters are the only route to business side effects.

## 6. Deployment view

```mermaid
flowchart TB
  Requester["Requester / approver / operator"] --> Web["React + Vite dev server (127.0.0.1:5173)"]
  Web -->|Same-origin /v1 proxy| API["FastAPI service (127.0.0.1:8000)"]
  API -->|Private Compose network| OPA["OPA 1.4.2 container (opa:8181)"]
  API -->|Private Compose network| DB[("PostgreSQL 16.8 container (postgres:5432)")]
  API -.->|Optional outbound HTTPS| Gemini["Gemini API (OPTIONAL_LIVE)"]
  API -.->|Optional host /api/chat| Ollama["Local Ollama daemon (OPTIONAL_LIVE, 11434)"]
  API -->|In-process adapters & exporter| Synth["SyntheticExpenseToolAdapter + BoundedTelemetryDispatcher"]

  subgraph Compose["Local Compose private network (gar_private)"]
    API
    OPA
    DB
  end
```

The React/Vite workspace (`web/`) consumes authoritative FastAPI/OpenAPI contracts (`web/openapi.json`). Local development runs Vite alongside Docker Compose (`postgres:16.8-alpine`, `openpolicyagent/opa:1.4.2-static`, and `api` on `gar_private`, with `127.0.0.1:8000` exposed on the host). `SyntheticExpenseToolAdapter`, `ScriptedModelAdapter`, and `BoundedTelemetryDispatcher` run in-process inside `api`—there is no standalone external telemetry collector container or production cloud cluster in `docker-compose.yml`. Production topology, real identity providers, TLS/KMS key management, HA failover, and external SIEM/alerting remain out of scope.

## 7. Architectural invariants

1. **No direct path:** Agent/model code cannot invoke a business adapter except through the PEP and executor.
2. **Server identity:** Authorization identity is sourced from authenticated context or a clearly labeled local test fixture.
3. **Explicit decision:** Missing, malformed, timed-out, or undefined policy decisions never authorize a protected action.
4. **Approval binding:** Approval is tied to exact normalized arguments, target, requester/agent, and validity window.
5. **Current check:** Policy is evaluated again before an approved action executes.
6. **Durable transitions:** Every state transition needed for resumption is persisted.
7. **No unsafe retry:** Unknown write outcome triggers reconciliation, not blind redispatch.
8. **Evidence hygiene:** Logs/traces omit credentials and default to redacted content.

## 8. Key failure behavior

| Failure | Required behavior |
|---|---|
| Model provider unavailable before any action | Stop or retry within budget; preserve run as retryable/failed with safe reason. |
| Invalid model tool proposal | Reject proposal; record validation reason; optionally ask model for a corrected proposal within the same run budget. |
| OPA unavailable, timeout, or undefined | Stop protected action; record a policy dependency/decision failure (`FAILED`), not an authorization denial. |
| Database unavailable | Do not dispatch new side effects because authorization/audit state cannot be durably recorded. |
| Approval expires or payload changes | Reject approval and require a new valid decision. |
| Tool returns a definitive error before applying effect | Record failure; retry only when error and operation semantics permit. |
| Tool call times out after dispatch | Mark outcome unknown; reconcile by downstream idempotency key or require operator action. |
| Process exits during pending approval | Resume from persisted pending state without creating a second approval/action. |

### 8a. Failure and recovery sequence

```mermaid
sequenceDiagram
  autonumber
  participant R as RunOrchestrator
  participant CB as CircuitBreakerRegistry
  participant M as ModelAdapter
  participant O as OpaHttpClient
  participant X as ActionExecutor
  participant T as SyntheticExpenseToolAdapter
  participant D as PostgreSQL
  actor Op as Operator

  alt OPA unavailable, timeout, undefined, or unsupported obligation
    R->>O: evaluate(policy_input)
    O->>CB: before_call("opa_pdp")
    O-->>R: POLICY_UNAVAILABLE / POLICY_UNDEFINED (fail closed)
    R->>D: Persist FAILED action + DEPENDENCY_ERROR (0 tool dispatches)
    Note over O,CB: Consecutive failures >= 3 -> opa_pdp OPEN (30s cooldown)
  else Model overload / breaker open & tier-aware fallback
    R->>M: propose_next(...)
    M-->>R: ModelCallError (429/503/timeout)
    R->>CB: record_failure("model_primary")
    Op->>R: select_compatible_fallback(risk_tier, capability_scope)
    alt HIGH_CRITICAL without approval or fallback exhausted
      R-->>Op: SAFE_STOP_HUMAN_TAKEOVER (no silent downgrade)
    else LOW / MEDIUM compatible fallback available
      R->>D: Route to configured fallback model inside exact capability scope
    end
  else Tool post_dispatch_timeout -> OUTCOME_UNKNOWN
    X->>T: execute(downstream_idempotency_key)
    T-->>X: AMBIGUOUS_TIMEOUT (write may have landed)
    X->>D: Persist OUTCOME_UNKNOWN + NEEDS_RECONCILIATION + Incident (DETECTED)
    Note over D: Premature /incidents/{id}/resolve returns 409 CONFLICT
    Op->>X: POST /v1/actions/{id}/reconcile (read-only lookup by key)
    alt Effect confirmed or absent deterministically
      X->>D: Update action SUCCEEDED or FAILED (0 duplicate writes)
    else Inconclusive outcome
      X->>D: Route to NEEDS_OPERATOR
      Op->>D: POST /v1/actions/{id}/resolution (EFFECT_CONFIRMED | EFFECT_ABSENT + evidence_ref)
    end
    Op->>D: POST /v1/incidents/{id}/triage -> POST /v1/incidents/{id}/resolve (200 RESOLVED)
  end
```

## 9. Evidence and architecture decisions

- State-based evaluation and repeated-run consistency follow the evaluation lessons from [τ-bench](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf).
- Attack coverage includes prompt, tool, and data-content paths motivated by [Agent Security Bench](https://arxiv.org/abs/2410.02644) and the [OWASP LLM application risk list](https://owasp.org/projects/top-10-for-large-language-model-applications).
- Risk framing and lifecycle documentation draw on the [NIST Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1).
- Runtime policy separation is consistent with the exploratory directions in [Governance-as-a-Service](https://openreview.net/pdf?id=hAT4kDOYj2) and [GAAT](https://arxiv.org/abs/2604.05119); those papers motivate design ideas and do not establish guarantees for this implementation.

## 10. Command-Center Expansion Boundary (`Phases 01–06` & `0.10.0` Core Runtime)

The diagrammed core runtime in Sections 2–6 (`app/api`, `app/agents`, `app/registry`, `app/policy`, `app/application`, `app/recovery`, `app/telemetry`, `app/tools`, `app/evaluation`, `policies/gar`, `migrations/001–012`, `web/`) implements both the `0.10.0` core runtime and the Phases 01–06 command-center services inside the same modular FastAPI + PostgreSQL + OPA boundary without weakening any trust boundary:

| Layer | Backend Implementation (`0.10.0` + `Phases 01–05`) | Command-Center UI (`Phase 06` Implemented) | Isolation / Trust Constraint |
|---|---|---|---|
| **Catalog & Risk** | `agent_registry` (seeded profiles + lifecycle) + `app/inventory` (`Phase 01` + `Stage 02`: 500 synthetic records, `DISCOVERED..RETIRED`, `risk-rubric-v1`, 8-dimension `gar-guardrail-posture-v1` evidence/freshness, `fleet_inventory_assets` `migrations/004+010` / `fleet_inventory_events`) | `/inventory` (`InventoryPage`) & `/inventory/:assetId` (`InventoryDetailPage`) + `/overview` (`CommandCenterOverviewPage`) | Un-onboarded catalog entries (`runtime_profile_id=None` or non-active) cannot execute `POST /v1/runs`; risk tier and guardrail posture (`grants_runtime_permission=false`) are server-computed, never LLM-assigned or self-verified on import, and never grant permissions. |
| **Telemetry & Health** | Redacted `StructuredTelemetryLogger` + `/health/live`, `/health/ready` + `app/telemetry` (`Phase 02`: `gar.telemetry.v2` OTel spans, `BoundedTelemetryDispatcher`, append-only `telemetry_records`, `run_feedback`, `/v1/telemetry/records`, `/v1/telemetry/summary`) | Exporter health & telemetry summaries on `/overview` + redacted trace visibility | Raw prompts, CoT, credentials, and receipts remain scrubbed before persistence/export; exporter failure degrades cleanly into bounded buffering without authorizing or blocking PEP actions. |
| **Evaluation & Report** | Offline `S01–S25` + `RT01–RT06` red-team suite + `pass^k` (`S21`) + `Phase 03` `AssuranceService` (`online_eval_samples`, advisory graders, human review queue, `agent_assessment_reports`) | `/evaluation` (`EvaluationPage`) + Sample Agent Assessment Report panel on `/agents/:profileId` | Deterministic oracles & OPA remain sole release/authz gates; online samples & advisory graders never grant permissions or overwrite `evaluation_runs`. |
| **Incidents & Resilience** | `OUTCOME_UNKNOWN` -> `NEEDS_OPERATOR`, manual resolution, profile revocation + `Phase 04` (`incidents`, `incident_events`, `dependency_breakers`, `profile_suspensions`, `CircuitBreakerRegistry`, `IncidentAndResilienceService`, immutable `rollback_profile_version`) | `/incidents` (`IncidentsPage`), `/incidents/:incidentId` (`IncidentDetailPage`), `/agents/:profileId` rollback action | Breakers and fallbacks never skip `AGENT_REGISTRY` or OPA fail-closed checks; Tier 3 disallows unapproved model downgrade and `OUTCOME_UNKNOWN` blocks incident resolution. |
| **Cost & Views** | Run turn/proposal budgets + `Phase 05` & `Stage 03` (`app/cost/`: `usage_ledger` across `scripted`, `gemini`, and bounded local `ollama`, `pricing_catalog`, `budget_pools`, `budget_reservations`, `cost_anomalies`, `optimization_recommendations`, `/v1/capacity/benchmark`) | `/operations/cost` (`CostPage`) & Executive/Risk/Platform/Dev lenses on `/overview` | Never fabricate vendor prices (`null` != `0`, local Ollama models remain unpriced `UNKNOWN`/`null`), never auto-apply optimization recommendations (`auto_applied=false`), and never show dashboard metrics disconnected from backend state. |

## 11. Integration Matrix

| Interface / Dependency | Purpose | Code Adapter / Module | Protocol / Contract | Data Exchanged | Trust Boundary | State | Test Evidence | Security / Failure Semantics | Explicit Limitations |
|---|---|---|---|---|---|---|---|---|---|
| **Identity & Auth Fixture** | Bind server-derived principal, roles, tenant | `app/api/auth.py`, `app/api/dependencies.py` | HTTP header `X-GAR-Dev-Principal` (dev fixture: `emp_101`, `emp_202`, `mgr_901`, `ops_001`, `ops_002`) | `PrincipalContext` (`principal_id`, `roles`, `tenant_id`) | Trusted server boundary | `SYNTHETIC` | `test_phase5_api_contracts.py`, `test_phase08_security_privacy_resilience.py` | Unknown/missing principal rejects `401`/`403`; dev header disabled in non-dev mode; model output cannot set identity | No production OIDC/SAML IdP SSO |
| **Model Provider (Scripted)** | Deterministic local test/demo proposals | `ScriptedModelAdapter` (`app/agents/model_adapter.py`) | In-process Python adapter | Bounded task context -> untrusted `ModelTurnResult` | Untrusted reasoning zone | `IMPLEMENTED_LOCAL` | `test_phase6_orchestrator_and_adapters.py`, `test_phase8_evaluation_harness.py` | Proposals validated & gated by `AGENT_REGISTRY` + OPA; fault injection drives `429`/`503` drills | Scripted rules, not live LLM reasoning |
| **Model Provider (Gemini)** | Hosted Gemini structured tool proposals | `GeminiModelAdapter` (`app/agents/model_adapter.py`) | HTTPS REST (`generativelanguage.googleapis.com`) | Prompt + tool names -> JSON proposal + token usage | Untrusted external reasoning zone | `OPTIONAL_LIVE` | `test_phase6_orchestrator_and_adapters.py`, `test_phase10_p1_operations.py` | Requires `GAR_GEMINI_API_KEY`; timeout/HTTP error maps to `ModelCallError` + `model_primary` breaker | Requires external key; live API not run in default CI |
| **Model Provider (Ollama)** | Bounded local LLM proposals | `OllamaModelAdapter` (`app/agents/model_adapter.py`) | Local HTTP (`127.0.0.1:11434/api/chat`) | Prompt + allowlisted model -> JSON proposal + tokens (`USD=null`) | Untrusted local model daemon | `OPTIONAL_LIVE` | `test_phase6_orchestrator_and_adapters.py`, `test_stage04_local_model_experiment.py` | Allowlisted models only; 64 KiB response cap; `httpx.MockTransport` unit tests + opt-in live `qwen2.5-coder:3b` (`k=10`, `exp_ollama_2fd7dcad413a`) | Local daemon must be pre-started; semantic metrics `null` |
| **Policy Decision Point (OPA)** | Declarative authorization evaluation | `OpaHttpClient`, `PolicyEnforcementPoint` (`app/policy/`) | HTTP `POST /v1/data/gar/expense/decision` (`127.0.0.1:8181`) | Canonical `PolicyInput` (no raw prose) -> `ALLOW`/`DENY`/`REQUIRE_APPROVAL` | Trusted external policy process | `IMPLEMENTED_LOCAL` | `opa test policies` (`10/10`), `test_opa_client.py`, `test_pep_and_executor.py`, `test_stage05_resilience_matrix.py` | Timeout, `ConnectError`, undefined `{}`, malformed JSON, or unsupported obligation fails closed; `opa_pdp` breaker opens at 3 | Single-node local OPA server; policy bundle mounted locally |
| **PostgreSQL Persistence** | Durable runs, approvals, inventory, incidents, cost | `app/persistence/` (`migrations/001–012`) | `psycopg` pool + SQL transactions | Relational rows (`runs`, `actions`, `approvals`, `fleet_inventory_assets`, `telemetry_records`, `incidents`, `usage_ledger`, `semantic_annotations`, `semantic_adjudications`) | Trusted local store | `IMPLEMENTED_LOCAL` | `test_phase7_contract_and_integration_matrix.py`, `test_stage05_resilience_postgres_opa.py`, `test_phase03_assurance_postgres_api.py` | Unreachable DB raises `DEPENDENCY_NOT_READY` (`/health/ready` `503`); `db_transaction` rolls back atomically; `SELECT ... FOR UPDATE` guards budget pools | Local single-node Docker Postgres (`16.8`); no multi-AZ replication |
| **Synthetic Business Tools** | Scoped expense claims read/draft/update/submit | `SyntheticExpenseToolAdapter`, `PostgresExpenseStore` (`app/tools/`) | Python adapter + `synthetic_claims` SQL table | `ExecutionAuthorization` seal + `downstream_idempotency_key` -> `ToolExecution` | Controlled side-effect zone | `SYNTHETIC` | `test_synthetic_tools.py`, `test_phase7_recovery_and_faults.py`, `test_stage05_resilience_postgres_opa.py` | Enforces single-use PEP seal, owner scoping, no payout tool; `post_dispatch_timeout` -> `OUTCOME_UNKNOWN` + `/reconcile` | No real ERP, payment, or HR APIs |
| **Telemetry & Export** | Redacted `gar.telemetry.v2` traces & health | `StructuredTelemetryLogger`, `BoundedTelemetryDispatcher` (`app/telemetry/`) | In-memory exporter / `telemetry_records` SQL | Redacted spans, outcomes, `TelemetryHealthSnapshot` | Trusted redacted observability | `IMPLEMENTED_LOCAL` | `test_phase02_telemetry_and_otel.py`, `test_phase9_telemetry_and_redaction.py`, `test_stage05_resilience_matrix.py` | Scrubs Bearer/DSN/JWT/API keys/CoT; exporter failure sets `degraded`, buffers max `256` with FIFO `dropped_count`, never blocks PEP | No external OTLP collector or PagerDuty/Slack alerting |
| **Evaluation & Human Review** | Offline oracles, online sampling, advisory graders | `app/evaluation/` (`harness.py`, `online_eval.py`, `report.py`) | Python services + `evaluation_runs`, `online_eval_samples`, `human_eval_reviews` | `S01–S25`, `RT01–RT06`, `S21 pass^k`, `OLM-01–OLM-05`, `ReferenceRuleTextGrader` | Trusted assurance lane | `IMPLEMENTED_LOCAL` | `test_phase8_evaluation_harness.py`, `test_phase03_assurance_and_catalog.py`, `test_phase09_evaluation_validity_and_scale.py` | Deterministic oracles stay separate from online samples & `ReferenceRuleTextGrader`; `GRADER_UNAVAILABLE` stores `null` & routes to human review | Semantic groundedness/relevance/hallucination remain `null` without external judge |
| **Frontend API & Workspace** | Role-based command-center UI | `web/src/api/`, `web/src/` (`React + Vite + TS`) | HTTP JSON over Vite `/v1` same-origin proxy (`openapi.json`) | Typed DTOs across `/overview`, `/inventory`, `/evaluation`, `/incidents`, `/operations/cost`, `/runs`, `/approvals`, `/agents`, `/recovery`, `/operations/scorecard`, `/settings` | Untrusted client browser | `IMPLEMENTED_LOCAL` | `check:api`, `tsc --noEmit`, `vitest run` (`22/22`), `test:e2e` (`10/10` Playwright + `axe-core`) | Server enforces RBAC (`403`), schema validation, and idempotency; UI never authorizes actions locally | Static `/policies` route and production SSO excluded |
| **Local Orchestration** | Reproducible Postgres + OPA + API stack | `docker-compose.yml`, `app/demo.py` | Docker Compose + Uvicorn + Vite | Local ports `5432` (PG), `8181` (OPA), `8000` (API), `5173` (UI) | Local dev host | `IMPLEMENTED_LOCAL` | `app.demo reset`, `app.demo smoke`, Phase 07–09 integration suites | Pinned image versions (`postgres:16.8`, `openpolicyagent/opa:1.4.2`) | Single-host dev topology only; not production K8s/HA |

## 12. Case 1 Requirement-to-Component-to-Evidence Table

| Official Case 1 Brief / Rubric Dimension | Weight | Implemented GAR Components | Verified Evidence / Tests / Artifacts | Scope / Target Boundary |
|---|---|---|---|---|
| **Problem framing & non-dashboard principle** (Brief pp. 1–3, 7) | 10 | Full control-plane loop (`app/inventory`, `app/policy`, `app/application`, `app/evaluation`, `web/`) | `docs/PRD.md`, `docs/RESEARCH_BASIS.md`, `SUBMISSION_EVIDENCE_AND_RUNBOOK.md` | Synthetic expense domain + `500`-row synthetic fleet catalog; no real enterprise connectors |
| **Architecture & integration** (Brief §2, §6) | 20 | Modular FastAPI + OPA PDP + PostgreSQL (`migrations/001–012`) + React SPA + `Scripted`/`Gemini`/`Ollama` adapters | `SYSTEM_ARCHITECTURE.md`, `PIPELINE_ARCHITECTURE.md`, `test_phase6_openapi_contract.py`, `test_phase07_contract_and_integration_matrix.py` | Local Compose / single-node; live external connectors (`OPTIONAL_LIVE` Gemini/Ollama) opt-in only |
| **Evaluation design** (Brief §3, §6) | 20 | Offline `S01–S25`, `RT01–RT06`, `S21 pass^k`, `S06–S08` baseline, `AssuranceService` (`online_eval_samples`, `human_eval_reviews`), `stage04` Ollama experiment | `test_phase8_evaluation_harness.py`, `test_phase03_assurance_and_catalog.py`, `test_phase09_evaluation_validity_and_scale.py`, `SAMPLE_AGENT_ASSESSMENT_REPORT.md`, `LOCAL_MODEL_EVALUATION_REPORT.md` | Semantic scores stay `null` without external judge; §6 SLA targets remain illustrative non-mandated examples |
| **Security & governance** (Brief §3, §6) | 15 | Server identity, pinned profile version, `AGENT_REGISTRY` gate, OPA Rego fail-closed PEP, approval digest/expiry, `redaction.py`, `risk-rubric-v1`, `gar-guardrail-posture-v1` | `opa test policies` (`10/10`), `test_pep_and_executor.py`, `test_phase08_security_privacy_resilience.py`, `test_stage07_security_adversarial.py` | Synthetic secrets & threat cases only; finite suites never claim universal prompt-injection immunity |
| **Resilience & operations** (Brief §3, §6) | 15 | `CircuitBreakerRegistry`, `select_compatible_fallback`, `IncidentAndResilienceService`, `OUTCOME_UNKNOWN` `/reconcile` & `/resolution`, `rollback_profile_version`, `BoundedTelemetryDispatcher` | `test_phase7_recovery_and_faults.py`, `test_phase04_resilience_postgres_api.py`, `test_stage05_resilience_matrix.py`, `test_stage05_resilience_postgres_opa.py`, `SECURITY_AND_EVALUATION.md` §6.7 | Simulated fault injection & single-node Postgres/OPA; no real multi-region DNS steering or external pager |
| **Cost & scalability** (Brief §3, §6) | 10 | `app/cost/` (`usage_ledger`, `pricing_catalog`, `budget_pools` `SELECT ... FOR UPDATE`, `cost_anomalies`, `optimization_recommendations`, `/v1/capacity/benchmark`) | `test_phase05_cost_and_budgets.py`, `test_phase05_cost_and_capacity_postgres.py`, `CAPACITY_BENCHMARK_REPORT.md` | Synthetic rate card (`price-ref-v1`), `null` unknown USD; no live vendor billing exports |
| **Communication & evidence** (Brief §4–§7) | 10 | Role-oriented UI (`/overview`, `/inventory`, `/evaluation`, `/incidents`, `/operations/cost`, `/agents/:profileId`), Assessment & Capacity reports, Runbook | `vitest run` (`22/22`), `npm --prefix web run test:e2e` (`10/10` + `axe-core`), `SUBMISSION_EVIDENCE_AND_RUNBOOK.md` | Dev identity persona switcher (`emp_101`/`mgr_901`/`ops_001`/`ops_002`); static `/policies` omitted |

