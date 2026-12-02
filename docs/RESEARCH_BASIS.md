# Research and Design Decisions — Governed Agent Runtime

**Status:** Reconciled research baseline against official Case 1 brief  
**Version:** 0.6  
**Scope:** PS1 — Resilient and Governed AI Agent Platform

This is the single PS1 research source of truth. The selected paper PDFs remain under `docs/papers/ps1/`; there is no separate synthesis document.

## 1. Challenge boundary

The official Case 1 brief (`C:/Users/tms10/Downloads/Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`, pages 1–3 & 7) defines the problem: governing an enterprise estate of ~500 heterogeneous AI agents across customer service, finance, procurement, HR, software engineering, and knowledge management using multiple LLMs, clouds, data sources, tools, and orchestration frameworks. The brief establishes a 100-point assessment rubric (`Problem framing 10`, `Architecture and integration 20`, `Evaluation design 20`, `Security and governance 15`, `Resilience and operations 15`, `Cost and scalability 10`, `Communication and evidence 10`), illustrative (non-mandated) acceptance measures, and an explicit design principle: **"Do not present a dashboard-only solution. The command center must produce verifiable evidence, enforce lifecycle controls, and support action when quality, security, cost, or availability degrades."**

Sonata's public offering ([Resilient AI Command Center](https://cms.sonata-software.com/node/1847) and [Spina](https://www.sonata-software.com/ai-solution/spina)) remains useful industry context for lifecycle framing, while the official Case 1 PDF and rubric are the authoritative requirements source. Target SLAs not fixed by the brief (organization-specific latency SLAs, production retention windows, or vendor unit pricing) remain disclosed prototype parameters rather than claimed mandates.

## 2. Research evidence & brief mapping

