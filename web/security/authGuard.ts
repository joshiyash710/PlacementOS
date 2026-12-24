// Auth security guard (T-AUTH-GUARD-1, auth & app-shell spec §15/AC-6).
// Defense-in-depth scanners asserting the frontend never embeds the Supabase
// service-role key and never imports an AI/LLM SDK into the auth code. These are
// pure functions; the sibling test runs them over the real tree in CI
// (`npm test`), and plants violations to prove the guard actually goes red.
//
// We forbid the *dangerous forms* of the service-role key (the env var, the
// `service_role` role identifier embedded in a key, camelCase variable names) —
// NOT a plain-English safety comment like "the service-role key must never reach
// the client", which is intentional documentation.

/** Service-role key references we must never ship to the browser. */
export const SERVICE_ROLE_PATTERNS: RegExp[] = [
  /service_role/i, // SUPABASE_SERVICE_ROLE_KEY env var + the `service_role` JWT claim
  /serviceRole/, // camelCase variable (e.g. serviceRoleKey) — case-sensitive, skips prose
];

/** AI/LLM SDK module names that must not be imported into web auth code. */
export const AI_IMPORT_PATTERNS: RegExp[] = [
  /openai/i,
  /anthropic/i,
  /langchain/i,
  /\bgroq\b/i,
  /generative-?ai/i,
  /\bgemini\b/i,
  /cohere/i,
  /mistral/i,
  /ollama/i,
  /huggingface/i,
  /replicate/i,
];

/** The web-relative auth source files (scanned for AI imports). */
export const AUTH_FILES: string[] = [
  "lib/supabaseClient.ts",
  "lib/auth.ts",
  "lib/apiClient.ts",
  "stores/authStore.ts",
  "context/AuthProvider.tsx",
  "components/auth/LoginForm.tsx",
  "components/auth/RequireAuth.tsx",
  "components/shell/AppShell.tsx",
  "app/login/page.tsx",
];

/** True if the file content references the service-role key in a dangerous form. */
export function hasServiceRoleRef(content: string): boolean {
  return SERVICE_ROLE_PATTERNS.some((re) => re.test(content));
}

/**
 * Return the AI module tokens found on import/require/from lines only — prose
 * mentioning a provider (e.g. "voice goes to Groq Whisper") is allowed.
 */
export function findAiImports(content: string): string[] {
  const hits: string[] = [];
  for (const line of content.split(/\r?\n/)) {
    if (!/\b(import|require|from)\b/.test(line)) continue;
    for (const re of AI_IMPORT_PATTERNS) {
      const m = line.match(re);
      if (m) hits.push(m[0]);
    }
  }
  return hits;
}
