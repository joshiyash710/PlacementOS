"use client";

import { useEffect, useRef, useState } from "react";
import type { TranscriptEntry as Entry } from "@/stores/sessionStore";

/**
 * T-FE-7 — one transcript turn (spec §8.3, FR-D2/D3, AC-7).
 *
 * Student turns are editable inline: click Edit → correct the text → Save. Save
 * persists the correction and re-scores on the server; the score chip shows a
 * loading state until the SERVER returns a score (never client-computed). A
 * "Correction saved" toast shows for ~2s and the judge `prompt_version` is
 * surfaced (Rule 2). Editing requires a server `turnId`.
 */
export interface TranscriptEntryProps {
  entry: Entry;
  /** Persist a correction + re-score. Resolves once the parent has the score. */
  onRescore?: (turnId: string, correctedText: string) => Promise<void>;
}

function scoreChipLabel(score: number | null): string {
  return score == null ? "Score pending" : `Score ${score.toFixed(1)} out of 5`;
}

export function TranscriptEntry({ entry, onRescore }: TranscriptEntryProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(entry.text);
  const [rescoring, setRescoring] = useState(false);
  const [savedToast, setSavedToast] = useState(false);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (toastTimer.current) clearTimeout(toastTimer.current);
    },
    [],
  );

  const canEdit =
    entry.speaker === "student" && Boolean(entry.turnId) && Boolean(onRescore);

  async function save() {
    if (!entry.turnId || !onRescore) return;
    const corrected = draft.trim();
    if (corrected === "") return;
    setEditing(false);
    setSavedToast(true);
    toastTimer.current = setTimeout(() => setSavedToast(false), 2000);
    setRescoring(true);
    try {
      await onRescore(entry.turnId, corrected);
    } finally {
      setRescoring(false);
    }
  }

  return (
    <li className="flex flex-col gap-1 rounded bg-surface-subtle px-3 py-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-ink-muted">
          {entry.speaker === "ai" ? "Interviewer" : "You"}
        </span>
        {canEdit && !editing ? (
          <button
            type="button"
            onClick={() => {
              setDraft(entry.text);
              setEditing(true);
            }}
            className="text-xs text-cobalt underline"
          >
            Edit
          </button>
        ) : null}
      </div>

      {editing ? (
        <div className="flex flex-col gap-2">
          <label htmlFor={`edit-${entry.id}`} className="sr-only">
            Correct your answer
          </label>
          <textarea
            id={`edit-${entry.id}`}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={3}
            className="rounded bg-surface px-3 py-2 text-sm text-ink-strong"
          />
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={save}
              disabled={draft.trim() === ""}
              className="rounded bg-cobalt px-3 py-1.5 text-sm text-white disabled:opacity-45"
            >
              Save
            </button>
            <button
              type="button"
              onClick={save}
              disabled={draft.trim() === ""}
              className="text-xs text-ink-muted underline disabled:opacity-45"
            >
              Re-score with correction
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="text-xs text-ink-muted"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <p className="text-sm text-ink-strong">{entry.text}</p>
      )}

      {savedToast ? (
        <span role="status" className="text-xs text-success">
          Correction saved
        </span>
      ) : null}

      {entry.speaker === "student" ? (
        <div className="flex items-center gap-2">
          <span
            aria-label={rescoring ? "Re-scoring" : scoreChipLabel(entry.score)}
            className="self-start rounded bg-surface-subtle px-2 py-0.5 text-xs text-ink-strong"
          >
            {rescoring || entry.score == null
              ? "Scoring…"
              : `${entry.score.toFixed(1)}/5`}
          </span>
          {entry.promptVersion ? (
            <span className="text-[10px] text-ink-muted">
              scored by {entry.promptVersion}
            </span>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}
