import { Link } from "react-router-dom";
import type { AuditEventItem } from "../api/types";
import {
  classifyAuditEventStage,
  formatSafeValue,
  formatTimestamp,
} from "../utils/runState";
import { EmptyState } from "./EmptyState";

export interface RunTimelineProps {
  events: readonly AuditEventItem[];
  total: number;
  hasMore: boolean;
  loadingMore?: boolean;
  onLoadMore?: () => void;
}

export function RunTimeline({
  events,
  total,
  hasMore,
  loadingMore = false,
  onLoadMore,
}: RunTimelineProps) {
  if (events.length === 0) {
    return (
      <EmptyState
        title="No audit events recorded yet"
        description="The backend has not returned any audit events for this run."
      />
    );
  }

  return (
    <div className="gar-stack">
      <p className="gar-field-help">
        Showing {events.length} of {total} server-redacted events (ordered oldest
        to newest).
      </p>
      <ol className="gar-timeline">
        {events.map((evt) => {
          const stageInfo = classifyAuditEventStage(evt.event_type);
          const detailEntries = Object.entries(evt.details);
          const rawApprovalId = evt.details.approval_id;
          const approvalId =
            typeof rawApprovalId === "string" ? rawApprovalId : null;

          return (
            <li key={evt.event_id} className="gar-timeline-item">
              <div className="gar-timeline-header">
                <div className="gar-row">
                  <span className="gar-stage-pill">{stageInfo.stage}</span>
                  <strong>{evt.event_type}</strong>
                </div>
                <time className="gar-field-help" dateTime={evt.timestamp}>
                  {formatTimestamp(evt.timestamp)}
                </time>
              </div>

              <p className="gar-panel-subtitle">{stageInfo.summary}</p>

              <dl className="gar-meta-list gar-timeline-meta">
                <div className="gar-meta-item">
                  <dt>Actor</dt>
                  <dd>
                    {evt.actor_type}: {evt.actor_id}
                  </dd>
                </div>
                <div className="gar-meta-item">
                  <dt>Correlation ID</dt>
                  <dd>{evt.correlation_id}</dd>
                </div>
                {evt.registry_version !== null ? (
                  <div className="gar-meta-item">
                    <dt>Profile version</dt>
                    <dd>v{evt.registry_version}</dd>
                  </div>
                ) : null}
                {evt.policy_version ? (
                  <div className="gar-meta-item">
                    <dt>Policy version</dt>
                    <dd>{evt.policy_version}</dd>
                  </div>
                ) : null}
                <div className="gar-meta-item">
                  <dt>Build</dt>
                  <dd>{evt.build_version}</dd>
                </div>
                {evt.action_id ? (
                  <div className="gar-meta-item">
                    <dt>Action ID</dt>
                    <dd>{evt.action_id}</dd>
                  </div>
                ) : null}
              </dl>

              {approvalId ? (
                <div className="gar-row">
                  <Link to={`/approvals/${encodeURIComponent(approvalId)}`}>
                    Inspect approval {approvalId}
                  </Link>
                </div>
              ) : null}

              {detailEntries.length > 0 ? (
                <div className="gar-detail-grid">
                  {detailEntries.map(([key, val]) => (
                    <div key={key} className="gar-detail-chip">
                      <span className="gar-detail-key">{key}:</span>{" "}
                      <span>{formatSafeValue(val)}</span>
                    </div>
                  ))}
                </div>
              ) : null}
            </li>
          );
        })}
      </ol>

      {hasMore && onLoadMore ? (
        <div>
          <button
            type="button"
            className="gar-btn gar-btn-secondary"
            disabled={loadingMore}
            onClick={onLoadMore}
          >
            {loadingMore ? "Loading older events..." : "Load more events"}
          </button>
        </div>
      ) : null}
    </div>
  );
}
