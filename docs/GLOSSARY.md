# Glossary

**Status:** Shared language for product, engineering, and coding agents  
**Version:** 0.3

| Term | Meaning in this prototype |
|---|---|
| **Agent** | The model-backed application component that interprets a task and proposes typed actions. |
| **Agent profile** | A versioned server-owned configuration for one agent identity: owner, model reference, exact capabilities, policy association, and budgets. A run pins one profile version. |
| **Action proposal** | Untrusted structured output describing a desired tool, target, and arguments. It is not yet authorized. |
| **Agent capability** | A server-side allowlist of actions the registered agent may request. A capability alone does not override policy. |
| **Authorization decision** | A durable outcome from the `AGENT_REGISTRY` capability gate or OPA (`ALLOW`, `DENY`, or `REQUIRE_APPROVAL`), with source and reason. Only current `ALLOW` or a valid approval followed by current `ALLOW` can reach execution. |
| **Principal** | The authenticated requester or service identity on whose behalf a run operates. It comes from trusted server context. |
| **PDP (Policy Decision Point)** | The service that evaluates a policy input and returns a decision. Here, OPA/Rego is the proposed PDP. |
| **PEP (Policy Enforcement Point)** | The backend gate that sends a decision request, validates the result, and prevents execution unless authorization is explicit. |
| **Policy obligation** | An extra condition that must be applied with a decision, such as a limit, redaction, or approval requirement. Unsupported obligations stop execution. |
| **Tool adapter** | A narrow backend integration that maps an authorized action to a business tool call. It applies scope, timeout, idempotency, and result handling. |
| **Canonical action** | A validated and normalized representation of tool, target, and arguments with stable formatting. |
| **Action digest** | A cryptographic hash reference over canonical action and authorization context, used to bind an approval to exact details. It is not authentication by itself. |
| **Human-in-the-loop (HITL)** | A workflow pause where an authorized human reviews and decides a specific pending action. |
| **Idempotency key** | A stable identifier that lets a service recognize a replay of the same operation and avoid duplicate effects when the downstream system supports it. |
| **Correlation ID** | An identifier for connecting logs/traces across components. It does not prevent duplicate requests or authorize an action. |
| **`OUTCOME_UNKNOWN`** | The system cannot establish whether a dispatched action took effect. It must reconcile before retrying. |
| **Reconciliation** | Checking downstream state or a stable execution reference to determine whether an ambiguous action happened. |
| **Run** | The bounded lifecycle for one user task; it can include one or more proposed actions. |
| **Final-state oracle** | A deterministic check of the resulting synthetic business data, rather than judging success from the agent’s response text alone. |
| **`pass^k`** | The fraction of tasks that succeed in all `k` independent attempts; report the tasks, model, and number of attempts. |
| **Fail closed** | If required authorization cannot be established, the protected action does not execute. |
| **Synthetic data** | Fake data created for testing and demonstration; it is not connected to real employees or payments. |
| **Inventory agent record** | Metadata entry in the simulated ~500-agent enterprise catalog (`OBSERVED_ONLY`, `ONBOARDED`, or `SUSPENDED`/`RETIRED`). Does not by itself confer execution capability in GAR. |
| **Onboarded runtime profile** | Explicitly registered, immutable server-side profile (`agent_registry`) bound to allowed roles, exact tool capabilities, policy bundle, risk tier, and runtime budgets. Only onboarded active profiles execute runs. |
| **Explainable risk tier** | Deterministic governance classification (`LOW`, `MEDIUM`, `HIGH_CRITICAL`) computed from explicit factors (data sensitivity, write/financial blast radius, autonomy level, guardrail coverage, business criticality) that controls evaluation frequency, online sampling, deployment approvals, and fallback restrictions. Never an LLM authorization token. |
| **Sampled online evaluation** | Post-run evaluation executed on a risk-tier-configured fraction of runs and persisted separately from deterministic offline pre-release benchmarks (`S01–S25+`). |
| **Model-based grader** | Optional LLM scorer measuring qualitative text properties (groundedness, relevance, hallucination risk) on bounded samples; never serves as a PEP/PDP or overrides deterministic state oracles. |
| **Incident** | Tracked governance, safety, dependency, latency, or cost-anomaly event (`DETECTED -> TRIAGED -> CONTAINED -> RESOLVED`) linked to triggering traces/actions and containment records. |
| **Circuit breaker** | Bounded dependency health guard (closed, open, half-open) that halts futile provider/tool calls during repeated failures while preserving fail-closed security for protected actions. |
| **Agent assessment report** | Structured, evidence-linked readiness and risk summary for an agent profile covering risk tier, deterministic/online evaluation metrics, critical risks, cost/latency observations, and prioritized recommendations. |

