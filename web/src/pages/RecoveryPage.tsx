import { AlertTriangle, ShieldAlert, UserCheck } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import type {
  ActionDetailResponse,
  ApiErrorDetail,
  ManualResolutionResponse,
  PendingRecoveryActionItem,
  ReconcileActionResponse,
} from "../api/types";
import {
  Button,
  DataTable,
  EmptyState,
  MetricSummaryStrip,
  Panel,
  StatusNotice,
  TextField,
  type DataColumn,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { formatTimestamp } from "../utils/runState";

type ResolutionChoice = "EFFECT_CONFIRMED" | "EFFECT_ABSENT" | "";

export function RecoveryPage() {
  const { actionId: routeActionId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";
  const isOperator = activePrincipal?.roles.includes("operator") ?? false;

  const selectedActionId =
    routeActionId ?? searchParams.get("actionId") ?? "";

  const [queue, setQueue] = useState<readonly PendingRecoveryActionItem[]>([]);
  const [queueStatus, setQueueStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [queueError, setQueueError] = useState<ApiErrorDetail | null>(null);
  const [lookupInput, setLookupInput] = useState<string>(selectedActionId);

  const [detailState, setDetailState] = useState<{
    actionKey: string;
    status: "ready" | "error";
    detail: ActionDetailResponse | null;
    error: ApiErrorDetail | null;
  } | null>(null);

  const currentActionKey = selectedActionId
    ? `${principalKey}:${selectedActionId}`
    : "";
  const isCurrentAction =
    Boolean(currentActionKey) && detailState?.actionKey === currentActionKey;
  const detail = isCurrentAction ? (detailState?.detail ?? null) : null;
  const detailStatus: "idle" | "loading" | "ready" | "error" = !selectedActionId
    ? "idle"
    : !isCurrentAction
      ? "loading"
      : (detailState?.status ?? "loading");
  const detailError = isCurrentAction ? (detailState?.error ?? null) : null;

  const [reconciling, setReconciling] = useState<boolean>(false);
  const [reconcileOutcome, setReconcileOutcome] =
    useState<ReconcileActionResponse | null>(null);
  const [reconcileError, setReconcileError] = useState<ApiErrorDetail | null>(null);

  const [resolutionChoice, setResolutionChoice] = useState<ResolutionChoice>("");
  const [evidenceRef, setEvidenceRef] = useState<string>("");
  const [resolutionReason, setResolutionReason] = useState<string>("");
  const [confirmResolution, setConfirmResolution] = useState<boolean>(false);
  const [resolving, setResolving] = useState<boolean>(false);
  const [resolutionSuccess, setResolutionSuccess] =
    useState<ManualResolutionResponse | null>(null);
  const [resolutionError, setResolutionError] = useState<ApiErrorDetail | null>(
    null,
  );

  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const refreshAll = useCallback(() => {
    setReloadNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void apiClient.listRecoveryActions(50, controller.signal).then((res) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!res.ok) {
        setQueue([]);
        setQueueStatus("error");
        setQueueError(res.error);
        return;
      }
      setQueue(res.data.actions);
      setQueueStatus("ready");
      setQueueError(null);
    });
    return () => controller.abort();
  }, [apiClient, principalKey, reloadNonce]);

  useEffect(() => {
    if (!selectedActionId) {
      return;
    }
    const controller = new AbortController();
    const requestKey = `${principalKey}:${selectedActionId}`;
    void apiClient
      .getActionDetail(selectedActionId, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        if (!res.ok) {
          setDetailState({
            actionKey: requestKey,
            status: "error",
            detail: null,
            error: res.error,
          });
          return;
        }
        setDetailState({
          actionKey: requestKey,
          status: "ready",
          detail: res.data,
          error: null,
        });
      });
    return () => controller.abort();
  }, [apiClient, selectedActionId, principalKey, reloadNonce]);

  const handleSelectAction = (actionId: string) => {
    setReconcileOutcome(null);
    setReconcileError(null);
    setResolutionSuccess(null);
    setResolutionError(null);
    setResolutionChoice("");
    setConfirmResolution(false);
    setLookupInput(actionId);
    setSearchParams({ actionId });
  };

  const handleLookupSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleaned = lookupInput.trim();
    if (!cleaned) {
      return;
    }
    handleSelectAction(cleaned);
  };

  const handleTriggerReconcile = async () => {
    if (!detail || reconciling) {
      return;
    }
    setReconciling(true);
    setReconcileError(null);
    setReconcileOutcome(null);
    const res = await apiClient.reconcileAction(detail.action_id);
    setReconciling(false);
    refreshAll();
    if (!res.ok) {
      setReconcileError(res.error);
      return;
    }
    setReconcileOutcome(res.data);
  };

  const handleManualResolution = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (
      !detail ||
      !resolutionChoice ||
      !confirmResolution ||
      resolving ||
      evidenceRef.trim().length < 3 ||
      resolutionReason.trim().length < 5
    ) {
      return;
    }
    setResolving(true);
    setResolutionError(null);
    setResolutionSuccess(null);

    const res = await apiClient.resolveActionManually(detail.action_id, {
      resolution: resolutionChoice,
      evidence_ref: evidenceRef.trim(),
      reason: resolutionReason.trim(),
    });
    setResolving(false);
    refreshAll();

    if (!res.ok) {
      setResolutionError(res.error);
      return;
    }
    setResolutionSuccess(res.data);
    setResolutionChoice("");
    setEvidenceRef("");
    setResolutionReason("");
    setConfirmResolution(false);
  };

  const queueColumns: readonly DataColumn<PendingRecoveryActionItem>[] = [
    {
      key: "action_id",
      header: "Action",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-mono">{row.action_id}</span>
          <Link to={`/runs/${encodeURIComponent(row.run_id)}`} className="gar-field-help">
            Run: {row.run_id}
          </Link>
        </div>
      ),
    },
    {
      key: "state",
      header: "States",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-status-badge gar-status-degraded">{row.action_state}</span>
          <span className="gar-field-help">Run: {row.run_state}</span>
        </div>
      ),
    },
    {
      key: "tool",
      header: "Tool & profile",
      render: (row) => (
        <div className="gar-stack">
          <span className="gar-mono">{row.tool}</span>
          <span className="gar-field-help">
            {row.agent_profile_id}@v{row.agent_profile_version} · attempts:{" "}
            {row.attempt_count}
          </span>
        </div>
      ),
    },
    {
      key: "updated_at",
      header: "Updated",
      render: (row) => (
        <time dateTime={row.updated_at}>{formatTimestamp(row.updated_at)}</time>
      ),
    },
    {
      key: "inspect",
      header: "Inspect",
      render: (row) => (
        <Button
          variant="secondary"
          onClick={() => handleSelectAction(row.action_id)}
        >
          Inspect evidence
        </Button>
      ),
    },
  ];

  const executionColumns: readonly DataColumn<ActionDetailResponse["executions"][number]>[] =
    [
      {
        key: "execution_id",
        header: "Execution",
        render: (row) => <span className="gar-mono">{row.execution_id}</span>,
      },
      {
        key: "attempt",
        header: "Attempt & idempotency key",
        render: (row) => (
          <div className="gar-stack">
            <span>Attempt #{row.attempt_sequence}</span>
            <span className="gar-mono">{row.downstream_idempotency_key}</span>
          </div>
        ),
      },
      {
        key: "result_class",
        header: "Result class",
        render: (row) => <span>{row.result_class ?? "PENDING"}</span>,
      },
      {
        key: "outcome_ref",
        header: "Outcome ref / error",
        render: (row) => (
          <span className="gar-mono">
            {row.outcome_ref ?? row.error_code ?? "—"}
          </span>
        ),
      },
      {
        key: "dispatched_at",
        header: "Timestamps",
        render: (row) => (
          <span className="gar-field-help">
            Sent: {formatTimestamp(row.dispatched_at)} · Responded:{" "}
            {formatTimestamp(row.responded_at)}
          </span>
        ),
      },
    ];

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1>Recovery</h1>
          <p className="gar-page-intro">
            Inspect actions with ambiguous, in-flight, or operator-escalated outcomes. Read-only reconciliation
            and evidence-backed resolution only—no blind retry controls exist.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setQueueStatus("loading");
            refreshAll();
          }}
        >
          Refresh recovery queue
        </Button>
      </div>

      {!isOperator ? (
        <StatusNotice
          state="degraded"
          title="Operator role required for recovery queue and manual resolution"
          message="Switch to ops_001 or rely on backend authorization; unauthorized calls to /v1/admin/actions, /reconcile, and /resolution return FORBIDDEN."
        />
      ) : (
        <MetricSummaryStrip
          label="Recovery queue summary from active backend response"
          items={[
            {
              id: "queue-total",
              label: "In recovery queue",
              value: queueStatus === "ready" ? queue.length : "—",
              hint: "Returned by GET /v1/admin/actions",
              tone: queue.length > 0 ? "warn" : "ready",
              icon: <ShieldAlert size={16} />,
            },
            {
              id: "unknown-count",
              label: "Outcome unknown",
              value:
                queueStatus === "ready"
                  ? queue.filter((q) => q.action_state === "OUTCOME_UNKNOWN")
                      .length
                  : "—",
              hint: "Reconcile read-only first",
              tone: queue.some((q) => q.action_state === "OUTCOME_UNKNOWN")
                ? "warn"
                : "neutral",
              icon: <AlertTriangle size={16} />,
            },
            {
              id: "needs-operator",
              label: "Needs operator",
              value:
                queueStatus === "ready"
                  ? queue.filter((q) => q.action_state === "NEEDS_OPERATOR")
                      .length
                  : "—",
              hint: "Requires evidence-backed resolution",
              tone: queue.some((q) => q.action_state === "NEEDS_OPERATOR")
                ? "error"
                : "neutral",
              icon: <UserCheck size={16} />,
            },
          ]}
        />
      )}

      <Panel
        title="Actions awaiting reconciliation or operator attention"
        subtitle="Queried from GET /v1/admin/actions."
      >
        {queueStatus === "loading" ? (
          <StatusNotice
            state="loading"
            title="Loading recovery queue"
            message="Fetching actions with unknown outcomes, in-flight execution, or pending operator review."
          />
        ) : null}

        {queueStatus === "error" && queueError ? (
          <StatusNotice
            state="error"
            title={`Could not load recovery queue (${queueError.code})`}
            message={`${queueError.message}${
              queueError.correlation_id ? ` · ${queueError.correlation_id}` : ""
            }`}
          />
        ) : null}

        {queueStatus === "ready" ? (
          <DataTable
            caption={`Recovery queue (${queue.length} actions)`}
            columns={queueColumns}
            rows={queue}
            rowKey={(a) => a.action_id}
            emptyFallback={
              <EmptyState
                title="No actions awaiting recovery"
                description="There are currently zero actions with unknown outcomes, in-flight execution, or pending operator review in this tenant."
              />
            }
          />
        ) : null}

        <form
          className="gar-row"
          style={{ marginTop: "16px" }}
          onSubmit={handleLookupSubmit}
        >
          <TextField
            label="Inspect action by ID"
            value={lookupInput}
            onChange={(e) => setLookupInput(e.target.value)}
            placeholder="act_..."
          />
          <Button type="submit" variant="secondary" disabled={!lookupInput.trim()}>
            Load action
          </Button>
        </form>
      </Panel>

      {selectedActionId ? (
        <Panel
          title={`Action inspection · ${selectedActionId}`}
          subtitle="Server-recorded executions, downstream idempotency keys, and manual resolution state."
        >
          {detailStatus === "loading" ? (
            <StatusNotice
              state="loading"
              title="Loading action evidence"
              message="Fetching GET /v1/actions/{action_id}."
            />
          ) : null}

          {detailStatus === "error" && detailError ? (
            <StatusNotice
              state="error"
              title={`Could not load action (${detailError.code})`}
              message={detailError.message}
            />
          ) : null}

          {detail ? (
            <div className="gar-stack">
              <StatusNotice
                state={
                  detail.state === "SUCCEEDED"
                    ? "ready"
                    : detail.state === "FAILED" || detail.state === "DENIED"
                      ? "error"
                      : "degraded"
                }
                title={`Action state: ${detail.state}`}
                message={
                  detail.state === "OUTCOME_UNKNOWN"
                    ? "Tool outcome is uncertain after dispatch. Automatic write retry is disabled; run read-only reconciliation by downstream idempotency key."
                    : detail.state === "NEEDS_OPERATOR"
                      ? "Reconciliation could not establish downstream state automatically. Record an evidence-backed EFFECT_CONFIRMED or EFFECT_ABSENT resolution."
                      : `Recorded result class: ${detail.result_class ?? "—"}; failure code: ${detail.failure_code ?? "—"}.`
                }
              />

              <dl className="gar-meta-list">
                <div className="gar-meta-item">
                  <dt>Tool</dt>
                  <dd className="gar-mono">{detail.tool}</dd>
                </div>
                <div className="gar-meta-item">
                  <dt>Linked Run</dt>
                  <dd className="gar-mono">
                    <Link to={`/runs/${encodeURIComponent(detail.run_id)}`}>
                      {detail.run_id}
                    </Link>
                  </dd>
                </div>
                <div className="gar-meta-item">
                  <dt>Attempts</dt>
                  <dd>{detail.attempt_count}</dd>
                </div>
                <div className="gar-meta-item">
                  <dt>Decision ID</dt>
                  <dd className="gar-mono">
                    {detail.authorization_decision_id ?? "—"}
                  </dd>
                </div>
                <div className="gar-meta-item">
                  <dt>Approval ID</dt>
                  <dd className="gar-mono">
                    {detail.approval_id ? (
                      <Link
                        to={`/approvals/${encodeURIComponent(detail.approval_id)}`}
                      >
                        {detail.approval_id}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </dd>
                </div>
              </dl>

              <DataTable
                caption={`Downstream execution records (${detail.executions.length})`}
                columns={executionColumns}
                rows={detail.executions}
                rowKey={(ex) => ex.execution_id}
                emptyFallback={
                  <EmptyState
                    title="No tool execution records"
                    description="No downstream execution attempt has been persisted for this action."
                  />
                }
              />

              {detail.state === "OUTCOME_UNKNOWN" ||
              detail.state === "EXECUTING" ? (
                <div className="gar-row">
                  <Button
                    variant="primary"
                    disabled={reconciling}
                    onClick={() => void handleTriggerReconcile()}
                  >
                    {reconciling
                      ? "Reconciling..."
                      : "Run read-only reconciliation check"}
                  </Button>
                </div>
              ) : null}

              {reconcileOutcome ? (
                <StatusNotice
                  state="stale"
                  title={`Reconciliation result: ${reconcileOutcome.reconciliation_outcome}`}
                  message={`Action is now ${reconcileOutcome.action_state}; Run is ${reconcileOutcome.run_state}.`}
                />
              ) : null}

              {reconcileError ? (
                <StatusNotice
                  state="error"
                  title={`Reconciliation error (${reconcileError.code})`}
                  message={reconcileError.message}
                />
              ) : null}

              {detail.manual_resolution ? (
                <Panel title="Recorded manual operator resolution">
                  <dl className="gar-meta-list">
                    <div className="gar-meta-item">
                      <dt>Resolution ID</dt>
                      <dd className="gar-mono">
                        {detail.manual_resolution.resolution_id}
                      </dd>
                    </div>
                    <div className="gar-meta-item">
                      <dt>Outcome</dt>
                      <dd>{detail.manual_resolution.resolution}</dd>
                    </div>
                    <div className="gar-meta-item">
                      <dt>Operator</dt>
                      <dd>{detail.manual_resolution.operator_id}</dd>
                    </div>
                    <div className="gar-meta-item">
                      <dt>Evidence reference</dt>
                      <dd className="gar-mono">
                        {detail.manual_resolution.evidence_ref}
                      </dd>
                    </div>
                    <div className="gar-meta-item">
                      <dt>Reason</dt>
                      <dd>{detail.manual_resolution.reason}</dd>
                    </div>
                    <div className="gar-meta-item">
                      <dt>Resolved at</dt>
                      <dd>{formatTimestamp(detail.manual_resolution.resolved_at)}</dd>
                    </div>
                  </dl>
                </Panel>
              ) : detail.state === "NEEDS_OPERATOR" && isOperator ? (
                <Panel
                  title="Record evidence-backed manual resolution"
                  subtitle="Immutable resolution of a NEEDS_OPERATOR action via POST /v1/actions/{action_id}/resolution."
                >
                  <form
                    className="gar-stack"
                    onSubmit={(e) => void handleManualResolution(e)}
                  >
                    <fieldset className="gar-choice-fieldset" disabled={resolving}>
                      <legend>Verified downstream outcome</legend>
                      <label className="gar-choice-option">
                        <input
                          type="radio"
                          name="manual-resolution"
                          value="EFFECT_CONFIRMED"
                          checked={resolutionChoice === "EFFECT_CONFIRMED"}
                          onChange={() => setResolutionChoice("EFFECT_CONFIRMED")}
                        />
                        <span>
                          EFFECT_CONFIRMED — downstream effect was verified present
                        </span>
                      </label>
                      <label className="gar-choice-option">
                        <input
                          type="radio"
                          name="manual-resolution"
                          value="EFFECT_ABSENT"
                          checked={resolutionChoice === "EFFECT_ABSENT"}
                          onChange={() => setResolutionChoice("EFFECT_ABSENT")}
                        />
                        <span>
                          EFFECT_ABSENT — downstream effect was verified absent
                        </span>
                      </label>
                    </fieldset>

                    <TextField
                      label="Evidence reference (min 3 chars)"
                      value={evidenceRef}
                      onChange={(e) => setEvidenceRef(e.target.value)}
                      minLength={3}
                      maxLength={200}
                      required
                      placeholder="erp-ledger-check-7712"
                    />

                    <TextField
                      label="Verification reason (min 5 chars)"
                      value={resolutionReason}
                      onChange={(e) => setResolutionReason(e.target.value)}
                      minLength={5}
                      maxLength={500}
                      required
                      placeholder="Confirmed single synthetic claim entry matching downstream idempotency key."
                    />

                    <label className="gar-choice-option">
                      <input
                        type="checkbox"
                        checked={confirmResolution}
                        onChange={(e) => setConfirmResolution(e.target.checked)}
                      />
                      <span>
                        Confirm recording immutable resolution for action{" "}
                        <strong className="gar-mono">{detail.action_id}</strong>
                      </span>
                    </label>

                    <Button
                      type="submit"
                      variant="primary"
                      disabled={
                        resolving ||
                        !resolutionChoice ||
                        !confirmResolution ||
                        evidenceRef.trim().length < 3 ||
                        resolutionReason.trim().length < 5
                      }
                    >
                      {resolving
                        ? "Recording resolution..."
                        : "Submit manual resolution"}
                    </Button>
                  </form>
                </Panel>
              ) : null}

              {resolutionSuccess ? (
                <StatusNotice
                  state="ready"
                  title={`Manual resolution saved (${resolutionSuccess.resolution_id})`}
                  message={`Outcome ${resolutionSuccess.resolution} with evidence '${resolutionSuccess.evidence_ref}'. Action is ${resolutionSuccess.action_state}; Run is ${resolutionSuccess.run_state}.`}
                />
              ) : null}

              {resolutionError ? (
                <StatusNotice
                  state="error"
                  title={`Resolution failed (${resolutionError.code})`}
                  message={resolutionError.message}
                />
              ) : null}
            </div>
          ) : null}
        </Panel>
      ) : null}
    </>
  );
}
