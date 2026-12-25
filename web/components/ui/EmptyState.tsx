import type { ReactNode } from "react";

export interface EmptyStateProps {
  title: string;
  /** Supporting line explaining why it's empty / what to do next. */
  description?: string;
  /** Optional pre-built action (e.g. a client button) rendered below. */
  action?: ReactNode;
  className?: string;
}

/**
 * Neutral empty state for panels with no content yet. Honest, never a
 * fabricated placeholder (Rule 1). 390px-safe single column.
 */
export function EmptyState({
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={`flex flex-col items-center gap-2 rounded-[var(--radius)] bg-surface-subtle px-4 py-6 text-center ${className ?? ""}`}
    >
      <p className="font-display text-base text-ink-strong">{title}</p>
      {description ? (
        <p className="text-sm text-ink-muted">{description}</p>
      ) : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
