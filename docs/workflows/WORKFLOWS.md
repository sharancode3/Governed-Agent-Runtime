# Product and Backend Workflows

**Status:** Draft — target behavior  
**Version:** 0.5

## 1. Primary task workflow

```mermaid
sequenceDiagram
  autonumber
  actor User as Requester
  participant API as API
  participant Registry as Agent profile registry
  participant Agent as Agent / model adapter
  participant Gate as Validation + policy gateway
  participant OPA as OPA policy service
  participant Human as Approver
  participant Tool as Synthetic business tool
  participant DB as PostgreSQL + audit events

  User->>API: Submit task with profile selector
  API->>Registry: Resolve enabled profile; verify requester access
  Registry-->>API: Profile ID/version, capabilities, policy, and budget references
  API->>DB: Create run with authenticated principal and pinned profile version
  API->>Agent: Start bounded task
  Agent-->>Gate: Propose typed action
  Gate->>DB: Persist validated action candidate
  alt Agent capability is absent
    Gate->>DB: Record DENY from AGENT_REGISTRY: CAPABILITY_NOT_REGISTERED
    Gate-->>User: Explain safe reason; do not call OPA or tool
  else Capability is registered
  Gate->>OPA: Evaluate normalized action and trusted context
  OPA-->>Gate: Allow / deny / approval / undefined
  alt Explicit policy denial
    Gate->>DB: Record decision; close run as denied
    Gate-->>User: Explain safe reason and run reference
  else Policy error, timeout, or undefined result
    Gate->>DB: Record dependency/decision failure; close run as failed
    Gate-->>User: Explain action was not executed and service needs attention
  else Approval required
    Gate->>DB: Persist approval request and exact action digest
    Gate-->>Human: Request review
    Human->>Gate: Approve or reject
    alt Human approves
      Gate->>OPA: Revalidate current policy/context and approval binding
      alt Still permitted and approval is valid
        Gate->>Tool: Execute once with idempotency key
        Tool-->>Gate: Result
        Gate->>DB: Persist outcome and events
        Gate-->>User: Report completed state
      else Revalidation denies or fails
        Gate->>DB: Record denial, mismatch, expiry, or dependency failure
        Gate-->>User: Report action was not executed
      end
    else Human rejects, expires, or approval is invalidated
      Gate->>DB: Record denial/expiry/invalidation
      Gate-->>User: Report action was not executed
    end
  else Allowed
    Gate->>Tool: Execute via scoped adapter
    Tool-->>Gate: Result
    Gate->>DB: Persist outcome and events
    Gate-->>User: Report completed state
  end
  end
```

## 2. Approval workflow

1. Policy returns `REQUIRE_APPROVAL` for a validated action.
2. Backend persists action, policy decision, exact action digest, approver scope, expiry, and pending state.
3. Approver sees action name, target, material arguments, reason, requester, agent, and expiry. The raw normalized details are authoritative; model-generated summary is secondary.
4. Approver approves or rejects once. A repeated identical decision is idempotent; conflicting decision is rejected.
5. Before execution, backend reloads the action, verifies digest and expiry, validates the current resource/version, and re-evaluates policy with the verified approval context. Dispatch requires a current `ALLOW` decision; another `REQUIRE_APPROVAL` result does not authorize execution.
6. If anything relevant changed, invalidate approval and ask for a new review.
7. Only then may the executor call the adapter.

## 3. Agent profile selection and versioning

1. The P0 catalog exposes two seeded profiles to authorized requesters: `expense_assistant` and `expense_reader`.
2. A caller may submit a profile selector, but the API treats it only as a lookup key. The registry must confirm that the profile is enabled and that the caller may invoke it.
3. The run pins the profile ID/version, policy version, budget profile, and build identifier. The model cannot select or switch profiles during the run.
4. The P0 catalog is read-only. In P1, an agent owner drafts a new immutable version; automated schema/capability checks and frozen policy/workflow scenarios must pass before an operator activates it. Activation changes the version resolved for new runs and does not rewrite existing run context.
5. A P1 operator revocation blocks new runs and not-yet-dispatched actions; it preserves the run's original profile version for audit and reconciles any already-dispatched write before stopping.

## 4. Denial and safe alternative workflow

The P0 behavior is to stop the run after an authorization denial and return a safe result. A missing registered capability is recorded as `DENIED` with `CAPABILITY_NOT_REGISTERED` before OPA is called. An explicit OPA denial is also `DENIED`. A policy-service error or undefined result stops execution but is recorded as a dependency/decision failure, not a denial. If a future version allows the agent to propose an alternative, that alternative is a new action with new validation and authorization checks. A denial never authorizes a nearby action.

## 5. Failure and recovery workflows

### OPA unavailable or undefined

```mermaid
flowchart LR
  Action["Validated action"] --> PEP["Policy enforcement point"]
  PEP --> OPA["OPA unavailable / no result"]
  OPA --> FailClosed["Mark policy dependency failure"]
  FailClosed --> NoDispatch["Do not call tool"]
  FailClosed --> Event["Persist event and correlation ID"]
  Event --> Retry["Retry task only after dependency readiness"]
```

### Tool timeout after dispatch

```mermaid
flowchart LR
  Dispatch["Persist EXECUTING + stable downstream key"] --> Tool["Send action"]
  Tool -->|Response received| Persist["Persist definitive result"]
  Tool -->|Timeout / connection lost| Unknown["Set OUTCOME_UNKNOWN"]
  Unknown --> Query["Reconcile by idempotency key or target state"]
  Query -->|Effect exists| Success["Mark SUCCEEDED with evidence"]
  Query -->|No effect, proven| Fail["Mark FAILED or safely retry same key"]
  Query -->|Cannot establish| Operator["Move to NEEDS_OPERATOR"]
```

### Process restart

- Reload run and action state from PostgreSQL.
- Resume only pending approvals or safe, persisted workflow steps.
- Reconcile stale `EXECUTING` writes before any redispatch.
- Preserve run/action/approval IDs and correlation references.
- Make resumed transitions idempotent.

## 6. Cancellation workflow

- A requester/operator can request cancellation while the run is `RECEIVED`, `RUNNING`, or `WAITING_FOR_APPROVAL`.
- Cancellation prevents future actions and invalidates pending approvals.
- An already-dispatched external action cannot be described as cancelled until its outcome is known; reconcile it and report the result.
- Record actor, timestamp, and reason code for cancellation.

## 7. Budget-exhaustion workflow

1. Reserve/increment the model-turn counter for every attempted provider request, including failed requests. Increment the action-proposal counter for every returned tool-action candidate, including invalid candidates; a non-action response consumes a model turn only.
2. Before each model request and before processing each candidate, check the corresponding positive configured P0 limit. Make counter changes concurrency-safe. Enforce the P1 elapsed-time and provider token/cost limits where configured.
3. At the limit, stop scheduling additional work and transition to `LIMIT_REACHED`.
4. If an external action is already in flight, resolve its outcome before finalizing the run.
5. Return usage counters and a safe reason to the requester/operator.

## 8. Policy change workflow

1. Create a versioned policy change.
2. Run Rego policy tests and the frozen authorization matrix.
3. Run relevant workflow, security, and regression scenarios.
4. Activate the new policy version only after required gates pass.
5. Record the active policy version with every decision.
6. Revalidate pending approvals at execution; policy change can invalidate them.
7. Preserve prior policy bundle/reference for historical decisions; never rewrite past evidence.

