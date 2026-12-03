import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type {
  ApiErrorDetail,
  ApprovalDecisionResponse,
  ApprovalSummaryItem,
  AuditEventItem,
  RunDetailResponse,
} from "../api/types";
import {
  ApprovalReview,
  Button,
  EmptyState,
  Panel,
  RunStatusBadge,
  RunTimeline,
  StatusNotice,
  TextField,
} from "../components";
import { useDemoIdentity } from "../state/useDemoIdentity";
import { getApprovalStateDescription } from "../utils/approvalState";
import { getRunStateDescription } from "../utils/runState";

type HumanChoice = "APPROVE" | "REJECT" | "";

export function ApprovalDetailPage() {
  const { approvalId = "" } = useParams();
  const { apiClient, activePrincipal } = useDemoIdentity();
  const principalKey = activePrincipal?.principalId ?? "anon";

  const [approval, setApproval] = useState<ApprovalSummaryItem | null>(null);
  const [linkedRun, setLinkedRun] = useState<RunDetailResponse | null>(null);
  const [linkedEvents, setLinkedEvents] = useState<readonly AuditEventItem[]>([]);
  const [linkedEventsTotal, setLinkedEventsTotal] = useState<number>(0);
  const [runAccessRestricted, setRunAccessRestricted] = useState<boolean>(false);

  const [loadStatus, setLoadStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [loadError, setLoadError] = useState<ApiErrorDetail | null>(null);
  const [refreshNonce, setRefreshNonce] = useState<number>(0);

  // Neutral human decision state: deliberately starts unselected ("")
  const [choice, setChoice] = useState<HumanChoice>("");
  const [comment, setComment] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [decisionOutcome, setDecisionOutcome] =
    useState<ApprovalDecisionResponse | null>(null);
  const [decisionError, setDecisionError] = useState<ApiErrorDetail | null>(null);

  const reloadApprovalAndRun = useCallback(
    async (signal?: AbortSignal) => {
      if (!approvalId) {
        return;
      }
      const aprRes = await apiClient.getApproval(approvalId, signal);
      if (signal?.aborted) {
        return;
      }
      if (!aprRes.ok) {
        setApproval(null);
        setLinkedRun(null);
        setLinkedEvents([]);
        setLinkedEventsTotal(0);
        setLoadStatus("error");
        setLoadError(aprRes.error);
        return;
      }

      setApproval(aprRes.data);
      setLoadStatus("ready");
      setLoadError(null);

      // Supplemental linked run context: approver-only non-owner callers (e.g. mgr_901) are scoped out;
      // skip guaranteed-403 fetches while keeping server RBAC authoritative.
      const canReadLinkedRun =
        Boolean(activePrincipal?.roles.includes("operator")) ||
        activePrincipal?.principalId === aprRes.data.requester_principal_id;
      if (!canReadLinkedRun) {
        setLinkedRun(null);
        setLinkedEvents([]);
        setLinkedEventsTotal(0);
        setRunAccessRestricted(true);
        return;
      }

      const [runRes, evtRes] = await Promise.all([
        apiClient.getRun(aprRes.data.run_id, signal),
        apiClient.getRunEvents(aprRes.data.run_id, { limit: 50, offset: 0 }, signal),
      ]);
      if (signal?.aborted) {
        return;
      }
      if (runRes.ok) {
        setLinkedRun(runRes.data);
        setRunAccessRestricted(false);
      } else {
        setLinkedRun(null);
        setRunAccessRestricted(runRes.status === 403);
      }
      if (evtRes.ok) {
        setLinkedEvents(evtRes.data.events);
        setLinkedEventsTotal(evtRes.data.total);
      } else {
        setLinkedEvents([]);
        setLinkedEventsTotal(0);
      }
    },
    [activePrincipal, apiClient, approvalId],
  );

  useEffect(() => {
    if (!approvalId) {
      return;
    }
    const controller = new AbortController();
    void apiClient.getApproval(approvalId, controller.signal).then(async (aprRes) => {
      if (controller.signal.aborted) {
        return;
      }
      if (!aprRes.ok) {
        setApproval(null);
        setLinkedRun(null);
        setLinkedEvents([]);
        setLinkedEventsTotal(0);
        setLoadStatus("error");
        setLoadError(aprRes.error);
        return;
      }
      setApproval(aprRes.data);
      setLoadStatus("ready");
      setLoadError(null);

      const canReadLinkedRun =
        Boolean(activePrincipal?.roles.includes("operator")) ||
        activePrincipal?.principalId === aprRes.data.requester_principal_id;
      if (!canReadLinkedRun) {
        setLinkedRun(null);
        setLinkedEvents([]);
        setLinkedEventsTotal(0);
        setRunAccessRestricted(true);
        return;
      }

      const [runRes, evtRes] = await Promise.all([
        apiClient.getRun(aprRes.data.run_id, controller.signal),
        apiClient.getRunEvents(
          aprRes.data.run_id,
          { limit: 50, offset: 0 },
          controller.signal,
        ),
      ]);
      if (controller.signal.aborted) {
        return;
      }
      if (runRes.ok) {
        setLinkedRun(runRes.data);
        setRunAccessRestricted(false);
      } else {
        setLinkedRun(null);
        setRunAccessRestricted(runRes.status === 403);
      }
      if (evtRes.ok) {
        setLinkedEvents(evtRes.data.events);
        setLinkedEventsTotal(evtRes.data.total);
      } else {
        setLinkedEvents([]);
        setLinkedEventsTotal(0);
      }
    });
    return () => controller.abort();
  }, [activePrincipal, apiClient, approvalId, principalKey, refreshNonce]);

  const handleDecisionSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!approval || !choice || submitting) {
      return;
    }
    setSubmitting(true);
    setDecisionError(null);
    setDecisionOutcome(null);

    const cleanComment = comment.trim();
    const res = await apiClient.decideApproval(approval.approval_id, {
      decision: choice,
      ...(cleanComment ? { comment: cleanComment } : {}),
    });

    // Always reload authoritative approval, run, and timeline views after any outcome or timeout.
    await reloadApprovalAndRun();
    setSubmitting(false);

    if (!res.ok) {
      setDecisionError(res.error);
      return;
    }

    setDecisionOutcome(res.data);
    setChoice("");
    setComment("");
  };

  if (loadStatus === "loading" && !approval) {
    return (
      <>
        <div className="gar-page-header">
          <h1>Approval review</h1>
          <Link className="gar-btn gar-btn-secondary" to="/approvals">
            Back to Approvals
          </Link>
        </div>
        <StatusNotice
          state="loading"
          title={`Loading approval ${approvalId}`}
          message="Fetching normalized action, digest, and expiry from FastAPI."
        />
      </>
    );
  }

  if (loadStatus === "error" && loadError) {
    return (
      <>
        <div className="gar-page-header">
          <h1>Approval review</h1>
          <Link className="gar-btn gar-btn-secondary" to="/approvals">
            Back to Approvals
          </Link>
        </div>
        <StatusNotice
          state="error"
          title={`Could not load approval (${loadError.code})`}
          message={`${loadError.message}${
            loadError.correlation_id ? ` · Correlation ID: ${loadError.correlation_id}` : ""
          }`}
        />
      </>
    );
  }

  if (!approval) {
    return (
      <EmptyState
        title="Approval not found"
        description="No approval matching this identifier is visible in your scope."
        action={
          <Link className="gar-btn gar-btn-primary" to="/approvals">
            Return to Approvals
          </Link>
        }
      />
    );
  }

  const approvalMeta = getApprovalStateDescription(approval.status);
  const canInspectApproverRole = activePrincipal?.roles.includes("approver") ?? true;
  const isSelfApproval =
    activePrincipal !== null &&
    approval.requester_principal_id === activePrincipal.principalId;
  const isPending = approval.status === "PENDING";
  const showDecisionControls =
    canInspectApproverRole && isPending && !isSelfApproval;

  return (
    <>
      <div className="gar-page-header">
        <div>
          <h1 className="gar-mono">{approval.approval_id}</h1>
          <p className="gar-page-intro">{approvalMeta.userText}</p>
        </div>
        <div className="gar-row">
          <Button
            variant="secondary"
            onClick={() => {
              setLoadStatus("loading");
              setRefreshNonce((n) => n + 1);
            }}
          >
            Refresh review
          </Button>
          <Link className="gar-btn gar-btn-secondary" to="/approvals">
            Back to Approvals
          </Link>
        </div>
      </div>

      {decisionOutcome ? (
        <StatusNotice
          state={
            decisionOutcome.approval_state === "REJECTED"
              ? "stale"
              : decisionOutcome.action_state === "SUCCEEDED"
                ? "ready"
                : "stale"
          }
          title={
            decisionOutcome.replayed
              ? `Decision recorded (${decisionOutcome.approval_state}, replayed)`
              : `Decision recorded (${decisionOutcome.approval_state})`
          }
          message={
            decisionOutcome.action_state === "SUCCEEDED"
              ? `Backend confirmed action state ${decisionOutcome.action_state} on run ${decisionOutcome.run_id}.`
              : `Decision recorded (${decisionOutcome.approval_state}); current backend action state is ${decisionOutcome.action_state}. Check run status to confirm execution completion.`
          }
        />
      ) : null}

      {decisionError ? (
        <StatusNotice
          state="error"
          title={`Decision could not be applied (${decisionError.code})`}
          message={`${decisionError.message}${
            decisionError.correlation_id
              ? ` · Correlation ID: ${decisionError.correlation_id}`
              : ""
          }. Approval and run views were refreshed above before next steps.`}
        />
      ) : null}

      <ApprovalReview
        approval={approval}
        secondaryTaskSummary={linkedRun?.task_summary ?? null}
      />

      <Panel
        title="Human approval decision"
        subtitle="Submit a single backend decision. Never preselected; the browser never dispatches tools."
      >
        {!canInspectApproverRole ? (
          <StatusNotice
            state="degraded"
            title="Decision controls hidden for non-approver persona"
            message="Switch to an approver or operator persona to submit decisions. The backend also blocks unauthorized decision requests with FORBIDDEN."
          />
        ) : isSelfApproval ? (
          <StatusNotice
            state="degraded"
            title="Self-approval is forbidden"
            message="The active persona is the requester who created this action. A distinct approver must review and decide it."
          />
        ) : !isPending ? (
          <StatusNotice
            state={approvalMeta.tone}
            title={`Approval is ${approval.status}`}
            message={`${approvalMeta.userText} Conflicting or repeated decisions cannot alter a finalized approval.`}
          />
        ) : showDecisionControls ? (
          <form
            className="gar-stack"
            onSubmit={(e) => void handleDecisionSubmit(e)}
          >
            <fieldset className="gar-choice-fieldset" disabled={submitting}>
              <legend>Select human decision</legend>

              <label className="gar-choice-option">
                <input
                  type="radio"
                  name="approval-decision"
                  value="APPROVE"
                  checked={choice === "APPROVE"}
                  onChange={() => setChoice("APPROVE")}
                />
                <span>
                  Approve exact normalized action (triggers backend policy &amp;
                  digest revalidation)
                </span>
              </label>

              <label className="gar-choice-option">
                <input
                  type="radio"
                  name="approval-decision"
                  value="REJECT"
                  checked={choice === "REJECT"}
                  onChange={() => setChoice("REJECT")}
                />
                <span>Reject proposed action (cancels execution permanently)</span>
              </label>
            </fieldset>

            <TextField
              label="Decision comment (optional)"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              maxLength={500}
              disabled={submitting}
              placeholder="Verified synthetic receipt reference and policy boundary"
            />

            <div className="gar-row">
              <Button
                type="submit"
                variant="secondary"
                disabled={!choice || submitting}
                disabledReason="Select Approve or Reject before submitting."
              >
                {submitting ? "Recording decision..." : "Submit decision"}
              </Button>
            </div>
          </form>
        ) : null}
      </Panel>

      {linkedRun ? (
        <Panel
          title="Linked run status & timeline"
          actions={
            <div className="gar-row">
              <RunStatusBadge state={linkedRun.state} />
              <Link to={`/runs/${encodeURIComponent(linkedRun.run_id)}`}>
                Open run workspace
              </Link>
            </div>
          }
        >
          <div className="gar-stack">
            <p className="gar-panel-subtitle">
              {getRunStateDescription(linkedRun.state).userText}
            </p>
            <RunTimeline
              events={linkedEvents}
              total={linkedEventsTotal}
              hasMore={false}
            />
          </div>
        </Panel>
      ) : runAccessRestricted ? (
        <Panel title="Linked run reference">
          <p className="gar-panel-subtitle">
            Run <span className="gar-mono">{approval.run_id}</span> timeline is
            scoped to the run owner or an operator. Normalized action evidence above
            contains all required approval fields.
          </p>
        </Panel>
      ) : null}
    </>
  );
}
