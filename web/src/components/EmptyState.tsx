import { Inbox } from "lucide-react";
import type { ReactNode } from "react";

export interface EmptyStateProps {
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="gar-empty" role="status">
      <div className="gar-row">
        <Inbox size={20} aria-hidden="true" />
        <h3>{title}</h3>
      </div>
      <p className="gar-panel-subtitle">{description}</p>
      {action ? <div>{action}</div> : null}
    </div>
  );
}
