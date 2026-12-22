"use client";

import type { PublicCard } from "@/lib/proofCard";

/**
 * T-FE-11 — the public Proof Card (spec §8.7, FR-F3, AC-6). Recruiter-facing,
 * no login, mobile-first (390px). Renders only the FR-F3 allowlist fields the
 * server projected; the Rule-4 footer states there are no hiring odds.
 */
export interface ProofCardPublicProps {
  card: PublicCard;
}

export function ProofCardPublic({ card }: ProofCardPublicProps) {
  return (
    <article className="mx-auto flex max-w-xl flex-col gap-4 px-4 py-6">
      <header className="flex flex-col gap-1">
        <h1 className="font-display text-xl text-pale-blue">{card.display_label}</h1>
        <p className="text-sm text-text-muted">{card.claim}</p>
        <p className="text-sm text-pale-blue">
          <span className="rounded bg-bg-panel px-2 py-0.5">
            {card.score.toFixed(1)}/5 · {card.status}
          </span>
        </p>
      </header>

      <section className="flex flex-col gap-1">
        <h2 className="font-display text-sm text-text-muted">Question</h2>
        <p className="text-sm text-pale-blue">{card.question}</p>
      </section>

      <section className="flex flex-col gap-1">
        <h2 className="font-display text-sm text-text-muted">Answer</h2>
        <p className="text-sm text-pale-blue">{card.answer}</p>
        <blockquote className="border-l-2 border-cobalt pl-3 text-sm text-text-muted">
          “{card.evidence_quote}”
        </blockquote>
      </section>

      {card.clip_ref ? (
        <section className="flex flex-col gap-1">
          <h2 className="font-display text-sm text-text-muted">Recorded answer</h2>
          {/* eslint-disable-next-line jsx-a11y/media-has-caption -- the transcript above is the caption */}
          <audio controls src={card.clip_ref} className="w-full" aria-label="Recorded answer clip" />
        </section>
      ) : null}

      <section className="flex flex-col gap-1">
        <h2 className="font-display text-sm text-text-muted">How to check this</h2>
        <p className="text-sm text-pale-blue">{card.how_to_check}</p>
      </section>

      <footer className="flex flex-col gap-1 border-t border-bg-panel pt-3">
        <p className="text-xs text-text-muted-2">{card.provenance_line}</p>
        <p className="text-xs text-text-muted-2">{card.footer}</p>
      </footer>
    </article>
  );
}
