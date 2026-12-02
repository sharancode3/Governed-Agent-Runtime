import type {
  ActionDetailResponse,
  ActivateProfileRequest,
  ActivateProfileResponse,
  AdjudicateSemanticSampleRequest,
  AgentAssessmentReportResponse,
  AgentCatalogResponse,
  AgentProfileResponse,
  ApiErrorDetail,
  ApiResult,
  ApprovalDecisionRequest,
  ApprovalDecisionResponse,
  ApprovalListQueryParams,
  ApprovalListResponse,
  ApprovalSummaryItem,
  BreakersResponse,
  CancelRunRequest,
  CancelRunResponse,
  CapacityBenchmarkRequest,
  CapacityBenchmarkResponse,
  ConfigureBudgetPoolRequest,
  BudgetPoolResponse,
  ContainIncidentRequest,
  ContainIncidentResponse,
  ControlBreakerRequest,
  CostAnomalyListResponse,
  CostSummaryResponse,
  CreateIncidentRequest,
  CreateIncidentResponse,
  CreatePricingCatalogRequest,
  CreateRunFeedbackRequest,
  CreateRunRequest,
  CreateRunResponse,
  DecideRecommendationRequest,
  DependencyBreakerItem,
  DetectCostAnomaliesRequest,
  DetectIncidentsRequest,
  DetectIncidentsResponse,
  DraftProfileVersionRequest,
  EvalCatalogResponse,
  EvalRunListResponse,
  GenerateAssessmentReportRequest,
  GenerateRecommendationsRequest,
  IncidentDetailResponse,
  IncidentListResponse,
  IncidentSummaryItem,
  InventoryDetailResponse,
  InventoryLifecycleTransitionRequest,
  InventoryListQueryParams,
  InventoryListResponse,
  InventorySummaryResponse,
  LivenessResponse,
  ManualResolutionRequest,
  ManualResolutionResponse,
  OnlineSampleItem,
  OnlineSampleListResponse,
  OperationalScorecardResponse,
  OptimizationRecommendationItem,
  PendingRecoveryActionsResponse,
  PricingCatalogItem,
  PricingCatalogResponse,
  ProfileVersionDetailResponse,
  ProfileVersionsListResponse,
  ReadinessResponse,
  ReconcileActionResponse,
  RecommendationListResponse,
  RegionalOutageResponse,
  ResolveIncidentRequest,
  ReviewOnlineSampleRequest,
  RevokeProfileRequest,
  RevokeProfileResponse,
  RollbackProfileRequest,
  RunDetailResponse,
  RunEventsQueryParams,
  RunEventsResponse,
  RunFeedbackListResponse,
  RunFeedbackResponse,
  RunListQueryParams,
  RunListResponse,
  SemanticAdjudicationItem,
  SemanticAnnotationItem,
  SemanticAnnotationListResponse,
  SimulateRegionalOutageRequest,
  SubmitSemanticAnnotationRequest,
  TelemetryRecordsResponse,
  TelemetrySummaryResponse,
  TriageIncidentRequest,
  TriggerEvalRunRequest,
  TriggerEvalRunResponse,
  TriggerOnlineSamplingRequest,
  TriggerOnlineSamplingResponse,
  UsageListResponse,
} from "./types";

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (!configured) {
    return "";
  }
  return configured.trim().replace(/\/+$/, "");
}

