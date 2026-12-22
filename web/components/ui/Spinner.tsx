import type { CSSProperties } from "react";

export interface SpinnerProps {
  /** Accessible status text announced to screen readers. */
  label?: string;
  className?: string;
}

/**
 * Loading indicator: three Cobalt dots that pulse. Under
 * prefers-reduced-motion the global rule in tokens.css freezes the animation,
 * leaving a static "···" (spec §8.2). role=status keeps it announced.
 */
export function Spinner({ label = "Loading…", className }: SpinnerProps) {
  return (
    <span
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-1 ${className ?? ""}`}
    >
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          aria-hidden="true"
          className="h-2 w-2 rounded-full bg-cobalt animate-pulse"
          style={{ animationDelay: `${i * 160}ms` } as CSSProperties}
        />
      ))}
      <span className="sr-only">{label}</span>
    </span>
  );
}
