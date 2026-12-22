// Fetch the final interview report (T-FE-9). GET /api/interviews/{id}/report
// returns 202 while scoring is still running, or 200 with the report body.
// Contract: ReportResponse (api/models/session.py). No odds/probability field
// exists server-side (Rule 4) and the renderer whitelists fields regardless.

import { apiUrl } from "./config";
import { ApiError } from "./interview";
import type { TurnScores } from "./rescore";

export interface AnswerReport {
  turn_id: string;
  question: string;
  answer: string;
  scores: TurnScores;
  /** Supporting quote per dimension; null when that dimension was not scorable. */
  quotes: Record<string, string | null>;
  verdict?: string | null;
  /** Whether a clip was kept — gates Proof Card eligibility (FR-F1). */
  has_clip?: boolean;
}

export interface SkillUpdate {
  skill: string;
  old_status?: string | null;
  new_status?: string | null;
  date?: string | null;
  rules_version: string;
}

export interface InterviewReport {
  answers: AnswerReport[];
  skill_updates: SkillUpdate[];
  closing_text?: string | null;
  prompt_version: string;
  rules_version: string;
}

export type ReportFetchState =
  | { status: "ready"; report: InterviewReport }
  | { status: "preparing" };

export interface FetchReportOptions {
  authToken?: string | null;
  fetchImpl?: typeof fetch;
}

export async function fetchReport(
  sessionId: string,
  { authToken = null, fetchImpl = fetch }: FetchReportOptions = {},
): Promise<ReportFetchState> {
  const headers: Record<string, string> = {};
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  const res = await fetchImpl(apiUrl(`/api/interviews/${sessionId}/report`), {
    headers,
  });

  if (res.status === 202) return { status: "preparing" };

  if (!res.ok) {
    let code = "unknown";
    let message = `Could not load the report (HTTP ${res.status})`;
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

  return { status: "ready", report: (await res.json()) as InterviewReport };
}
