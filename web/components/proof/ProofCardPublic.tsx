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
        <h1 className="font-display text-xl text-ink-strong">{card.display_label}</h1>
        <p className="text-sm text-ink-muted">{card.claim}</p>
        <p className="text-sm text-ink-strong">
          <span className="rounded bg-surface-subtle px-2 py-0.5">
            {card.score.toFixed(1)}/5 · {card.status}
          </span>
        </p>
      </header>

      <section className="flex flex-col gap-1">
        <h2 className="font-display text-sm text-ink-muted">Question</h2>
        <p className="text-sm text-ink-strong">{card.question}</p>
      </section>

      <section className="flex flex-col gap-1">
        <h2 className="font-display text-sm text-ink-muted">Answer</h2>
        <p className="text-sm text-ink-strong">{card.answer}</p>
        <blockquote className="border-l-2 border-cobalt pl-3 text-sm text-ink-muted">
          “{card.evidence_quote}”
        </blockquote>
      </section>

      {card.clip_ref ? (
        <section className="flex flex-col gap-1">
          <h2 className="font-display text-sm text-ink-muted">Recorded answer</h2>
          {/* eslint-disable-next-line jsx-a11y/media-has-caption -- the transcript above is the caption */}
          <audio controls src={card.clip_ref} className="w-full" aria-label="Recorded answer clip" />
        </section>
      ) : null}

      <section className="flex flex-col gap-1">
        <h2 className="font-display text-sm text-ink-muted">How to check this</h2>
        <p className="text-sm text-ink-strong">{card.how_to_check}</p>
      </section>

      <footer className="flex flex-col gap-1 border-t border-bg-panel pt-3">
        <p className="text-xs text-ink-muted">{card.provenance_line}</p>
        <p className="text-xs text-ink-muted">{card.footer}</p>
      </footer>
    </article>
  );
}
