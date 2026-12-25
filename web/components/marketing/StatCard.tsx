/**
 * StatCard (spec §4.6) — a landing stat with a 2px top rule.
 *
 * Default: white background, 40px navy number, bold label, muted sub, cobalt
 * top rule. The "Prepare first" variant is a full gold card (the one gap
 * marker, Constitution §8) with no number — title + sub only.
 */
export interface StatCardProps {
  /** Big number (e.g. "2", "₹299"). Omit for the accent/gap variant. */
  value?: string;
  /** Bold label under the number (e.g. "you can prove"). */
  label: string;
  /** Muted supporting line (e.g. "RAG pipelines, Python"). */
  sub?: string;
  /** `rule` = top-rule stat; `accent` = full gold gap card ("Prepare first"). */
  variant?: "rule" | "accent";
  className?: string;
}

export function StatCard({
  value,
  label,
  sub,
  variant = "rule",
  className,
}: StatCardProps) {
  if (variant === "accent") {
    return (
      <div
        className={`flex flex-col gap-2 rounded-card bg-surface-accent p-5 text-on-accent ${className ?? ""}`.trim()}
      >
        <span className="font-display text-xl font-extrabold leading-tight">
          {label}
        </span>
        {sub ? <span className="text-sm font-medium leading-snug">{sub}</span> : null}
      </div>
    );
  }

  return (
    <div
      className={`flex flex-col gap-1 border-t-2 border-cobalt pt-4 ${className ?? ""}`.trim()}
    >
      {value ? (
        <span className="font-display text-[40px] font-extrabold leading-none text-ink-strong">
          {value}
        </span>
      ) : null}
      <span className="text-sm font-semibold text-ink">{label}</span>
      {sub ? <span className="text-[13px] text-ink-muted">{sub}</span> : null}
    </div>
  );
}
