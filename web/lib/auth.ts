// Email + password auth (T-AUTH-1, auth & app-shell spec §9/FR-2/3). Wraps the
// Supabase Auth (GoTrue) calls and maps their outcomes to NON-LEAKY user
// messages (§15/§16) — sign-in never reveals whether an email exists. A client
// is injectable (defaults to the singleton) so tests drive fakes, mirroring the
// repo's `fetchImpl` injection style.

import type { Session, SupabaseClient, User } from "@supabase/supabase-js";

import { getSupabaseClient } from "./supabaseClient";

export type AuthErrorCode =
  | "invalid_credentials"
  | "email_not_confirmed"
  | "network"
  | "unknown";

/** Typed auth error carrying a stable code + a user-safe, non-leaky message. */
export class AuthError extends Error {
  constructor(
    readonly code: AuthErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "AuthError";
  }
}

/** Data returned by sign-in / sign-up. `session` is null until confirmed. */
export interface AuthData {
  session: Session | null;
  user: User | null;
}

const MESSAGES: Record<AuthErrorCode, string> = {
  invalid_credentials: "Email or password is incorrect.",
  email_not_confirmed: "Confirm your email first — check your inbox.",
  network: "Couldn't reach the server; try again.",
  unknown: "Something went wrong. Please try again.",
};

function classify(err: unknown): AuthErrorCode {
  const e = (err ?? {}) as { code?: unknown; message?: unknown; status?: unknown; name?: unknown };
  const code = String(e.code ?? "").toLowerCase();
  const msg = String(e.message ?? "").toLowerCase();
  const name = String(e.name ?? "");

  if (name === "AuthRetryableFetchError" || e.status === 0 || msg.includes("fetch") || msg.includes("network")) {
    return "network";
  }
  if (code.includes("invalid_credentials") || msg.includes("invalid login")) {
    return "invalid_credentials";
  }
  if (code.includes("email_not_confirmed") || msg.includes("not confirmed") || msg.includes("confirm your email")) {
    return "email_not_confirmed";
  }
  return "unknown";
}

/** Map any GoTrue error (returned or thrown) to a non-leaky AuthError. */
export function mapAuthError(err: unknown): AuthError {
  const code = classify(err);
  return new AuthError(code, MESSAGES[code]);
}

/**
 * Sign in with email + password. Returns the session + user on success;
 * throws a non-leaky AuthError otherwise.
 */
export async function signIn(
  email: string,
  password: string,
  client: SupabaseClient = getSupabaseClient(),
): Promise<AuthData> {
  let res;
  try {
    res = await client.auth.signInWithPassword({ email, password });
  } catch (e) {
    throw mapAuthError(e);
  }
  if (res.error) throw mapAuthError(res.error);
  return res.data as AuthData;
}

/**
 * Create an account. If the project requires email confirmation, the returned
 * `session` is null and the caller shows a "check your email" state — no throw.
 * The optional `fullName` is stored as Supabase user metadata (`full_name`).
 */
export async function signUp(
  email: string,
  password: string,
  fullName?: string,
  client: SupabaseClient = getSupabaseClient(),
): Promise<AuthData> {
  const trimmedName = fullName?.trim();
  let res;
  try {
    res = await client.auth.signUp({
      email,
      password,
      ...(trimmedName
        ? { options: { data: { full_name: trimmedName } } }
        : {}),
    });
  } catch (e) {
    throw mapAuthError(e);
  }
  if (res.error) throw mapAuthError(res.error);
  return res.data as AuthData;
}

/** Sign out and clear the session. Throws a non-leaky AuthError on failure. */
export async function signOut(
  client: SupabaseClient = getSupabaseClient(),
): Promise<void> {
  let res;
  try {
    res = await client.auth.signOut();
  } catch (e) {
    throw mapAuthError(e);
  }
  if (res.error) throw mapAuthError(res.error);
}
