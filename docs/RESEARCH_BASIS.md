# Research and Design Decisions — Governed Agent Runtime

**Status:** Reviewed research baseline  
**Version:** 0.5  
**Scope:** PS1 — Resilient and Governed AI Agent Platform

This is the single PS1 research source of truth. The selected paper PDFs remain under `docs/papers/ps1/`; there is no separate synthesis document.

## 1. Challenge boundary

The supplied registration screenshot shows the PS1 title and form fields, but not the full challenge narrative, judging rubric, required deployment environment, or time constraints. Sonata's public offering describes a lifecycle spanning assessment, build/configure controls, and run operations; its product material calls out agent inventory, evaluation, identity controls, guardrails, runtime monitoring, audit, cost management, and recovery. This is useful context for interpreting the word **platform** and for keeping the concept broader than a single guarded workflow. It is company product context, not the official event specification or judging rubric. See [Resilient AI Command Center](https://cms.sonata-software.com/node/1847) and [Spina](https://www.sonata-software.com/ai-solution/spina).

## 2. Research evidence

| Source | Local copy | Evidence and maturity | Design implication | Limit |
|---|---|---|---|---|
| [`τ`-bench, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf) | [PDF](papers/ps1/tau_bench_2406.12045.pdf) | Published benchmark for tool-agent-user tasks with policy documents, APIs, final-state checks, and `pass^k` consistency. | Evaluate final synthetic state and repeat stochastic cases. | Results are tied to its domains, models, and setup. |
| [Agent Security Bench (ASB)](https://arxiv.org/abs/2410.02644) | [PDF](papers/ps1/agent_security_bench_2410.02644.pdf) | Evaluates direct/indirect prompt injection, memory and tool attack/defense paths. Reports a highest average attack-success result of 84.30% in its evaluated configurations. | Test prompt, retrieved-content, and tool-action paths; enforce policy at the backend boundary. | The 84.30% figure is benchmark-specific, not a universal rate. Prompt filters are not complete security. |
| [AgentBench](https://arxiv.org/abs/2308.03688) | [PDF](papers/ps1/agentbench_2308.03688.pdf) | Multi-environment agent benchmark analyzing reasoning, decisions, long-horizon, and instruction-following behavior. | Bound steps/tool calls/budgets; test multi-step tasks. | Broad capability benchmark, not an authorization design. |
| [ReAct](https://arxiv.org/abs/2210.03629) | Not stored locally | Foundational reasoning-and-acting pattern with tool/environment observations. | Use a bounded propose → controlled act → observe loop. | Agent behavior method, not authorization or recovery. |
| [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1) | [PDF](papers/ps1/nist_ai_600_1.pdf) | Official NIST generative-AI risk-management profile. | Document context, risks, measurements, and mitigations across the lifecycle. | Guidance does not certify this prototype or define the contest rubric. |
| [OWASP LLM Top 10](https://owasp.org/projects/top-10-for-large-language-model-applications) | Not stored locally | Maintained risk taxonomy including prompt injection and excessive agency. | Map threat cases and mitigations; check the current edition at implementation. | Mapping a control to a risk category does not prove the risk is eliminated. |
| [Governance-as-a-Service](https://openreview.net/pdf?id=hAT4kDOYj2) | [PDF](papers/ps1/governance_as_a_service_2508.18765.pdf) | ICLR 2026 Workshop on MALGAI paper; proposes external runtime policy mediation and adaptive interventions, evaluated in simulations. | Keep governance outside the model; treat adaptive trust as an optional research direction. | Workshop/simulation evidence; trust scores are not proven authorization controls. |
| [GAAT](https://arxiv.org/abs/2604.05119) | [PDF](papers/ps1/governance_aware_agent_telemetry_2604.05119.pdf) | Recent preprint proposing telemetry-linked enforcement and lineage. | Correlate policy decisions with traces; consider lineage if multi-agent flows are added. | Preprint/reference architecture; multi-agent lineage is beyond the first demo. |
| Trustworthy Agentic AI survey | [PDF](papers/ps1/trustworthy_agentic_ai_survey_2605.23989.pdf) | Survey/preprint covering agent assurance themes. | Use it to find topics, then verify specific claims against primary sources. | Secondary synthesis; not the sole basis for a control or statistic. |

## 3. Recommended solution concept

**Working title:** Governed Agent Runtime (GAR). This is an internal working name, not an official Sonata product name or final submission title.

GAR is a backend-first vertical slice of an agent governance and resilience control plane. A versioned, server-owned registry describes each profile's owner, model configuration, exact capabilities, policy association, and budgets. Two profiles with different permissions use the same runtime, policy gateway, and tools. The runtime validates typed proposals, applies current policy and approval, scopes execution, and records recoverable evidence. A separate evaluation path compares final state and reliability by profile and version.

The prototype should prove this platform loop:

1. **Register:** Resolve one of two versioned agent profiles through the server-owned catalog and pin its identity, capabilities, policy, and budgets to the run.
2. **Run:** Accept a task with requester identity from trusted context; do not let the model select or change the profile. Validate each typed proposal, enforce the profile capability gate, then evaluate eligible actions with versioned deterministic policy.
3. **Govern:** Bind human approval to the exact action, revalidate current policy before execution, and execute only through a scoped adapter.
4. **Resist failure:** Enforce run budgets, idempotency, durable transitions, and a safe `OUTCOME_UNKNOWN` reconciliation path. Dependency failures stop protected work.
5. **Assure and improve:** Compare final synthetic state against a versioned scenario oracle, report repeated-run reliability by profile/configuration, and use observed failure, latency, and cost data to guide later tuning.

P0 is a meaningful platform slice: two registered profiles, one shared runtime, a versioned policy boundary, a durable evidence path, a recovery path, and a repeatable evaluation. Live fleet monitoring, automatic discovery, operator lifecycle controls, adaptive trust scoring, and multi-agent coordination remain later stages. The design does not claim research novelty or complete enterprise command-center coverage.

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
