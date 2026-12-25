"use client";

import { useState } from "react";
import { Banner, ErrorCard, Spinner } from "@/components/ui";
import { ConsentToggles } from "./ConsentToggles";
import { DEFAULT_CONSENT, submitConsents, type ConsentState } from "@/lib/consents";
import {
  ApiError,
  createInterview,
  ERROR_CODES,
  runPlan,
  type CreateInterviewInput,
  type SessionResponse,
} from "@/lib/interview";

/**
 * T-FE-3 — interview setup form (spec §8.1).
 *
 * Collects grounding sources (GitHub + pasted notes), an optional role, and the
 * four consent switches, then on Begin: records consent → creates the session →
 * runs the planner, and calls `onReady(sessionId)` so the page can enter the
 * room (T-FE-4). Every documented state is handled: empty (no source), loading
 * (planner running), planner error, GitHub fail → paste-only fallback, and
 * quota exhausted.
 *
 * The three network actions are injected (defaulting to the real lib fns) so
 * the whole Begin flow is testable without a backend.
 */
export interface SetupFormProps {
  onReady: (sessionId: string) => void;
  authToken?: string | null;
  /** Known remaining count, if the caller has one; otherwise shown as Unknown. */
  initialRemaining?: number | null;
  // Injectable actions (tests pass mocks).
  createInterviewFn?: typeof createInterview;
  runPlanFn?: typeof runPlan;
  submitConsentsFn?: typeof submitConsents;
  className?: string;
}

type Phase = "idle" | "preparing";

export function SetupForm({
  onReady,
  authToken = null,
  initialRemaining = null,
  createInterviewFn = createInterview,
  runPlanFn = runPlan,
  submitConsentsFn = submitConsents,
  className,
}: SetupFormProps) {
  const [github, setGithub] = useState("");
  const [paste, setPaste] = useState("");
  const [role, setRole] = useState("");
  const [consents, setConsents] = useState<ConsentState>(DEFAULT_CONSENT);

  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<{ message: string } | null>(null);
  const [githubFailed, setGithubFailed] = useState(false);
  const [quotaExhausted, setQuotaExhausted] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(initialRemaining);

  const hasGroundingSource = github.trim() !== "" || paste.trim() !== "";
  const preparing = phase === "preparing";
  // Begin needs a grounding source (FR-A1); typing is always available so the
  // "mic-or-typing consent" condition is inherently satisfiable.
  const canBegin = hasGroundingSource && !preparing && !quotaExhausted;

  async function handleBegin() {
    setError(null);
    setGithubFailed(false);
    setPhase("preparing");
    try {
      // Record consent BEFORE anything is created or recorded (AC-15, FR-I1).
      await submitConsentsFn(consents, { authToken, sessionId: null });

      const input: CreateInterviewInput = {
        github: github.trim() || null,
        resumeText: paste.trim() || null,
        targetRole: role.trim() || null,
        consents,
      };
      const session: SessionResponse = await createInterviewFn(input, { authToken });
      setRemaining(session.remaining_today);

      await runPlanFn(session.session_id, { authToken });
      onReady(session.session_id);
    } catch (err) {
      if (err instanceof ApiError && err.code === ERROR_CODES.capReached) {
        setQuotaExhausted(true);
      } else if (err instanceof ApiError && err.code === ERROR_CODES.githubUnavailable) {
        // FR-A6: drop GitHub, let the student continue with pasted notes.
        setGithubFailed(true);
        setError({
          message:
            "We couldn't read that GitHub account. Paste your project notes below and try again — nothing about GitHub is required.",
        });
      } else {
        setError({
          message:
            err instanceof Error
              ? err.message
              : "Could not prepare your interview plan. Try again, or add more context.",
        });
      }
      setPhase("idle");
    }
  }

  return (
    <form
      className={`flex flex-col gap-4 ${className ?? ""}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (canBegin) void handleBegin();
      }}
    >
      {/* Remaining-count with its source (Rule 2); Unknown when we don't know. */}
      <p className="text-xs text-ink-muted">
        {remaining === null
          ? "Interviews remaining today: Unknown"
          : `Interviews remaining today: ${remaining}`}{" "}
        · Source: free-tier quota
      </p>

      <div className="flex flex-col gap-1">
        <label htmlFor="setup-github" className="text-sm text-ink-strong">
          GitHub username or repo URL
        </label>
        <input
          id="setup-github"
          type="text"
          value={github}
          onChange={(e) => setGithub(e.target.value)}
          placeholder="e.g. your-handle or github.com/you/project"
          className="rounded bg-surface-subtle px-3 py-2 text-sm text-ink-strong placeholder:text-ink-muted"
        />
        {githubFailed ? (
          <span className="text-xs text-ink-muted">
            GitHub is optional — pasted notes are enough.
          </span>
        ) : null}
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor="setup-paste" className="text-sm text-ink-strong">
          Or paste notes about your project
        </label>
        <textarea
          id="setup-paste"
          value={paste}
          onChange={(e) => setPaste(e.target.value)}
          rows={4}
          placeholder="What you built, the tech you used, decisions you made…"
          className="rounded bg-surface-subtle px-3 py-2 text-sm text-ink-strong placeholder:text-ink-muted"
        />
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor="setup-role" className="text-sm text-ink-strong">
          Target role <span className="text-ink-muted">(optional)</span>
        </label>
        <input
          id="setup-role"
          type="text"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          placeholder="e.g. Backend Engineer"
          className="rounded bg-surface-subtle px-3 py-2 text-sm text-ink-strong placeholder:text-ink-muted"
        />
      </div>

      <ConsentToggles value={consents} onChange={setConsents} />

      {error ? (
        <ErrorCard
          title="Could not prepare your interview plan"
          message={error.message}
          source="Source: planner model"
          onRetry={() => (canBegin ? void handleBegin() : setError(null))}
        />
      ) : null}

      {preparing ? (
        <Spinner label="Preparing your interview plan…" />
      ) : quotaExhausted ? (
        <div className="flex flex-col gap-1">
          <Banner variant="info">
            No interviews remaining today — resets at midnight IST.
          </Banner>
          <a
            href="/interview"
            className="self-start text-sm text-cobalt underline"
          >
            Book for tomorrow
          </a>
        </div>
      ) : (
        <>
          <button
            type="submit"
            disabled={!canBegin}
            aria-disabled={!canBegin}
            className="self-start rounded bg-gold px-5 py-2.5 font-display text-sm text-navy disabled:opacity-45"
          >
            Begin
          </button>
          {!hasGroundingSource ? (
            <p className="text-xs text-ink-muted">
              Add your GitHub or paste project notes so every question is about
              your real work.
            </p>
          ) : null}
        </>
      )}
    </form>
  );
}
