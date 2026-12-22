// Client-side streaming text-to-speech (T-FE-8, FR-B6/B7, spec §8.2).
// Consumes streamed delta fragments and speaks sentence-by-sentence via the
// browser SpeechSynthesis API, so the first sentence is spoken before the full
// reply has arrived. The synth is injectable so this is testable in jsdom
// (which has no speechSynthesis). Barge-in = cancel().

export interface TtsPlayer {
  /** Feed a streamed text fragment; complete sentences are spoken immediately. */
  push: (fragment: string) => void;
  /** Reply finished: speak any remaining (unterminated) buffered text. */
  end: () => void;
  /** Speak a short filler word (used when the first sentence is slow). */
  speakFiller: () => void;
  /** Barge-in: stop speaking and drop everything queued (incl. filler). */
  cancel: () => void;
}

export interface TtsOptions {
  synth?: SpeechSynthesis | null;
  makeUtterance?: (text: string) => SpeechSynthesisUtterance;
  /** Called when speaking starts/stops — drives barge-in enablement + UI. */
  onSpeakingChange?: (speaking: boolean) => void;
  fillers?: string[];
}

const DEFAULT_FILLERS = ["Right.", "Okay.", "Got it."];
// Pulls leading complete sentences (ending in . ! ?); partials stay buffered.
const SENTENCE_RE = /[^.!?]*[.!?]+[\s"')\]]*/g;

export function createTtsPlayer(options: TtsOptions = {}): TtsPlayer {
  const synth =
    options.synth ?? (typeof window !== "undefined" ? window.speechSynthesis : null);
  const makeUtterance =
    options.makeUtterance ?? ((text: string) => new SpeechSynthesisUtterance(text));
  const onSpeakingChange = options.onSpeakingChange;
  const fillers = options.fillers ?? DEFAULT_FILLERS;

  let buffer = "";
  let pending = 0;
  let speaking = false;
  let fillerIdx = 0;

  function setSpeaking(next: boolean) {
    if (next !== speaking) {
      speaking = next;
      onSpeakingChange?.(next);
    }
  }

  function speakText(raw: string) {
    const text = raw.trim();
    if (text === "" || !synth) return;
    const utterance = makeUtterance(text);
    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => {
      pending = Math.max(0, pending - 1);
      if (pending === 0) setSpeaking(false);
    };
    pending += 1;
    synth.speak(utterance);
  }

  function drainSentences() {
    SENTENCE_RE.lastIndex = 0;
    let match: RegExpExecArray | null;
    let consumed = 0;
    while ((match = SENTENCE_RE.exec(buffer)) !== null) {
      speakText(match[0]);
      consumed = SENTENCE_RE.lastIndex;
    }
    if (consumed > 0) buffer = buffer.slice(consumed);
  }

  return {
    push(fragment: string) {
      buffer += fragment;
      drainSentences();
    },
    end() {
      if (buffer.trim() !== "") {
        speakText(buffer);
        buffer = "";
      }
    },
    speakFiller() {
      speakText(fillers[fillerIdx % fillers.length]);
      fillerIdx += 1;
    },
    cancel() {
      buffer = "";
      pending = 0;
      setSpeaking(false);
      synth?.cancel();
    },
  };
}
