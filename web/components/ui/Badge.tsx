import type { ReactNode } from "react";

/**
 * Badge — advice pills (spec §4.3). Radius 6px, 13px / weight 600, px-3 py-1.
 *
 * Tones:
 *  - `apply-now`  cobalt fill / white text ("Apply now")
 *  - `prepare`    gold fill / navy text ("Prepare first" — gap/attention, §8)
 *  - `stretch`    outline cobalt ("Stretch")
 *  - `plain`      muted text only ("Eligible" / "Uncertain")
 *
 * Gold tone is reserved for the gap signal only.
 */
export type BadgeTone = "apply-now" | "prepare" | "stretch" | "plain";

const TONE: Record<BadgeTone, string> = {
  "apply-now": "bg-cobalt text-on-brand",
  prepare: "bg-gold text-on-accent",
  stretch: "border border-cobalt text-cobalt",
  plain: "text-ink-muted",
};

export interface BadgeProps {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}

export function Badge({ tone = "plain", children, className }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-[6px] px-3 py-1 text-[13px] font-semibold leading-none ${TONE[tone]} ${className ?? ""}`.trim()}
    >
      {children}
    </span>
  );
}
