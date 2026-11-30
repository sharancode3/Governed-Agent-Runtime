# Backend Specification

**Status:** Draft — target implementation contract  
**Version:** 0.4

## 1. Backend responsibilities

The backend owns identity context, run state, action validation, policy mediation, approvals, tool execution, idempotency, persistence, observability, and recovery. The model adapter is an input/output integration inside this boundary; it is not an authorization component.

## 2. Proposed module boundaries

| Module | Responsibility |
|---|---|
| `app/api` | HTTP routes, auth context, request/response models. |
| `app/application` | Run orchestration and approval application service. |
| `app/domain` | Run/action/approval entities and transition rules. |
| `app/registry` | Versioned profile lookup, access validation, and capability/configuration resolution. |
| `app/policy` | OPA client, policy input/output contracts, and PEP. |
| `app/agents` | Provider-neutral agent loop and model adapters. |
| `app/tools` | Tool registry, adapters, and synthetic expense tools. |
| `app/persistence` | PostgreSQL repositories and transaction helpers. |
| `app/recovery` | Stale-action scanner and reconciliation protocol. |
| `app/telemetry` | Redaction, traces, metrics, and correlation context. |
| `app/configuration` | Validated settings and dependency wiring. |
| `tests/policy` | Rego tests and policy fixtures. |
| `tests/unit` | Domain and application tests. |
| `tests/integration` | PostgreSQL, OPA, API, and adapter integration tests. |
| `tests/scenarios` | Versioned evaluation cases and final-state oracles. |

The exact folder names may change during implementation. Responsibilities and call direction are the important contracts. P0 seeds two profiles with different capabilities; both use the same runtime and model adapter, with no inter-agent delegation.

## 3. Dependency and call direction

- API calls application services; API code does not contain business authorization rules.
- Application orchestration depends on domain interfaces for policy, persistence, model, and tools.
- The domain layer does not import provider SDKs, FastAPI, or OPA HTTP types.
- The model adapter returns a typed candidate; the orchestrator passes it to the normalizer and PEP.
- Only the executor may call a tool adapter, and it requires an authorization reference created by the PEP.
- Persistence stores domain state and events. No model SDK object is serialized as a domain entity.
- Recovery services inspect durable state and use the tool adapter's lookup/reconciliation capability where available.

## 4. Domain entities

| Entity | Required fields | Notes |
|---|---|---|
| `PrincipalContext` | principal ID, role set, tenant/scope, authentication method | Created by server-side auth or explicit local fixture. Never model-generated. |
| `AgentRegistration` | profile ID and immutable version, owner reference, enabled state, exact tool-operation capability allowlist, model/provider reference, policy bundle reference, budget profile | Server-side registry; use exact operation identifiers rather than broad wildcard namespaces. Create a new version when effective configuration changes. |
| `Run` | run ID, principal ID, resolved agent profile ID and immutable version, task reference, state, creation/update timestamps, budget counters, version | One user goal bound to one registered profile configuration for its entire lifecycle. Raw task text stored only as needed and retained briefly. |
| `Action` | action ID, run ID, tool ID, target reference, canonical argument reference/digest, state, idempotency key, attempt count, authorization decision reference | Exact action proposed by the agent and its execution lifecycle. |
| `AuthorizationDecision` | decision ID, action ID, source (`AGENT_REGISTRY` or `OPA`), decision, reason code, optional policy ID/version or registry version, evaluation timestamp, input digest | Store the authorization outcome and necessary evidence, not arbitrary model chain-of-thought. |
| `Approval` | approval ID, action ID/digest, requester/agent context, status, approver ID, created/expiry/decision timestamps | Single-action authorization; one-time transition. |
| `ToolExecution` | execution ID, action ID, downstream idempotency key, dispatch/response timestamps, result class, outcome reference | Preserve ambiguity when the response is not conclusive. |
| `AuditEvent` | event ID, run/action IDs, event type, actor, timestamp, redacted details, policy version, correlation ID | Append-only through application contract; admin DB users remain in the threat model. |

## 5. State machines

### 5.1 Run states

