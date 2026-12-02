import { Bot, CheckCircle2, Clock, PlayCircle } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type {
  AgentProfileResponse,
  ApiErrorDetail,
  CreateRunResponse,
  RunListQueryParams,
  RunState,
  RunSummaryItem,
} from "../api/types";
import {
  Button,
  DataTable,
  Disclosure,
  EmptyState,
  MetricSummaryStrip,
  Panel,
  RunStatusBadge,
  Select,
  StatusNotice,
  TextField,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatProfileLabel } from "../utils/formatters";
import {
  ALL_RUN_STATES,
  createClientIdempotencyKey,
  formatTimestamp,
  getRunStateDescription,
} from "../utils/runState";

function toIsoDateStart(dateValue: string): string | undefined {
  if (!dateValue) {
    return undefined;
  }
  return `${dateValue}T00:00:00Z`;
}

function toIsoDateEnd(dateValue: string): string | undefined {
  if (!dateValue) {
    return undefined;
  }
  return `${dateValue}T23:59:59Z`;
}

export function RunsPage() {
  const { apiClient, activePrincipal } = useDemoIdentity();
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;
  const principalKey = activePrincipal?.principalId ?? "anon";

  // Authorized agent catalog state
  const [agents, setAgents] = useState<readonly AgentProfileResponse[]>([]);
  const [agentsStatus, setAgentsStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [agentsError, setAgentsError] = useState<ApiErrorDetail | null>(null);

  // Run creation form & explicit client-managed Idempotency-Key
  const [selectedProfileId, setSelectedProfileId] = useState<string>("");
  const [taskInput, setTaskInput] = useState<string>("");
  const [clientReqId, setClientReqId] = useState<string>("");
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() =>
    createClientIdempotencyKey("run"),
  );
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [submitError, setSubmitError] = useState<{
    detail: ApiErrorDetail;
    retryable: boolean;
  } | null>(null);
  const [createdRun, setCreatedRun] = useState<CreateRunResponse | null>(null);

  // Server-side scoped & paginated run list state
  const [stateFilter, setStateFilter] = useState<string>("");
  const [profileFilter, setProfileFilter] = useState<string>("");
  const [requesterFilter, setRequesterFilter] = useState<string>("");
  const [afterDate, setAfterDate] = useState<string>("");
  const [beforeDate, setBeforeDate] = useState<string>("");
  const [limit, setLimit] = useState<number>(20);
  const [offset, setOffset] = useState<number>(0);

  const [runs, setRuns] = useState<readonly RunSummaryItem[]>([]);
  const [runsTotal, setRunsTotal] = useState<number>(0);
  const [runsStatus, setRunsStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [runsError, setRunsError] = useState<ApiErrorDetail | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  // Fetch authorized profile catalog on persona change
  useEffect(() => {
    const controller = new AbortController();
    void apiClient.listAgents(controller.signal).then((res) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!res.ok) {
        setAgents([]);
        setAgentsStatus("error");
        setAgentsError(res.error);
        return;
      }
      const catalog = res.data.agents;
      setAgents(catalog);
      setAgentsStatus("ready");
      setAgentsError(null);
      setSelectedProfileId((prev) =>
        catalog.some((a) => a.agent_profile_id === prev)
          ? prev
          : (catalog[0]?.agent_profile_id ?? ""),
      );
    });
    return () => controller.abort();
  }, [apiClient, principalKey]);

  const effectiveRequesterFilter = isOperator ? requesterFilter.trim() : "";

  const dateRangeInvalid =
    Boolean(afterDate) && Boolean(beforeDate) && afterDate > beforeDate;

  // Query bounded, server-scoped GET /v1/runs
  useEffect(() => {
    if (dateRangeInvalid) {
      return;
    }
    const controller = new AbortController();
    const query: RunListQueryParams = {
      limit,
      offset,
      ...(stateFilter ? { state: stateFilter as RunState } : {}),
      ...(profileFilter.trim() ? { agent_profile_id: profileFilter.trim() } : {}),
      ...(effectiveRequesterFilter
        ? { requester_principal_id: effectiveRequesterFilter }
        : {}),
      ...(afterDate ? { created_after: toIsoDateStart(afterDate) } : {}),
      ...(beforeDate ? { created_before: toIsoDateEnd(beforeDate) } : {}),
    };

    void apiClient.listRuns(query, controller.signal).then((res) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!res.ok) {
        setRuns([]);
        setRunsTotal(0);
        setRunsStatus("error");
        setRunsError(res.error);
        return;
      }
      setRuns(res.data.runs);
      setRunsTotal(res.data.total);
      setRunsStatus("ready");
      setRunsError(null);
    });
    return () => controller.abort();
  }, [
    apiClient,
    principalKey,
    limit,
    offset,
    stateFilter,
    profileFilter,
    effectiveRequesterFilter,
    afterDate,
    beforeDate,
    dateRangeInvalid,
    reloadNonce,
  ]);

  const submitWithCurrentKey = useCallback(async () => {
    const cleanTask = taskInput.trim();
    const cleanProfile = selectedProfileId.trim();
    if (!cleanTask || !cleanProfile || submitting) {
      return;
    }
    setSubmitting(true);
    setSubmitError(null);

    const cleanClientReq = clientReqId.trim();
    const res = await apiClient.createRun(
      {
        task: cleanTask,
        agent_profile_id: cleanProfile,
        ...(cleanClientReq ? { client_request_id: cleanClientReq } : {}),
      },
      idempotencyKey,
    );

    setSubmitting(false);
    if (!res.ok) {
      const retryable = res.status === 0 || res.status >= 500;
      setSubmitError({ detail: res.error, retryable });
      return;
    }

    setCreatedRun(res.data);
    setTaskInput("");
    setClientReqId("");
    setIdempotencyKey(createClientIdempotencyKey("run"));
    setOffset(0);
    setRunsStatus("loading");
    setReloadNonce((n) => n + 1);
  }, [apiClient, taskInput, selectedProfileId, clientReqId, idempotencyKey, submitting]);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitWithCurrentKey();
  };

  const selectedProfile =
    agents.find((a) => a.agent_profile_id === selectedProfileId) ?? null;

  const columns: readonly DataColumn<RunSummaryItem>[] = [
    {
      key: "run_id",
      header: "Run",
      render: (row) => (
        <div className="gar-stack">
          <Link to={`/runs/${encodeURIComponent(row.run_id)}`} className="gar-mono">
            {row.run_id}
          </Link>
          <span className="gar-field-help">Owner: {row.principal_id}</span>
        </div>
      ),
    },
    {
      key: "state",
      header: "State",
      render: (row) => {
        const desc = getRunStateDescription(row.state);
        return (
          <div className="gar-stack">
            <RunStatusBadge state={row.state} />
            <span className="gar-field-help">{desc.userText}</span>
          </div>
        );
      },
    },
    {
      key: "profile",
      header: "Profile & model",
      render: (row) => (
        <div className="gar-stack">
          <span>
            {row.agent_profile_id}@v{row.agent_profile_version}
          </span>
          <span className="gar-field-help">
            Model: {row.effective_model_ref ?? "—"} · Policy: {row.policy_version}
          </span>
        </div>
      ),
    },
    {
      key: "usage",
      header: "Budgets",
      render: (row) => (
        <span className="gar-field-help">
          {row.usage.consumed_model_turns}/{row.usage.max_model_turns} turns ·{" "}
          {row.usage.consumed_action_proposals}/{row.usage.max_action_proposals} proposals
        </span>
      ),
    },
    {
      key: "task_summary",
      header: "Task summary",
      render: (row) => <span>{row.task_summary}</span>,
    },
    {
      key: "created_at",
      header: "Created",
      render: (row) => (
        <time dateTime={row.created_at}>{formatTimestamp(row.created_at)}</time>
      ),
    },
    {
      key: "actions",
      header: "Details",
      render: (row) => (
        <div className="gar-stack">
          <Link to={`/runs/${encodeURIComponent(row.run_id)}`}>Inspect run</Link>
          {row.pending_approval_id ? (
            <Link to={`/approvals/${encodeURIComponent(row.pending_approval_id)}`}>
              Review approval
            </Link>
          ) : null}
        </div>
      ),
    },
  ];

  const pageStart = runsTotal === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + runs.length, runsTotal);

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1>Runs</h1>
          <p className="gar-page-intro">
            Submit tasks using an authorized server-owned agent profile and inspect
            scoped run states returned by the FastAPI control plane.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setRunsStatus("loading");
            setReloadNonce((n) => n + 1);
          }}
        >
          Refresh list
        </Button>
      </div>

      <MetricSummaryStrip
        label="Runs summary from active backend response"
        items={[
          {
            id: "profiles",
            label: "Authorized profiles",
            value: agentsStatus === "ready" ? agents.length : "—",
            hint: "Enabled for active persona",
            tone: "accent",
            icon: <Bot size={16} />,
          },
          {
            id: "matching",
            label: "Matching runs",
            value: runsStatus === "ready" ? runsTotal : "—",
            hint: "Within caller tenant scope",
            tone: "neutral",
            icon: <PlayCircle size={16} />,
          },
          {
            id: "succeeded",
            label: "Succeeded (page)",
            value:
              runsStatus === "ready"
                ? runs.filter((r) => r.state === "SUCCEEDED").length
                : "—",
            hint: "In current paginated slice",
            tone: "ready",
            icon: <CheckCircle2 size={16} />,
          },
          {
            id: "waiting",
            label: "Waiting approval",
            value:
              runsStatus === "ready"
                ? runs.filter((r) => r.state === "WAITING_FOR_APPROVAL").length
                : "—",
            hint: "Pending review on this page",
            tone:
              runs.some((r) => r.state === "WAITING_FOR_APPROVAL")
                ? "warn"
                : "neutral",
            icon: <Clock size={16} />,
          },
        ]}
      />

      <Panel
        title="Start a governed run"
        subtitle="Profile selection is resolved and pinned server-side; model output cannot escalate identity or capabilities."
      >
        {agentsStatus === "loading" ? (
          <StatusNotice
            state="loading"
            title="Loading authorized agent catalog"
            message="Fetching active profiles permitted for the active persona."
          />
        ) : null}

        {agentsStatus === "error" && agentsError ? (
          <StatusNotice
            state="error"
            title="Could not load agent profiles"
            message={`${agentsError.code}: ${agentsError.message}${
              agentsError.correlation_id ? ` (${agentsError.correlation_id})` : ""
            }`}
          />
        ) : null}

        {agentsStatus === "ready" && agents.length === 0 ? (
          <EmptyState
            title="No runnable agent profiles in scope"
            description="The active principal role is not permitted to invoke any enabled agent profile. Switch to a requester or operator demo persona to create a run."
          />
        ) : null}

        {agentsStatus === "ready" && agents.length > 0 ? (
          <form className="gar-stack" onSubmit={handleSubmit}>
            <div className="gar-grid">
              <Select
                label="Agent profile"
                value={selectedProfileId}
                onChange={(e) => {
                  setSelectedProfileId(e.target.value);
                  setIdempotencyKey(createClientIdempotencyKey("run"));
                  setSubmitError(null);
                }}
                options={agents.map((a) => ({
                  value: a.agent_profile_id,
                  label: `${formatProfileLabel(a.agent_profile_id, a.profile_version)} · ${a.model_ref}`,
                }))}
                helpText="Only enabled profiles authorized for your caller role appear."
              />
              <TextField
                label="Client correlation ID (optional)"
                value={clientReqId}
                onChange={(e) => setClientReqId(e.target.value)}
                maxLength={64}
                placeholder="req_ui_trace_01"
                helpText="Tracing identifier only; never grants authorization."
              />
            </div>

            <TextField
              label="Task"
              value={taskInput}
              onChange={(e) => {
                setTaskInput(e.target.value);
                setIdempotencyKey(createClientIdempotencyKey("run"));
                setSubmitError(null);
              }}
              maxLength={4000}
              required
              placeholder="List my pending expense claims"
              helpText={`Request Idempotency-Key: ${idempotencyKey}`}
            />

            {selectedProfile ? (
              <Disclosure summary="Selected profile capabilities & budgets">
                <dl className="gar-meta-list">
                  <div className="gar-meta-item">
                    <dt>Capabilities</dt>
                    <dd>{selectedProfile.capabilities.join(", ")}</dd>
                  </div>
                  <div className="gar-meta-item">
                    <dt>Policy bundle</dt>
                    <dd>{selectedProfile.policy_bundle_ref}</dd>
                  </div>
                  <div className="gar-meta-item">
                    <dt>Budgets</dt>
                    <dd>
                      {selectedProfile.budget.max_model_turns} turns ·{" "}
                      {selectedProfile.budget.max_action_proposals} action proposals
                    </dd>
                  </div>
                </dl>
              </Disclosure>
            ) : null}

            <div className="gar-row">
              <Button
                type="submit"
                variant="primary"
                disabled={submitting || !taskInput.trim() || !selectedProfileId}
              >
                {submitting ? "Submitting run..." : "Create run"}
              </Button>
              {submitError?.retryable ? (
                <Button
                  type="button"
                  variant="secondary"
                  disabled={submitting}
                  onClick={() => {
                    void submitWithCurrentKey();
                  }}
                >
                  Retry same request (reuses idempotency key)
                </Button>
              ) : null}
            </div>
          </form>
        ) : null}

        {submitError ? (
          <div style={{ marginTop: "16px" }}>
            <StatusNotice
              state="error"
              title={`Run creation failed (${submitError.detail.code})`}
              message={`${submitError.detail.message}${
                submitError.detail.correlation_id
                  ? ` · Correlation ID: ${submitError.detail.correlation_id}`
                  : ""
              }`}
            />
          </div>
        ) : null}

        {createdRun ? (
          <div style={{ marginTop: "16px" }}>
            <StatusNotice
              state={
                createdRun.state === "SUCCEEDED"
                  ? "ready"
                  : createdRun.state === "DENIED" || createdRun.state === "FAILED"
                    ? "error"
                    : "stale"
              }
              title={`Run ${createdRun.run_id} · ${createdRun.state}`}
              message={`${getRunStateDescription(createdRun.state).userText} Profile ${
                createdRun.agent_profile_id
              }@v${createdRun.agent_profile_version}, policy ${
                createdRun.policy_version
              }, effective model ${createdRun.effective_model_ref ?? "—"}.`}
              actions={
                <Link
                  className="gar-btn gar-btn-secondary"
                  to={`/runs/${encodeURIComponent(createdRun.run_id)}`}
                >
                  Open run timeline
                </Link>
              }
            />
          </div>
        ) : null}
      </Panel>

      <Panel
        title="Scoped run history"
        subtitle="Filtered and paginated server-side via GET /v1/runs."
      >
        <div className="gar-stack">
          <div className="gar-filter-grid">
            <Select
              label="Run state"
              value={stateFilter}
              onChange={(e) => {
                setRunsStatus("loading");
                setStateFilter(e.target.value);
                setOffset(0);
              }}
              options={[
                { value: "", label: "All states" },
                ...ALL_RUN_STATES.map((st) => ({ value: st, label: st })),
              ]}
            />
            <TextField
              label="Agent profile filter"
              value={profileFilter}
              onChange={(e) => {
                setRunsStatus("loading");
                setProfileFilter(e.target.value);
                setOffset(0);
              }}
              placeholder="expense_assistant"
            />
            {isOperator ? (
              <TextField
                label="Requester principal (operator)"
                value={requesterFilter}
                onChange={(e) => {
                  setRunsStatus("loading");
                  setRequesterFilter(e.target.value);
                  setOffset(0);
                }}
                placeholder="emp_101"
                helpText="Same-tenant operator filter only."
              />
            ) : null}
            <TextField
              label="Created after (UTC date)"
              type="date"
              value={afterDate}
              onChange={(e) => {
                setRunsStatus("loading");
                setAfterDate(e.target.value);
                setOffset(0);
              }}
            />
            <TextField
              label="Created before (UTC date)"
              type="date"
              value={beforeDate}
              onChange={(e) => {
                setRunsStatus("loading");
                setBeforeDate(e.target.value);
                setOffset(0);
              }}
            />
            <Select
              label="Page size"
              value={String(limit)}
              onChange={(e) => {
                setRunsStatus("loading");
                setLimit(Number(e.target.value));
                setOffset(0);
              }}
              options={[
                { value: "10", label: "10 per page" },
                { value: "20", label: "20 per page" },
                { value: "50", label: "50 per page" },
              ]}
            />
          </div>

          {dateRangeInvalid ? (
            <StatusNotice
              state="error"
              title="Invalid date range"
              message="Created after must not be later than created before."
            />
          ) : null}

          {!dateRangeInvalid && runsStatus === "loading" ? (
            <StatusNotice
              state="loading"
              title="Loading scoped runs"
              message="Querying authorized runs from FastAPI."
            />
          ) : null}

          {!dateRangeInvalid && runsStatus === "error" && runsError ? (
            <StatusNotice
              state="error"
              title={`Could not load runs (${runsError.code})`}
              message={`${runsError.message}${
                runsError.correlation_id ? ` · ${runsError.correlation_id}` : ""
              }`}
            />
          ) : null}

          {!dateRangeInvalid && runsStatus === "ready" ? (
            <>
              <DataTable
                caption={`Authorized runs (${pageStart}–${pageEnd} of ${runsTotal})`}
                columns={columns}
                rows={runs}
                rowKey={(r) => r.run_id}
                emptyFallback={
                  <EmptyState
                    title="No runs matched your scope and filters"
                    description="Create a run above or clear state/date filters to inspect authorized runs."
                    action={
                      stateFilter || profileFilter || requesterFilter || afterDate || beforeDate ? (
                        <Button
                          variant="secondary"
                          onClick={() => {
                            setRunsStatus("loading");
                            setStateFilter("");
                            setProfileFilter("");
                            setRequesterFilter("");
                            setAfterDate("");
                            setBeforeDate("");
                            setOffset(0);
                          }}
                        >
                          Clear filters
                        </Button>
                      ) : undefined
                    }
                  />
                }
              />

              <div className="gar-row">
                <span className="gar-field-help">
                  Showing {pageStart}–{pageEnd} of {runsTotal} runs
                </span>
                <Button
                  variant="secondary"
                  disabled={offset === 0}
                  onClick={() => {
                    setRunsStatus("loading");
                    setOffset((o) => Math.max(0, o - limit));
                  }}
                >
                  Previous page
                </Button>
                <Button
                  variant="secondary"
                  disabled={offset + limit >= runsTotal}
                  onClick={() => {
                    setRunsStatus("loading");
                    setOffset((o) => o + limit);
                  }}
                >
                  Next page
                </Button>
              </div>
            </>
          ) : null}
        </div>
      </Panel>
    </>
  );
}
