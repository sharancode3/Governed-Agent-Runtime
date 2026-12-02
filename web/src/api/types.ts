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

// Phase 01 — Inventory & Risk Tiers
export type InventoryAssetItem = components["schemas"]["InventoryAssetSummaryItem"];
export type InventoryListResponse = components["schemas"]["InventoryAssetsListResponse"];
export type InventoryDetailResponse = components["schemas"]["InventoryAssetDetailResponse"];
export type InventorySummaryResponse = components["schemas"]["InventorySummaryResponse"];
export type InventoryLifecycleTransitionRequest =
  components["schemas"]["TransitionInventoryLifecycleRequest"];
export type RiskTierAssessmentResponse = components["schemas"]["RiskTierAssessmentResponse"];

// Phase 02 — Telemetry
export type TelemetryRecordItem = components["schemas"]["TelemetryRecordItem"];
export type TelemetryRecordsResponse = components["schemas"]["TelemetryRecordsResponse"];
export type TelemetrySummaryResponse = components["schemas"]["TelemetrySummaryResponse"];
export type RunFeedbackResponse = components["schemas"]["RunFeedbackItem"];
export type RunFeedbackListResponse = components["schemas"]["RunFeedbackListResponse"];
export type CreateRunFeedbackRequest = components["schemas"]["SubmitRunFeedbackRequest"];

// Phase 03 — Evaluation & Assessment Reports
export interface EvalCatalogResponse {
  catalog_version: string;
  datasets: Record<string, unknown>;
  metrics: Array<Record<string, unknown>>;
  calibration_rules?: Record<string, unknown>;
  risk_tier_schedules?: Record<string, unknown>;
  [key: string]: unknown;
}
export type EvalRunSummaryItem = components["schemas"]["OfflineEvaluationRunItem"];
export type EvalRunListResponse = components["schemas"]["OfflineEvaluationRunsResponse"];
export type TriggerEvalRunRequest = components["schemas"]["RunOfflineEvaluationRequest"];
export type TriggerEvalRunResponse = components["schemas"]["OfflineEvaluationRunItem"];
export type OnlineSampleItem = components["schemas"]["OnlineEvalSampleItem"];
export type OnlineSampleListResponse = components["schemas"]["OnlineEvalSampleListResponse"];
export type TriggerOnlineSamplingRequest =
  components["schemas"]["SampleOnlineEvalRequest"];
export type TriggerOnlineSamplingResponse =
  components["schemas"]["OnlineSamplingTriggerResponse"];
export type ReviewOnlineSampleRequest = components["schemas"]["ReviewOnlineSampleRequest"];
export type AgentAssessmentReportResponse =
  components["schemas"]["AssessmentReportResponse"];
export type GenerateAssessmentReportRequest =
  components["schemas"]["GenerateAssessmentReportRequest"];

// Phase 04 — Incidents, Resilience & Rollback
export type IncidentSummaryItem = components["schemas"]["IncidentSummaryItem"];
export type IncidentEventItem = components["schemas"]["IncidentEventItem"];
export type IncidentListResponse = components["schemas"]["IncidentListResponse"];
export type IncidentDetailResponse = components["schemas"]["IncidentDetailResponse"];
export type CreateIncidentRequest = components["schemas"]["CreateIncidentRequest"];
export type CreateIncidentResponse = components["schemas"]["CreateIncidentResponse"];
export type TriageIncidentRequest = components["schemas"]["TriageIncidentRequest"];
export type ContainIncidentRequest = components["schemas"]["ContainIncidentRequest"];
export type ContainIncidentResponse = components["schemas"]["ContainIncidentResponse"];
export type ResolveIncidentRequest = components["schemas"]["ResolveIncidentRequest"];
export type DetectIncidentsRequest = components["schemas"]["DetectionSweepRequest"];
export type DetectIncidentsResponse = components["schemas"]["DetectionSweepResponse"];
export type DependencyBreakerItem = components["schemas"]["DependencyBreakerItem"];
export type BreakersResponse = components["schemas"]["BreakersResponse"];
export type ControlBreakerRequest = components["schemas"]["ControlBreakerRequest"];
export type SimulateRegionalOutageRequest =
  components["schemas"]["SimulateRegionalOutageRequest"];
export type RegionalOutageResponse = components["schemas"]["RegionalOutageResponse"];
export type RollbackProfileRequest = components["schemas"]["RollbackProfileRequest"];

// Phase 05 — Cost & Capacity
export type PricingCatalogItem = components["schemas"]["PricingCatalogItem"];
export type PricingCatalogResponse = components["schemas"]["PricingCatalogResponse"];
export type CreatePricingCatalogRequest =
  components["schemas"]["CreatePricingCatalogRequest"];
export type UsageRecordItem = components["schemas"]["UsageRecordItem"];
export type UsageListResponse = components["schemas"]["UsageListResponse"];
export type CostProfileSummaryItem = components["schemas"]["CostProfileSummaryItem"];
export type CostSummaryResponse = components["schemas"]["CostSummaryResponse"];
export type BudgetPoolResponse = components["schemas"]["BudgetPoolResponse"];
export type ConfigureBudgetPoolRequest =
  components["schemas"]["ConfigureBudgetPoolRequest"];
export type CostAnomalyItem = components["schemas"]["CostAnomalyItem"];
export type CostAnomalyListResponse = components["schemas"]["CostAnomalyListResponse"];
export type DetectCostAnomaliesRequest =
  components["schemas"]["DetectCostAnomaliesRequest"];
export type OptimizationRecommendationItem =
  components["schemas"]["OptimizationRecommendationItem"];
export type RecommendationListResponse =
  components["schemas"]["RecommendationListResponse"];
export type GenerateRecommendationsRequest =
  components["schemas"]["GenerateRecommendationsRequest"];
export type DecideRecommendationRequest =
  components["schemas"]["DecideRecommendationRequest"];
export type CapacityBenchmarkRequest =
  components["schemas"]["CapacityBenchmarkRequest"];
export type CapacityBenchmarkResponse =
  components["schemas"]["CapacityBenchmarkResponse"];
export type SubmitSemanticAnnotationRequest =
  components["schemas"]["SubmitSemanticAnnotationRequest"];
export type SemanticAnnotationItem =
  components["schemas"]["SemanticAnnotationItem"];
export type SemanticAnnotationListResponse =
  components["schemas"]["SemanticAnnotationListResponse"];
export type AdjudicateSemanticSampleRequest =
  components["schemas"]["AdjudicateSemanticSampleRequest"];
export type SemanticAdjudicationItem =
  components["schemas"]["SemanticAdjudicationItem"];

export interface InventoryListQueryParams {
  lifecycle_state?: string;
  risk_tier?: string;
  domain?: string;
  business_criticality?: string;
  search?: string;
  limit?: number;
  offset?: number;
}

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
