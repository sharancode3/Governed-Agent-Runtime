# API and Data Contracts

**Status:** Implemented backend prototype contract (P0 + selected Phase 10 P1 extensions)  
**Version:** 0.10.0

## 1. API principles

- Version the API prefix (`/v1`).
- Derive requester, approver, and operator identity from authenticated server context (`app/api/auth.py` maps server-owned synthetic demo bearer tokens or `X-GAR-Dev-Principal` only in `synthetic_fixture_only` local demo mode — never production authentication); never accept privileged identity or capabilities from request bodies or model output.
- Keep external run/approval/action resources separate from internal agent-to-tool proposals (`SharedRuntimeService.evaluate_proposal` -> `PolicyEnforcementPoint`).
- Treat `agent_profile_id` as a profile selector only; resolve it to an active, enabled server-owned profile version and verify the caller may invoke it.
- Use stable error codes and correlation IDs.
- Return explicit state and next action; do not imply a pending action has executed.
- Paginate collection and history queries with explicit bounds (`limit` 1..200, `offset` >= 0) and redact sensitive fields.
- Browser local development uses the Vite same-origin proxy to FastAPI; do not enable wildcard origins with credentials.

## 2. Implemented HTTP endpoints

| Method and path | Caller | Purpose |
|---|---|---|
| `GET /v1/agents` | Requester/operator | List safe metadata for active, enabled profiles the caller may invoke or inspect. |
| `GET /v1/agents/{agent_profile_id}` | Requester/operator | Inspect active profile version, enabled state, declared capabilities, and safe model/policy references; never return secrets. |
| `GET /v1/admin/agents/{agent_profile_id}/versions` | Operator (P1) | Inspect immutable profile versions and lifecycle audit events. |
| `POST /v1/admin/agents/{agent_profile_id}/versions` | Operator (P1) | Draft a new immutable profile version; validate capability IDs, policy reference, model reference, and positive budgets. |
| `POST /v1/admin/agents/{agent_profile_id}/versions/{version}/activate` | Operator (P1) | Activate only after candidate model/role/capability probes, live OPA policy matrix, and frozen P0 scenario gates pass; preserve prior versions and runs. |
| `POST /v1/admin/agents/{agent_profile_id}/revoke` | Privileged operator (P1) | Revoke a profile with reason and audit event; block new runs and undispatched actions, then reconcile in-flight writes. |
| `GET /v1/admin/scorecard` | Operator (P1) | Read per-profile/version runtime scorecard separately from stored evaluation runs, disclosing sample sizes and unmeasured cost/latency fields. |
| `GET /v1/admin/actions` | Operator (P1) | List actions awaiting reconciliation (`OUTCOME_UNKNOWN`, `EXECUTING`) or manual resolution (`NEEDS_OPERATOR`) within tenant scope. |
| `GET /v1/runs` | Requester/operator | List bounded, paginated runs (`limit` 1..200, `offset` >= 0) ordered deterministically (`created_at DESC, run_id DESC`), scoped to caller (or tenant for operators) with optional `state`, `agent_profile_id`, operator-only `requester_principal_id`, `created_after`, and `created_before` filters. |
| `POST /v1/runs` | Requester | Create a run from a task; identity comes from auth context. Require `Idempotency-Key` for retry-safe creation. When `GAR_AUTO_EXECUTE_RUNS=true`, executes bounded orchestration synchronously in-request. |
| `GET /v1/runs/{run_id}` | Requester/operator | Read state, pinned profile/policy/build/`effective_model_ref`, safe task summary, usage, and pending-approval indicator. |
| `GET /v1/runs/{run_id}/events` | Requester/operator | Read paginated, redacted audit event timeline (`limit` 1..200, `offset` >= 0). |
| `POST /v1/runs/{run_id}/cancel` | Requester/operator | Request cancellation if run state permits and no in-flight action awaits reconciliation. |
| `GET /v1/approvals` | Approver/operator | List paginated approvals (`status`, `limit` 1..200, `offset` >= 0) within authorized tenant scope. |
| `GET /v1/approvals/{approval_id}` | Approver/operator | Inspect exact normalized action, target, arguments, reason code, expiry, and digest reference. |
| `POST /v1/approvals/{approval_id}/decision` | Approver/operator | Approve or reject a pending action (`APPROVE`/`REJECT`) with pre-dispatch revalidation; non-self-approval enforced. |
| `GET /v1/actions/{action_id}` | Authorized owner/operator | Read the action state, execution records, and manual resolution summary. |
| `POST /v1/actions/{action_id}/reconcile` | Operator (P1) | Trigger a read-only reconciliation check by downstream idempotency reference, escalating inconclusive timeouts to `NEEDS_OPERATOR`. |
| `POST /v1/actions/{action_id}/resolution` | Privileged operator (P1) | Record a manual evidence-backed resolution (`EFFECT_CONFIRMED`/`EFFECT_ABSENT`) for a `NEEDS_OPERATOR` action. |
| `GET /health/live` | Runtime probe | Process liveness metadata. |
| `GET /health/ready` | Runtime/operator | Live PostgreSQL and OPA readiness (`503` when either dependency is unavailable). |

