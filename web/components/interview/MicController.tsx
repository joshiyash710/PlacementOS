"use client";

import { useEffect, useRef, useState } from "react";
import { createVad, DEFAULT_VAD, type Vad } from "@/lib/vad";
import { createBrowserMicEngine, type MicEngine } from "@/lib/micEngine";
import { uploadAnswerAudio, type SttResult } from "@/lib/stt";

/**
 * T-FE-5 — mic capture + VAD (spec §8.2, FR-C1/C2, AC-9).
 *
 * Records via an injected engine, runs hysteresis VAD over its energy samples,
 * and only uploads a turn once ≥600ms of real speech ends with a pause (near-
 * silence is never uploaded). Barge-in: speech onset while the AI is speaking
 * cancels TTS. A blocked mic flips to typed answers within ~2s. Max answer
 * length 120s (OQ-C) with a visible cue. Idle mic = Cobalt fill; active = Gold
 * ring (OQ-J); 48×48 touch target.
 */
export interface MicControllerProps {
  sessionId: string;
  /** True while the interviewer's TTS is speaking — enables barge-in. */
  aiSpeaking?: boolean;
  /** When true (type panel active), silence does not auto-end the turn. */
  paused?: boolean;
  vocab?: string[];
  authToken?: string | null;
  maxAnswerMs?: number;
  onAnswer: (result: SttResult) => void;
  onMicBlocked: () => void;
  onBargeIn?: () => void;
  // Injectable seams for tests.
  createEngine?: () => MicEngine;
  uploadFn?: typeof uploadAnswerAudio;
  cancelSpeech?: () => void;
}

type MicState = "idle" | "listening" | "uploading";

export function MicController({
  sessionId,
  aiSpeaking = false,
  paused = false,
  vocab = [],
  authToken = null,
  maxAnswerMs = 120_000,
  onAnswer,
  onMicBlocked,
  onBargeIn,
  createEngine = createBrowserMicEngine,
  uploadFn = uploadAnswerAudio,
  cancelSpeech = () => globalThis.speechSynthesis?.cancel(),
}: MicControllerProps) {
  const [state, setState] = useState<MicState>("idle");
  const engineRef = useRef<MicEngine | null>(null);
  const vadRef = useRef<Vad | null>(null);
  const maxTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const aiSpeakingRef = useRef(aiSpeaking);
  aiSpeakingRef.current = aiSpeaking;
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  function clearMaxTimer() {
    if (maxTimerRef.current) {
      clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
  }

  async function finalize() {
    const engine = engineRef.current;
    if (!engine) return;
    clearMaxTimer();
    setState("uploading");
    try {
      const blob = await engine.stop();
      const result = await uploadFn(sessionId, blob, { vocab, authToken });
      onAnswer(result);
    } catch {
      // A failed/near-silent upload leaves the room usable; surface nothing noisy.
    } finally {
      engine.dispose();
      engineRef.current = null;
      setState("idle");
    }
  }

  function handleSample(rms: number, atMs: number) {
    const event = vadRef.current?.push(rms, atMs);
    if (!event) return;
    if (event.type === "speech-start") {
      // Barge-in: interrupt the interviewer the instant the student speaks.
      if (aiSpeakingRef.current) {
        cancelSpeech();
        onBargeIn?.();
      }
    } else if (event.type === "speech-end" && event.realSpeech) {
      // Silence auto-advance is paused while the student is typing (FR-C6).
      if (!pausedRef.current) void finalize();
    }
    // speech-end with realSpeech === false → near-silence; never uploaded.
  }

  async function startListening() {
    if (state !== "idle") return;
    vadRef.current = createVad(DEFAULT_VAD);
    const engine = createEngine();
    engineRef.current = engine;
    try {
      await engine.start(handleSample);
      setState("listening");
      maxTimerRef.current = setTimeout(() => void finalize(), maxAnswerMs);
    } catch {
      // Blocked/unavailable mic → typed answers (calm, not an error). AC-9.
      engineRef.current = null;
      setState("idle");
      onMicBlocked();
    }
  }

  // Clean up if the room unmounts mid-recording.
  useEffect(() => {
    return () => {
      clearMaxTimer();
      engineRef.current?.dispose();
    };
  }, []);

  const listening = state === "listening";
  const maxLabel = `${Math.round(maxAnswerMs / 1000)}s max`;

  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        onClick={() => (listening ? void finalize() : void startListening())}
        disabled={state === "uploading"}
        aria-pressed={listening}
        aria-label={listening ? "Stop and send your answer" : "Answer with your microphone"}
        className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-cobalt text-white disabled:opacity-45 ${
          listening ? "ring-2 ring-gold" : ""
        }`}
      >
        <span aria-hidden="true">●</span>
      </button>
      <span className="text-xs text-text-muted">
        {state === "uploading"
          ? "Transcribing…"
          : listening
            ? `Listening — ${maxLabel}`
            : `Tap to speak (${maxLabel})`}
      </span>
    </div>
  );
}
