import { AlertCircle, CheckCircle2, Clock, ShieldOff } from "lucide-react";
import { Link } from "react-router-dom";
import type { ApprovalSummaryItem } from "../api/types";
import {
  formatMinorCurrencyHint,
  getApprovalStateDescription,
  isApprovalPastExpiry,
} from "../utils/approvalState";
import { formatSafeValue, formatTimestamp } from "../utils/runState";
import { Disclosure } from "./Disclosure";
import { Panel } from "./Panel";
import { StatusNotice } from "./StatusNotice";

export interface ApprovalReviewProps {
  approval: ApprovalSummaryItem;
  secondaryTaskSummary?: string | null;
}

function renderApprovalIcon(status: string) {
  switch (status) {
    case "APPROVED":
      return <CheckCircle2 size={15} aria-hidden="true" />;
    case "PENDING":
      return <Clock size={15} aria-hidden="true" />;
    case "REJECTED":
      return <ShieldOff size={15} aria-hidden="true" />;
    default:
      return <AlertCircle size={15} aria-hidden="true" />;
  }
}

export function ApprovalReview({
  approval,
  secondaryTaskSummary = null,
}: ApprovalReviewProps) {
  const meta = getApprovalStateDescription(approval.status);
  const pastExpiry =
    approval.status === "PENDING" && isApprovalPastExpiry(approval.expires_at);
  const targetEntries = Object.entries(approval.target);
  const argEntries = Object.entries(approval.arguments);
  const currencyHint = formatMinorCurrencyHint(approval.arguments);

  return (
    <Panel
      title="Exact action normalized by backend"
      subtitle="Approve or reject applies strictly to these server-validated parameters and digest, never model prose."
      actions={
        <span className={`gar-status-badge gar-status-${meta.tone}`}>
          {renderApprovalIcon(approval.status)}
          <span>{meta.label}</span>
        </span>
      }
    >
      <div className="gar-stack">
        {pastExpiry ? (
          <StatusNotice
            state="degraded"
            title="Approval expiry timestamp has passed"
            message="Attempting to approve this expired request will be rejected by the backend as APPROVAL_EXPIRED."
          />
        ) : null}

        <dl className="gar-meta-list">
          <div className="gar-meta-item">
            <dt>Tool / operation</dt>
            <dd className="gar-mono">{approval.tool}</dd>
          </div>
          <div className="gar-meta-item">
            <dt>Requester</dt>
            <dd>{approval.requester_principal_id}</dd>
          </div>
          <div className="gar-meta-item">
            <dt>Agent profile</dt>
            <dd>
              {approval.agent_profile_id}@v{approval.agent_profile_version}
            </dd>
          </div>
          <div className="gar-meta-item">
            <dt>Policy & reason</dt>
            <dd>
              {approval.policy_version} · {approval.reason_code ?? "—"}
            </dd>
          </div>
          <div className="gar-meta-item">
            <dt>Resource version</dt>
            <dd>{approval.resource_version ?? "—"}</dd>
          </div>
          <div className="gar-meta-item">
            <dt>Run / Action IDs</dt>
            <dd className="gar-mono">
              <Link to={`/runs/${encodeURIComponent(approval.run_id)}`}>
                {approval.run_id}
              </Link>{" "}
              · {approval.action_id}
            </dd>
          </div>
          <div className="gar-meta-item">
            <dt>Created / Expires</dt>
            <dd>
              {formatTimestamp(approval.created_at)} →{" "}
              {formatTimestamp(approval.expires_at)}
            </dd>
          </div>
          <div className="gar-meta-item">
            <dt>Action digest (SHA-256)</dt>
            <dd className="gar-mono">{approval.action_digest}</dd>
          </div>
          {approval.decided_at ? (
            <div className="gar-meta-item">
              <dt>Decided by / at</dt>
              <dd>
                {approval.approver_id ?? "—"} at {formatTimestamp(approval.decided_at)}
              </dd>
            </div>
          ) : null}
          {approval.decision_comment ? (
            <div className="gar-meta-item">
              <dt>Recorded comment</dt>
              <dd>{approval.decision_comment}</dd>
            </div>
          ) : null}
        </dl>

        <div className="gar-grid">
          <div className="gar-subcard">
            <h3>Normalized target</h3>
            {targetEntries.length === 0 ? (
              <p className="gar-field-help">No target attributes.</p>
            ) : (
              <dl className="gar-kv-list">
                {targetEntries.map(([key, val]) => (
                  <div key={key} className="gar-kv-row">
                    <dt>{key}</dt>
                    <dd className="gar-mono">{formatSafeValue(val)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>

          <div className="gar-subcard">
            <h3>Material arguments</h3>
            {currencyHint ? (
              <p className="gar-field-help">Computed display: {currencyHint}</p>
            ) : null}
            {argEntries.length === 0 ? (
              <p className="gar-field-help">No argument attributes.</p>
            ) : (
              <dl className="gar-kv-list">
                {argEntries.map(([key, val]) => (
                  <div key={key} className="gar-kv-row">
                    <dt>{key}</dt>
                    <dd className="gar-mono">{formatSafeValue(val)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        </div>

        <Disclosure summary="Secondary request summary (untrusted, non-authoritative)">
          <p>
            {secondaryTaskSummary
              ? `Submitted task summary: "${secondaryTaskSummary}". `
              : "Run narrative is only displayed when permitted for your role. "}
            Human approval authorizes only the normalized tool, target,
            material arguments, and digest shown above—never model claims or
            prompt text.
          </p>
        </Disclosure>
      </div>
    </Panel>
  );
}
