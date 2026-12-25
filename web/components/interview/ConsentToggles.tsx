"use client";

import type { ConsentScope, ConsentState } from "@/lib/consents";

/**
 * T-FE-2 — granular consent UI (spec §8.6, FR-I1).
 *
 * Four INDEPENDENT `role="switch"` controls, never one blanket checkbox. Each
 * has a visible label and an `aria-describedby` description. OFF = Navy,
 * ON = Cobalt — Gold is never used here (it is reserved for the single primary
 * action / mic ring, Constitution §8).
 *
 * Controlled component: the parent (SetupForm, T-FE-3) owns the state and calls
 * `submitConsents` on Begin, so the student's consent snapshot is POSTed before
 * any recording starts.
 */

interface ConsentOption {
  scope: ConsentScope;
  label: string;
  description: string;
}

// Copy from spec §8.6. keep_clip has no prescribed blurb; its description only
// states what the control does (no invented claims — Rule 1).
const OPTIONS: readonly ConsentOption[] = [
  {
    scope: "mic",
    label: "Microphone",
    description:
      "On by default — or answer by typing. Your voice goes to Groq Whisper for transcription and is not stored permanently.",
  },
  {
    scope: "save_recording",
    label: "Save full session recording",
    description: "Audio is deleted once your report is ready unless this is on.",
  },
  {
    scope: "keep_clip",
    label: "Keep a specific clip",
    description: "Keep one chosen answer's audio clip after the session.",
  },
  {
    scope: "publish_clip",
    label: "Publish a clip to a Proof Card",
    description: "You choose which clip — nothing is published automatically.",
  },
];

export interface ConsentTogglesProps {
  value: ConsentState;
  onChange: (next: ConsentState) => void;
  className?: string;
}

export function ConsentToggles({ value, onChange, className }: ConsentTogglesProps) {
  return (
    <fieldset className={`flex flex-col gap-3 border-0 p-0 ${className ?? ""}`}>
      <legend className="mb-1 font-display text-sm text-ink-strong">
        You control your data. Change any of these any time.
      </legend>

      <ul className="flex flex-col gap-2">
        {OPTIONS.map((opt) => {
          const on = value[opt.scope];
          const labelId = `consent-${opt.scope}-label`;
          const descId = `consent-${opt.scope}-desc`;
          return (
            <li
              key={opt.scope}
              className="flex w-full items-start justify-between gap-3 rounded bg-surface-subtle px-3 py-3"
            >
              <div className="flex flex-col gap-1">
                <span id={labelId} className="text-sm text-ink-strong">
                  {opt.label}
                </span>
                <span id={descId} className="text-xs text-ink-muted">
                  {opt.description}
                </span>
              </div>

              <button
                type="button"
                role="switch"
                aria-checked={on}
                aria-labelledby={labelId}
                aria-describedby={descId}
                onClick={() => onChange({ ...value, [opt.scope]: !on })}
                className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cobalt ${
                  on ? "bg-cobalt" : "bg-line-strong"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`inline-block h-5 w-5 transform rounded bg-white transition-transform ${
                    on ? "translate-x-5" : "translate-x-0.5"
                  }`}
                />
              </button>
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}
