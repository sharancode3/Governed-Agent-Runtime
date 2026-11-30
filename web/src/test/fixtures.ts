import type {
  ActionDetailResponse,
  AgentProfileResponse,
  ApprovalSummaryItem,
  AuditEventItem,
  OperationalScorecardResponse,
  ProfileVersionDetailResponse,
  RunDetailResponse,
  RunSummaryItem,
} from "../api/types";

export const NOW_ISO = "2026-11-30T05:00:00Z";
export const FUTURE_ISO = "2099-11-30T05:00:00Z";
export const PAST_ISO = "2020-01-01T00:00:00Z";

export const SEED_AGENT_READER: AgentProfileResponse = {
  agent_profile_id: "expense_reader",
  profile_version: 1,
  enabled: true,
  capabilities: ["expense.read_claims"],
  model_ref: "scripted-deterministic-v1",
  policy_bundle_ref: "demo-policy-1",
  budget: { max_model_turns: 8, max_action_proposals: 12 },
};

export const SEED_AGENT_ASSISTANT: AgentProfileResponse = {
  agent_profile_id: "expense_assistant",
  profile_version: 2,
  enabled: true,
  capabilities: [
    "expense.read_claims",
    "expense.create_draft",
    "expense.update_draft",
    "expense.submit_claim",
  ],
  model_ref: "scripted-deterministic-v1",
  policy_bundle_ref: "demo-policy-1",
  budget: { max_model_turns: 8, max_action_proposals: 12 },
};

export function makeRunSummary(overrides: Partial<RunSummaryItem> = {}): RunSummaryItem {
  return {
    run_id: "run_test_001",
    principal_id: "emp_101",
    state: "SUCCEEDED",
    agent_profile_id: "expense_reader",
    agent_profile_version: 1,
    policy_version: "demo-policy-1",
    build_version: "0.10.0",
    effective_model_ref: "scripted-deterministic-v1",
    task_summary: "List my expense claims",
    pending_approval_id: null,
    failure_code: null,
    limit_reason: null,
    usage: {
      consumed_model_turns: 1,
      max_model_turns: 8,
      consumed_action_proposals: 1,
      max_action_proposals: 12,
    },
    correlation_id: "corr_test_001",
    created_at: NOW_ISO,
    updated_at: NOW_ISO,
    finished_at: NOW_ISO,
    ...overrides,
  };
}

export function makeRunDetail(overrides: Partial<RunDetailResponse> = {}): RunDetailResponse {
  return {
    run_id: "run_test_001",
    state: "SUCCEEDED",
    agent_profile_id: "expense_reader",
    agent_profile_version: 1,
    policy_version: "demo-policy-1",
    build_version: "0.10.0",
    effective_model_ref: "scripted-deterministic-v1",
    task_summary: "List my expense claims",
    pending_approval_id: null,
    failure_code: null,
    limit_reason: null,
    usage: {
      consumed_model_turns: 1,
      max_model_turns: 8,
      consumed_action_proposals: 1,
      max_action_proposals: 12,
    },
    correlation_id: "corr_test_001",
    created_at: NOW_ISO,
    updated_at: NOW_ISO,
    finished_at: NOW_ISO,
    ...overrides,
  };
}

export function makeAuditEvent(overrides: Partial<AuditEventItem> = {}): AuditEventItem {
  return {
    event_id: "evt_001",
    run_id: "run_test_001",
    action_id: null,
    event_type: "RUN_CREATED",
    actor_type: "principal",
    actor_id: "emp_101",
    timestamp: NOW_ISO,
    registry_version: 1,
    policy_version: "demo-policy-1",
    build_version: "0.10.0",
    correlation_id: "corr_test_001",
    details: { agent_profile_id: "expense_reader" },
    ...overrides,
  };
}

