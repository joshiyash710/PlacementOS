"use client";

import { useState } from "react";
import { Banner } from "@/components/ui";

/**
 * T-FE-6 — typed-answer fallback (spec §8.2, FR-C6).
 *
 * Always available so a student can type instead of speaking; surfaced
 * prominently when the mic is blocked. Enter submits (Shift+Enter inserts a
 * newline). Text turns carry no audio (the caller sends a `typed-answer` frame
 * with a null audio ref). Activating this panel pauses the mic's silence
 * auto-advance — InterviewRoom passes `paused` to MicController.
 */
export interface TypeAnswerPanelProps {
  onSubmit: (text: string) => void;
  /** When the mic is unavailable, show the panel prominently with a notice. */
  prominent?: boolean;
  className?: string;
}

export function TypeAnswerPanel({ onSubmit, prominent, className }: TypeAnswerPanelProps) {
  const [text, setText] = useState("");

  function submit() {
    const trimmed = text.trim();
    if (trimmed === "") return;
    onSubmit(trimmed);
    setText("");
  }

  return (
    <div
      className={`flex flex-col gap-2 ${prominent ? "rounded bg-surface-subtle p-3" : ""} ${className ?? ""}`}
    >
      {prominent ? (
        <Banner variant="info">
          Microphone unavailable — type your answer here instead.
        </Banner>
      ) : null}

      <label htmlFor="type-answer" className="sr-only">
        Type your answer
      </label>
      <textarea
        id="type-answer"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
        rows={3}
        placeholder="Type your answer… (Enter to send, Shift+Enter for a new line)"
        className="rounded bg-surface-subtle px-3 py-2 text-sm text-ink-strong placeholder:text-ink-muted"
      />
      <button
        type="button"
        onClick={submit}
        disabled={text.trim() === ""}
        className="self-start rounded bg-cobalt px-4 py-2 text-sm text-white disabled:opacity-45"
      >
        Send answer
      </button>
    </div>
  );
}
