// Consent contract shared by the setup screen (T-FE-3) and ConsentToggles
// (T-FE-2). Scope values MUST match the backend ConsentScope enum
// (api/models/consent.py) and migration 0003 exactly — the API returns 422 on
// any other value. FR-I1 / spec §8.6.

import { apiUrl } from "./config";

/** The four granular consent dimensions (backend ConsentScope enum). */
export type ConsentScope = "mic" | "save_recording" | "keep_clip" | "publish_clip";

/** On/off state for every scope. */
export type ConsentState = Record<ConsentScope, boolean>;

/** Fixed order — one row per dimension, never a single blanket toggle. */
export const CONSENT_SCOPES: readonly ConsentScope[] = [
  "mic",
  "save_recording",
  "keep_clip",
  "publish_clip",
];

/**
 * Spec §8.6 defaults: microphone ON (the student can switch to typed answers),
 * everything else OFF. Nothing is recorded, kept, or published without an
 * explicit opt-in.
 */
export const DEFAULT_CONSENT: ConsentState = {
  mic: true,
  save_recording: false,
  keep_clip: false,
  publish_clip: false,
};

export interface SubmitConsentsOptions {
  /** Interview session UUID, when the session already exists. Omit on setup. */
  sessionId?: string | null;
  /** Supabase JWT; sent as a Bearer token. Auth wiring lands with T-FE-3. */
  authToken?: string | null;
  /** Injectable fetch for tests. */
  fetchImpl?: typeof fetch;
}

/**
 * Record the student's consent snapshot BEFORE any recording begins (AC-15,
 * FR-I1). POSTs one append-only grant per scope to `POST /api/consents`. The
 * backend is append-only, so re-submitting is safe (a new row per call).
 *
 * Rejects if any grant fails so the caller (the Begin handler, T-FE-3) can
 * block entry and surface an error rather than start an interview with an
 * unrecorded consent state.
 */
export async function submitConsents(
  state: ConsentState,
  options: SubmitConsentsOptions = {},
): Promise<void> {
  const { sessionId = null, authToken = null, fetchImpl = fetch } = options;

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  await Promise.all(
    CONSENT_SCOPES.map(async (scope) => {
      const res = await fetchImpl(apiUrl("/api/consents"), {
        method: "POST",
        headers,
        body: JSON.stringify({ scope, granted: state[scope], session_id: sessionId }),
      });
      if (!res.ok) {
        throw new Error(`Consent grant failed for "${scope}" (HTTP ${res.status})`);
      }
    }),
  );
}