```mermaid
stateDiagram-v2
  [*] --> RECEIVED
  RECEIVED --> RUNNING
  RUNNING --> WAITING_FOR_APPROVAL
  WAITING_FOR_APPROVAL --> RUNNING: Approved and revalidated
  WAITING_FOR_APPROVAL --> DENIED: Rejected, expired, or invalidated
  WAITING_FOR_APPROVAL --> FAILED: Policy revalidation error or undefined
  RUNNING --> SUCCEEDED
  RUNNING --> DENIED
  RUNNING --> FAILED
  RUNNING --> CANCELLED
  RUNNING --> LIMIT_REACHED
  RUNNING --> NEEDS_RECONCILIATION
  NEEDS_RECONCILIATION --> SUCCEEDED: Effect confirmed
  NEEDS_RECONCILIATION --> FAILED: No effect confirmed
  NEEDS_RECONCILIATION --> NEEDS_OPERATOR: Automated reconciliation inconclusive
  NEEDS_OPERATOR --> SUCCEEDED: Operator resolves with evidence
  NEEDS_OPERATOR --> FAILED: Operator resolves with evidence
  SUCCEEDED --> [*]
  DENIED --> [*]
  FAILED --> [*]
  CANCELLED --> [*]
  LIMIT_REACHED --> [*]
```

Terminal states are immutable except through a separate, audited operator-resolution event. A request to resume a terminal run creates a new run with a link to the prior run.

### 5.2 Action states

```mermaid
stateDiagram-v2
  [*] --> PROPOSED
  PROPOSED --> VALIDATED
  PROPOSED --> FAILED: Invalid/unknown action
  VALIDATED --> DENIED: Agent capability absent
  VALIDATED --> DENIED: Explicit policy deny
  VALIDATED --> FAILED: Policy error, timeout, or undefined
  VALIDATED --> PENDING_APPROVAL: Policy requires approval
  VALIDATED --> AUTHORIZED: Policy allows
  PENDING_APPROVAL --> AUTHORIZED: Human approves, then policy revalidates
  PENDING_APPROVAL --> DENIED: Rejected or explicit revalidation deny
  PENDING_APPROVAL --> FAILED: Revalidation error, timeout, or undefined
  PENDING_APPROVAL --> EXPIRED
  AUTHORIZED --> EXECUTING
  AUTHORIZED --> DENIED: Recovery reauthorization deny
  AUTHORIZED --> FAILED: Recovery reauthorization error/disabled
  EXECUTING --> SUCCEEDED
  EXECUTING --> FAILED: Definitive no-effect failure
  EXECUTING --> OUTCOME_UNKNOWN: Dispatch/result ambiguous
  OUTCOME_UNKNOWN --> SUCCEEDED: Reconciled effect exists
  OUTCOME_UNKNOWN --> FAILED: Reconciled no effect
  OUTCOME_UNKNOWN --> NEEDS_OPERATOR: Reconciliation inconclusive
  NEEDS_OPERATOR --> SUCCEEDED: Audited resolution
  NEEDS_OPERATOR --> FAILED: Audited resolution
  SUCCEEDED --> [*]
  DENIED --> [*]
  FAILED --> [*]
  EXPIRED --> [*]
```

The P0 workflow stops the run on a denied action. A registered-capability denial is recorded as an `AuthorizationDecision` from `AGENT_REGISTRY` with `CAPABILITY_NOT_REGISTERED`; OPA is not called. An agent retry or alternate plan must be a new action proposal, validated and checked independently.

## 6. Authorization contract

### Trusted policy input

After the independent capability check passes, construct OPA policy input from:

- Authenticated principal and roles.
- Resolved agent profile ID/version. The registry's capability list is enforced by the PEP before OPA and need not be duplicated as an OPA authorization mechanism.
- Canonical tool/action name and target resource.
- Normalized, policy-relevant arguments (for example, integer minor currency units, owner ID, and operation type).
- Tenant/data-scope information from the server.
- Run budget and risk context.
- Server-verified approval context during post-approval revalidation (approver identity/role, approval state, action digest, and expiry); never a client-asserted approval flag.
- Current policy bundle/version metadata where applicable.

Do not pass raw natural-language reasoning as an authorization fact. Do not use an LLM classifier as the final allow/deny authority.

### Decision response

Before calling OPA, the PEP checks the normalized action against the active agent registration. If the capability is absent, it records a `DENY` authorization decision with source `AGENT_REGISTRY`, reason `CAPABILITY_NOT_REGISTERED`, and registry version; it skips OPA and execution. For an allowed registered capability, the PEP accepts only a fully validated OPA response with:

- `decision`: `ALLOW`, `DENY`, or `REQUIRE_APPROVAL`.
- `reason_code`: stable, machine-readable reason.
- `policy_id` and `policy_version`.
- `obligations`: optional restrictions, such as approval requirement or argument limit.
- `decision_id` and evaluation timestamp.

