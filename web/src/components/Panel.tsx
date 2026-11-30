import type { ReactNode } from "react";

export interface PanelProps {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function Panel({
  title,
  subtitle,
  actions,
  className = "",
  children,
}: PanelProps) {
  return (
    <section className={`gar-panel ${className}`.trim()}>
      {title || subtitle || actions ? (
        <div className="gar-panel-header">
          <div>
            {title ? <h2>{title}</h2> : null}
            {subtitle ? <p className="gar-panel-subtitle">{subtitle}</p> : null}
          </div>
          {actions ? <div className="gar-row">{actions}</div> : null}
        </div>
      ) : null}
      {children}
    </section>
  );
}
