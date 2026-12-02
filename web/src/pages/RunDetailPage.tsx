import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type {
  ApiErrorDetail,
  AuditEventItem,
  RunDetailResponse,
} from "../api/types";
import {
  Button,
  Disclosure,
  EmptyState,
  Panel,
  RunStatusBadge,
  RunTimeline,
  StatusNotice,
  TextField,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { usePreferences } from "../state/usePreferences";
import {
  canCancelRun,
  formatTimestamp,
  getRunStateDescription,
  isRunTerminal,
  isUnknownOutcomeRun,
} from "../utils/runState";

const POLL_BACKOFF_MS: readonly number[] = [2000, 3000, 5000, 8000, 10000];
const MAX_AUTO_POLLS = 15;
const EVENT_PAGE_SIZE = 50;

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const { apiClient, activePrincipal } = useDemoIdentity();
  const {
    preferences: { autoRefreshRuns },
  } = usePreferences();
  const principalKey = activePrincipal?.principalId ?? "anon";

  const [run, setRun] = useState<RunDetailResponse | null>(null);
  const [events, setEvents] = useState<readonly AuditEventItem[]>([]);
  const [eventsTotal, setEventsTotal] = useState<number>(0);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [loadingMoreEvents, setLoadingMoreEvents] = useState<boolean>(false);

  // Bounded polling state (stops cleanly on terminal states, cap, or unmount)
  const [pollCount, setPollCount] = useState<number>(0);
  const [pollingExhausted, setPollingExhausted] = useState<boolean>(false);
  const [refreshNonce, setRefreshNonce] = useState<number>(0);

  // Cancellation state
  const [cancelReason, setCancelReason] = useState<string>("");
  const [cancelling, setCancelling] = useState<boolean>(false);
  const [cancelError, setCancelError] = useState<ApiErrorDetail | null>(null);
  const [cancelFeedback, setCancelFeedback] = useState<string | null>(null);

  const pollTimerRef = useRef<number | null>(null);

  const fetchRunAndEvents = useCallback(
    async (signal?: AbortSignal) => {
      if (!runId) {
        return;
      }
      const [runRes, evtRes] = await Promise.all([
        apiClient.getRun(runId, signal),
        apiClient.getRunEvents(runId, { limit: EVENT_PAGE_SIZE, offset: 0 }, signal),
      ]);
      if (signal?.aborted) {
        return;
      }
      if (!runRes.ok) {
        setRun(null);
        setEvents([]);
        setEventsTotal(0);
        setStatus("error");
        setError(runRes.error);
        return;
      }
      setRun(runRes.data);
      setStatus("ready");
      setError(null);
      if (evtRes.ok) {
        setEvents(evtRes.data.events);
        setEventsTotal(evtRes.data.total);
      }
    },
    [apiClient, runId],
  );

  // Reset per-run / per-persona view state cleanly on navigation or identity change
  useEffect(() => {
    if (!runId) {
      return;
    }
    const controller = new AbortController();
    void Promise.all([
      apiClient.getRun(runId, controller.signal),
      apiClient.getRunEvents(
        runId,
        { limit: EVENT_PAGE_SIZE, offset: 0 },
        controller.signal,
      ),
    ]).then(([runRes, evtRes]) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!runRes.ok) {
        setRun(null);
        setEvents([]);
        setEventsTotal(0);
        setStatus("error");
        setError(runRes.error);
        return;
      }
      setRun(runRes.data);
      setStatus("ready");
      setError(null);
      if (evtRes.ok) {
        setEvents(evtRes.data.events);
        setEventsTotal(evtRes.data.total);
      }
    });
    return () => {
      controller.abort();
    };
  }, [apiClient, runId, principalKey, refreshNonce]);

  // Bounded non-terminal polling loop
  const currentRunState = run?.state ?? null;
  useEffect(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }

    if (!autoRefreshRuns || !currentRunState || isRunTerminal(currentRunState)) {
      return;
    }
    if (pollCount >= MAX_AUTO_POLLS) {
      return;
    }

    const delayIdx = Math.min(pollCount, POLL_BACKOFF_MS.length - 1);
    const delayMs = POLL_BACKOFF_MS[delayIdx] ?? 10000;

    pollTimerRef.current = window.setTimeout(() => {
      const nextCount = pollCount + 1;
      setPollCount(nextCount);
      if (nextCount >= MAX_AUTO_POLLS) {
        setPollingExhausted(true);
      }
      setRefreshNonce((n) => n + 1);
    }, delayMs);

    return () => {
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };
  }, [autoRefreshRuns, currentRunState, pollCount]);

  const handleManualRefresh = () => {
    setPollCount(0);
    setPollingExhausted(false);
    setRefreshNonce((n) => n + 1);
  };

  const handleLoadMoreEvents = async () => {
    if (!runId || loadingMoreEvents || events.length >= eventsTotal) {
      return;
    }
    setLoadingMoreEvents(true);
    const res = await apiClient.getRunEvents(runId, {
      limit: EVENT_PAGE_SIZE,
      offset: events.length,
    });
    setLoadingMoreEvents(false);
    if (res.ok) {
      setEvents((prev) => {
        const seen = new Set(prev.map((e) => e.event_id));
        const extra = res.data.events.filter((e) => !seen.has(e.event_id));
        return [...prev, ...extra];
      });
      setEventsTotal(res.data.total);
    }
  };

  const handleCancelRun = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!run || !canCancelRun(run.state) || cancelling) {
      return;
    }
    setCancelling(true);
    setCancelError(null);
    setCancelFeedback(null);

    const trimmedReason = cancelReason.trim();
    const res = await apiClient.cancelRun(
      run.run_id,
      trimmedReason ? { reason: trimmedReason } : undefined,
    );
    setCancelling(false);

    if (!res.ok) {
      setCancelError(res.error);
      // Reload authoritative run state even on conflict so caller sees current truth.
      setRefreshNonce((n) => n + 1);
      return;
    }

    setCancelReason("");
    setCancelFeedback(
      res.data.pending_approval_invalidated
        ? `Cancelled at ${formatTimestamp(res.data.cancelled_at)}; linked pending approval invalidated.`
        : `Cancelled at ${formatTimestamp(res.data.cancelled_at)}.`,
    );
    await fetchRunAndEvents();
  };

  if (status === "loading" && run === null) {
    return (
      <>
        <div className="gar-page-header">
          <div>
            <h1>Run detail</h1>
          </div>
          <Link className="gar-btn gar-btn-secondary" to="/runs">
            Back to Runs
          </Link>
        </div>
        <StatusNotice
          state="loading"
          title={`Loading run ${runId}`}
          message="Fetching server-owned run record and redacted timeline."
        />
      </>
    );
  }

  if (status === "error" && error) {
    return (
      <>
        <div className="gar-page-header">
          <div>
            <h1>Run detail</h1>
          </div>
          <Link className="gar-btn gar-btn-secondary" to="/runs">
            Back to Runs
          </Link>
        </div>
        <StatusNotice
          state="error"
          title={`Could not load run (${error.code})`}
          message={`${error.message}${
            error.correlation_id ? ` · Correlation ID: ${error.correlation_id}` : ""
          }`}
        />
      </>
    );
  }

  if (!run) {
    return (
      <EmptyState
        title="Run not found"
        description="No run record is visible in your authorized scope."
        action={
          <Link className="gar-btn gar-btn-primary" to="/runs">
            Return to Runs
          </Link>
        }
      />
    );
  }

  const stateMeta = getRunStateDescription(run.state);
  const terminal = isRunTerminal(run.state);
  const unknownOutcome = isUnknownOutcomeRun(run.state, run.failure_code);
  const canCancel = canCancelRun(run.state);
  const outcomeUnknownActionId =
    events.find((e) => e.event_type === "ACTION_ESCALATED_NEEDS_OPERATOR")
      ?.action_id ??
    events.find((e) => e.event_type === "ACTION_EXECUTION_RECORDED")?.action_id ??
    null;

  return (
    <>
      <div className="gar-page-header">
        <div>
          <div className="gar-row">
            <h1 className="gar-mono">{run.run_id}</h1>
            <RunStatusBadge state={run.state} />
          </div>
          <p className="gar-page-intro">{stateMeta.userText}</p>
        </div>
        <div className="gar-row">
          <Button variant="secondary" onClick={handleManualRefresh}>
            Refresh run
          </Button>
          <Link className="gar-btn gar-btn-secondary" to="/runs">
            Back to Runs
          </Link>
        </div>
      </div>

      <StatusNotice
        state={stateMeta.tone}
        title={`${stateMeta.label} — Authoritative server state`}
        message={
          run.failure_code
            ? `${stateMeta.guidance} Failure code: ${run.failure_code}.`
            : run.limit_reason
              ? `${stateMeta.guidance} Limit reason: ${run.limit_reason}.`
              : stateMeta.guidance
        }
        actions={
          <>
            {run.pending_approval_id ? (
              <Link
                className="gar-btn gar-btn-primary"
                to={`/approvals/${encodeURIComponent(run.pending_approval_id)}`}
              >
                Review pending approval {run.pending_approval_id}
              </Link>
            ) : null}
            {unknownOutcome ? (
              <Link className="gar-btn gar-btn-secondary" to="/recovery">
                Open operator recovery{outcomeUnknownActionId ? ` (${outcomeUnknownActionId})` : ""}
              </Link>
            ) : null}
          </>
        }
      />

      {!terminal && !pollingExhausted ? (
        <StatusNotice
          state="loading"
          title="Monitoring active run"
          message={`Auto-refreshing with bounded backoff (attempt ${pollCount} of ${MAX_AUTO_POLLS}). Stops automatically when this run reaches a terminal state.`}
        />
      ) : null}

      {!terminal && pollingExhausted ? (
        <StatusNotice
          state="stale"
          title="Automatic polling stopped at cap"
          message="This run is still non-terminal. Refresh manually rather than resubmitting any write task."
          actions={
            <Button variant="secondary" onClick={handleManualRefresh}>
              Resume polling / refresh
            </Button>
          }
        />
      ) : null}

      {unknownOutcome ? (
        <StatusNotice
          state="degraded"
          title="Ambiguous execution outcome — automatic retry disabled"
          message="The system cannot yet confirm whether the downstream action took effect. No retry-write control is shown; reconcile first or record evidence-backed operator resolution."
        />
      ) : null}

      <div className="gar-grid">
        <Panel title="Run evidence & pinned configuration">
          <dl className="gar-meta-list">
            <div className="gar-meta-item">
              <dt>Pinned profile</dt>
              <dd>
                {run.agent_profile_id}@v{run.agent_profile_version}
              </dd>
            </div>
            <div className="gar-meta-item">
              <dt>Policy version</dt>
              <dd>{run.policy_version}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Effective model</dt>
              <dd>{run.effective_model_ref ?? "—"}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Build version</dt>
              <dd>{run.build_version}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Model turns used</dt>
              <dd>
                {run.usage.consumed_model_turns} / {run.usage.max_model_turns}
              </dd>
            </div>
            <div className="gar-meta-item">
              <dt>Action proposals used</dt>
              <dd>
                {run.usage.consumed_action_proposals} /{" "}
                {run.usage.max_action_proposals}
              </dd>
            </div>
            <div className="gar-meta-item">
              <dt>Correlation ID</dt>
              <dd className="gar-mono">{run.correlation_id}</dd>
            </div>
            <div className="gar-meta-item">
              <dt>Created / Updated / Finished</dt>
              <dd>
                {formatTimestamp(run.created_at)} ·{" "}
                {formatTimestamp(run.updated_at)} ·{" "}
                {formatTimestamp(run.finished_at)}
              </dd>
            </div>
          </dl>

          <div style={{ marginTop: "14px" }}>
            <Disclosure summary="Submitted task summary (escaped untrusted input)" defaultOpen>
              <p>{run.task_summary}</p>
            </Disclosure>
          </div>
        </Panel>

        <Panel
          title="Run controls"
          subtitle="Cancellation is permitted only before dispatch or while awaiting review."
        >
          {canCancel ? (
            <form className="gar-stack" onSubmit={(e) => void handleCancelRun(e)}>
              <TextField
                label="Cancellation reason (optional)"
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
                maxLength={256}
                placeholder="No longer needed"
                helpText="Invalidates pending approvals if this run is waiting for review."
              />
              <div>
                <Button type="submit" variant="danger" disabled={cancelling}>
                  {cancelling ? "Cancelling..." : "Cancel run"}
                </Button>
              </div>
            </form>
          ) : (
            <StatusNotice
              state="empty"
              title="Cancellation unavailable"
              message={`Runs in state ${run.state} cannot be cancelled by the client. Completed or reconciled side effects remain preserved.`}
            />
          )}

          {cancelError ? (
            <div style={{ marginTop: "12px" }}>
              <StatusNotice
                state="error"
                title={`Cancel failed (${cancelError.code})`}
                message={`${cancelError.message}${
                  cancelError.correlation_id ? ` · ${cancelError.correlation_id}` : ""
                }`}
              />
            </div>
          ) : null}

          {cancelFeedback ? (
            <div style={{ marginTop: "12px" }}>
              <StatusNotice state="ready" title="Cancellation applied" message={cancelFeedback} />
            </div>
          ) : null}
        </Panel>
      </div>

      <Panel
        title="Audit event timeline"
        subtitle="Separates run lifecycle, proposal & validation, capability & OPA policy, human approval, tool dispatch, and recovery."
      >
        <RunTimeline
          events={events}
          total={eventsTotal}
          hasMore={events.length < eventsTotal}
          loadingMore={loadingMoreEvents}
          onLoadMore={() => {
            void handleLoadMoreEvents();
          }}
        />
      </Panel>

      <p className="gar-field-help">
        State summary reflects {terminal ? "terminal" : "non-terminal"} state{" "}
        {run.state} from the FastAPI control plane, not model-generated completion
        text.
      </p>
    </>
  );
}