The PEP must implement every obligation before execution. An unknown obligation, an unmet argument constraint, or an obligation that the current adapter cannot enforce blocks the action. Unknown decision enums, missing fields, policy timeout, HTTP failure, and undefined response also block protected actions. An explicit policy `DENY` is recorded as `DENIED`; policy dependency failure or undefined decision is recorded as `FAILED` with a dependency/decision error code. The UI can display a safe reason without exposing internal policy details.

## 7. Approval binding and revalidation

Canonical action digest should cover at least the action ID, requester/agent scope, tool, target, normalized arguments, and relevant resource version. Use a stable canonical serialization and a cryptographic digest. The digest is an integrity reference; it is not a substitute for authentication or policy evaluation.

Approval rules:

1. Only an authenticated human approver with the configured role can decide.
2. Approval request displays the exact target and material arguments. The model’s prose summary is supplementary.
3. The decision is one-time and expires.
4. Reusing an approval ID is idempotent only for the same decision; conflicting reuse is rejected.
5. Before dispatch, recompute the action digest and re-run validation and policy. Execution requires a current `ALLOW` decision plus the still-valid approval; a repeated `REQUIRE_APPROVAL` decision does not itself authorize dispatch.
6. If the action, principal, target state, or relevant policy version changed, invalidate the approval and request review again.
7. A human approval cannot grant a capability absent from the agent registration or override a hard-deny rule.

## 8. Idempotency, concurrency, and retries

- Generate or accept an idempotency key at the trusted API boundary; a model-supplied key is not trusted by itself.
- Store a uniqueness constraint scoped by principal, operation, and key.
- Same key + same canonical request returns the existing run/action state; same key + different request is a conflict.
- Use transaction/row-version checks for approval transitions and action dispatch so concurrent approvals cannot both execute.
- Persist `EXECUTING` and the downstream key before dispatch.
- For external writes, use downstream idempotency where available. If response is lost, reconcile by that key or query the target system.
- Retry safe reads with bounded exponential backoff. Retry writes only when downstream semantics prove replay safe.
- If no reconciliation API exists and dispatch outcome is ambiguous, route to `NEEDS_OPERATOR` rather than guessing.

## 9. Persistence and event recording

Recommended tables: `principals` (or local fixtures), `agent_registry`, `runs`, `actions`, `authorization_decisions`, `approvals`, `tool_executions`, `audit_events`, and `evaluation_runs`. Foreign keys connect the records; unique constraints protect idempotency and single approval transitions. Reserve model-turn budget transactionally before provider calls; increment proposal budget before validating returned candidates. Use row/version checks to prevent concurrent workers from overshooting either limit.

Each state change and its audit event should commit atomically. Use database transactions for internal state changes. External tools cannot generally participate in the same database transaction; use `OUTCOME_UNKNOWN` plus reconciliation for that boundary.

An append-only application API is useful, but PostgreSQL administrators can still alter records. If stronger tamper evidence is demonstrated later, add signed checkpoints or an external anchor and state the threat model. A hash chain alone is not an immutable log.

## 10. Error model

| Error category | Public result | Internal state/evidence |
|---|---|---|
| Invalid request/action | 4xx validation response or safe action rejection | Validation code; no policy/tool invocation for invalid shape. |
| Policy deny | Safe denied result | Policy decision and reason code. |
| Policy unavailable/undefined | Authorization/dependency failure | Dependency status; protected action not dispatched. |
| Approval required | Pending response with approval reference | Action/run persisted as waiting. |
| Tool definitive failure | Failed result | Adapter error class; no sensitive exception content. |
| Tool ambiguous timeout | Pending reconciliation | `OUTCOME_UNKNOWN`; downstream key and attempt metadata. |
| Budget exceeded | Limit reached | Usage counters and stopping reason. |
| Database unavailable | Service unavailable | No new protected dispatch. |

Public errors use stable codes and correlation IDs. Stack traces, credentials, model prompts, and full tool payloads stay out of client-facing errors.

## 11. Recovery scanner

On startup and periodically during the demo, inspect stale `EXECUTING` actions and pending runs. For each action:

1. Check whether a tool outcome or reconciliation result is already persisted.
2. Query the adapter using the stable downstream key if supported.
3. Mark `SUCCEEDED` or `FAILED` only when evidence is conclusive.
4. Otherwise move to `NEEDS_OPERATOR` and expose the evidence needed for resolution.
5. Never create a new idempotency key for an automatic retry of the same action.

## 12. Backend non-goals

- Model self-assessed trust score deciding permissions.
- Arbitrary shell, SQL, browser, or HTTP tools in the first release.
- Automatic policy learning from violations.
- Cross-agent lineage enforcement before agent-to-agent delegation is introduced.
- Distributed exactly-once guarantees for arbitrary external systems.

