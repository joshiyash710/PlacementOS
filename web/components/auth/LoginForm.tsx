// Login / sign-up form (T-AUTH-4, auth & app-shell spec §8/FR-2/FR-3).
// A professional segmented tab control switches between "Sign in" (email +
// password) and "Sign up" (full name + email + password + confirm password).
// Submit is disabled until the required fields are non-empty. Errors are the
// non-leaky §16 messages, shown in a role=alert region that receives focus.
// Sign-up with email confirmation shows a "check your email" banner instead of
// signing in.
//
// The auth functions are injected (defaulting to the lib wrappers, which use
// the Supabase singleton) so the whole flow is testable without a backend.

"use client";

import { useEffect, useRef, useState } from "react";

import { AuthError, signIn as libSignIn, signUp as libSignUp } from "@/lib/auth";

type Mode = "signin" | "signup";

export interface LoginFormProps {
  /** Called after a successful sign-in (a session exists). */
  onSignedIn?: () => void;
  signInFn?: typeof libSignIn;
  signUpFn?: typeof libSignUp;
  className?: string;
}

const TABS: { mode: Mode; label: string }[] = [
  { mode: "signin", label: "Sign in" },
  { mode: "signup", label: "Sign up" },
];

export function LoginForm({
  onSignedIn,
  signInFn = libSignIn,
  signUpFn = libSignUp,
  className,
}: LoginFormProps) {
  const [mode, setMode] = useState<Mode>("signin");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmEmail, setConfirmEmail] = useState<string | null>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const tabRefs = useRef<Record<Mode, HTMLButtonElement | null>>({
    signin: null,
    signup: null,
  });

  const isSignup = mode === "signup";
  const baseValid = email.trim() !== "" && password !== "";
  const signupValid = baseValid && fullName.trim() !== "" && confirmPassword !== "";
  const canSubmit = (isSignup ? signupValid : baseValid) && !submitting;

  // When an error appears, move focus to it so assistive tech lands on it.
  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);

  function selectMode(next: Mode) {
    if (next === mode) return;
    setMode(next);
    setError(null);
    setConfirmEmail(null);
  }

  // Arrow-key navigation across the segmented tabs (WAI-ARIA tabs pattern).
  function onTabKeyDown(e: React.KeyboardEvent) {
    const order: Mode[] = ["signin", "signup"];
    const idx = order.indexOf(mode);
    let next: Mode | null = null;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      next = order[(idx + 1) % order.length];
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      next = order[(idx - 1 + order.length) % order.length];
    } else if (e.key === "Home") {
      next = order[0];
    } else if (e.key === "End") {
      next = order[order.length - 1];
    }
    if (next) {
      e.preventDefault();
      selectMode(next);
      tabRefs.current[next]?.focus();
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setError(null);
    setConfirmEmail(null);

    if (isSignup && password !== confirmPassword) {
      setError("Passwords don't match.");
      return;
    }

    setSubmitting(true);
    try {
      if (isSignup) {
        const { session } = await signUpFn(email.trim(), password, fullName.trim());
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
    <div className={`flex flex-col gap-6 ${className ?? ""}`}>
      {/* Segmented tab control — cobalt active pill on a lavender track. */}
      <div
        role="tablist"
        aria-label="Sign in or sign up"
        className="grid grid-cols-2 gap-1 rounded-[var(--radius)] border border-line bg-surface-subtle p-1"
      >
        {TABS.map(({ mode: tabMode, label }) => {
          const active = mode === tabMode;
          return (
            <button
              key={tabMode}
              ref={(el) => {
                tabRefs.current[tabMode] = el;
              }}
              type="button"
              role="tab"
              id={`auth-tab-${tabMode}`}
              aria-selected={active}
              aria-controls="auth-panel"
              tabIndex={active ? 0 : -1}
              onClick={() => selectMode(tabMode)}
              onKeyDown={onTabKeyDown}
              className={`rounded-[var(--radius-sm)] px-4 py-2 text-sm font-semibold transition-colors ${
                active
                  ? "bg-cobalt text-on-brand shadow-sm"
                  : "bg-transparent text-ink-muted hover:text-ink-strong"
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>

      <div id="auth-panel" role="tabpanel" aria-labelledby={`auth-tab-${mode}`}>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate>
        {error ? (
          // Focusable alert so assistive tech is taken straight to the failure
          // reason (spec §8). Same error tokens as Banner's error variant.
          <div
            id="login-error"
            ref={errorRef}
            role="alert"
            aria-live="assertive"
            tabIndex={-1}
            className="rounded-[var(--radius-sm)] border border-error bg-surface-subtle px-3 py-2 text-sm text-ink-strong outline-none"
          >
            {error}
          </div>
        ) : null}

        {confirmEmail ? (
          <div
            role="status"
            className="rounded-[var(--radius-sm)] border border-success bg-surface-subtle px-3 py-2 text-sm text-ink-strong"
          >
            We&apos;ve sent a confirmation link to {confirmEmail}.
          </div>
        ) : null}

        {isSignup ? (
          <div className="flex flex-col gap-1">
            <label htmlFor="login-fullname" className="text-sm font-medium text-ink-strong">
              Full name
            </label>
            <input
              id="login-fullname"
              type="text"
              autoComplete="name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              aria-describedby={error ? "login-error" : undefined}
              className="rounded-[var(--radius-sm)] border border-line bg-surface px-3 py-2 text-sm text-ink-strong"
            />
          </div>
        ) : null}

        <div className="flex flex-col gap-1">
          <label htmlFor="login-email" className="text-sm font-medium text-ink-strong">
            Email
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-describedby={error ? "login-error" : undefined}
            className="rounded-[var(--radius-sm)] border border-line bg-surface px-3 py-2 text-sm text-ink-strong"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="login-password" className="text-sm font-medium text-ink-strong">
            Password
          </label>
          <input
            id="login-password"
            type="password"
            autoComplete={isSignup ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-describedby={error ? "login-error" : undefined}
            className="rounded-[var(--radius-sm)] border border-line bg-surface px-3 py-2 text-sm text-ink-strong"
          />
        </div>

        {isSignup ? (
          <div className="flex flex-col gap-1">
            <label
              htmlFor="login-confirm-password"
              className="text-sm font-medium text-ink-strong"
            >
              Confirm password
            </label>
            <input
              id="login-confirm-password"
              type="password"
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              aria-describedby={error ? "login-error" : undefined}
              className="rounded-[var(--radius-sm)] border border-line bg-surface px-3 py-2 text-sm text-ink-strong"
            />
          </div>
        ) : null}

        <button
          type="submit"
          disabled={!canSubmit}
          className="rounded-[var(--radius-sm)] bg-cobalt px-4 py-2.5 text-sm font-semibold text-on-brand disabled:opacity-50"
        >
          {submitting ? "Working…" : submitLabel}
        </button>
      </form>
      </div>
    </div>
  );
}
