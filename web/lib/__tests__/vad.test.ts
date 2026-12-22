import { createVad, DEFAULT_VAD, rmsOf, type VadEvent } from "../vad";

describe("rmsOf", () => {
  it("is 0 for silence and positive for signal", () => {
    expect(rmsOf(new Float32Array([0, 0, 0]))).toBe(0);
    expect(rmsOf([0.5, -0.5])).toBeCloseTo(0.5);
  });
});

describe("createVad hysteresis (T-FE-5, FR-C1/C2)", () => {
  it("never starts a segment for near-silence (no upload trigger)", () => {
    const vad = createVad(DEFAULT_VAD);
    const events: (VadEvent | null)[] = [];
    for (let t = 0; t <= 3000; t += 100) events.push(vad.push(0.005, t));
    expect(events.every((e) => e === null)).toBe(true);
    expect(vad.isSpeaking()).toBe(false);
  });

  it("starts above the start threshold and stays via the lower continue threshold", () => {
    const vad = createVad(DEFAULT_VAD);
    expect(vad.push(0.05, 0)).toEqual({ type: "speech-start", at: 0 });
    // 0.03 is below start (0.04) but above continue (0.02): stays speaking, no new event.
    expect(vad.push(0.03, 50)).toBeNull();
    expect(vad.isSpeaking()).toBe(true);
  });

  it("ends a real-speech segment after the pause tolerance", () => {
    const vad = createVad(DEFAULT_VAD);
    vad.push(0.05, 0); // start
    vad.push(0.03, 800); // still talking until 800ms
    expect(vad.push(0.005, 900)).toBeNull(); // 100ms silence < 1800ms tolerance
    const end = vad.push(0.005, 2700); // 1900ms since last voice ≥ tolerance
    expect(end).toMatchObject({ type: "speech-end", realSpeech: true });
    expect((end as { speechMs: number }).speechMs).toBe(800);
  });

  it("flags a too-short blip as not real speech (never uploaded)", () => {
    const vad = createVad(DEFAULT_VAD);
    vad.push(0.05, 0); // brief onset
    vad.push(0.005, 100); // immediate silence
    const end = vad.push(0.005, 2000); // pause tolerance elapsed
    expect(end).toMatchObject({ type: "speech-end", realSpeech: false });
    expect((end as { speechMs: number }).speechMs).toBeLessThan(DEFAULT_VAD.minSpeechMs);
  });
});
