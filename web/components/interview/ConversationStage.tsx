"use client";

import { useEffect, useRef, useState } from "react";

/**
 * T-FE-4/8 — the conversation stage (spec §8.2): the interviewer's current line
 * as a large caption, a Level chip (Explain→Justify→Break→Scale ladder), and a
 * grounding source chip that is NEVER hidden ("Unknown" when absent, Rule 2).
 *
 * While the AI is preparing a reply (`thinking`), it runs the §16 waiting
 * ladder: a short spoken filler at ~800ms, "Still processing…" at ~2s, and
 * "Taking longer than usual" + a Skip control at ~5s. The pulse is static under
 * prefers-reduced-motion.
 */
export interface ConversationStageProps {
  caption: string;
  level: number | null;
  sourcePath: string | null;
  /** True between the student's answer and the first fragment of the next line. */
  thinking?: boolean;
  /** Play a short spoken filler (wired to the TTS player by the room). */
  speakFiller?: () => void;
  /** Skip the current question (marks the topic not-completed). */
  onSkip?: () => void;
}

const LADDER: Record<number, string> = {
  1: "Explain",
  2: "Justify",
  3: "Break it",
  4: "Scale it",
};

export function ConversationStage({
  caption,
  level,
  sourcePath,
  thinking = false,
  speakFiller,
  onSkip,
}: ConversationStageProps) {
  const [processing, setProcessing] = useState(false);
  const [showSkip, setShowSkip] = useState(false);
  const speakFillerRef = useRef(speakFiller);
  speakFillerRef.current = speakFiller;

  useEffect(() => {
    if (!thinking) {
      setProcessing(false);
      setShowSkip(false);
      return;
    }
    const filler = setTimeout(() => speakFillerRef.current?.(), 800);
    const processingTimer = setTimeout(() => setProcessing(true), 2000);
    const skipTimer = setTimeout(() => setShowSkip(true), 5000);
    return () => {
      clearTimeout(filler);
      clearTimeout(processingTimer);
      clearTimeout(skipTimer);
    };
  }, [thinking]);

  return (
    <section aria-label="Interviewer" className="flex flex-col gap-3">
      {thinking ? (
        <p aria-live="off" className="font-display text-lg text-ink-muted">
          <span className="animate-pulse motion-reduce:animate-none" aria-hidden="true">
            ···
          </span>
          {processing ? (
            <span className="ml-3 text-sm">
              {showSkip ? "Taking longer than usual." : "Still processing…"}
            </span>
          ) : null}
        </p>
      ) : (
        // The caption is an aid for spoken audio → aria-live="off" (spec §8.2).
        <p aria-live="off" className="font-display text-lg leading-snug text-ink-strong">
          {caption || "Preparing the interview room…"}
        </p>
      )}

      {thinking && showSkip ? (
        <button
          type="button"
          onClick={onSkip}
          className="self-start text-sm text-cobalt underline"
        >
          Skip this question
        </button>
      ) : null}

      <div className="flex flex-wrap items-center gap-2 text-xs">
        {level != null ? (
          <span className="rounded bg-surface-subtle px-2 py-1 text-ink-strong">
            Level {level}
            {LADDER[level] ? ` · ${LADDER[level]}` : ""}
          </span>
        ) : null}
        <span className="rounded bg-surface-subtle px-2 py-1 text-ink-muted">
          source: {sourcePath ?? "Unknown"}
        </span>
      </div>
    </section>
  );
}
