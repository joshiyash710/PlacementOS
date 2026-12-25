"use client";

import { useEffect, useRef, useState } from "react";
import { connectLive, type LiveClient } from "@/lib/liveClient";
import { useSessionStore } from "@/stores/sessionStore";
import type { SttResult } from "@/lib/stt";
import { submitCorrection } from "@/lib/rescore";
import { createTtsPlayer, type TtsPlayer } from "@/lib/tts";
import { ConversationStage } from "./ConversationStage";
import { LiveTranscript } from "./LiveTranscript";
import { MicController } from "./MicController";
import { TypeAnswerPanel } from "./TypeAnswerPanel";

/**
 * T-FE-4 — the live interview room orchestrator (spec §8.2).
 *
 * Owns the WebSocket lifecycle (connect on mount → close on unmount), maps
 * server frames into the session store, and lays out the header strip, the
 * conversation stage, the transcript, and the candidate controls. Mic capture
 * + VAD land in T-FE-5 and the full type panel in T-FE-6; here the mic button
 * is a state toggle and the type box sends a `typed-answer` frame so the room
 * already drives end-to-end. `connect` is injectable for tests.
 */
export interface InterviewRoomProps {
  sessionId: string;
  title?: string;
  authToken?: string | null;
  /** Topic count for the progress dots; dots are hidden when unknown (0). */
  topicCount?: number;
  onEnd?: () => void;
  connect?: typeof connectLive;
}

function ElapsedTimer() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, []);
  const mm = String(Math.floor(seconds / 60)).padStart(2, "0");
  const ss = String(seconds % 60).padStart(2, "0");
  return (
    <span aria-label="Elapsed time" className="font-display text-sm tabular-nums text-ink-strong">
      {mm}:{ss}
    </span>
  );
}

