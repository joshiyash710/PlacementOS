import { StatusSquare, StatusLabel, type EvidenceStatus } from "./Status";

/**
 * EvidenceRow (spec §4.5) — one skill's evidence line in the job-scan evidence
 * list (PDF p7). A status marker, the skill (bold navy), a muted source line and
 * a right-aligned status label, with a divider below.
 *
 * The status marker reuses {@link StatusSquare}: a cobalt ✓ for Demonstrated, a
 * cobalt-outlined − for Claimed, a gold ⚠ for Needs-improvement / No-evidence
 * (Constitution §8 — gold is reserved for gaps/attention). The glyph is
 * decorative (`aria-hidden`); the meaning is carried in text — the skill name,
 * the source (Rule 2: always show the source), and the {@link StatusLabel}.
 */
export interface EvidenceRowProps {
  /** The requirement / skill, e.g. "RAG pipelines". */
  skill: string;
  /** Where the verdict comes from, e.g. "Project and mock interview" (Rule 2). */
  source: string;
  /** The evidence verdict. */
  status: EvidenceStatus;
  className?: string;
}

export function EvidenceRow({
  skill,
  source,
  status,
  className,
}: EvidenceRowProps) {
  return (
    <div
      className={`flex items-start gap-3 border-b border-line py-4 ${className ?? ""}`.trim()}
    >
      {/* Status marker (decorative — meaning is in the text). Nudged to align
          with the skill's cap-height. */}
      <StatusSquare status={status} className="mt-0.5" />

      <div className="min-w-0 flex-1">
        <p className="font-semibold text-ink-strong">{skill}</p>
        <p className="mt-0.5 text-sm text-ink-muted">{source}</p>
      </div>

      {/* Right-aligned verdict text (color-coded, legible without color). */}
      <StatusLabel status={status} className="shrink-0 pt-0.5 text-right" />
    </div>
  );
}
