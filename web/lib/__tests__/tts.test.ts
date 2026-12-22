import { createTtsPlayer } from "../tts";

interface FakeUtterance {
  text: string;
  onstart: (() => void) | null;
  onend: (() => void) | null;
}

function fakeSynth() {
  const utterances: FakeUtterance[] = [];
  const cancel = jest.fn();
  const synth = {
    speak: jest.fn((u: FakeUtterance) => {
      utterances.push(u);
      u.onstart?.();
    }),
    cancel,
  } as unknown as SpeechSynthesis;
  const makeUtterance = (text: string): SpeechSynthesisUtterance =>
    ({ text, onstart: null, onend: null }) as unknown as SpeechSynthesisUtterance;
  const spoken = () => utterances.map((u) => u.text);
  return { synth, makeUtterance, utterances, spoken, cancel };
}

describe("createTtsPlayer (T-FE-8, FR-B6)", () => {
  it("speaks the first complete sentence before the full reply arrives", () => {
    const { synth, makeUtterance, spoken } = fakeSynth();
    const tts = createTtsPlayer({ synth, makeUtterance });

    tts.push("Tell me about your pipeline. How did ");
    expect(spoken()).toEqual(["Tell me about your pipeline."]);

    tts.push("you index it?");
    expect(spoken()).toEqual([
      "Tell me about your pipeline.",
      "How did you index it?",
    ]);
  });

  it("flushes a trailing unterminated fragment on end()", () => {
    const { synth, makeUtterance, spoken } = fakeSynth();
    const tts = createTtsPlayer({ synth, makeUtterance });
    tts.push("No terminal punctuation yet");
    expect(spoken()).toEqual([]);
    tts.end();
    expect(spoken()).toEqual(["No terminal punctuation yet"]);
  });

  it("reports speaking start and stop", () => {
    const { synth, makeUtterance, utterances } = fakeSynth();
    const changes: boolean[] = [];
    const tts = createTtsPlayer({
      synth,
      makeUtterance,
      onSpeakingChange: (s) => changes.push(s),
    });
    tts.push("Hello there.");
    expect(changes[0]).toBe(true);
    utterances[0].onend?.();
    expect(changes).toContain(false);
  });

  it("speaks a filler word", () => {
    const { synth, makeUtterance, spoken } = fakeSynth();
    const tts = createTtsPlayer({ synth, makeUtterance, fillers: ["Right."] });
    tts.speakFiller();
    expect(spoken()).toEqual(["Right."]);
  });

  it("barge-in cancels the synth and clears the buffer", () => {
    const { synth, makeUtterance, cancel } = fakeSynth();
    const tts = createTtsPlayer({ synth, makeUtterance });
    tts.push("A long answer that keeps going");
    tts.cancel();
    expect(cancel).toHaveBeenCalledTimes(1);
    // Buffer cleared — end() after cancel speaks nothing.
    const before = (synth.speak as jest.Mock).mock.calls.length;
    tts.end();
    expect((synth.speak as jest.Mock).mock.calls.length).toBe(before);
  });
});
