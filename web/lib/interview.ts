// Client for the interview session endpoints used by the setup screen (T-FE-3).
// Contract: api/routes/interviews.py + api/models/session.py. Errors arrive as
// the canonical envelope {"error": {"code", "message"}} (api/main.py).

import { apiUrl } from "./config";
import type { ConsentState } from "./consents";

export interface CreateInterviewInput {
  github?: string | null;
  repoUrl?: string | null;
  resumeText?: string | null;
  targetRole?: string | null;
  consents: ConsentState;
}

/** SessionResponse (spec §11.1). No odds/probability field (Rule 4). */
export interface SessionResponse {
  session_id: string;
  status: string;
  remaining_today: number;
  remaining_source: string;
}

/** Typed API error carrying the backend's error code so the UI can branch. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Well-known codes the setup screen reacts to specifically. */
export const ERROR_CODES = {
  capReached: "cap_reached",
  githubUnavailable: "github_unavailable",
  planUngrounded: "plan_ungrounded",
} as const;

interface RequestOptions {
  authToken?: string | null;
  fetchImpl?: typeof fetch;
}

function jsonHeaders(authToken?: string | null): Record<string, string> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;
  return headers;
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
    // Non-JSON error body — keep the generic message.
  }
  return new ApiError(code, res.status, message);
}

/**
 * Create a session (POST /api/interviews, T-API-1). At least one grounding
 * source must be present — the backend's model validator enforces FR-A1 too.
 * Throws ApiError("cap_reached", 409) when the daily quota is exhausted.
 */
export async function createInterview(
  input: CreateInterviewInput,
  { authToken = null, fetchImpl = fetch }: RequestOptions = {},
): Promise<SessionResponse> {
  const res = await fetchImpl(apiUrl("/api/interviews"), {
    method: "POST",
    headers: jsonHeaders(authToken),
    body: JSON.stringify({
      github: input.github ?? null,
      repo_url: input.repoUrl ?? null,
      resume_text: input.resumeText ?? null,
      target_role: input.targetRole ?? null,
      consents: input.consents,
    }),
  });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as SessionResponse;
}

/**
 * Run the grounding planner (POST /api/interviews/{id}/plan, T-API-2).
 * Throws ApiError("github_unavailable", 502) so the UI can fall back to
 * paste-only, or ("plan_ungrounded", 422) when no student-specific plan exists.
 */
export async function runPlan(
  sessionId: string,
  { authToken = null, fetchImpl = fetch }: RequestOptions = {},
): Promise<void> {
  const res = await fetchImpl(apiUrl(`/api/interviews/${sessionId}/plan`), {
    method: "POST",
    headers: jsonHeaders(authToken),
  });
  if (!res.ok) throw await toApiError(res);
}
