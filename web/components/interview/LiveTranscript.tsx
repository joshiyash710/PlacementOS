"use client";

import type { TranscriptEntry } from "@/stores/sessionStore";
import { EmptyState } from "@/components/ui";

/**
 * T-FE-4 — the live transcript (spec §8.2/§8.3): a scrollable per-turn list.
 * Each student turn carries a score chip that stays in a loading state until
 * the server returns a score (never a client-computed number). Inline editing +
 * re-score land in T-FE-7.
 */
export interface LiveTranscriptProps {
  entries: TranscriptEntry[];
  className?: string;
}

export function LiveTranscript({ entries, className }: LiveTranscriptProps) {
  if (entries.length === 0) {
    return (
      <EmptyState
        title="Your answers will appear here"
        description="Each turn is saved so you can review and correct it."
      />
    );
  }

  return (
    <ol
      aria-label="Transcript"
      className={`flex max-h-80 flex-col gap-3 overflow-y-auto ${className ?? ""}`}
    >
      {entries.map((entry) => (
        <li key={entry.id} className="flex flex-col gap-1 rounded bg-bg-panel px-3 py-2">
          <span className="text-xs text-text-muted">
            {entry.speaker === "ai" ? "Interviewer" : "You"}
          </span>
          <p className="text-sm text-pale-blue">{entry.text}</p>
          {entry.speaker === "student" ? (
            <span
              aria-label={
                entry.score == null
                  ? "Score pending"
                  : `Score ${entry.score} out of 5`
              }
              className="self-start rounded bg-navy px-2 py-0.5 text-xs text-pale-blue"
            >
              {entry.score == null ? "Scoring…" : `${entry.score}/5`}
            </span>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
