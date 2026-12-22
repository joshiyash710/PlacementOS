// Transcript correction + re-score (T-FE-7). POST the corrected text; the
// backend stores a new version row (no silent overwrite), re-runs the judge,
// and returns fresh server-computed scores. The client never computes a score.
// Contract: correct_transcript_route + RescoreResponse (api/models/turn.py).

import { apiUrl } from "./config";
import { ApiError } from "./interview";

export interface TurnScores {
  technical: number | null;
  depth: number | null;
  problem_solving: number | null;
  practical: number | null;
  /** Rules-computed weighted composite (the aggregate shown on the chip). */
  weighted: number | null;
}

export interface RescoreResult {
  turn_id: string;
  scores: TurnScores;
  prompt_version: string;
}

export interface RescoreOptions {
  authToken?: string | null;
  fetchImpl?: typeof fetch;
}

export async function submitCorrection(
  sessionId: string,
  turnId: string,
  correctedText: string,
  { authToken = null, fetchImpl = fetch }: RescoreOptions = {},
): Promise<RescoreResult> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  const res = await fetchImpl(
    apiUrl(`/api/interviews/${sessionId}/turns/${turnId}/transcript`),
    { method: "POST", headers, body: JSON.stringify({ corrected_text: correctedText }) },
  );

  if (!res.ok) {
    let code = "unknown";
    let message = `Re-score failed (HTTP ${res.status})`;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
      }
    } catch {
      // keep generic message
    }
    throw new ApiError(code, res.status, message);
  }

  return (await res.json()) as RescoreResult;
}
