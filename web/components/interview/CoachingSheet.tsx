"use client";

import { useState } from "react";
import { Banner, ErrorCard, Spinner } from "@/components/ui";
import {
  coachingToMarkdown,
  generateCoaching,
  type CoachingSheet as Sheet,
} from "@/lib/coaching";

/**
 * T-FE-10 — the private coaching sheet (spec §8.5, FR-G1/G3/G4, AC-14).
 *
 * Generated on demand: one batched call → a suggested self-intro + per-question
 * coaching (what a strong answer covers, specific improvements, a practice
 * item), downloadable as Markdown. A banner states it is private and never on
 * the Proof Card. No hiring language anywhere. The generate + download seams
 * are injectable for tests.
 */
export interface CoachingSheetProps {
  sessionId: string;
  authToken?: string | null;
  generateFn?: typeof generateCoaching;
  downloadFn?: (filename: string, markdown: string) => void;
}

type Phase = "idle" | "loading" | "ready" | "error";

function browserDownload(filename: string, markdown: string) {
  const blob = new Blob([markdown], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function CoachingSheet({
  sessionId,
  authToken = null,
  generateFn = generateCoaching,
  downloadFn = browserDownload,
}: CoachingSheetProps) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [sheet, setSheet] = useState<Sheet | null>(null);

  async function generate() {
    setPhase("loading");
    try {
      setSheet(await generateFn(sessionId, { authToken }));
      setPhase("ready");
    } catch {
      setPhase("error");
    }
  }

  return (
    <section aria-label="Coaching prep sheet" className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-display text-sm text-ink-strong">Private coaching</h2>
        {phase !== "loading" ? (
          <button
            type="button"
            onClick={generate}
            className="rounded bg-cobalt px-3 py-1.5 text-sm text-white"
          >
            {phase === "ready" ? "Regenerate" : "Generate my prep sheet"}
          </button>
        ) : null}
      </div>

      <Banner variant="info">
        This prep sheet is private — it is never shown on your Proof Card.
      </Banner>

      {phase === "loading" ? <Spinner label="Writing your prep sheet…" /> : null}

      {phase === "error" ? (
        <ErrorCard
          title="Could not generate coaching"
          message="Your transcript and report are unaffected. Try again."
          onRetry={generate}
        />
      ) : null}

      {phase === "ready" && sheet ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <h3 className="font-display text-sm text-ink-strong">
              Suggested introduction
            </h3>
            <p className="text-sm text-ink-muted">{sheet.introduction}</p>
          </div>

          {sheet.coaching.map((item, index) => (
            <article
              key={`${index}-${item.question}`}
              className="flex flex-col gap-2 rounded bg-surface-subtle px-3 py-3"
            >
              <h3 className="font-display text-sm text-ink-strong">{item.question}</h3>

              {item.model_answer_covers.length > 0 ? (
                <div className="flex flex-col gap-1">
                  <span className="text-xs text-ink-strong">A strong answer covers</span>
                  <ul className="list-disc pl-5 text-xs text-ink-muted">
                    {item.model_answer_covers.map((point, i) => (
                      <li key={i}>{point}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {item.improvements.length > 0 ? (
                <div className="flex flex-col gap-1">
                  <span className="text-xs text-ink-strong">What to improve</span>
                  <ul className="list-disc pl-5 text-xs text-ink-muted">
                    {item.improvements.map((point, i) => (
                      <li key={i}>{point}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <p className="text-xs text-ink-muted">
                <span className="text-ink-strong">Practice:</span> {item.practice}
              </p>
            </article>
          ))}

          <button
            type="button"
            onClick={() => downloadFn("prep-sheet.md", coachingToMarkdown(sheet))}
            className="self-start rounded border border-cobalt px-3 py-1.5 text-sm text-cobalt"
          >
            Download prep sheet (.md)
          </button>
        </div>
      ) : null}
    </section>
  );
}
