"use client";

export interface ErrorCardProps {
  title: string;
  /** Human-readable explanation of what failed. */
  message?: string;
  /**
   * Source/provenance label (Rule 2), e.g. the model that failed:
   * "Source: planner model". Rendered as muted text.
   */
  source?: string;
  /** Retry handler; when provided a retry button is shown. */
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

/**
 * Error panel used by every screen's error state (FR-J9 / spec §8).
 * role=alert so screen readers announce it; retry is optional.
 */
export function ErrorCard({
  title,
  message,
  source,
  onRetry,
  retryLabel = "Try again",
  className,
}: ErrorCardProps) {
  return (
    <div
      role="alert"
      className={`flex flex-col gap-2 rounded-[var(--radius)] border border-error bg-surface-subtle px-4 py-4 ${className ?? ""}`}
    >
      <p className="font-display text-base text-error">{title}</p>
      {message ? <p className="text-sm text-ink">{message}</p> : null}
      {source ? <p className="text-xs text-ink-muted">{source}</p> : null}
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-1 self-start rounded-[var(--radius-sm)] bg-cobalt px-3 py-2 text-sm text-on-brand"
        >
          {retryLabel}
        </button>
      ) : null}
    </div>
  );
}
