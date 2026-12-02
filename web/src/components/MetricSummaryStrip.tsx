import type { ReactNode } from "react";

export type MetricTone = "neutral" | "accent" | "ready" | "warn" | "error";

export interface MetricSummaryItem {
  id: string;
  label: string;
  value: string | number;
  hint?: string;
  tone?: MetricTone;
  icon?: ReactNode;
}

export function MetricSummaryStrip({
  label,
  items,
}: {
  label: string;
  items: readonly MetricSummaryItem[];
}) {
  if (items.length === 0) {
    return null;
  }

  return (
    <section aria-label={label} className="gar-stat-grid">
      {items.map((item) => (
        <div
          key={item.id}
          className={`gar-stat-card gar-stat-${item.tone ?? "neutral"}`}
        >
          <div className="gar-stat-top">
            <span className="gar-stat-label">{item.label}</span>
            {item.icon ? (
              <span className="gar-stat-icon" aria-hidden="true">
                {item.icon}
              </span>
            ) : null}
          </div>
          <div className="gar-stat-value">{item.value}</div>
          {item.hint ? <div className="gar-stat-hint">{item.hint}</div> : null}
        </div>
      ))}
    </section>
  );
}
