"use client";

import { useState } from "react";

import { Banner, EmptyState, ErrorCard, Spinner } from "@/components/ui";
import { authedFetch } from "@/lib/apiClient";
import {
  deleteGithubData as deleteGithubDataLib,
  runScan as runScanLib,
  submitGithubScanConsent as submitConsentLib,
  type ScanResult,
} from "@/lib/githubCheck";

/**
 * T-GC-FE-2 — GitHub Check screen (GitHub Check spec §8/§9).
 *
 * Flow: enter a username → grant the `github_scan` consent → Scan. Consent is
 * POSTed BEFORE the scan (consent-before-action). The scan returns Demonstrated
 * skills; C-1 means each is shown as an UNVERIFIED, self-asserted signal
 * ("Verify by explaining it in an interview") — never as a proven fact, and
 * never compared to anyone else (Rule 4). A clear path lets the student remove
 * their GitHub data (revoke ≠ delete, C-6).
 *
 * Lib functions are injected as props for testing (mirrors SetupForm). The
 * JWT is carried by `authedFetch` (FR-9): it attaches the current access token
 * from the auth store and handles a 401 centrally, so no token is threaded here.
 */

type Phase = "idle" | "loading" | "done" | "error";

export interface GitHubCheckProps {
  /** Auth-aware fetch (default); attaches the JWT + central 401 handling. */
  fetchImpl?: typeof fetch;
  runScanFn?: typeof runScanLib;
  submitConsentFn?: typeof submitConsentLib;
  deleteFn?: typeof deleteGithubDataLib;
  className?: string;
}

export function GitHubCheck({
  fetchImpl = authedFetch,
  runScanFn = runScanLib,
  submitConsentFn = submitConsentLib,
  deleteFn = deleteGithubDataLib,
  className,
}: GitHubCheckProps) {
  const [username, setUsername] = useState("");
  const [consent, setConsent] = useState(false);
  const [phase, setPhase] = useState<Phase>("idle");
  const [result, setResult] = useState<ScanResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [deleted, setDeleted] = useState(false);

  const canScan = consent && username.trim().length > 0 && phase !== "loading";

  async function handleScan() {
    setPhase("loading");
    setErrorMsg(null);
    setDeleted(false);
    try {
      // Consent-before-action: record the github_scan grant, then scan.
      await submitConsentFn(true, { fetchImpl });
      const scan = await runScanFn(username.trim(), { fetchImpl });
      setResult(scan);
      setPhase("done");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Something went wrong.");
      setPhase("error");
    }
  }

  async function handleDelete() {
    try {
      await deleteFn({ fetchImpl });
      setResult(null);
      setPhase("idle");
      setDeleted(true);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not remove your data.");
      setPhase("error");
    }
  }

  const descId = "github-scan-consent-desc";

  return (
    <section className={`flex flex-col gap-4 ${className ?? ""}`}>
      <header className="flex flex-col gap-1">
        <h1 className="font-display text-xl text-ink-strong">Check your GitHub</h1>
        <p className="text-sm text-ink-muted">
          We read your public, non-fork repositories (forks skipped) to find skills your
          code demonstrates. Read-only — we never write to your repos.
        </p>
      </header>

      <div className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm text-ink-strong">
          GitHub username or profile URL
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="e.g. your-username"
            autoComplete="off"
            className="rounded bg-surface-subtle px-3 py-2 text-ink-strong outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cobalt"
          />
        </label>

        <div className="flex w-full items-start justify-between gap-3 rounded bg-surface-subtle px-3 py-3">
          <div className="flex flex-col gap-1">
            <span id="github-scan-consent-label" className="text-sm text-ink-strong">
              Scan my public GitHub
            </span>
            <span id={descId} className="text-xs text-ink-muted">
              Read-only, public repos only. We store what we read. We take the account
              on your word — we don&apos;t yet verify that you own it.
            </span>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={consent}
            aria-labelledby="github-scan-consent-label"
            aria-describedby={descId}
            onClick={() => setConsent((c) => !c)}
            className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cobalt ${
              consent ? "bg-cobalt" : "bg-line-strong"
            }`}
          >
            <span
              aria-hidden="true"
              className={`inline-block h-5 w-5 transform rounded bg-white transition-transform ${
                consent ? "translate-x-5" : "translate-x-0.5"
              }`}
            />
          </button>
        </div>

        <button
          type="button"
          onClick={handleScan}
          disabled={!canScan}
          className="self-start rounded bg-cobalt px-4 py-2 text-sm text-white disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cobalt"
        >
          Scan
        </button>
      </div>

      <div aria-live="polite" className="flex flex-col gap-3">
        {phase === "loading" ? (
          <Spinner label="Reading your public repositories…" />
        ) : null}

        {deleted ? (
          <Banner variant="success" onDismiss={() => setDeleted(false)}>
            Your GitHub Check data has been removed.
          </Banner>
        ) : null}

        {phase === "error" ? (
          <ErrorCard
            title="Couldn't complete the scan"
            message={errorMsg ?? undefined}
            onRetry={handleScan}
            retryLabel="Try again"
          />
        ) : null}

        {phase === "done" && result ? (
          result.skills.length > 0 ? (
            <Results result={result} onDelete={handleDelete} />
          ) : (
            <EmptyState
              title="No clear signal yet"
              description={`We scanned ${result.scanned_repo_count} repo${
                result.scanned_repo_count === 1 ? "" : "s"
              } and nothing matched the checks. That isn't a judgment — explaining your work in an interview can still Verify a skill.`}
            />
          )
        ) : null}
      </div>
    </section>
  );
}

function Results({
  result,
  onDelete,
}: {
  result: ScanResult;
  onDelete: () => void;
}) {
  return (
    <div className="flex flex-col gap-3">
      <Banner variant="info">
        These are <strong>unverified</strong> — we found them in the GitHub account you
        entered but haven&apos;t confirmed it&apos;s yours. Explain the work in an
        interview to turn a signal into a <strong>Verified</strong> skill.
      </Banner>

      <ul className="flex flex-col gap-2">
        {result.skills.map((s) => (
          <li key={s.skill} className="flex flex-col gap-1 rounded bg-surface-subtle px-3 py-3">
            <div className="flex items-center gap-2">
              <span className="text-sm text-ink-strong">{s.skill}</span>
              <span className="rounded bg-surface-subtle px-2 py-0.5 text-xs text-ink-strong">
                Demonstrated
              </span>
              <span className="text-xs text-ink-muted">
                unverified — Verify in an interview
              </span>
            </div>
            <ul className="flex flex-col gap-0.5">
              {s.evidence.map((e, i) => (
                <li key={`${e.repo}-${i}`} className="text-xs text-ink-muted">
                  seen in {e.repo} ({e.detail})
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>

      <button
        type="button"
        onClick={onDelete}
        className="self-start text-xs text-ink-muted underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cobalt"
      >
        Remove my GitHub data
      </button>
    </div>
  );
}
