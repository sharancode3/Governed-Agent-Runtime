import type {
  ActionDetailResponse,
  ActivateProfileRequest,
  ActivateProfileResponse,
  AgentCatalogResponse,
  AgentProfileResponse,
  ApiErrorDetail,
  ApiResult,
  ApprovalDecisionRequest,
  ApprovalDecisionResponse,
  ApprovalListQueryParams,
  ApprovalListResponse,
  ApprovalSummaryItem,
  CancelRunRequest,
  CancelRunResponse,
  CreateRunRequest,
  CreateRunResponse,
  DraftProfileVersionRequest,
  LivenessResponse,
  ManualResolutionRequest,
  ManualResolutionResponse,
  OperationalScorecardResponse,
  PendingRecoveryActionsResponse,
  ProfileVersionDetailResponse,
  ProfileVersionsListResponse,
  ReadinessResponse,
  ReconcileActionResponse,
  RevokeProfileRequest,
  RevokeProfileResponse,
  RunDetailResponse,
  RunEventsQueryParams,
  RunEventsResponse,
  RunListQueryParams,
  RunListResponse,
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
}
