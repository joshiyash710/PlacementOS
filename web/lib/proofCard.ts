// Proof Card client (T-FE-11). The differentiator: a recruiter-verifiable card.
// Endpoints: POST /api/proof-card/publish, GET /public/proof/{id} (no auth).
// Contracts: api/models/proof_card.py, api/routes/proof_card.py + public_proof.py.

import { apiUrl } from "./config";
import { ApiError } from "./interview";

/** Mirrors api/rules/proofcard_eligibility.ELIGIBILITY_THRESHOLD (server re-checks). */
export const ELIGIBILITY_THRESHOLD = 3.5;

/** A turn offered in the picker. hasClip must come from the server (a clip was kept). */
export interface ProofCandidate {
  turnId: string;
  skill: string;
  score: number;
  status: string;
  hasClip: boolean;
}

/** Eligibility is weighted ≥ 3.5 AND a clip exists (FR-F1). */
export function isEligible(score: number, hasClip: boolean): boolean {
  return score >= ELIGIBILITY_THRESHOLD && hasClip;
}

/** POST /api/proof-card/publish response (CardResponse). */
export interface CardResult {
  card_id: string;
  public_url: string;
  /** Server-generated QR as a data: URI — never an external QR service (AC-15). */
  qr_png_ref: string;
  status: string;
  score: number;
}

/** GET /public/proof/{id} — the FR-F3 public allowlist projection. */
export interface PublicCard {
  display_label: string;
  claim: string;
  question: string;
  answer: string;
  evidence_quote: string;
  score: number;
  status: string;
  clip_ref?: string | null;
  how_to_check: string;
  provenance_line: string;
  footer: string;
  public_id: string;
}

async function toApiError(res: Response): Promise<ApiError> {
  let code = "unknown";
  let message = `Request failed (HTTP ${res.status})`;
  try {
    const body = await res.json();
    if (body?.error) {
      code = body.error.code ?? code;
      message = body.error.message ?? message;
    }
  } catch {
    // keep generic message
  }
  return new ApiError(code, res.status, message);
}

export interface PublishCardOptions {
  displayLabel?: string | null;
  authToken?: string | null;
  fetchImpl?: typeof fetch;
}

export async function publishCard(
  sessionId: string,
  turnId: string,
  { displayLabel = null, authToken = null, fetchImpl = fetch }: PublishCardOptions = {},
): Promise<CardResult> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  const res = await fetchImpl(apiUrl("/api/proof-card/publish"), {
    method: "POST",
    headers,
    body: JSON.stringify({
      session_id: sessionId,
      turn_id: turnId,
      display_label: displayLabel,
      publish_consent: true, // the UI gates on the consent tick before calling
    }),
  });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as CardResult;
}

export async function fetchPublicCard(
  publicId: string,
  { fetchImpl = fetch }: { fetchImpl?: typeof fetch } = {},
): Promise<PublicCard> {
  // Public endpoint — no auth. 404 is deliberately indistinguishable (no leak).
  const res = await fetchImpl(apiUrl(`/public/proof/${publicId}`));
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as PublicCard;
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** Build a self-contained, offline HTML Proof Card for download (FR-F6). */
export function buildStandaloneCardHtml(card: PublicCard): string {
  const clip = card.clip_ref
    ? `<audio controls src="${escapeHtml(card.clip_ref)}"></audio>`
    : "";
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex" />
<title>${escapeHtml(card.display_label)} — Proof Card</title>
<style>body{font-family:system-ui,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem;color:#0a1a66}h1{color:#1532c8}blockquote{border-left:3px solid #1532c8;margin:0;padding-left:1rem;color:#333}small{color:#666}</style>
</head>
<body>
<h1>${escapeHtml(card.display_label)}</h1>
<p>${escapeHtml(card.claim)}</p>
<p><strong>Score:</strong> ${card.score.toFixed(1)}/5 · ${escapeHtml(card.status)}</p>
<h2>Question</h2>
<p>${escapeHtml(card.question)}</p>
<h2>Answer</h2>
<p>${escapeHtml(card.answer)}</p>
<blockquote>${escapeHtml(card.evidence_quote)}</blockquote>
${clip}
<h2>How to check</h2>
<p>${escapeHtml(card.how_to_check)}</p>
<small>${escapeHtml(card.provenance_line)}</small>
<p><small>${escapeHtml(card.footer)}</small></p>
</body>
</html>`;
}