Note: Proposal gating (`SharedRuntimeService.evaluate_proposal` -> `PolicyEnforcementPoint`) runs in-process inside the orchestrator boundary rather than as a public HTTP route. Standalone `/v1/policies`, `/v1/evaluation`, and `/v1/overview` summary routes are intentionally not implemented (`app/evaluation/` CLI and operator `/v1/admin/scorecard` cover current evaluation inspection).

## 3. Request and response shapes

### Create run

Request headers: authenticated requester context and an `Idempotency-Key` scoped to run creation. `client_request_id` is only a correlation value and is not an authorization or idempotency token.

Request body:

```json
{
  "task": "Show my pending claims and prepare a draft for the hotel receipt.",
  "agent_profile_id": "expense_assistant",
  "client_request_id": "optional-caller-generated-correlation"
}
```

`agent_profile_id` is an untrusted selector, not an authority claim. The server resolves it against the registry, verifies the profile is enabled and available to this requester, then pins the returned profile version on the run. Do not include `principal_id`, `role`, `tenant_id`, model configuration, or capability claims in this body. Reject undeclared fields; the model cannot select or change the profile.

Response body:

```json
{
  "run_id": "run_...",
  "state": "RUNNING",
  "agent_profile_id": "expense_assistant",
  "agent_profile_version": 1,
  "policy_version": "demo-policy-1",
  "build_version": "0.10.0",
  "effective_model_ref": "scripted-deterministic-v1",
  "created_at": "RFC3339 timestamp",
  "status_url": "/v1/runs/run_..."
}
```

### List runs (`GET /v1/runs`)

Query parameters: optional `state` (`RunState`), `agent_profile_id`, `requester_principal_id` (operator-only filter; non-operators specifying another principal fail closed with `403 FORBIDDEN`), `created_after`, `created_before` (UTC/ISO-8601 window with `created_after <= created_before`), `limit` (`1..200`, default `50`), `offset` (`>= 0`, default `0`). Deterministic order: `created_at DESC, run_id DESC`. Non-operators see only their own runs within their tenant; operators see same-tenant runs only.

### Read run

Response includes:

- `run_id`, `state`, timestamps, `agent_profile_id`, `agent_profile_version`, `policy_version`, `build_version`, `effective_model_ref`, and safe user-facing `task_summary`.
- `pending_approval_id` if waiting.
- `failure_code` or `limit_reason` if applicable.
- `usage` summary (`consumed_model_turns`, `max_model_turns`, `consumed_action_proposals`, `max_action_proposals`).
- `correlation_id`, `created_at`, `updated_at`, `finished_at`.
- No secrets, unredacted prompts, or unrelated employee records.

### Internal action proposal

Conceptual payload from the agent adapter:

```json
{
  "tool": "expense.create_draft",
  "target": {"owner_ref": "requester"},
  "arguments": {
    "amount_minor": 125000,
    "currency": "INR",
    "merchant": "Example Stay",
    "receipt_ref": "receipt_synthetic_001"
  }
}
```

This is untrusted until validated. The server attaches `run_id`, principal, registered agent, trace ID, and idempotency context. Money uses integer minor units; never use binary floating point for policy comparisons.

### Policy request

Contains normalized tool/action, target, validated arguments relevant to the rule, server-derived identity, registered agent ID, resource scope, and correlation identifiers. The PEP checks the agent registry first; an absent capability is recorded as an `AGENT_REGISTRY` authorization denial and is not sent to OPA. For registered capabilities, avoid passing chain-of-thought or raw document text to OPA.

### Policy response

```json
{
  "decision": "REQUIRE_APPROVAL",
  "reason_code": "EXPENSE_SUBMISSION_REQUIRES_REVIEW",
  "policy_id": "expense-policy",
  "policy_version": "demo-policy-1",
  "obligations": [{"type": "human_approval"}]
}
```

