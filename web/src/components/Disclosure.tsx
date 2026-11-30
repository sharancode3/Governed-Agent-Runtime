import type { ReactNode } from "react";

export interface DisclosureProps {
  summary: string;
  defaultOpen?: boolean;
  children: ReactNode;
}

export function Disclosure({
  summary,
  defaultOpen = false,
  children,
}: DisclosureProps) {
  return (
    <details className="gar-disclosure" open={defaultOpen}>
      <summary>{summary}</summary>
      <div className="gar-disclosure-body">{children}</div>
    </details>
  );
}