function createCorrelationId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `ui_${crypto.randomUUID().replace(/-/g, "").slice(0, 16)}`;
  }
  return `ui_${Date.now().toString(36)}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function extractApiError(
  payload: unknown,
  status: number,
  headerCorrelationId: string | null,
): ApiErrorDetail {
  if (isRecord(payload) && isRecord(payload.error)) {
    const code = typeof payload.error.code === "string" ? payload.error.code : "API_ERROR";
    const message =
      typeof payload.error.message === "string"
        ? payload.error.message
        : `Request failed with HTTP ${status}.`;
    const corr =
      typeof payload.error.correlation_id === "string"
        ? payload.error.correlation_id
        : headerCorrelationId;
    return { code, message, correlation_id: corr };
  }

  return {
    code: status === 503 ? "DEPENDENCY_NOT_READY" : "HTTP_ERROR",
    message: `Request failed with HTTP ${status}.`,
    correlation_id: headerCorrelationId,
  };
}

function buildQueryString(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== "") {
      search.set(key, String(val));
    }
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export interface GarClientOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  getDevPrincipalHeader?: () => string | null;
}

export class GarApiClient {
  private readonly baseUrl: string;
  private readonly fetchFn: typeof fetch;
  private readonly getDevPrincipalHeader: () => string | null;

  constructor(options: GarClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? getApiBaseUrl()).replace(/\/+$/, "");
    this.fetchFn = options.fetchImpl ?? ((input, init) => fetch(input, init));
    this.getDevPrincipalHeader = options.getDevPrincipalHeader ?? (() => null);
  }

  private async request<T>(
    method: "GET" | "POST",
    path: string,
    options: {
      body?: unknown;
      headers?: Record<string, string>;
      signal?: AbortSignal;
      acceptStatuses?: readonly number[];
    } = {},
  ): Promise<ApiResult<T>> {
    const headers = new Headers(options.headers);
    headers.set("Accept", "application/json");
    if (!headers.has("X-Correlation-ID")) {
      headers.set("X-Correlation-ID", createCorrelationId());
    }
    const devPrincipal = this.getDevPrincipalHeader();
    if (devPrincipal) {
      headers.set("X-GAR-Dev-Principal", devPrincipal);
    }

    let serializedBody: string | undefined;
    if (options.body !== undefined) {
      headers.set("Content-Type", "application/json");
      serializedBody = JSON.stringify(options.body);
    }

    let response: Response;
    try {
      response = await this.fetchFn(`${this.baseUrl}${path}`, {
        method,
        headers,
        body: serializedBody,
        signal: options.signal,
      });
    } catch {
      return {
        ok: false,
        status: 0,
        error: {
          code: "NETWORK_ERROR",
          message: "Unable to reach the GAR backend API.",
          correlation_id: headers.get("X-Correlation-ID"),
        },
      };
    }

    const corrHeader = response.headers.get("X-Correlation-ID");
    let parsed: unknown;
    try {
      parsed = await response.json();
    } catch {
      parsed = null;
    }

    const accepted = options.acceptStatuses?.includes(response.status) ?? response.ok;
    if (accepted && parsed !== null) {
      return {
        ok: true,
        status: response.status,
        data: parsed as T,
        correlationId: corrHeader,
      };
    }

    return {
      ok: false,
      status: response.status,
      error: extractApiError(parsed, response.status, corrHeader),
    };
  }

  getHealthLive(signal?: AbortSignal): Promise<ApiResult<LivenessResponse>> {
    return this.request<LivenessResponse>("GET", "/health/live", { signal });
  }

  getHealthReady(signal?: AbortSignal): Promise<ApiResult<ReadinessResponse>> {
    return this.request<ReadinessResponse>("GET", "/health/ready", {
      signal,
      acceptStatuses: [200, 503],
    });
  }

  listAgents(signal?: AbortSignal): Promise<ApiResult<AgentCatalogResponse>> {
    return this.request<AgentCatalogResponse>("GET", "/v1/agents", { signal });
  }

  getAgentDetail(
    profileId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<AgentProfileResponse>> {
    return this.request<AgentProfileResponse>(
      "GET",
      `/v1/agents/${encodeURIComponent(profileId)}`,
      { signal },
    );
  }

  listRuns(
    params: RunListQueryParams = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<RunListResponse>> {
    const qs = buildQueryString({
      state: params.state,
      agent_profile_id: params.agent_profile_id,
      requester_principal_id: params.requester_principal_id,
      created_after: params.created_after,
      created_before: params.created_before,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<RunListResponse>("GET", `/v1/runs${qs}`, { signal });
  }

  createRun(
    payload: CreateRunRequest,
    idempotencyKey: string,
  ): Promise<ApiResult<CreateRunResponse>> {
    return this.request<CreateRunResponse>("POST", "/v1/runs", {
      body: payload,
      headers: { "Idempotency-Key": idempotencyKey },
    });
  }

  getRun(runId: string, signal?: AbortSignal): Promise<ApiResult<RunDetailResponse>> {
    return this.request<RunDetailResponse>(
      "GET",
      `/v1/runs/${encodeURIComponent(runId)}`,
      { signal },
    );
  }

  getRunEvents(
    runId: string,
    params: RunEventsQueryParams = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<RunEventsResponse>> {
    const qs = buildQueryString({ limit: params.limit, offset: params.offset });
    return this.request<RunEventsResponse>(
      "GET",
      `/v1/runs/${encodeURIComponent(runId)}/events${qs}`,
      { signal },
    );
  }

  cancelRun(
    runId: string,
    payload?: CancelRunRequest,
  ): Promise<ApiResult<CancelRunResponse>> {
    return this.request<CancelRunResponse>(
      "POST",
      `/v1/runs/${encodeURIComponent(runId)}/cancel`,
      payload ? { body: payload } : {},
    );
  }

  listApprovals(
    params: ApprovalListQueryParams = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<ApprovalListResponse>> {
    const qs = buildQueryString({
      status: params.status,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<ApprovalListResponse>("GET", `/v1/approvals${qs}`, { signal });
  }

  getApproval(
    approvalId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<ApprovalSummaryItem>> {
    return this.request<ApprovalSummaryItem>(
      "GET",
      `/v1/approvals/${encodeURIComponent(approvalId)}`,
      { signal },
    );
  }

  decideApproval(
    approvalId: string,
    payload: ApprovalDecisionRequest,
  ): Promise<ApiResult<ApprovalDecisionResponse>> {
    return this.request<ApprovalDecisionResponse>(
      "POST",
      `/v1/approvals/${encodeURIComponent(approvalId)}/decision`,
      { body: payload },
    );
  }

  getActionDetail(
    actionId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<ActionDetailResponse>> {
    return this.request<ActionDetailResponse>(
      "GET",
      `/v1/actions/${encodeURIComponent(actionId)}`,
      { signal },
    );
  }

  reconcileAction(actionId: string): Promise<ApiResult<ReconcileActionResponse>> {
    return this.request<ReconcileActionResponse>(
      "POST",
      `/v1/actions/${encodeURIComponent(actionId)}/reconcile`,
    );
  }

  resolveActionManually(
    actionId: string,
    payload: ManualResolutionRequest,
  ): Promise<ApiResult<ManualResolutionResponse>> {
    return this.request<ManualResolutionResponse>(
      "POST",
      `/v1/actions/${encodeURIComponent(actionId)}/resolution`,
      { body: payload },
    );
  }

  listAgentVersions(
    profileId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<ProfileVersionsListResponse>> {
    return this.request<ProfileVersionsListResponse>(
      "GET",
      `/v1/admin/agents/${encodeURIComponent(profileId)}/versions`,
      { signal },
    );
  }

  draftAgentVersion(
    profileId: string,
    payload: DraftProfileVersionRequest,
  ): Promise<ApiResult<ProfileVersionDetailResponse>> {
    return this.request<ProfileVersionDetailResponse>(
      "POST",
      `/v1/admin/agents/${encodeURIComponent(profileId)}/versions`,
      { body: payload },
    );
  }

  activateAgentVersion(
    profileId: string,
    version: number,
    payload?: ActivateProfileRequest,
  ): Promise<ApiResult<ActivateProfileResponse>> {
    return this.request<ActivateProfileResponse>(
      "POST",
      `/v1/admin/agents/${encodeURIComponent(profileId)}/versions/${version}/activate`,
      payload ? { body: payload } : {},
    );
  }

  revokeAgent(
    profileId: string,
    payload: RevokeProfileRequest,
  ): Promise<ApiResult<RevokeProfileResponse>> {
    return this.request<RevokeProfileResponse>(
      "POST",
      `/v1/admin/agents/${encodeURIComponent(profileId)}/revoke`,
      { body: payload },
    );
  }

  listRecoveryActions(
    limit = 50,
    signal?: AbortSignal,
  ): Promise<ApiResult<PendingRecoveryActionsResponse>> {
    const qs = buildQueryString({ limit });
    return this.request<PendingRecoveryActionsResponse>(
      "GET",
      `/v1/admin/actions${qs}`,
      { signal },
    );
  }

  getOperationalScorecard(
    agentProfileId?: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<OperationalScorecardResponse>> {
    const qs = buildQueryString({ agent_profile_id: agentProfileId });
    return this.request<OperationalScorecardResponse>(
      "GET",
      `/v1/admin/scorecard${qs}`,
      { signal },
    );
  }

  rollbackAgentVersion(
    profileId: string,
    payload: RollbackProfileRequest,
  ): Promise<ApiResult<ActivateProfileResponse>> {
    return this.request<ActivateProfileResponse>(
      "POST",
      `/v1/admin/agents/${encodeURIComponent(profileId)}/rollback`,
      { body: payload },
    );
  }

  // Phase 01 — Inventory & Risk Tiers
  listInventoryAssets(
    params: InventoryListQueryParams = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<InventoryListResponse>> {
    const qs = buildQueryString({
      lifecycle_state: params.lifecycle_state,
      risk_tier: params.risk_tier,
      domain: params.domain,
      business_criticality: params.business_criticality,
      search: params.search,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<InventoryListResponse>("GET", `/v1/inventory/agents${qs}`, {
      signal,
    });
  }

  getInventorySummary(signal?: AbortSignal): Promise<ApiResult<InventorySummaryResponse>> {
    return this.request<InventorySummaryResponse>("GET", "/v1/inventory/summary", {
      signal,
    });
  }

  getInventoryAsset(
    assetId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<InventoryDetailResponse>> {
    return this.request<InventoryDetailResponse>(
      "GET",
      `/v1/inventory/agents/${encodeURIComponent(assetId)}`,
      { signal },
    );
  }

  transitionInventoryAssetLifecycle(
    assetId: string,
    payload: InventoryLifecycleTransitionRequest,
  ): Promise<ApiResult<InventoryDetailResponse>> {
    return this.request<InventoryDetailResponse>(
      "POST",
      `/v1/inventory/agents/${encodeURIComponent(assetId)}/lifecycle`,
      { body: payload },
    );
  }

  // Phase 02 — Telemetry & Run Feedback
  listTelemetryRecords(
    params: { run_id?: string; agent_profile_id?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<TelemetryRecordsResponse>> {
    const qs = buildQueryString({
      run_id: params.run_id,
      agent_profile_id: params.agent_profile_id,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<TelemetryRecordsResponse>(
      "GET",
      `/v1/telemetry/records${qs}`,
      { signal },
    );
  }

  getTelemetrySummary(
    agentProfileId?: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<TelemetrySummaryResponse>> {
    const qs = buildQueryString({ agent_profile_id: agentProfileId });
    return this.request<TelemetrySummaryResponse>(
      "GET",
      `/v1/telemetry/summary${qs}`,
      { signal },
    );
  }

  listRunFeedback(
    runId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<RunFeedbackListResponse>> {
    return this.request<RunFeedbackListResponse>(
      "GET",
      `/v1/runs/${encodeURIComponent(runId)}/feedback`,
      { signal },
    );
  }

  submitRunFeedback(
    runId: string,
    payload: CreateRunFeedbackRequest,
  ): Promise<ApiResult<RunFeedbackResponse>> {
    return this.request<RunFeedbackResponse>(
      "POST",
      `/v1/runs/${encodeURIComponent(runId)}/feedback`,
      { body: payload },
    );
  }

  // Phase 03 — Evaluation & Assessment Reports
  getEvaluationCatalog(signal?: AbortSignal): Promise<ApiResult<EvalCatalogResponse>> {
    return this.request<EvalCatalogResponse>("GET", "/v1/evaluation/catalog", {
      signal,
    });
  }

  listEvaluationRuns(
    limit = 20,
    signal?: AbortSignal,
  ): Promise<ApiResult<EvalRunListResponse>> {
    const qs = buildQueryString({ limit });
    return this.request<EvalRunListResponse>("GET", `/v1/evaluation/runs${qs}`, {
      signal,
    });
  }

  triggerEvaluationRun(
    payload: TriggerEvalRunRequest,
  ): Promise<ApiResult<TriggerEvalRunResponse>> {
    return this.request<TriggerEvalRunResponse>("POST", "/v1/evaluation/runs", {
      body: payload,
    });
  }

  listOnlineEvalSamples(
    params: { agent_profile_id?: string; human_review_required?: number; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<OnlineSampleListResponse>> {
    const qs = buildQueryString({
      agent_profile_id: params.agent_profile_id,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<OnlineSampleListResponse>(
      "GET",
      `/v1/evaluation/online-samples${qs}`,
      { signal },
    );
  }

  triggerOnlineSampling(
    payload: TriggerOnlineSamplingRequest,
  ): Promise<ApiResult<TriggerOnlineSamplingResponse>> {
    return this.request<TriggerOnlineSamplingResponse>(
      "POST",
      "/v1/evaluation/online-samples",
      { body: payload },
    );
  }

  reviewOnlineEvalSample(
    sampleId: string,
    payload: ReviewOnlineSampleRequest,
  ): Promise<ApiResult<OnlineSampleItem>> {
    return this.request<OnlineSampleItem>(
      "POST",
      `/v1/evaluation/samples/${encodeURIComponent(sampleId)}/review`,
      { body: payload },
    );
  }

  listSemanticAnnotations(
    sampleId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<SemanticAnnotationListResponse>> {
    return this.request<SemanticAnnotationListResponse>(
      "GET",
      `/v1/evaluation/samples/${encodeURIComponent(sampleId)}/semantic-annotations`,
      { signal },
    );
  }

  submitSemanticAnnotation(
    sampleId: string,
    payload: SubmitSemanticAnnotationRequest,
  ): Promise<ApiResult<SemanticAnnotationItem>> {
    return this.request<SemanticAnnotationItem>(
      "POST",
      `/v1/evaluation/samples/${encodeURIComponent(sampleId)}/semantic-annotations`,
      { body: payload },
    );
  }

  adjudicateSemanticSample(
    sampleId: string,
    payload: Partial<AdjudicateSemanticSampleRequest> = {},
  ): Promise<ApiResult<SemanticAdjudicationItem>> {
    return this.request<SemanticAdjudicationItem>(
      "POST",
      `/v1/evaluation/samples/${encodeURIComponent(sampleId)}/semantic-adjudicate`,
      { body: { rubric_version: "gar-semantic-rubric-v1", ...payload } },
    );
  }

  getAgentAssessmentReport(
    profileId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<AgentAssessmentReportResponse>> {
    return this.request<AgentAssessmentReportResponse>(
      "GET",
      `/v1/reports/agents/${encodeURIComponent(profileId)}/assessment`,
      { signal },
    );
  }

  generateAgentAssessmentReport(
    profileId: string,
    payload: Partial<GenerateAssessmentReportRequest> = {},
  ): Promise<ApiResult<AgentAssessmentReportResponse>> {
    return this.request<AgentAssessmentReportResponse>(
      "POST",
      `/v1/reports/agents/${encodeURIComponent(profileId)}/assessment`,
      { body: { telemetry_window_hours: 24, ...payload } },
    );
  }

  // Phase 04 — Incidents & Resilience
  listIncidents(
    params: { state?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<IncidentListResponse>> {
    const qs = buildQueryString({
      state: params.state,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<IncidentListResponse>("GET", `/v1/incidents${qs}`, { signal });
  }

  createIncident(
    payload: CreateIncidentRequest,
  ): Promise<ApiResult<CreateIncidentResponse>> {
    return this.request<CreateIncidentResponse>("POST", "/v1/incidents", {
      body: payload,
    });
  }

  detectIncidents(
    payload: Partial<DetectIncidentsRequest> = {},
  ): Promise<ApiResult<DetectIncidentsResponse>> {
    return this.request<DetectIncidentsResponse>("POST", "/v1/incidents/detect", {
      body: { window_minutes: 60, ...payload },
    });
  }

  getIncidentDetail(
    incidentId: string,
    signal?: AbortSignal,
  ): Promise<ApiResult<IncidentDetailResponse>> {
    return this.request<IncidentDetailResponse>(
      "GET",
      `/v1/incidents/${encodeURIComponent(incidentId)}`,
      { signal },
    );
  }

  triageIncident(
    incidentId: string,
    payload: TriageIncidentRequest,
  ): Promise<ApiResult<IncidentSummaryItem>> {
    return this.request<IncidentSummaryItem>(
      "POST",
      `/v1/incidents/${encodeURIComponent(incidentId)}/triage`,
      { body: payload },
    );
  }

  containIncident(
    incidentId: string,
    payload: ContainIncidentRequest,
    idempotencyKey?: string,
  ): Promise<ApiResult<ContainIncidentResponse>> {
    return this.request<ContainIncidentResponse>(
      "POST",
      `/v1/incidents/${encodeURIComponent(incidentId)}/contain`,
      {
        body: payload,
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      },
    );
  }

  resolveIncident(
    incidentId: string,
    payload: ResolveIncidentRequest,
  ): Promise<ApiResult<IncidentSummaryItem>> {
    return this.request<IncidentSummaryItem>(
      "POST",
      `/v1/incidents/${encodeURIComponent(incidentId)}/resolve`,
      { body: payload },
    );
  }

  listBreakers(signal?: AbortSignal): Promise<ApiResult<BreakersResponse>> {
    return this.request<BreakersResponse>("GET", "/v1/resilience/breakers", { signal });
  }

  controlBreaker(
    dependencyName: string,
    payload: ControlBreakerRequest,
  ): Promise<ApiResult<DependencyBreakerItem>> {
    return this.request<DependencyBreakerItem>(
      "POST",
      `/v1/resilience/breakers/${encodeURIComponent(dependencyName)}/control`,
      { body: payload },
    );
  }

  simulateRegionalOutage(
    payload: SimulateRegionalOutageRequest,
  ): Promise<ApiResult<RegionalOutageResponse>> {
    return this.request<RegionalOutageResponse>(
      "POST",
      "/v1/resilience/regional-outage",
      { body: payload },
    );
  }

  // Phase 05 — Cost & Capacity
  listPricingCatalog(
    params: { limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<PricingCatalogResponse>> {
    const qs = buildQueryString({ limit: params.limit, offset: params.offset });
    return this.request<PricingCatalogResponse>("GET", `/v1/cost/pricing${qs}`, {
      signal,
    });
  }

  createPricingEntry(
    payload: CreatePricingCatalogRequest,
  ): Promise<ApiResult<PricingCatalogItem>> {
    return this.request<PricingCatalogItem>("POST", "/v1/cost/pricing", {
      body: payload,
    });
  }

  listUsageRecords(
    params: { agent_profile_id?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<UsageListResponse>> {
    const qs = buildQueryString({
      agent_profile_id: params.agent_profile_id,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<UsageListResponse>("GET", `/v1/cost/usage${qs}`, { signal });
  }

  getCostSummary(
    params: { agent_profile_id?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<CostSummaryResponse>> {
    const qs = buildQueryString({
      agent_profile_id: params.agent_profile_id,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<CostSummaryResponse>("GET", `/v1/cost/summary${qs}`, {
      signal,
    });
  }

  configureBudgetPool(
    payload: ConfigureBudgetPoolRequest,
  ): Promise<ApiResult<BudgetPoolResponse>> {
    return this.request<BudgetPoolResponse>("POST", "/v1/cost/budgets", {
      body: payload,
    });
  }

  listCostAnomalies(
    params: { agent_profile_id?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<CostAnomalyListResponse>> {
    const qs = buildQueryString({
      agent_profile_id: params.agent_profile_id,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<CostAnomalyListResponse>("GET", `/v1/cost/anomalies${qs}`, {
      signal,
    });
  }

  detectCostAnomalies(
    payload: Partial<DetectCostAnomaliesRequest> = {},
  ): Promise<ApiResult<CostAnomalyListResponse>> {
    return this.request<CostAnomalyListResponse>(
      "POST",
      "/v1/cost/anomalies/detect",
      {
        body: {
          window_minutes: 60,
          token_spike_threshold: 4000,
          cost_spike_threshold_usd: 0.25,
          failed_call_threshold: 3,
          ...payload,
        },
      },
    );
  }

  listRecommendations(
    params: { agent_profile_id?: string; status?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ): Promise<ApiResult<RecommendationListResponse>> {
    const qs = buildQueryString({
      agent_profile_id: params.agent_profile_id,
      status: params.status,
      limit: params.limit,
      offset: params.offset,
    });
    return this.request<RecommendationListResponse>(
      "GET",
      `/v1/cost/recommendations${qs}`,
      { signal },
    );
  }

  generateRecommendations(
    payload: GenerateRecommendationsRequest = {},
  ): Promise<ApiResult<RecommendationListResponse>> {
    return this.request<RecommendationListResponse>(
      "POST",
      "/v1/cost/recommendations/generate",
      { body: payload },
    );
  }

  decideRecommendation(
    recId: string,
    payload: DecideRecommendationRequest,
  ): Promise<ApiResult<OptimizationRecommendationItem>> {
    return this.request<OptimizationRecommendationItem>(
      "POST",
      `/v1/cost/recommendations/${encodeURIComponent(recId)}/decision`,
      { body: payload },
    );
  }

  runCapacityBenchmark(
    payload: Partial<CapacityBenchmarkRequest> = {},
  ): Promise<ApiResult<CapacityBenchmarkResponse>> {
    return this.request<CapacityBenchmarkResponse>("POST", "/v1/capacity/benchmark", {
      body: {
        repeats: 5,
        seed_scale_data: true,
        telemetry_event_count: 1000,
        usage_event_count: 1000,
        ...payload,
      },
    });
  }
}
