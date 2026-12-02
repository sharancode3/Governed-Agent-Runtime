# Technical Requirements Document

**Status:** Reconciled technical baseline (`0.10.0` local prototype + Phases 01–06 command-center backend and UI implemented)  
**Version:** 0.6  
**Applies to:** Case 1 — Resilient and Governed AI Agent Platform

## 1. Technical objective

Deliver a local, reproducible backend control plane for multiple versioned agent profiles. Every profile uses the same runtime, capability and policy gates, durable execution state, evidence capture, and evaluation path. Model output is untrusted; consequential actions can pause for human approval; workflow state survives process restarts.

The backend P0 + selected P1 control plane is implemented under `app/`, `migrations/`, `policies/`, and `tests/`. The React/TypeScript/Vite workspace (`web/`) consumes only documented FastAPI routes via Vite's same-origin development proxy (never wildcard credentialed CORS).

## 2. Recommended stack

| Concern | Recommendation | Rationale / constraint |
|---|---|---|
| Language | Python | FastAPI, schema validation, and model/tool SDKs fit a compact backend. |
| HTTP API | FastAPI + Pydantic | Typed request/response validation and generated OpenAPI documentation. |
| Web client | React + TypeScript + Vite | Small routed workspace, implemented after backend contracts; FastAPI remains the service backend. |
| Client routing | React Router | P0/P1 run, approval, profile, recovery, scorecard routes plus Phase 06 command-center routes (`/overview`, `/inventory`, `/evaluation`, `/incidents`, `/operations/cost`); static `/policies` catalog remains omitted unless backed by read APIs. |
| Styling | Plain CSS custom properties | One authoritative token source; no arbitrary feature-local theme values. |
| Typography/icons | Self-hosted `@fontsource` Host Grotesk and Instrument Sans; Lucide | Consistent type/icon system without runtime Google Fonts dependency. |
| Policy decision point | Open Policy Agent (OPA) + Rego | Declarative policy independent of prompts, model provider, and tool adapter. |
| Persistent store | PostgreSQL | Durable run/approval state, transactions, uniqueness constraints for idempotency, and queryable audit events. |
| Agent workflow | Explicit Python state machine | Clear transitions and recoverable states without adding an orchestration platform too early. |
| Model integration | One provider behind an adapter | Keep provider-specific SDK types outside domain and policy modules. |
| Observability | OpenTelemetry-compatible spans and metrics | Correlate model call, decision, approval, tool execution, and result; redact content fields. |
| Local orchestration | Docker Compose | Reproducible API, OPA, and PostgreSQL services. |
| API schema | OpenAPI generated from typed contracts | Keep consumer-facing API discoverable and reviewable. |

Pin exact dependency and container versions in lockfiles, the frontend package lock, and Compose configuration when implementation begins. Do not use floating `latest` tags for a judged demo.

## 3. System constraints

### 3.1 Trust and identity

- The authenticated principal is created by the API/authentication layer. A model response must never set `principal_id`, `role`, `tenant_id`, or `agent_id` as authoritative identity.
- The agent identity and available capabilities come from server-side registry/configuration.
- Resolve a caller-selected `agent_profile_id` as an untrusted selector: verify caller access and active registry state, then bind the run to the server-owned profile ID and immutable profile version. The model cannot select or switch profiles mid-run.
- The PEP checks the registered agent's capability allowlist before calling OPA. A missing capability is a recorded authorization denial with reason `CAPABILITY_NOT_REGISTERED`; unknown tools and malformed proposals remain validation failures.
- Tool adapters receive only the context and capability needed for one action.
- The local demo may use a clearly labeled synthetic identity provider. That is a simulation boundary, not production authentication.
- Use strict request/action schemas for security-sensitive fields: forbid undeclared fields and reject ambiguous coercions for identity, role, target, amount, and permission-related values.

### 3.2 Policy

- The policy input is constructed from canonical server-side values after schema and resource checks.
- The policy result is structured: decision, reason code, policy identifier/version, and obligations.
- The PEP enforces every returned obligation it understands; an unknown or unfulfilled obligation blocks the action.
- An OPA transport error, missing `result`, malformed result, timeout, or undefined decision blocks protected actions.
- Policy evaluation occurs before every tool side effect, including a resumed or approved action.
- An approval authorizes only the action digest and context shown to the approver. The backend revalidates at execution.

