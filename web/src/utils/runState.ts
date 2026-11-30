import type { RunState } from "../api/types";

export const ALL_RUN_STATES: readonly RunState[] = [
  "RECEIVED",
  "RUNNING",
  "WAITING_FOR_APPROVAL",
  "NEEDS_RECONCILIATION",
  "NEEDS_OPERATOR",
  "SUCCEEDED",
  "DENIED",
  "FAILED",
  "CANCELLED",
  "LIMIT_REACHED",
] as const;

export const TERMINAL_RUN_STATES: ReadonlySet<string> = new Set<string>([
  "SUCCEEDED",
  "DENIED",
  "FAILED",
  "CANCELLED",
  "LIMIT_REACHED",
]);

export const CANCELLABLE_RUN_STATES: ReadonlySet<string> = new Set<string>([
  "RECEIVED",
  "RUNNING",
  "WAITING_FOR_APPROVAL",
]);

export function isRunTerminal(state: string): boolean {
  return TERMINAL_RUN_STATES.has(state);
}

export function canCancelRun(state: string): boolean {
  return CANCELLABLE_RUN_STATES.has(state);
}

export function isUnknownOutcomeRun(
  state: string,
  failureCode?: string | null,
): boolean {
  return (
    state === "NEEDS_RECONCILIATION" ||
    state === "NEEDS_OPERATOR" ||
    failureCode === "OUTCOME_UNKNOWN"
  );
}

export interface RunStateDescription {
  label: string;
  userText: string;
  guidance: string;
  tone: "ready" | "loading" | "stale" | "degraded" | "error";
}

/**
 * Authoritative state copy aligned with docs/ui-ux/UI_UX_SPEC.md §5.
 */
export const RUN_STATE_DESCRIPTIONS: Record<RunState, RunStateDescription> = {
  RECEIVED: {
    label: "RECEIVED",
    userText: "The request was accepted and queued for execution.",
    guidance: "Inspect status or refresh the timeline.",
    tone: "loading",
  },
  RUNNING: {
    label: "RUNNING",
    userText: "The task is in progress.",
    guidance: "Refresh or inspect the timeline; cancel only if needed.",
    tone: "loading",
  },
  WAITING_FOR_APPROVAL: {
    label: "WAITING_FOR_APPROVAL",
    userText: "A specific action is waiting for review.",
    guidance:
      "Pending approval is not execution. An authorized approver must review the exact normalized action.",
    tone: "stale",
  },
  NEEDS_RECONCILIATION: {
    label: "NEEDS_RECONCILIATION",
    userText: "The system cannot yet confirm whether the action took effect.",
    guidance:
      "Automatic retry is paused. Wait for read-only reconciliation or operator verification; do not resubmit writes.",
    tone: "degraded",
  },
  NEEDS_OPERATOR: {
    label: "NEEDS_OPERATOR",
    userText: "An operator must review the available evidence.",
    guidance:
      "Escalated for evidence-backed manual resolution. Do not retry this action blindly.",
    tone: "degraded",
  },
  SUCCEEDED: {
    label: "SUCCEEDED",
    userText: "The action completed.",
    guidance: "Inspect durable timeline events and recorded outcome evidence below.",
    tone: "ready",
  },
  DENIED: {
    label: "DENIED",
    userText: "The requested action was not performed.",
    guidance: "Inspect the capability or policy denial code; submit a revised task as a new run.",
    tone: "error",
  },
  FAILED: {
    label: "FAILED",
    userText: "The service could not authorize or complete this action.",
    guidance:
      "Inspect the safe failure code. Check readiness before submitting a new run if a dependency failed.",
    tone: "error",
  },
  CANCELLED: {
    label: "CANCELLED",
    userText: "The run was cancelled; pending approvals were invalidated.",
    guidance: "Inspect final timeline state below.",
    tone: "stale",
  },
  LIMIT_REACHED: {
    label: "LIMIT_REACHED",
    userText: "The run stopped at a configured limit.",
    guidance: "Inspect turn and proposal usage against configured P0 run budgets.",
    tone: "stale",
  },
};

export function isKnownRunState(state: string): state is RunState {
  return Object.prototype.hasOwnProperty.call(RUN_STATE_DESCRIPTIONS, state);
}

export function getRunStateDescription(state: string): RunStateDescription {
  if (isKnownRunState(state)) {
    return RUN_STATE_DESCRIPTIONS[state];
  }
  return {
    label: state,
    userText: `Backend returned state: ${state}`,
    guidance: "Inspect the returned timeline and correlation ID.",
    tone: "stale",
  };
}

export type AuditStage =
  | "Run lifecycle"
  | "Proposal & validation"
  | "Capability & policy"
  | "Approval"
  | "Tool dispatch & execution"
  | "Recovery & resolution";

export interface AuditStageInfo {
  stage: AuditStage;
  summary: string;
}

