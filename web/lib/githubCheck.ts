// Client for the GitHub Check endpoints (T-GC-FE-1). Contract: GitHub Check
// spec §11 + api/routes/github_check.py. Errors arrive as the canonical
// envelope {"error": {"code", "message"}} (api/main.py), where `code` is the
// backend reason (consent_required / rate_limited_local / a GithubUnavailable
// reason) and `message` is the actionable message shown to the student.

import { apiUrl } from "./config";

/** One skill demonstrated by the student's repos. C-1: always unverified. */
export interface GithubSkill {
  skill: string;
  status: "Demonstrated";
  points: number; // 0.8 (IMPL §3)
  verified: false; // self-asserted source — Verify by explaining it in an interview
  evidence: { repo: string; detail: string }[];
}

/** POST /api/github-check/scan 200 body (spec §11). */
export interface ScanResult {
  scan_id: string;
  scanned_repo_count: number;
  skills: GithubSkill[];
  rules_version: string;
  scanned_at: string;
}

/** GET /api/github-check/latest 200 body — the persisted github layer (C-3). */
export interface LatestResult {
  scan_id: string | null;
  scanned_at?: string | null;
  skills: GithubSkill[];
}

/** Typed API error carrying the backend's reason code so the UI can branch. */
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

/**
 * Well-known codes the GitHub Check UI reacts to. The GithubUnavailable reasons
 * (rate_limited / no_public_repos / user_not_found / network_error /
 * unexpected_error) are surfaced verbatim via `error.message`, so the UI mostly
 * shows the message; these constants are for the cases it branches on.
 */
export const ERROR_CODES = {
  consentRequired: "consent_required",
  rateLimitedLocal: "rate_limited_local",
  rateLimited: "rate_limited",
  noPublicRepos: "no_public_repos",
  userNotFound: "user_not_found",
  networkError: "network_error",
} as const;

interface RequestOptions {
  authToken?: string | null;
  fetchImpl?: typeof fetch;
}

function headers(authToken?: string | null): Record<string, string> {
  const h: Record<string, string> = { "Content-Type": "application/json" };
  if (authToken) h.Authorization = `Bearer ${authToken}`;
  return h;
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
 * Record the student's `github_scan` consent before scanning (POST
 * /api/consents, spec §9 consent-before-action). Profile-scoped, so
 * `session_id` is null. `granted=false` revokes (append-only new row, C-6).
 * Rejects if the grant fails so the caller blocks the scan.
 */
export async function submitGithubScanConsent(
  granted: boolean,
  { authToken = null, fetchImpl = fetch }: RequestOptions = {},
): Promise<void> {
  const res = await fetchImpl(apiUrl("/api/consents"), {
    method: "POST",
    headers: headers(authToken),
    body: JSON.stringify({ scope: "github_scan", granted, session_id: null }),
  });
  if (!res.ok) throw await toApiError(res);
}

/**
 * Scan the student's public GitHub (POST /api/github-check/scan, T-GC-API-1).
 * Requires a granted `github_scan` consent first (the UI POSTs consent before
 * calling this). Throws ApiError with the backend reason code:
 *   - "consent_required" (409)    — no consent granted.
 *   - "rate_limited_local" (429)  — local 5/hr cap hit.
 *   - a GithubUnavailable reason (502/503) — GitHub could not be reached;
 *     `error.message` is the actionable message to show verbatim.
 * On any failure nothing is persisted server-side (FR-9).
 */
export async function runScan(
  usernameOrUrl: string,
  { authToken = null, fetchImpl = fetch }: RequestOptions = {},
): Promise<ScanResult> {
  const res = await fetchImpl(apiUrl("/api/github-check/scan"), {
    method: "POST",
    headers: headers(authToken),
    body: JSON.stringify({ username_or_url: usernameOrUrl }),
  });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as ScanResult;
}

/**
 * Read the student's current github-layer skills (GET /api/github-check/latest).
 * Reads the persisted layer, not a re-score (C-3). Returns the empty shape
 * ({ scan_id: null, skills: [] }) when they have never scanned.
 */
export async function fetchLatest(
  { authToken = null, fetchImpl = fetch }: RequestOptions = {},
): Promise<LatestResult> {
  const res = await fetchImpl(apiUrl("/api/github-check/latest"), {
    method: "GET",
    headers: headers(authToken),
  });
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as LatestResult;
}

/**
 * Delete all of the student's GitHub Check data — scan records + github-layer
 * skill evidence (DELETE /api/github-check, FR-11 / C-6). Interview/resume
 * evidence is untouched. Resolves on 204.
 */
export async function deleteGithubData(
  { authToken = null, fetchImpl = fetch }: RequestOptions = {},
): Promise<void> {
  const res = await fetchImpl(apiUrl("/api/github-check"), {
    method: "DELETE",
    headers: headers(authToken),
  });
  if (!res.ok) throw await toApiError(res);
}