OPA’s HTTP API can return HTTP 200 with no `result` for an undefined decision. The application must treat this as no authorization and fail closed for protected operations. See the [OPA integration](https://www.openpolicyagent.org/docs/integration) and [operations guidance](https://www.openpolicyagent.org/docs/operations).

### 3.3 Model boundary

- Prefer provider-supported structured output for action proposals, then validate the result again with the server's strict schema. Structured output improves parsing; it is not an authorization or trust boundary.
- Use one model provider and one bounded model-to-proposal loop for P0. Keep the provider behind an adapter and disable direct framework tool execution.
- Do not add a vector database or RAG pipeline to the synthetic first scenario. If receipt or retrieved text is included in model context, treat it as untrusted input and enforce every proposed action through the same capability and policy gates.
- Use a deterministic fake model adapter for repeatable offline tests; use a real provider only for representative behavior and measured demo runs.

### 3.4 Agent profile and lifecycle

- Store profiles as versioned server-owned records with owner reference, enabled state, model configuration reference, exact operation-level capabilities, policy bundle reference, and positive run-budget profile.
- Pin the selected profile version, policy version, and build version to every run and authorization event. Configuration changes create a new profile version; do not rewrite historical run context.
- Seed two profiles over the same synthetic expense tools: an assistant profile with read/draft/submit-request capabilities and a reader profile with read-only capability. Both use the same policy enforcement and execution path.
- The P0 catalog is read-only. Dynamic discovery, unreviewed self-registration, and multi-agent delegation are outside this prototype.
- In P1, profile owners may draft immutable versions through an authorized API; activation requires registry/schema validation and frozen policy/workflow gates. Privileged revocation blocks new runs and undispatched actions, with in-flight writes reconciled.

### 3.5 Persistence and side effects

- Persist a run and action record before dispatching a side effect.
- Persist each state transition and its audit event transactionally in PostgreSQL where practical.
- Use a unique idempotency key scoped to principal/agent and action operation; reject a key reused with a different normalized payload.
- Pass a stable downstream idempotency key to tools that support one.
- A timeout after dispatch is an ambiguous result, not proof that the action did not occur. Mark it `OUTCOME_UNKNOWN` and reconcile before retrying.
- Do not claim exactly-once execution across a remote tool unless that tool provides a compatible idempotency or query mechanism.

## 4. Quality attributes

| Attribute | Requirement |
|---|---|
| Security | Least privilege; deny by default; authorization outside the model; no direct model-to-tool credentials. |
| Reliability | Explicit timeouts, bounded retries for safe operations, durable pending approval, and recoverable unknown outcomes. |
| Auditability | Correlation IDs and append-only application events with identity, decision, policy version, and outcome metadata. |
| Privacy | Synthetic records; no raw prompt/tool content in routine traces; redaction and retention limits. |
| Maintainability | Separate API, orchestration, domain, policy client, repository, model adapter, and tool adapter. |
| Testability | Policy tests, deterministic fake model/tool adapters, state-transition tests, scenario tests, and fault injection. |
| Efficiency | One backend process and local dependencies for the demo; avoid broker and distributed orchestration until justified. |
| Portability | Provider-neutral internal action and model interfaces; policy inputs do not contain provider SDK objects. |

## 5. Runtime budgets

Make the following limits explicit configuration. P0 limits must be positive, loaded with the agent/run configuration, visible in run evidence, and checked before starting work; the evaluation harness must include a deliberately low-limit case:

- **P0:** Maximum model turns per run and maximum action proposals per run. Count each attempted model request as a turn, including failed requests, and each returned tool-action candidate as a proposal, including invalid candidates. A non-action response consumes a turn but no proposal. If a response contains multiple proposals, enforce the remaining proposal budget before processing any excess candidate.
- **P1:** Maximum wall-clock duration per run and maximum input/output tokens or provider cost when provider usage data is available.
- Per-request, policy, approval, and tool timeouts.
- Bounded retry count with backoff only for operations known to be safe to repeat.

P0 budget exhaustion moves the run into a visible `LIMIT_REACHED` state before additional model/action work. Cancellation remains a separate requester/operator transition; it is not a budget outcome.

Reserve/increment the model-turn counter transactionally before each provider request and increment proposal counters before validation or authorization. Use a row lock or optimistic-version check so concurrent workers cannot exceed a run's configured limits.

## 6. Observability requirements

Each run has a correlation ID. A trace should connect:

1. API request acceptance.
2. Model request/response metadata.
3. Parsed action proposal and validation result.
4. Policy input reference, decision, reason code, and policy version.
5. Approval request and decision, if applicable.
6. Tool dispatch, idempotency reference, and outcome.
7. Final run state and resource/cost measurements.

Store full prompts, private records, and raw tool results only when the prototype explicitly needs them, with synthetic data and bounded retention. OpenTelemetry GenAI conventions include fields that may contain sensitive data; use an allowlist and redaction policy rather than indiscriminate capture. See the [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/).

## 7. Deployment topology

Local demo topology:

- `api`: FastAPI service, versioned profile resolver/catalog, agent orchestration, adapters, and background recovery scan.
- `web`: React/Vite workspace bundle or development server, added after the backend action and approval paths are stable.
- `opa`: local policy decision service, not directly reachable from public clients.
- `postgres`: durable prototype state.
- `model provider`: external service accessed through the model adapter, or deterministic fake adapter for offline evaluation.
- `synthetic tools`: local service/repository with fake expense data; no real payment or employee systems.

Only the API and (when added) web development ports are exposed to the host by default. Database and OPA ports remain on the private Compose network unless local development requires otherwise.

## 8. Security and operations constraints

- Secrets are provided through local environment configuration or a secret manager; never commit API keys.
- Never execute shell, SQL, arbitrary URLs, or dynamic code directly from model output.
- Tool names resolve through an allowlisted registry; unknown tools are rejected before policy evaluation.
- A known tool absent from the active agent registration is denied and audited before OPA evaluation; capability registration and OPA policy are independent gates.
- Tool adapters re-check resource ownership/scope where the downstream operation permits it, adding defense in depth.
- Rate-limit run creation; apply input-size limits. The per-run P0 turn/proposal budgets are enforced in the orchestrator and action gateway, not only at the HTTP edge.
- Restrict health and metrics endpoints to local/operator access.
- Logs must avoid credentials, access tokens, private user data, and full model chain-of-thought.
- Development policy changes are versioned and tested before activation.
- Record the active build/configuration identifier in the demo evidence.

## 9. Technology decision gates

- **PostgreSQL vs SQLite:** PostgreSQL is the target because approval persistence, uniqueness constraints, and transactions are central. SQLite is acceptable only for a time-boxed local spike; run the final persistence scenarios against PostgreSQL semantics.
- **OPA vs in-process policy:** OPA is recommended to make policy separation visible and independently testable. Keep the policy client behind an interface so a deliberate future deployment can embed policy evaluation without changing domain contracts.
- **Workflow framework:** Keep the explicit persisted Python state machine (`app/agents/orchestrator.py` + `app/recovery/service.py`). Avoid adding Temporal, Celery, or Kafka unless multi-node async worker queues exceed single-node transactional throughput; all command-center expansions (`inventory`, `telemetry`, `evaluation`, `incidents`, `cost`) fit cleanly inside modular FastAPI services + PostgreSQL transactions.
- **Scale & storage choice (`~500` synthetic agents):** Indexed PostgreSQL tables (`fleet_agents`, `risk_assessments`, `evaluation_samples`, `incidents`, `usage_cost_ledger`) handle 500–5,000 agent records and thousands of telemetry/event rows in single-digit milliseconds without introducing a secondary analytics store, vector database, or Elasticsearch cluster.
- **Cost & telemetry honesty:** Keep OpenTelemetry GenAI attribute mapping behind an adapter (`app/telemetry/`) with strict allowlist/redaction (`prompts`/keys scrubbed by default). Never default missing provider prices to `0.0`: represent unconfigured/unmeasured prices as `null` alongside optional explicitly tagged `synthetic_benchmark_rate_card` estimates.
- **Risk tiering & fallback rules:** Risk tier (`LOW`, `MEDIUM`, `HIGH_CRITICAL`) is computed deterministically on the backend from catalog attributes and enforced before activation/fallback (`HIGH_CRITICAL` blocks silent downgrade to weaker models; missing risk metadata defaults conservatively upward and flags `UNVERIFIED_METADATA`). Circuit breakers (`OPEN`/`HALF_OPEN`/`CLOSED`) halt failing dependencies safely without bypassing OPA fail-closed semantics.
- **Agent framework:** Keep provider SDK/HTTP details behind `ModelAdapterPort` (`ScriptedModelAdapter` default, plus optional `GeminiModelAdapter` and bounded local `OllamaModelAdapter` over `POST /api/chat` with `stream=false` and strict JSON-schema output); framework-level or provider-native automatic tool invocation remains disabled.
- **MCP:** Optional connector protocol only; if introduced later, every MCP tool call must traverse the identical `AGENT_REGISTRY` + OPA PEP + executor boundary.

## 10. Technical acceptance checklist

**Implemented (`0.10.0` + `Phases 01–05` verified against local stack):**
- [x] `docker compose config` validates pinned API, OPA (`1.4.2`), and PostgreSQL (`16.8`) configuration; `requirements.lock`, `requirements-dev.lock`, and `web/package-lock.json` pin dependencies.
- [x] Health readiness (`/health/ready`) distinguishes API liveness (`/health/live`) from PostgreSQL and OPA availability (`503` fail-closed).
- [x] Protected tool actions fail closed if OPA is unavailable, returns empty/undefined `result`, or emits unknown obligations.
- [x] Agent capability denial (`AGENT_REGISTRY: CAPABILITY_NOT_REGISTERED`) is recorded before OPA, and positive model-turn/action-proposal limits hold under concurrent PostgreSQL workers.
- [x] `expense_assistant@v1` and `expense_reader@v1` resolve through one runtime with immutable versions and persisted run bindings; operator lifecycle APIs support gated candidate activation, revocation, and audited `SUPERSEDED -> ACTIVE` rollback (`migrations/002`, `migrations/007`).
- [x] Schema validation occurs before policy input construction; approval binds to exact action digest and revalidates before dispatch.
- [x] Duplicate idempotency keys replay identical state or reject payload conflicts; `OUTCOME_UNKNOWN` reconciles safely rather than blindly retrying.
- [x] Redacted telemetry scrubs credentials, DSNs, bearer tokens, raw prompts, and raw tool payloads by default.
- [x] Synthetic 500-agent catalog (`migrations/004_fleet_inventory_and_risk.sql`, `app/inventory/seed.py`) seeds deterministically across 6 domains and blocks `POST /v1/runs` on non-onboarded inventory records.
- [x] Deterministic 3-tier risk classification (`risk-rubric-v1`) and 8-dimension guardrail posture evidence (`gar-guardrail-posture-v1`, `migrations/010_inventory_guardrail_posture.sql`) enforce conservative missing/stale-evidence handling (`UNVERIFIED_*` / `STALE_GUARDRAIL_POSTURE` never `LOW`, imported self-declarations never trusted as `VERIFIED`, `grants_runtime_permission=false`), persist rationale/controls/posture, and block missing-evidence `ONBOARDED`/`ACTIVE` promotion.
- [x] Offline deterministic scenarios remain persisted and reported separately from sampled online evaluations and advisory model-based graders (`migrations/006_evaluation_assurance.sql`).
- [x] Incident lifecycle (`DETECTED -> TRIAGED -> CONTAINED -> RESOLVED`), dependency circuit breakers (`CLOSED`/`OPEN`/`HALF_OPEN`), risk-aware fallback routing, `OUTCOME_UNKNOWN` closure guards, and immutable profile rollback operate under injected failures (`migrations/007_incidents_and_resilience.sql`, `test_phase04_incidents_and_breakers.py`, `test_phase04_resilience_postgres_api.py`).
- [x] Cost/usage accounting reports measured vs. estimated vs. unknown (`null`) tokens/pricing (`migrations/008_cost_and_capacity.sql`), enforces concurrent reserve/settle/refund budget limits with zero overshoot, detects anomalies & human-reviewed recommendations (`auto_applied=false`), and passes repeatable 500-agent PostgreSQL `EXPLAIN` capacity checks (`docs/quality/CAPACITY_BENCHMARK_REPORT.md`).

**Implemented command-center checks (`Phase 06` UI):**
- [x] Role-based command-center UI views (`/overview`, `/inventory`, `/inventory/:assetId`, `/evaluation`, `/incidents`, `/incidents/:incidentId`, `/operations/cost`, `/agents/:profileId`) surface Phase 01–05 endpoints transparently alongside Sample Agent Assessment Reports without dashboard-only metrics, verified via `vitest`, OpenAPI contract tests, and Playwright E2E/`axe-core` WCAG AA audits across `[1440..320]` viewports.

