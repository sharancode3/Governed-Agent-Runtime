import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Inbox,
  Loader2,
} from "lucide-react";
import type { ReactNode } from "react";

export type UiResourceState =
  | "loading"
  | "empty"
  | "ready"
  | "stale"
  | "degraded"
  | "error";

export interface StatusNoticeProps {
  state: UiResourceState;
  title?: string;
  message?: string;
  actions?: ReactNode;
}

const DEFAULT_TITLES: Record<UiResourceState, string> = {
  loading: "Loading backend state",
  empty: "No records in scope",
  ready: "Backend status ready",
  stale: "Displayed state may be stale",
  degraded: "Dependency readiness degraded",
  error: "Request could not be completed",
};

const DEFAULT_MESSAGES: Record<UiResourceState, string> = {
  loading: "Fetching server-owned records from the control plane.",
  empty: "The server returned zero authorized records for the active scope.",
  ready: "State synchronized with FastAPI control plane responses.",
  stale: "Refresh this view to verify the latest server-side state.",
  degraded: "One or more backend dependencies reported unavailable readiness.",
  error: "Inspect the returned backend error code and correlation ID.",
};

function renderStateIcon(state: UiResourceState) {
  switch (state) {
    case "loading":
      return <Loader2 size={18} aria-hidden="true" className="gar-notice-icon" />;
    case "empty":
      return <Inbox size={18} aria-hidden="true" className="gar-notice-icon" />;
    case "ready":
      return <CheckCircle2 size={18} aria-hidden="true" className="gar-notice-icon" />;
    case "stale":
      return <Clock size={18} aria-hidden="true" className="gar-notice-icon" />;
    case "degraded":
      return <AlertTriangle size={18} aria-hidden="true" className="gar-notice-icon" />;
    case "error":
      return <AlertCircle size={18} aria-hidden="true" className="gar-notice-icon" />;
  }
}

export function StatusNotice({ state, title, message, actions }: StatusNoticeProps) {
  const isUrgent = state === "error" || state === "degraded";
  const resolvedTitle = title ?? DEFAULT_TITLES[state];
  const resolvedMessage = message ?? DEFAULT_MESSAGES[state];

  return (
    <div
      className={`gar-notice gar-notice-${state}`}
      role={isUrgent ? "alert" : "status"}
    >
      {renderStateIcon(state)}
      <div className="gar-notice-content">
        <span className="gar-notice-title">{resolvedTitle}</span>
        <span>{resolvedMessage}</span>
        {actions ? <div className="gar-row">{actions}</div> : null}
      </div>
    </div>
  );
}