export function InterviewRoom({
  sessionId,
  title = "Your project interview",
  authToken = null,
  topicCount = 0,
  onEnd,
  connect = connectLive,
}: InterviewRoomProps) {
  const clientRef = useRef<LiveClient | null>(null);
  const ttsRef = useRef<TtsPlayer | null>(null);
  const [typing, setTyping] = useState(false);
  const [micBlocked, setMicBlocked] = useState(false);
  const [aiSpeaking, setAiSpeaking] = useState(false);
  const [thinking, setThinking] = useState(false);

  const status = useSessionStore((s) => s.status);
  const caption = useSessionStore((s) => s.caption);
  const level = useSessionStore((s) => s.level);
  const sourcePath = useSessionStore((s) => s.sourcePath);
  const remaining = useSessionStore((s) => s.remaining);
  const transcript = useSessionStore((s) => s.transcript);
  const closingText = useSessionStore((s) => s.closingText);

  useEffect(() => {
    const store = useSessionStore.getState();
    store.reset();
    const tts = createTtsPlayer({ onSpeakingChange: setAiSpeaking });
    ttsRef.current = tts;
    const client = connect(
      sessionId,
      {
        onOpen: () => useSessionStore.getState().setStatus("live"),
        onClose: (code) => {
          const s = useSessionStore.getState();
          if (s.status !== "done") s.setStatus(code === 1000 ? "done" : "error");
        },
        onError: () => useSessionStore.getState().setStatus("error"),
        onFrame: (frame) => {
          const s = useSessionStore.getState();
          switch (frame.type) {
            case "delta":
              setThinking(false); // the interviewer has started replying
              tts.push(frame.text);
              s.appendDelta(frame.text);
              break;
            case "source":
              s.setSource(frame.path);
              break;
            case "level":
              s.setLevel(frame.value);
              break;
            case "turn-saved": {
              // Attach the real turn id to the most recent student turn so it
              // becomes editable / re-scorable (T-FE-7).
              const last = [...s.transcript]
                .reverse()
                .find((e) => e.speaker === "student" && !e.turnId);
              if (last) s.updateTranscriptEntry(last.id, { turnId: frame.turn_id });
              break;
            }
            case "done":
              tts.end();
              s.finishTurn(frame.closing_text);
              break;
          }
        },
      },
      { authToken },
    );
    clientRef.current = client;
    return () => {
      tts.cancel();
      client.close();
    };
    // Reconnect only when the session changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  /** Record a completed answer turn (shared by the mic and typed paths). */
  function recordAnswer(text: string, frame: "turn-complete" | "typed-answer") {
    if (!text) return;
    const store = useSessionStore.getState();
    clientRef.current?.send({ type: frame, text });
    if (store.caption) {
      store.addTranscriptEntry({ speaker: "ai", text: store.caption, score: null });
    }
    store.addTranscriptEntry({ speaker: "student", text, score: null });
    store.resetCaption();
    setThinking(true); // waiting for the interviewer's next line
  }

  /** Skip the current question (FR-B7): tell the server to advance (topic left
   *  not-completed, no fabricated score), cancel any filler, stop waiting. */
  function handleSkip() {
    clientRef.current?.send({ type: "skip" });
    ttsRef.current?.cancel();
    setThinking(false);
  }

  function handleSpokenAnswer(result: SttResult) {
    recordAnswer(result.text.trim(), "turn-complete");
  }

  /** Persist a transcript correction and swap in the server's re-score. */
  async function handleRescore(turnId: string, correctedText: string) {
    const store = useSessionStore.getState();
    const entry = store.transcript.find((e) => e.turnId === turnId);
    // Optimistically show the corrected text; the score comes from the server.
    if (entry) store.updateTranscriptEntry(entry.id, { text: correctedText, score: null });
    const result = await submitCorrection(sessionId, turnId, correctedText, { authToken });
    if (entry) {
      store.updateTranscriptEntry(entry.id, {
        score: result.scores.weighted,
        promptVersion: result.prompt_version,
      });
    }
  }

  const statusText =
    status === "connecting"
      ? "Connecting…"
      : status === "error"
        ? "Connection lost. Trying to reconnect…"
        : status === "done"
          ? "Interview complete."
          : "Answer by voice or type your answer.";

  return (
    <div className="mx-auto flex min-h-screen max-w-2xl flex-col">
      {/* Header strip — at 390px the title hides; dots/timer/End stay. */}
      <header className="flex items-center justify-between gap-2 border-b border-bg-panel px-3 py-2">
        <h1 className="hidden truncate font-display text-sm text-ink-strong sm:block">
          {title}
        </h1>
        {topicCount > 0 ? (
          <ol aria-label="Topic progress" className="flex items-center gap-1">
            {Array.from({ length: topicCount }).map((_, i) => (
              <li
                key={i}
                aria-hidden="true"
                className={`h-2 w-2 rounded ${i === 0 ? "bg-cobalt" : "bg-surface-subtle"}`}
              />
            ))}
          </ol>
        ) : null}
        <ElapsedTimer />
        <button
          type="button"
          onClick={() => {
            clientRef.current?.close();
            onEnd?.();
          }}
          className="rounded bg-surface-subtle px-3 py-1.5 text-sm text-ink-strong"
        >
          End
        </button>
      </header>

      <main className="flex flex-1 flex-col gap-4 px-3 py-4">
        <ConversationStage
          caption={caption}
          level={level}
          sourcePath={sourcePath}
          thinking={thinking}
          speakFiller={() => ttsRef.current?.speakFiller()}
          onSkip={handleSkip}
        />
        <LiveTranscript entries={transcript} onRescore={handleRescore} />
        {closingText ? (
          <p className="text-sm text-ink-muted">{closingText}</p>
        ) : null}
      </main>

      {/* Candidate controls */}
      <footer className="flex flex-col gap-2 border-t border-bg-panel px-3 py-3">
        <p role="status" aria-live="polite" className="text-xs text-ink-muted">
          {statusText}
        </p>
        <div className="flex items-center gap-3">
          <MicController
            sessionId={sessionId}
            authToken={authToken}
            paused={typing}
            aiSpeaking={aiSpeaking}
            cancelSpeech={() => ttsRef.current?.cancel()}
            onAnswer={handleSpokenAnswer}
            onMicBlocked={() => {
              setMicBlocked(true);
              setTyping(true);
            }}
            onBargeIn={() => clientRef.current?.send({ type: "barge-in" })}
          />
          <button
            type="button"
            onClick={() => setTyping((v) => !v)}
            className="text-sm text-cobalt underline"
          >
            {typing ? "Hide typing" : "Type my answer"}
          </button>
          <span className="ml-auto text-xs text-ink-muted">
            {remaining === null ? "Remaining: Unknown" : `Remaining: ${remaining}`}
          </span>
        </div>

        {typing ? (
          <TypeAnswerPanel
            prominent={micBlocked}
            onSubmit={(text) => recordAnswer(text, "typed-answer")}
          />
        ) : null}
      </footer>
    </div>
  );
}