const AUDIT_STAGE_MAP: Record<string, AuditStageInfo> = {
  RUN_CREATED: {
    stage: "Run lifecycle",
    summary: "Run created with server-derived principal and pinned profile version",
  },
  MODEL_TURN_RESERVED: {
    stage: "Run lifecycle",
    summary: "Reserved P0 model-turn budget slot",
  },
  MODEL_TURN_COMPLETED: {
    stage: "Proposal & validation",
    summary: "Received typed untrusted proposals from model adapter",
  },
  MODEL_CALL_FAILED: {
    stage: "Run lifecycle",
    summary: "Model provider call failed or timed out",
  },
  RUN_BLOCKED_MODEL_MISMATCH: {
    stage: "Run lifecycle",
    summary: "Blocked run because profile model_ref did not match effective runtime model",
  },
  RUN_BLOCKED_PROFILE_UNAVAILABLE: {
    stage: "Run lifecycle",
    summary: "Blocked run because pinned or active agent profile became unavailable",
  },
  RUN_LIMIT_REACHED: {
    stage: "Run lifecycle",
    summary: "Stopped at configured P0 turn or proposal budget limit",
  },
  RUN_CANCELLED: {
    stage: "Run lifecycle",
    summary: "Cancelled run and invalidated any pending approval",
  },
  RUN_COMPLETED: {
    stage: "Run lifecycle",
    summary: "Run finished cleanly",
  },
  ACTION_PROPOSAL_RESERVED: {
    stage: "Proposal & validation",
    summary: "Reserved P0 action-proposal slot before validation",
  },
  ACTION_VALIDATION_FAILED: {
    stage: "Proposal & validation",
    summary: "Rejected invalid or schema-disallowed proposal before OPA",
  },
  ACTION_CAPABILITY_DENIED: {
    stage: "Capability & policy",
    summary: "Denied by AGENT_REGISTRY capability boundary (OPA skipped)",
  },
  ACTION_POLICY_DENIED: {
    stage: "Capability & policy",
    summary: "Denied by OPA policy evaluation",
  },
  ACTION_AUTHORIZED: {
    stage: "Capability & policy",
    summary: "Authorized by policy enforcement point with short-lived seal",
  },
  ACTION_APPROVAL_REQUIRED: {
    stage: "Approval",
    summary: "Paused pending human review (not executed)",
  },
  POLICY_DEPENDENCY_FAILURE: {
    stage: "Capability & policy",
    summary: "Failed closed on policy service error or undefined result",
  },
  UNSUPPORTED_OBLIGATION_BLOCKED: {
    stage: "Capability & policy",
    summary: "Blocked unsupported policy obligation",
  },
  APPROVAL_APPROVED: {
    stage: "Approval",
    summary: "Human approver approved action (queued for revalidation)",
  },
  APPROVAL_REJECTED: {
    stage: "Approval",
    summary: "Human approver rejected action",
  },
  APPROVAL_EXPIRED: {
    stage: "Approval",
    summary: "Pending approval expired before decision or dispatch",
  },
  APPROVAL_REVALIDATION_BLOCKED: {
    stage: "Approval",
    summary: "Pre-dispatch revalidation invalidated or blocked execution",
  },
  ACTION_EXECUTION_RECORDED: {
    stage: "Tool dispatch & execution",
    summary: "Scoped tool adapter execution recorded",
  },
  SAFE_TOOL_RETRY_SCHEDULED: {
    stage: "Tool dispatch & execution",
    summary: "Scheduled bounded retry for idempotent read-only tool failure",
  },
  ACTION_RECONCILED: {
    stage: "Recovery & resolution",
    summary: "Reconciled uncertain action from downstream lookup",
  },
  ACTION_RECONCILED_FROM_LOG: {
    stage: "Recovery & resolution",
    summary: "Reconciled uncertain action from durable execution log",
  },
  ACTION_RECONCILIATION_INCONCLUSIVE: {
    stage: "Recovery & resolution",
    summary: "Read-only reconciliation could not confirm outcome",
  },
  ACTION_RECONCILED_FAILURE: {
    stage: "Recovery & resolution",
    summary: "Reconciliation confirmed action failure without side effect",
  },
  ACTION_ESCALATED_NEEDS_OPERATOR: {
    stage: "Recovery & resolution",
    summary: "Escalated action to NEEDS_OPERATOR for evidence-backed resolution",
  },
  OPERATOR_MANUAL_RESOLUTION: {
    stage: "Recovery & resolution",
    summary: "Operator recorded evidence-backed manual resolution",
  },
  RECOVERY_REVALIDATION_BLOCKED: {
    stage: "Recovery & resolution",
    summary: "Recovery revalidation failed closed and blocked dispatch",
  },
  PROFILE_REVOKED_RUN_BLOCKED: {
    stage: "Recovery & resolution",
    summary: "Blocked non-terminal run after operator revoked profile",
  },
  PROFILE_REVOKED_ACTION_BLOCKED: {
    stage: "Recovery & resolution",
    summary: "Blocked pending action after operator revoked profile",
  },
};

export function classifyAuditEventStage(eventType: string): AuditStageInfo {
  return (
    AUDIT_STAGE_MAP[eventType] ?? {
      stage: "Run lifecycle",
      summary: eventType,
    }
  );
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatSafeValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  try {
    return JSON.stringify(value);
  } catch {
    return "[unserializable]";
  }
}

export function createClientIdempotencyKey(prefix = "run"): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}_${crypto.randomUUID().replace(/-/g, "").slice(0, 20)}`;
  }
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
}
