# System Architecture

**Status:** Draft — target architecture  
**Version:** 0.5  
**Architecture style:** Routed web client over a modular backend with an external policy decision service and durable workflow state

## 1. Architecture intent

The system separates platform control from agent reasoning and action execution. A versioned agent catalog configures model, capabilities, policy, and budgets. All profiles share a runtime that validates typed proposals and enforces capability and policy decisions before scoped tool execution. Assurance components preserve evidence, evaluate outcomes by profile/version, and support recovery.

The first release uses two agent profiles in one synthetic domain to prove profile isolation through the shared control plane. It does not implement inter-agent collaboration. Components are separated by responsibility, not split into a fleet of network services without a measured need.

## 2. System context

```mermaid
flowchart LR
  Requester["Requester"] --> Workspace["PS1 React workspace"]
  Approver["Human approver"] --> Workspace
  Operator["Operator / evaluator"] --> Workspace
  Workspace -->|Authenticated API calls| Platform["Governed Agent Runtime (GAR)"]
  Platform -->|Prompt| Model["External model provider\nUntrusted reasoning component"]
  Model -->|Typed response| Platform
  Platform -->|Policy input| OPA["OPA policy decision point"]
  Platform -->|Scoped authorized call| Tools["Synthetic business tools"]
  Platform -->|Run state, approvals, audit events| DB[("PostgreSQL")]
  Platform -->|Redacted traces and metrics| Telemetry["Telemetry collector / local viewer"]
```

The model provider and business tools are outside the trusted authorization core. A model response is data, not permission. The synthetic tools are the only side-effect boundary in the demo.

## 3. Logical components

```mermaid
flowchart TB
  subgraph Web["Future web workspace"]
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
  Requester["Requester / approver / operator"] --> Web["React + Vite workspace"]
  Web -->|Authenticated API calls| API["FastAPI service"]
  API -->|Private network| OPA["OPA container"]
  API -->|Private network| DB[("PostgreSQL container")]
  API -->|Outbound via model adapter| Provider["Approved model endpoint"]
  API -->|Private service call| Tool["Synthetic expense tool"]
  API -->|OTLP, redacted| Collector["Optional local telemetry collector"]

  subgraph Compose["Local Compose network"]
    Web
    API
    OPA
    DB
    Tool
    Collector
  end
```

The UI is a later milestone; backend and API contracts remain authoritative. Local development may run Vite alongside Docker Compose or as a Compose service. Only the web and API development ports are exposed to the host. OPA, PostgreSQL, and the synthetic tool stay on the private service network. The production topology is out of scope; it would require real identity, key management, network policy, backup, retention, availability, and incident-response designs.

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

## 9. Evidence and architecture decisions

- State-based evaluation and repeated-run consistency follow the evaluation lessons from [τ-bench](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf).
- Attack coverage includes prompt, tool, and data-content paths motivated by [Agent Security Bench](https://arxiv.org/abs/2410.02644) and the [OWASP LLM application risk list](https://owasp.org/projects/top-10-for-large-language-model-applications).
- Risk framing and lifecycle documentation draw on the [NIST Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1).
- Runtime policy separation is consistent with the exploratory directions in [Governance-as-a-Service](https://openreview.net/pdf?id=hAT4kDOYj2) and [GAAT](https://arxiv.org/abs/2604.05119); those papers motivate design ideas and do not establish guarantees for this implementation.

