# Product and Backend Workflows

**Status:** Reconciled workflows (`0.10.0` runtime flows implemented; Sections 9–11 Case 1 command-center flows planned)  
**Version:** 0.6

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

## 9. Fleet inventory, risk classification & onboarding workflow (Phase 01 Implemented)

1. Import (`POST /v1/inventory/import`) or deterministically seed (`python -m app.demo seed`) 500 synthetic heterogeneous catalog entries across 6 enterprise domains (`is_synthetic=true`; non-synthetic or live-discovery claims are rejected). Unknown `owner`, `provider`, `model_name`, or privilege fields stay explicitly `"UNKNOWN"` and are never guessed from text.
2. Evaluate deterministic 3-tier risk classification (`LOW`, `MEDIUM`, `HIGH_CRITICAL`, `risk-rubric-v1` over `business_criticality`, `data_sensitivity`, `permissions`, `external_exposure`, `side_effect_impact`) and independent 8-dimension guardrail posture (`gar-guardrail-posture-v1`: `VERIFIED`, `NOT_VERIFIED`, `UNKNOWN`, `STALE`, `NOT_APPLICABLE` with `24h`/`72h`/`168h` tier freshness TTL and `grants_runtime_permission=false`). Missing or stale evidence never classifies `LOW` (`1` `UNVERIFIED_*` -> `MEDIUM` floor; `>=2` unknowns or `STALE_GUARDRAIL_POSTURE` escalates/blocks onboarding), and self-declared imported posture stays `NOT_VERIFIED` (`IMPORT_DECLARATION_UNVERIFIED`).
3. Attempts to invoke `POST /v1/runs` with a cataloged un-onboarded `asset_id` fail closed (`404 AGENT_PROFILE_NOT_FOUND`) before any model work.
4. Onboarding (`ASSESSED -> ONBOARDED -> ACTIVE` via `/v1/inventory/agents/{asset_id}/lifecycle`) is blocked while critical evidence remains `UNKNOWN` and requires an active, enabled `runtime_profile_id` in `agent_registry`.

## 10. Incident detection, containment, failover & rollback workflow (Implemented Phase 04)

1. Deterministic signals (`gar-detect-v1.0` sweep or manual report: repeated dependency failures, OPA/model outage, `OUTCOME_UNKNOWN`/`NEEDS_OPERATOR` spike, latency/budget/quality threshold breach) open or deduplicate (`dedup_key`) an `Incident` in `DETECTED` with correlated trace/action references.
2. Operator triage transitions `DETECTED -> TRIAGED`; containment (`contain_incident`) supports `dry_run=true` impact preview and idempotent `CONTAINED` execution (`SUSPEND_PROFILE`, `REVOKE_PROFILE`, `PAUSE_DEPENDENCY`, `REQUEST_HUMAN_TAKEOVER`, `OPEN_RECOVERY_TASK`) blocking new runs via `profile_suspensions` without altering pinned runs.
3. Dependency outages trigger bounded `CircuitBreakerRegistry` (`CLOSED -> OPEN -> HALF_OPEN` single-flight probes via consecutive failure count + cooldown seconds per isolated dependency; fail-closed on `opa_pdp` and `model_primary` without opening unrelated dependencies); synthetic `region_primary` failover routes via `select_compatible_fallback` where permitted by risk tier (`HIGH_CRITICAL` mandates `SAFE_STOP_HUMAN_TAKEOVER` unless downgraded with explicit approval; dual-region or adapter exhaustion enters `SAFE_STOP_HUMAN_TAKEOVER`) and never bypasses OPA or broadens registered `capabilities`. Detection rules (`DEFAULT_DETECTION_THRESHOLDS`) are provisional prototype defaults rather than production SLAs.
4. Rollback (`POST /v1/admin/agents/{profile_id}/rollback`) reactivates a prior validated `SUPERSEDED` immutable `agent_registry` version without mutating historical run provenance. Resolution (`RESOLVED`) requires prior `TRIAGED`/`CONTAINED` state, non-empty `resolution_summary`, `closure_reason`, and `evidence_refs`, and rejects (`409 CONFLICT`) while any linked `OUTCOME_UNKNOWN`/`NEEDS_OPERATOR` action remains unresolved.

## 11. Sampled online evaluation & assessment report workflow (Implemented Phase 03)

1. Completed runs undergo deterministic risk-tier sampling (`LOW: 5%`, `MEDIUM: 20%`, `HIGH_CRITICAL: 50%`) when `opt_in_eligible=true`; raw prompt text is scrubbed and hashed before entering `online_eval_samples`.
2. Deterministic policy/state metrics stay separate from post-run advisory checks: `ReferenceRuleTextGrader` (`gar-rule-consistency-check-v2`) evaluates structural capability scope & `claim_state_mismatch` (`rule_consistency_passed`) while leaving semantic groundedness, semantic relevance, and hallucination explicitly `null` (`NOT_MEASURED`) unless a reference-grounded semantic judge runs; legacy pre-Stage-01 constant rows stay quarantined from calibrated means, and disagreements, high-critical runs, user flags, and `GRADER_UNAVAILABLE` states route automatically to `HumanReviewDecision.PENDING` under `gar-human-review-rubric-v1`.
3. Operators/approvers generate snapshot-traceable persisted **Agent Assessment Reports** (`/v1/reports/agents/{profile_id}/assessment`) recording `generator_version`, `source_git_sha`, `source_git_dirty`, `eval_run_id`, exact included/excluded offline IDs + separate `S21` `pass^k`, separated online rule-consistency vs. `NOT_MEASURED` semantic metrics, telemetry/recovery coverage, `provider_cost_usd: null`, and explicit unknowns.

