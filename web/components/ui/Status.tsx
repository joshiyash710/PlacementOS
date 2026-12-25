/**
 * StatusSquare + StatusLabel (spec §4.4) — the evidence-state marker reused in
 * the job-scan evidence list, Career-GPS stations and mobile.
 *
 * States (status accents, spec §1):
 *  - demonstrated      cobalt filled, white check
 *  - claimed           white, cobalt border, minus
 *  - needs-improvement gold filled, navy warn (gap/attention, §8)
 *  - no-evidence       gold filled, navy warn (gap/attention, §8)
 *  - unknown           muted outline, no glyph
 *
 * The square is a 16px rounded tile; the glyph is decorative (the StatusLabel
 * text carries the meaning for assistive tech).
 */
export type EvidenceStatus =
  | "demonstrated"
  | "claimed"
  | "needs-improvement"
  | "no-evidence"
  | "unknown";

interface StatusSpec {
  square: string;
  glyph: string;
  glyphColor: string;
  label: string;
  labelColor: string;
}

const STATUS: Record<EvidenceStatus, StatusSpec> = {
  demonstrated: {
    square: "bg-cobalt",
    glyph: "M4 8.5l2.5 2.5L12 5",
    glyphColor: "#ffffff",
    label: "Demonstrated",
    labelColor: "text-cobalt",
  },
  claimed: {
    square: "bg-white border border-cobalt",
    glyph: "M4 8h8",
    glyphColor: "#1b37e0",
    label: "Claimed",
    labelColor: "text-ink",
  },
  "needs-improvement": {
    square: "bg-gold",
    glyph: "M8 4.5v4M8 11h.01",
    glyphColor: "#0a1a66",
    label: "Needs improvement",
    labelColor: "text-ink-strong",
  },
  "no-evidence": {
    square: "bg-gold",
    glyph: "M8 4.5v4M8 11h.01",
    glyphColor: "#0a1a66",
    label: "No evidence",
    labelColor: "text-ink-strong",
  },
  unknown: {
    square: "bg-transparent border border-line-strong",
    glyph: "",
    glyphColor: "transparent",
    label: "Unknown",
    labelColor: "text-ink-muted",
  },
};

export function StatusSquare({
  status,
  className,
}: {
  status: EvidenceStatus;
  className?: string;
}) {
  const s = STATUS[status];
  return (
    <span
      aria-hidden="true"
      className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] ${s.square} ${className ?? ""}`.trim()}
    >
      {s.glyph ? (
        <svg viewBox="0 0 16 16" className="h-3 w-3" fill="none">
          <path
            d={s.glyph}
            stroke={s.glyphColor}
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      ) : null}
    </span>
  );
}

/** The text that carries the meaning (color-coded, but legible without color). */
export function StatusLabel({
  status,
  className,
}: {
  status: EvidenceStatus;
  className?: string;
}) {
  const s = STATUS[status];
  return (
    <span className={`text-[13px] font-semibold ${s.labelColor} ${className ?? ""}`.trim()}>
      {s.label}
    </span>
  );
}

/** Square + label as one inline unit (the common composition). */
export function StatusTag({
  status,
  className,
}: {
  status: EvidenceStatus;
  className?: string;
}) {
  return (
    <span className={`inline-flex items-center gap-2 ${className ?? ""}`.trim()}>
      <StatusSquare status={status} />
      <StatusLabel status={status} />
    </span>
  );
}

export const STATUS_LABEL: Record<EvidenceStatus, string> = {
  demonstrated: STATUS.demonstrated.label,
  claimed: STATUS.claimed.label,
  "needs-improvement": STATUS["needs-improvement"].label,
  "no-evidence": STATUS["no-evidence"].label,
  unknown: STATUS.unknown.label,
};
