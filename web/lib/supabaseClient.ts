// Browser Supabase client (T-AUTH-1, auth & app-shell spec §9/FR-1).
// Client-side only — the static export has no server session. ONLY the
// anon/publishable key is used here; the service-role key must never reach the
// client (RLS is the protection, spec §15).

import { createClient, type SupabaseClient } from "@supabase/supabase-js";

let _client: SupabaseClient | null = null;

/**
 * Return the process-wide Supabase browser client (singleton).
 *
 * `url` / `anonKey` default to the `NEXT_PUBLIC_*` env vars; they are
 * parameters so tests can inject values without depending on build-time env
 * inlining. Throws a clear, actionable error when either is missing — never a
 * silently broken client (FR-1 / §16).
 */
export function getSupabaseClient(
  url: string | undefined = process.env.NEXT_PUBLIC_SUPABASE_URL,
  anonKey: string | undefined = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
): SupabaseClient {
  if (_client) return _client;
  if (!url || !anonKey) {
    throw new Error(
      "Missing NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY. " +
        "Copy web/.env.example to .env.local and set your Supabase project's " +
        "URL and anon (publishable) key.",
    );
  }
  _client = createClient(url, anonKey);
  return _client;
}

/** Test-only: drop the cached singleton so each test builds fresh. */
export function resetSupabaseClientForTests(): void {
  _client = null;
}
