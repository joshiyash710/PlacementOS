// Interview-room session store (T-FE-4, spec §8.2). Single source of truth for
// the live room: the streamed interviewer caption, grounding source, level,
// remaining count, consent flags, transcript, and connection status. Consumed
// by InterviewRoom and (later) MicController/LiveTranscript/TTS.

import { create } from "zustand";
import { DEFAULT_CONSENT, type ConsentState } from "@/lib/consents";

export type RoomStatus = "connecting" | "live" | "done" | "error";

export interface TranscriptEntry {
  id: string;
  speaker: "ai" | "student";
  text: string;
  /** Per-answer aggregate score; null = pending/not yet scored (never invented). */
  score: number | null;
  /** Server turn id — required to edit/re-score; absent for live WS turns. */
  turnId?: string | null;
  /** Judge prompt version behind the latest score (Rule 2 — show the source). */
  promptVersion?: string | null;
}

interface SessionState {
  status: RoomStatus;
  /** The interviewer line currently being streamed (deltas appended). */
  caption: string;
  /** Grounding source for the current question; null renders as "Unknown". */
  sourcePath: string | null;
  level: number | null;
  remaining: number | null;
  consents: ConsentState;
  closingText: string | null;
  transcript: TranscriptEntry[];

  setStatus: (status: RoomStatus) => void;
  appendDelta: (text: string) => void;
  resetCaption: () => void;
  setSource: (path: string) => void;
  setLevel: (value: number) => void;
  setRemaining: (n: number) => void;
  setConsents: (consents: ConsentState) => void;
  addTranscriptEntry: (entry: Omit<TranscriptEntry, "id">) => void;
  /** Patch an existing entry (e.g. after a re-score returns server scores). */
  updateTranscriptEntry: (id: string, patch: Partial<Omit<TranscriptEntry, "id">>) => void;
  /** Handle a `done` frame: flush the caption, record the closing, end. */
  finishTurn: (closingText: string | null) => void;
  reset: () => void;
}

const INITIAL: Omit<
  SessionState,
  | "setStatus"
  | "appendDelta"
  | "resetCaption"
  | "setSource"
  | "setLevel"
  | "setRemaining"
  | "setConsents"
  | "addTranscriptEntry"
  | "updateTranscriptEntry"
  | "finishTurn"
  | "reset"
> = {
  status: "connecting",
  caption: "",
  sourcePath: null,
  level: null,
  remaining: null,
  consents: DEFAULT_CONSENT,
  closingText: null,
  transcript: [],
};

let entrySeq = 0;
function nextId(): string {
  const uuid = globalThis.crypto?.randomUUID?.();
  return uuid ?? `entry-${++entrySeq}`;
}

export const useSessionStore = create<SessionState>((set) => ({
  ...INITIAL,

  setStatus: (status) => set({ status }),
  appendDelta: (text) =>
    set((s) => ({ caption: s.caption + text, status: "live" })),
  resetCaption: () => set({ caption: "" }),
  setSource: (path) => set({ sourcePath: path }),
  setLevel: (value) => set({ level: value }),
  setRemaining: (n) => set({ remaining: n }),
  setConsents: (consents) => set({ consents }),
  addTranscriptEntry: (entry) =>
    set((s) => ({ transcript: [...s.transcript, { ...entry, id: nextId() }] })),
  updateTranscriptEntry: (id, patch) =>
    set((s) => ({
      transcript: s.transcript.map((e) => (e.id === id ? { ...e, ...patch } : e)),
    })),
  finishTurn: (closingText) =>
    set((s) => ({
      status: "done",
      closingText,
      caption: "",
      transcript: s.caption
        ? [...s.transcript, { id: nextId(), speaker: "ai", text: s.caption, score: null }]
        : s.transcript,
    })),
  reset: () => set({ ...INITIAL }),
}));