| Source | Local copy | Evidence and maturity | Official brief mapping & design implication | Limit |
|---|---|---|---|---|
| [`τ`-bench, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf) | [PDF](papers/ps1/tau_bench_2406.12045.pdf) | Published benchmark for tool-agent-user tasks with policy documents, APIs, final-state checks, and `pass^k` consistency. | Maps to **Continuous Evaluation** & **Workflow Oracles**: evaluate final synthetic DB state and repeat stochastic runs (`pass^k` with sample size and repeats). | Results are tied to its domains, models, and setup; never copy `τ`-bench scores as GAR results. |
| [Agent Security Bench (ASB)](https://arxiv.org/abs/2410.02644) | [PDF](papers/ps1/agent_security_bench_2410.02644.pdf) | Evaluates direct/indirect prompt injection, memory and tool attack/defense paths. Reports a highest average attack-success result of 84.30% in benchmarked configurations. | Maps to **Security & Guardrails**: test direct/indirect prompt injection, retrieved-content tampering, and unsafe tool invocation at the backend boundary. | The 84.30% rate is benchmark-specific, not a universal attack rate or guarantee for GAR. |
| [OWASP LLM Top 10](https://owasp.org/projects/top-10-for-large-language-model-applications) | Not stored locally | Maintained risk taxonomy covering prompt injection, sensitive information disclosure, excessive agency, and unbounded consumption. | Maps to **Security Threat Scenarios & Guardrails**: structure threat catalog across prompt injection, excessive agency, sensitive data leakage, and resource bounds. | Mapping a control to a risk category does not prove the risk is eliminated. |
| [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1) | [PDF](papers/ps1/nist_ai_600_1.pdf) | Official NIST AI RMF Generative AI Profile (Govern, Map, Measure, Manage lifecycle actions). | Maps to **Risk Tiering, Lifecycle Governance & Assessment Report**: justify explainable 3-tier risk classification, pre-deployment gates, continuous measurement, and explicit limitation disclosure. | Guidance does not certify this prototype or serve as an authorization rule. |
| [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/) | Not stored locally | Evolving OTel semantic conventions (`gen_ai.*` operation, provider/model, token usage, latency). | Maps to **Observability & Cost Accounting**: align structured event/trace attribute names behind an isolated mapper while enforcing allowlist/redaction before persistence/export. | Conventions evolve and include sensitive content attributes by optional opt-in; never log unredacted prompts/secrets by default. |
| [AgentBench](https://arxiv.org/abs/2308.03688) | [PDF](papers/ps1/agentbench_2308.03688.pdf) | Multi-environment agent benchmark analyzing reasoning, decisions, long-horizon, and instruction-following behavior. | Bound turns, proposals, retries, and elapsed budgets in orchestrator loops. | Broad capability benchmark, not an authorization design. |
| [ReAct](https://arxiv.org/abs/2210.03629) | Not stored locally | Foundational reasoning-and-acting pattern with tool/environment observations. | Use a bounded propose → controlled act → observe loop. | Agent behavior method, not authorization or recovery. |
| [Governance-as-a-Service](https://openreview.net/pdf?id=hAT4kDOYj2) | [PDF](papers/ps1/governance_as_a_service_2508.18765.pdf) | ICLR 2026 Workshop on MALGAI paper; proposes external runtime policy mediation and adaptive interventions, evaluated in simulations. | Keep governance outside the model; treat adaptive trust as non-authorizing telemetry rather than an override of deterministic policy. | Workshop/simulation evidence; trust scores must never act as authorization controls. |
| [GAAT](https://arxiv.org/abs/2604.05119) | [PDF](papers/ps1/governance_aware_agent_telemetry_2604.05119.pdf) | Preprint proposing telemetry-linked enforcement and lineage. | Correlate policy/risk decisions with redacted trace spans and incident linkage. | Preprint/reference architecture; multi-agent delegation lineage stays out of MVP unless needed. |
| Trustworthy Agentic AI survey | [PDF](papers/ps1/trustworthy_agentic_ai_survey_2605.23989.pdf) | Survey/preprint covering agent assurance themes. | Topic checklist only; verify claims against primary sources (`τ`-bench, ASB, NIST AI 600-1, OWASP). | Secondary synthesis; not a sole basis for a control or statistic. |

## 3. Reconciled solution concept

**Working title:** Governed Agent Runtime (GAR) — Command Center Extension. This is an internal working name, not an official Sonata product name or final submission title.

GAR extends the existing verified runtime foundation (`0.10.0`: versioned profiles, `AGENT_REGISTRY` capability gate, OPA/Rego PEP, approval binding/revalidation, idempotent synthetic tools, restart/unknown recovery, redacted telemetry, and `S01–S25` offline evaluation) into an enterprise-grade command center over a synthetic ~500-agent catalog:

1. **Inventory & Risk-Tier (`Fleet` vs. `Onboarded`):** Maintain a deterministic synthetic ~500-agent catalog across 6 enterprise domains (`customer_service`, `finance`, `procurement`, `hr`, `software_engineering`, `knowledge_management`) clearly separating `OBSERVED_ONLY` catalog records from executable, onboarded GAR profiles, classified under three explainable risk tiers (`Tier 1 Low`, `Tier 2 Standard`, `Tier 3 High/Critical`).
2. **Execute & Govern (Existing Runtime Boundary):** Run onboarded profiles through server-derived principal binding, pinned immutable profile version, `AGENT_REGISTRY` gate, OPA policy, exact human approval, and scoped synthetic tool execution.
3. **Observe & Assure (OTel-Aligned Telemetry + Dual Evaluation):** Emit redacted OTel-aligned spans/metrics (`gen_ai.*` + governance attributes), separate **offline oracle evaluation** (`S01–S25+`) from **sampled online evaluation** (bounded post-run quality/safety/groundedness checks), and strictly separate deterministic checks, optional model-based quality graders, human review, and bounded remediation.
4. **Contain & Recover (Incidents + Failover/Circuit Breakers):** Track incidents (`DETECTED -> TRIAGED -> CONTAINED -> RESOLVED`), enforce dependency circuit breakers, configured fallback models respecting risk tier, graceful degradation, human takeover, and profile version rollback.
5. **Account & Report (Cost Visibility + Role-Based Assessment):** Measure token/call usage and configured synthetic unit cost (preserving `null` when prices are unknown), detect consumption anomalies without unverified optimization claims, and generate role-oriented views plus a **Sample Agent Assessment Report**.

## 4. Technology decisions

| Decision | Chosen direction | Reason | Reconsider if |
|---|---|---|---|
| API/schema | FastAPI + Pydantic | Typed API and schema-driven validation/OpenAPI. | The coding team has materially stronger experience elsewhere. |
| Policy | OPA + Rego behind a policy client | Declarative, separate decision point with its own tests. | Deployment requires embedded evaluation. |
| State | PostgreSQL | Durable approvals, transactions, and idempotency constraints. | The work is limited to a short-lived CLI spike. |
| Orchestration | Explicit Python state machine | Inspectable transitions for one bounded workflow. | Durable multi-worker orchestration becomes a demonstrated requirement. |
| Model | One provider behind an adapter | Keeps the prototype focused and replaceable. | The official brief requires multiple providers or local inference. |
| Tools | Synthetic adapters | Safely exercises governance and recovery without production systems. | The official brief requires a named integration and safe credentials are available. |
| Telemetry | OpenTelemetry-compatible traces/metrics with redaction | Correlates model, policy, approval, tool, and final-state events. | The event names a required platform. |
| Web UI | React + TypeScript + Vite, as specified in the selected design reference | Routed workspace can follow the shared UI system after backend contracts stabilize. | The team or official environment requires a different client. |

OPA integration has a critical edge case: a successful HTTP response can have no `result` when the decision is undefined. The caller must fail closed for protected actions. See [OPA integration](https://www.openpolicyagent.org/docs/integration) and [OPA policy testing](https://www.openpolicyagent.org/docs/policy-testing). Additional implementation references: [FastAPI request validation](https://fastapi.tiangolo.com/tutorial/body/) and [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/). GenAI telemetry may contain sensitive values; capture an allowlist and redact content.

For P0, request provider-constrained structured output where supported, then validate the proposal again in the backend. Do not add a vector store or RAG pipeline unless the official brief or a specific scenario requires a retrieval corpus; retrieved text remains untrusted and never becomes an authorization fact.

## 5. Claims intentionally excluded

- ASB’s 84.30% result is specific to its benchmark configuration; it is not a universal attack rate.
- Do not quote GAAT false-positive or latency values until the exact experimental tables and definitions are independently checked.
- GaaS trust scoring is a simulation-backed proposal; it must not grant permissions in this prototype.
- A finite test suite cannot prove all possible model behavior or actions.
- Stage 04's bounded local-model experiment (`gar-local-model-exp-v1.0`, `exp_ollama_2fd7dcad413a`, `qwen2.5-coder:3b` `Q4_K_M`, `k=10` per task / `50` trials) operationalizes `τ`-bench state/repeat checks and ASB prompt-injection paths on synthetic fixtures (`LOCAL_MODEL_EVALUATION_REPORT.md`); small `k=10` describes observed behavior only and cannot claim population reliability, model superiority, or production readiness.
- A hash chain alone does not prevent a privileged actor from rewriting/truncating the entire log; stronger claims require external signing/anchoring.
- Inter-agent lineage/delegation, dynamic trust scoring, broad discovery, and graduated interventions are extensions after profile isolation and runtime controls work.
- Sonata product pages give company product context, not contest criteria or independent evaluation results for GAR.

## 6. Reading order

1. `τ`-bench — final-state evaluation and repeated-run consistency.
2. ASB — attack surface and adversarial scenario coverage.
3. NIST AI 600-1 and OWASP — risk framing and threat taxonomy.
4. GaaS and GAAT — emerging runtime-governance ideas for optional extensions.
5. AgentBench and ReAct — agent capability and execution-loop background.

## 7. PS2 research boundary

`docs/papers/ps2/` remains available for “Agentic Modernization of a Legacy Application.” Those papers are not evidence for GAR and are not summarized here.
