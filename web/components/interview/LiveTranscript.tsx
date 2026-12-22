"use client";

import type { TranscriptEntry as Entry } from "@/stores/sessionStore";
import { EmptyState } from "@/components/ui";
import { TranscriptEntry } from "./TranscriptEntry";

/**
 * T-FE-4/7 — the live transcript (spec §8.2/§8.3): a scrollable per-turn list.
 * Each student turn is editable inline and carries a score chip that stays in a
 * loading state until the server scores it (never a client-computed number).
 */
export interface LiveTranscriptProps {
  entries: Entry[];
  /** Persist a correction + re-score for an editable (server-known) turn. */
  onRescore?: (turnId: string, correctedText: string) => Promise<void>;
  className?: string;
}

export function LiveTranscript({ entries, onRescore, className }: LiveTranscriptProps) {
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
        <TranscriptEntry key={entry.id} entry={entry} onRescore={onRescore} />
      ))}
    </ol>
  );
}