export function makeApproval(overrides: Partial<ApprovalSummaryItem> = {}): ApprovalSummaryItem {
  return {
    approval_id: "apr_test_001",
    action_id: "act_test_001",
    run_id: "run_test_001",
    status: "PENDING",
    requester_principal_id: "emp_101",
    agent_profile_id: "expense_assistant",
    agent_profile_version: 2,
    policy_version: "demo-policy-1",
    tool: "expense.submit_claim",
    target: { claim_id: "claim_demo_001", owner_id: "emp_101" },
    arguments: { amount_minor: 45000, currency: "INR" },
    resource_version: "v1",
    action_digest: "sha256_deadbeef1234",
    reason_code: "REQUIRE_APPROVAL",
    created_at: NOW_ISO,
    expires_at: FUTURE_ISO,
    decided_at: null,
    approver_id: null,
    decision_comment: null,
    ...overrides,
  };
}

export function makeProfileVersion(
  overrides: Partial<ProfileVersionDetailResponse> = {},
): ProfileVersionDetailResponse {
  return {
    agent_profile_id: "expense_assistant",
    profile_version: 1,
    owner_id: "platform-seed-owner",
    enabled: true,
    lifecycle_state: "ACTIVE",
    is_active: true,
    capabilities: ["expense.read_claims", "expense.submit_claim"],
    allowed_roles: ["requester", "operator"],
    model_ref: "scripted-deterministic-v1",
    policy_bundle_ref: "demo-policy-1",
    budget: { max_model_turns: 8, max_action_proposals: 12 },
    created_at: NOW_ISO,
    activated_by: "ops_001",
    activated_at: NOW_ISO,
    activation_eval_run_id: "eval_001",
    revoked_by: null,
    revoked_at: null,
    revocation_reason: null,
    ...overrides,
  };
}

export function makeActionDetail(
  overrides: Partial<ActionDetailResponse> = {},
): ActionDetailResponse {
  return {
    action_id: "act_rec_001",
    run_id: "run_rec_001",
    state: "OUTCOME_UNKNOWN",
    tool: "expense.create_draft",
    result_class: "AMBIGUOUS_TIMEOUT",
    failure_code: "OUTCOME_UNKNOWN",
    attempt_count: 1,
    authorization_decision_id: "dec_001",
    approval_id: null,
    executions: [
      {
        execution_id: "exec_001",
        attempt_sequence: 1,
        downstream_idempotency_key: "dk_act_rec_001",
        dispatched_at: NOW_ISO,
        responded_at: NOW_ISO,
        result_class: "AMBIGUOUS_TIMEOUT",
        outcome_ref: null,
        error_code: "OUTCOME_UNKNOWN",
      },
    ],
    manual_resolution: null,
    created_at: NOW_ISO,
    updated_at: NOW_ISO,
    ...overrides,
  };
}

export function makeScorecard(
  overrides: Partial<OperationalScorecardResponse> = {},
): OperationalScorecardResponse {
  return {
    tenant_id: "tenant_demo",
    runtime_telemetry_by_profile: [
      {
        agent_profile_id: "expense_reader",
        agent_profile_version: 1,
        total_runs: 2,
        completed_runs: 2,
        denied_runs: 0,
        failed_runs: 0,
        cancelled_runs: 0,
        limit_reached_runs: 0,
        active_or_paused_runs: 0,
        total_actions: 2,
        approval_requested_count: 0,
        approval_approved_count: 0,
        approval_rejected_count: 0,
        outcome_unknown_count: 0,
        needs_operator_count: 0,
        reconciled_count: 0,
        manual_resolution_count: 0,
        measured_latency_sample_count: 0,
        median_latency_ms: null,
        p95_latency_ms: null,
        measured_token_turn_count: 0,
        unmeasured_token_turn_count: 2,
        input_tokens_total: null,
        output_tokens_total: null,
        provider_cost_usd: null,
        small_sample_disclosure: "Small runtime sample (n=2); do not extrapolate.",
      },
    ],
    deterministic_evaluation_runs: [
      {
        eval_run_id: "eval_seed_001",
        status: "PASSED",
        created_at: NOW_ISO,
        summary: {
          policy_passed: 8,
          policy_total: 8,
          workflow_passed: 12,
          workflow_total: 12,
          total_unauthorized_side_effects: 0,
        },
      },
    ],
    measurement_disclosures: [
      "Runtime counts are reported strictly separately from stored offline evaluation runs.",
    ],
    ...overrides,
  };
}

export function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") {
    return input;
  }
  if (input instanceof URL) {
    return input.toString();
  }
  return input.url;
}

export function createJsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
  });
}
