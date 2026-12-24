// Login / sign-up form (T-AUTH-4, auth & app-shell spec §8/FR-2/FR-3).
// Email + password, with a sign-in ⇄ sign-up toggle. Submit is disabled until
// both fields are non-empty. Errors are the non-leaky §16 messages, shown in a
// role=alert region that receives focus. Sign-up with email confirmation shows
// a "check your email" banner instead of signing in.
//
// The auth functions are injected (defaulting to the lib wrappers, which use
// the Supabase singleton) so the whole flow is testable without a backend.

"use client";

import { useEffect, useRef, useState } from "react";

import { Banner } from "@/components/ui";
import { AuthError, signIn as libSignIn, signUp as libSignUp } from "@/lib/auth";

type Mode = "signin" | "signup";

export interface LoginFormProps {
  /** Called after a successful sign-in (a session exists). */
  onSignedIn?: () => void;
  signInFn?: typeof libSignIn;
  signUpFn?: typeof libSignUp;
  className?: string;
}

export function LoginForm({
  onSignedIn,
  signInFn = libSignIn,
  signUpFn = libSignUp,
  className,
}: LoginFormProps) {
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmEmail, setConfirmEmail] = useState<string | null>(null);
  const errorRef = useRef<HTMLDivElement>(null);

  const canSubmit = email.trim() !== "" && password !== "" && !submitting;
  const isSignup = mode === "signup";

  // When an error appears, move focus to it so assistive tech lands on it.
  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);

  function toggleMode() {
    setMode((m) => (m === "signin" ? "signup" : "signin"));
    setError(null);
    setConfirmEmail(null);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setError(null);
    setConfirmEmail(null);
    setSubmitting(true);
    try {
      if (isSignup) {
        const { session } = await signUpFn(email.trim(), password);
        if (session) {
          onSignedIn?.();
        } else {
          // Confirmation required — no session yet.
          setConfirmEmail(email.trim());
        }
      } else {
        await signInFn(email.trim(), password);
        onSignedIn?.();
      }
    } catch (err) {
      setError(
        err instanceof AuthError ? err.message : "Something went wrong. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  const submitLabel = isSignup ? "Create account" : "Sign in";

  return (
    <form onSubmit={handleSubmit} className={`flex flex-col gap-4 ${className ?? ""}`} noValidate>
      {error ? (
        // Focusable alert so assistive tech is taken straight to the failure
        // reason (spec §8). Same error tokens as Banner's error variant.
        <div
          id="login-error"
          ref={errorRef}
          role="alert"
          aria-live="assertive"
          tabIndex={-1}
          className="rounded border border-error bg-bg-panel px-3 py-2 text-sm text-pale-blue outline-none"
        >
          {error}
        </div>
      ) : null}

      {confirmEmail ? (
        <Banner variant="success">
          We&apos;ve sent a confirmation link to {confirmEmail}.
        </Banner>
      ) : null}

      <div className="flex flex-col gap-1">
        <label htmlFor="login-email" className="text-sm text-pale-blue">
          Email
        </label>
        <input
          id="login-email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-describedby={error ? "login-error" : undefined}
          className="rounded border border-text-muted bg-bg-panel px-3 py-2 text-sm text-pale-blue"
        />
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor="login-password" className="text-sm text-pale-blue">
          Password
        </label>
        <input
          id="login-password"
          type="password"
          autoComplete={isSignup ? "new-password" : "current-password"}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-describedby={error ? "login-error" : undefined}
          className="rounded border border-text-muted bg-bg-panel px-3 py-2 text-sm text-pale-blue"
        />
      </div>

      <button
        type="submit"
        disabled={!canSubmit}
        className="rounded bg-cobalt px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
      >
        {submitting ? "Working…" : submitLabel}
      </button>

      <button
        type="button"
        onClick={toggleMode}
        className="self-center text-sm text-text-muted underline"
      >
        {isSignup ? "Already have an account? Sign in" : "Create an account"}
      </button>
    </form>
  );
}
