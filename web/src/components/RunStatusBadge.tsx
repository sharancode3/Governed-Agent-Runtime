import {
  AlertCircle,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  ShieldOff,
  StopCircle,
} from "lucide-react";
import { getRunStateDescription } from "../utils/runState";

function renderRunIcon(state: string) {
  switch (state) {
    case "SUCCEEDED":
      return <CheckCircle2 size={15} aria-hidden="true" />;
    case "RECEIVED":
    case "RUNNING":
      return <Loader2 size={15} aria-hidden="true" />;
    case "WAITING_FOR_APPROVAL":
      return <Clock size={15} aria-hidden="true" />;
    case "NEEDS_RECONCILIATION":
    case "NEEDS_OPERATOR":
      return <AlertTriangle size={15} aria-hidden="true" />;
    case "DENIED":
      return <ShieldOff size={15} aria-hidden="true" />;
    case "FAILED":
      return <AlertCircle size={15} aria-hidden="true" />;
    case "CANCELLED":
      return <Ban size={15} aria-hidden="true" />;
    case "LIMIT_REACHED":
      return <StopCircle size={15} aria-hidden="true" />;
    default:
      return <HelpCircle size={15} aria-hidden="true" />;
  }
}

export function RunStatusBadge({ state }: { state: string }) {
  const meta = getRunStateDescription(state);
  return (
    <span className={`gar-status-badge gar-status-${meta.tone}`}>
      {renderRunIcon(state)}
      <span>{meta.label}</span>
    </span>
  );
}
