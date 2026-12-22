"use client";

/**
 * T-FE-4 — the conversation stage (spec §8.2): the interviewer's current line
 * as a large caption, a Level chip (the Explain→Justify→Break→Scale ladder),
 * and a grounding source chip that is NEVER hidden — it shows "Unknown" when
 * no source is set (Rule 2). TTS/speech is wired later (T-FE-8).
 */
export interface ConversationStageProps {
  caption: string;
  level: number | null;
  sourcePath: string | null;
}

const LADDER: Record<number, string> = {
  1: "Explain",
  2: "Justify",
  3: "Break it",
  4: "Scale it",
};

export function ConversationStage({ caption, level, sourcePath }: ConversationStageProps) {
  return (
    <section aria-label="Interviewer" className="flex flex-col gap-3">
      {/*
        The caption is an accessibility aid for spoken audio, so it is
        aria-live="off" (spec §8.2) — the student's own STT region is the polite
        one (the status line in the controls).
      */}
      <p aria-live="off" className="font-display text-lg leading-snug text-pale-blue">
        {caption || "Preparing the interview room…"}
      </p>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        {level != null ? (
          <span className="rounded bg-bg-panel px-2 py-1 text-pale-blue">
            Level {level}
            {LADDER[level] ? ` · ${LADDER[level]}` : ""}
          </span>
        ) : null}
        <span className="rounded bg-bg-panel px-2 py-1 text-text-muted">
          source: {sourcePath ?? "Unknown"}
        </span>
      </div>
    </section>
  );
}
