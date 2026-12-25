"use client";

import type { ReactNode } from "react";

export type BannerVariant = "info" | "success" | "warning" | "error";

export interface BannerProps {
  variant?: BannerVariant;
  children: ReactNode;
  /** When provided, a dismiss control is shown. */
  onDismiss?: () => void;
  className?: string;
}

// Calm, non-alarming notices (spec §8 uses these for reconnect / consent-off /
// fallback messages). Gold is never used here — status color only.
const VARIANT_STYLE: Record<BannerVariant, string> = {
  info: "border-cobalt text-ink",
  success: "border-success text-ink",
  warning: "border-line text-ink",
  error: "border-error text-ink-strong",
};

export function Banner({
  variant = "info",
  children,
  onDismiss,
  className,
}: BannerProps) {
  // Errors assert; everything else is a polite status region.
  const role = variant === "error" ? "alert" : "status";
  return (
    <div
      role={role}
      aria-live={variant === "error" ? "assertive" : "polite"}
      className={`flex items-start justify-between gap-3 rounded-[var(--radius-sm)] border bg-surface-subtle px-3 py-2 text-sm ${VARIANT_STYLE[variant]} ${className ?? ""}`}
    >
      <div>{children}</div>
      {onDismiss ? (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss"
          className="shrink-0 rounded px-2 text-ink-muted"
        >
          ×
        </button>
      ) : null}
    </div>
  );
}
