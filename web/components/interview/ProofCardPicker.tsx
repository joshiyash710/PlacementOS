"use client";

import { useState } from "react";
import { Banner, ErrorCard, Spinner } from "@/components/ui";
import {
  buildStandaloneCardHtml,
  fetchPublicCard,
  isEligible,
  publishCard,
  type CardResult,
  type ProofCandidate,
  type PublicCard,
} from "@/lib/proofCard";

/**
 * T-FE-11 — the Proof Card picker (spec §8.7, FR-F1/F2/F8, AC-6).
 *
 * Lists ONLY eligible answers (weighted ≥ 3.5 + a clip), with their real score
 * and rules-derived status. NOTHING is pre-selected (Rule 5). The student
 * renames the display label, must tick "I choose to publish this answer", then
 * Create. The result panel shows the public link, the server-generated QR, and
 * a standalone HTML download. Empty state links to coaching — never an inflated
 * score.
 */
export interface ProofCardPickerProps {
  sessionId: string;
  candidates: ProofCandidate[];
  authToken?: string | null;
  coachingHref?: string;
  publishFn?: typeof publishCard;
  fetchPublicCardFn?: typeof fetchPublicCard;
  downloadFn?: (filename: string, html: string) => void;
}

type Phase = "picking" | "publishing" | "published" | "error";

function browserDownload(filename: string, html: string) {
  const blob = new Blob([html], { type: "text/html" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function ProofCardPicker({
  sessionId,
  candidates,
  authToken = null,
  coachingHref = "#coaching",
  publishFn = publishCard,
  fetchPublicCardFn = fetchPublicCard,
  downloadFn = browserDownload,
}: ProofCardPickerProps) {
  const eligible = candidates.filter((c) => isEligible(c.score, c.hasClip));

  const [selected, setSelected] = useState<string | null>(null); // nothing pre-selected
  const [label, setLabel] = useState("");
  const [consent, setConsent] = useState(false);
  const [phase, setPhase] = useState<Phase>("picking");
  const [result, setResult] = useState<CardResult | null>(null);
  const [card, setCard] = useState<PublicCard | null>(null);

  function selectRow(candidate: ProofCandidate) {
    setSelected(candidate.turnId);
    setLabel(candidate.skill); // prefill; student can rename (FR-F8)
  }

  async function create() {
    if (!selected || !consent) return;
    setPhase("publishing");
    try {
      const published = await publishFn(sessionId, selected, {
        displayLabel: label.trim() || null,
        authToken,
      });
      setResult(published);
      setCard(await fetchPublicCardFn(published.card_id));
      setPhase("published");
    } catch {
      setPhase("error");
    }
  }

  if (eligible.length === 0) {
    return (
      <section aria-label="Proof Card" className="flex flex-col gap-2">
        <h2 className="font-display text-sm text-ink-strong">Proof Card</h2>
        <Banner variant="info">
          No answers reached the Proof-Card bar this time — here&apos;s what to
          work on.
        </Banner>
        <a href={coachingHref} className="self-start text-sm text-cobalt underline">
          See your coaching
        </a>
      </section>
    );
  }

  if (phase === "published" && result) {
    return (
      <section aria-label="Proof Card" className="flex flex-col gap-3">
        <h2 className="font-display text-sm text-ink-strong">
          Your Proof Card is live
        </h2>
        <a
          href={result.public_url}
          className="break-all text-sm text-cobalt underline"
        >
          {result.public_url}
        </a>
        {/* QR is a server-generated data: URI — next/image can't optimize a
            data URI and static export has no image optimizer, so a plain <img>
            is correct here. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={result.qr_png_ref}
          alt="QR code linking to your Proof Card"
          className="h-40 w-40 rounded bg-white p-2"
        />
        <button
          type="button"
          disabled={!card}
          onClick={() =>
            card && downloadFn("proof-card.html", buildStandaloneCardHtml(card))
          }
          className="self-start rounded border border-cobalt px-3 py-1.5 text-sm text-cobalt disabled:opacity-45"
        >
          Download card file
        </button>
      </section>
    );
  }

  return (
    <section aria-label="Proof Card" className="flex flex-col gap-3">
      <h2 className="font-display text-sm text-ink-strong">
        Create a Proof Card
      </h2>
      <p className="text-xs text-ink-muted">
        Pick one verified answer to share. You choose what goes public.
      </p>

      <fieldset className="flex flex-col gap-2 border-0 p-0">
        <legend className="sr-only">Eligible answers</legend>
        {eligible.map((candidate) => (
          <label
            key={candidate.turnId}
            className="flex items-center gap-3 rounded bg-surface-subtle px-3 py-2 text-sm text-ink-strong"
          >
            <input
              type="radio"
              name="proof-answer"
              checked={selected === candidate.turnId}
              onChange={() => selectRow(candidate)}
            />
            <span>
              {candidate.skill} — {candidate.score.toFixed(1)}/5 · {candidate.status}
            </span>
          </label>
        ))}
      </fieldset>

      {selected ? (
        <div className="flex flex-col gap-1">
          <label htmlFor="card-label" className="text-sm text-ink-strong">
            Display label
          </label>
          <input
            id="card-label"
            type="text"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            className="rounded bg-surface-subtle px-3 py-2 text-sm text-ink-strong"
          />
        </div>
      ) : null}

      <label className="flex items-center gap-2 text-sm text-ink-strong">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
        />
        I choose to publish this answer
      </label>

      {phase === "error" ? (
        <ErrorCard
          title="Could not create your Proof Card"
          message="Nothing was published. Try again."
          onRetry={create}
        />
      ) : null}

      {phase === "publishing" ? (
        <Spinner label="Creating your Proof Card…" />
      ) : (
        <button
          type="button"
          onClick={create}
          disabled={!selected || !consent}
          className="self-start rounded bg-cobalt px-5 py-2.5 font-display text-sm text-white disabled:opacity-45"
        >
          Create Proof Card
        </button>
      )}
    </section>
  );
}
