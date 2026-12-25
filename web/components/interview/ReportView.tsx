"use client";

import type { AnswerReport, InterviewReport } from "@/lib/report";

/**
 * T-FE-9 — the interview report (spec §8.4, AC-5/8/14, FR-H3).
 *
 * Renders per-answer four-part scores each with its evidence quote, the
 * deterministic skill-status deltas with dates, and an honest closing. The
 * zero-answer case shows "too short to assess" — never a fabricated score.
 *
 * FRONTEND FIELD WHITELIST (Rule 4, AC-14): this renderer only ever reads the
 * known fields below. A stray odds/probability field in the payload is never
 * read, so it can never be rendered.
 */
export interface ReportViewProps {
  report: InterviewReport;
}

const DIMENSIONS: ReadonlyArray<readonly [keyof AnswerReport["scores"], string]> = [
  ["technical", "Technical accuracy"],
  ["depth", "Depth"],
  ["problem_solving", "Problem-solving"],
  ["practical", "Practical knowledge"],
];

function Provenance({ report }: { report: InterviewReport }) {
  return (
    <p className="text-xs text-ink-muted">
      Scored by {report.prompt_version} · rules {report.rules_version}
    </p>
  );
}

function AnswerCard({ answer }: { answer: AnswerReport }) {
  return (
    <article className="flex flex-col gap-2 rounded bg-surface-subtle px-4 py-3">
      <h3 className="font-display text-sm text-ink-strong">{answer.question}</h3>
      <p className="text-sm text-ink-muted">{answer.answer}</p>

      <dl className="flex flex-col gap-2">
        {DIMENSIONS.map(([key, label]) => {
          const score = answer.scores[key];
          const quote = answer.quotes?.[key] ?? null;
          return (
            <div key={key} className="flex flex-col gap-0.5">
              <dt className="text-xs text-ink-strong">
                {label}: {score == null ? "Unknown" : `${score}/5`}
              </dt>
              <dd className="text-xs text-ink-muted">
                {quote
                  ? `“${quote}”`
                  : "No supporting quote — not scored (Unknown)."}
              </dd>
            </div>
          );
        })}
      </dl>

      {answer.scores.weighted != null ? (
        <p className="text-xs text-ink-strong">
          Weighted score: {answer.scores.weighted.toFixed(1)}/5
        </p>
      ) : null}
      {answer.verdict ? (
        <p className="text-xs text-ink-muted">{answer.verdict}</p>
      ) : null}
    </article>
  );
}

export function ReportView({ report }: ReportViewProps) {
  const zeroAnswers = report.answers.length === 0;

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-col gap-1">
        <h1 className="font-display text-xl text-ink-strong">Your interview report</h1>
        <p className="text-sm text-ink-muted">
          Scores are backed by quotes from your answers. There are no hiring odds
          here — only what you showed.
        </p>
      </header>

      {zeroAnswers ? (
        <section className="flex flex-col gap-2 rounded bg-surface-subtle px-4 py-3">
          <p className="text-sm text-ink-strong">
            This interview was too short to assess.
          </p>
          {report.closing_text ? (
            <p className="text-sm text-ink-muted">{report.closing_text}</p>
          ) : null}
        </section>
      ) : (
        <section aria-label="Per-answer scores" className="flex flex-col gap-3">
          {report.answers.map((answer) => (
            <AnswerCard key={answer.turn_id} answer={answer} />
          ))}
        </section>
      )}

      {report.skill_updates.length > 0 ? (
        <section aria-label="Skill updates" className="flex flex-col gap-2">
          <h2 className="font-display text-sm text-ink-strong">Skill updates</h2>
          <ul className="flex flex-col gap-1">
            {report.skill_updates.map((update) => (
              <li key={update.skill} className="text-xs text-ink-muted">
                <span className="text-ink-strong">{update.skill}</span>:{" "}
                {update.old_status ?? "Unknown"} → {update.new_status ?? "Unknown"}
                {update.date ? ` (${update.date})` : ""} · rules {update.rules_version}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {!zeroAnswers && report.closing_text ? (
        <p className="text-sm text-ink-muted">{report.closing_text}</p>
      ) : null}

      <Provenance report={report} />
    </div>
  );
}