The PEP rejects missing or unrecognized fields and must enforce all returned obligations. An unknown or unsupported obligation stops the action. An undefined OPA result is not a decision; protected actions must stop. [OPA REST integration behavior](https://www.openpolicyagent.org/docs/integration)

### Approval decision

```json
{
  "decision": "APPROVE",
  "comment": "Reviewed synthetic receipt and amount."
}
```

Approver identity and role come from the authentication context. The server loads the pending action and its digest. The caller does not supply a replacement action payload.

Response body:

```json
{
  "approval_id": "approval_...",
  "approval_state": "APPROVED",
  "run_id": "run_...",
  "action_state": "AUTHORIZED",
  "replayed": false
}
```

The response does not mean that the tool action has completed. The client reads the run/action status until it reaches a final or reconciliation state.

### Operator resolution

Conceptual request:

```json
{
  "resolution": "EFFECT_CONFIRMED",
  "evidence_ref": "synthetic-tool-query-...",
  "reason": "Reconciliation found the claim submission by its downstream key."
}
```

Only a privileged operator can submit a resolution. The backend verifies that the action is in `NEEDS_OPERATOR`, records the operator and evidence reference, and performs an atomic transition. It does not accept a bare status override.

## 4. State enums

### Run state

`RECEIVED`, `RUNNING`, `WAITING_FOR_APPROVAL`, `NEEDS_RECONCILIATION`, `NEEDS_OPERATOR`, `SUCCEEDED`, `DENIED`, `FAILED`, `CANCELLED`, `LIMIT_REACHED`.

### Action state

`PROPOSED`, `VALIDATED`, `PENDING_APPROVAL`, `AUTHORIZED`, `EXECUTING`, `OUTCOME_UNKNOWN`, `NEEDS_OPERATOR`, `SUCCEEDED`, `DENIED`, `FAILED`, `EXPIRED`.

### Approval state

`PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`, `INVALIDATED`.

States are server-owned. Clients may request transitions such as cancel or decide approval, but cannot set an arbitrary status.

## 5. Data records

### `runs`

Primary key `run_id`; principal reference; resolved agent profile ID and immutable version; state; task reference or minimized task payload; policy/build versions; positive configured and consumed model-turn/action-proposal counters; created/updated/finished timestamps; optimistic version.

### `agent_registry`

Composite primary key `(profile_id, profile_version)`; owner reference; enabled state; model adapter/configuration reference; exact capability set; policy bundle reference; positive budget profile; creation/activation metadata. The P0 demo seeds two profiles and exposes only safe catalog fields. Profile versions are immutable; the server resolves new runs to the active version. Secrets and provider credentials remain outside the record/API response.

### `actions`

Primary key `action_id`; run reference; tool and target; canonical payload digest; idempotency key; action state; authorization decision reference; attempt count; execution timestamps; result classification.

### `approvals`

Primary key `approval_id`; action reference; action digest; scope/principal reference; status; approver; created/expiry/decision timestamps; decision comment subject to redaction/retention.

### `authorization_decisions`

Decision ID; action reference; source (`AGENT_REGISTRY` or `OPA`); decision and reason code; registry version or optional policy ID/version; evaluation timestamp; normalized input digest. A capability denial is a durable `DENY` decision even though OPA is not called.

### `audit_events`

Append-only event ID; run/action references; event type; actor type/ID; event timestamp; policy/registry/build version; correlation ID; redacted structured attributes. Enforce append-only through the application role; document that database superusers remain privileged.

### `tool_executions`

Execution ID; action reference; downstream idempotency key; attempt sequence; dispatch/result timestamps; result classification; reconciliation evidence reference.

## 6. Error contract

Use JSON errors shaped like:

```json
{
  "error": {
    "code": "POLICY_UNAVAILABLE",
    "message": "This action could not be authorized right now.",
    "correlation_id": "trace_..."
  }
}
```

Suggested stable codes: `VALIDATION_ERROR`, `AUTHENTICATION_REQUIRED`, `FORBIDDEN`, `AGENT_PROFILE_NOT_FOUND`, `AGENT_PROFILE_DISABLED`, `CAPABILITY_NOT_REGISTERED`, `NOT_FOUND`, `IDEMPOTENCY_CONFLICT`, `APPROVAL_EXPIRED`, `APPROVAL_MISMATCH`, `POLICY_UNAVAILABLE`, `POLICY_UNDEFINED`, `TOOL_FAILURE`, `OUTCOME_UNKNOWN`, `BUDGET_EXCEEDED`, `DEPENDENCY_NOT_READY`, `CONFLICT`.

Do not return stack traces, SQL, credentials, full prompts, or unredacted downstream error bodies.

Operator resolution endpoints require a dedicated role, an evidence reference, and an audit event. A caller cannot resolve an outcome by merely choosing `SUCCEEDED`; the endpoint must include reconciliation evidence or a documented manual verification reason.

## 7. API invariants

1. All user-facing reads are filtered by authorized principal/scope.
2. Approval listing and decision endpoints require an approver role.
3. An approval decision is an atomic state transition; a second conflicting decision returns conflict.
4. Identical idempotency-key replay returns the original resource/outcome; different payload under the same key returns conflict.
5. Every action has a durable authorization decision reference before dispatch; registry-denied actions retain their `AGENT_REGISTRY` decision without an OPA call.
6. `WAITING_FOR_APPROVAL` is never reported as successful execution.
7. A returned `SUCCEEDED` state means the expected side effect/result was durably recorded, not merely that a model produced a success sentence.
8. An `OUTCOME_UNKNOWN` or `NEEDS_OPERATOR` action is never automatically labeled failed without evidence.
9. Concurrent work cannot exceed configured model-turn or action-proposal budgets for a run.

