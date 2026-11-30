import type { components, paths } from "./openapi";

export type { components, paths };

export type LivenessResponse = components["schemas"]["LivenessResponse"];
export type ReadinessResponse = components["schemas"]["ReadinessResponse"];
export type AgentProfileResponse = components["schemas"]["AgentProfileResponse"];
export type AgentCatalogResponse = components["schemas"]["AgentCatalogResponse"];
export type RunState = components["schemas"]["RunState"];
export type ApprovalState = components["schemas"]["ApprovalState"];
export type CreateRunRequest = components["schemas"]["CreateRunRequest"];
export type CreateRunResponse = components["schemas"]["CreateRunResponse"];
export type RunDetailResponse = components["schemas"]["RunDetailResponse"];
export type RunSummaryItem = components["schemas"]["RunSummaryItem"];
export type RunListResponse = components["schemas"]["RunListResponse"];
export type AuditEventItem = components["schemas"]["AuditEventItem"];
export type RunEventsResponse = components["schemas"]["RunEventsResponse"];
export type CancelRunRequest = components["schemas"]["CancelRunRequest"];
export type CancelRunResponse = components["schemas"]["CancelRunResponse"];
export type ApprovalSummaryItem = components["schemas"]["ApprovalSummaryItem"];
export type ApprovalListResponse = components["schemas"]["ApprovalListResponse"];
export type ApprovalDecisionRequest = components["schemas"]["ApprovalDecisionRequest"];
export type ApprovalDecisionResponse = components["schemas"]["ApprovalDecisionResponse"];
export type ActionDetailResponse = components["schemas"]["ActionDetailResponse"];
export type ReconcileActionResponse = components["schemas"]["ReconcileActionResponse"];
export type ManualResolutionRequest = components["schemas"]["ManualResolutionRequest"];
export type ManualResolutionResponse = components["schemas"]["ManualResolutionResponse"];
export type PendingRecoveryActionItem = components["schemas"]["PendingRecoveryActionItem"];
export type PendingRecoveryActionsResponse =
  components["schemas"]["PendingRecoveryActionsResponse"];
export type ProfileLifecycleEventItem =
  components["schemas"]["ProfileLifecycleEventItem"];
export type ProfileVersionDetailResponse =
  components["schemas"]["ProfileVersionDetailResponse"];
export type ProfileVersionsListResponse =
  components["schemas"]["ProfileVersionsListResponse"];
export type DraftProfileVersionRequest = components["schemas"]["DraftProfileVersionRequest"];
export type ActivateProfileRequest = components["schemas"]["ActivateProfileRequest"];
export type ActivateProfileResponse = components["schemas"]["ActivateProfileResponse"];
export type RevokeProfileRequest = components["schemas"]["RevokeProfileRequest"];
export type RevokeProfileResponse = components["schemas"]["RevokeProfileResponse"];
export type RuntimeTelemetryProfileEntry =
  components["schemas"]["RuntimeTelemetryProfileEntry"];
export type OperationalScorecardResponse =
  components["schemas"]["OperationalScorecardResponse"];

export interface ApiErrorDetail {
  code: string;
  message: string;
  correlation_id: string | null;
}

export type ApiResult<T> =
  | {
      ok: true;
      status: number;
      data: T;
      correlationId: string | null;
    }
  | {
      ok: false;
      status: number;
      error: ApiErrorDetail;
    };

export interface RunListQueryParams {
  state?: RunState;
  agent_profile_id?: string;
  requester_principal_id?: string;
  created_after?: string;
  created_before?: string;
  limit?: number;
  offset?: number;
}

export interface ApprovalListQueryParams {
  status?: ApprovalState;
  limit?: number;
  offset?: number;
}

export interface RunEventsQueryParams {
  limit?: number;
  offset?: number;
}
