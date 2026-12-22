import { useSessionStore } from "../sessionStore";

function fresh() {
  useSessionStore.getState().reset();
  return useSessionStore.getState();
}

describe("sessionStore (T-FE-4)", () => {
  it("starts connecting with empty caption and unknown source", () => {
    const s = fresh();
    expect(s.status).toBe("connecting");
    expect(s.caption).toBe("");
    expect(s.sourcePath).toBeNull();
    expect(s.transcript).toEqual([]);
  });

  it("accumulates streamed deltas into the caption and goes live", () => {
    fresh().appendDelta("Tell me ");
    useSessionStore.getState().appendDelta("about your code.");
    expect(useSessionStore.getState().caption).toBe("Tell me about your code.");
    expect(useSessionStore.getState().status).toBe("live");
  });

  it("sets source, level, and remaining from frames", () => {
    const s = fresh();
    s.setSource("app/rag.py");
    s.setLevel(3);
    s.setRemaining(2);
    const next = useSessionStore.getState();
    expect(next.sourcePath).toBe("app/rag.py");
    expect(next.level).toBe(3);
    expect(next.remaining).toBe(2);
  });

  it("assigns ids to transcript entries and keeps order", () => {
    const s = fresh();
    s.addTranscriptEntry({ speaker: "ai", text: "Q1", score: null });
    s.addTranscriptEntry({ speaker: "student", text: "A1", score: null });
    const t = useSessionStore.getState().transcript;
    expect(t).toHaveLength(2);
    expect(t[0].id).not.toBe(t[1].id);
    expect(t.map((e) => e.speaker)).toEqual(["ai", "student"]);
  });

  it("updateTranscriptEntry patches a single entry in place", () => {
    const s = fresh();
    s.addTranscriptEntry({ speaker: "student", text: "orig", score: null });
    const id = useSessionStore.getState().transcript[0].id;
    s.updateTranscriptEntry(id, { text: "fixed", score: 3.4, promptVersion: "judge-v2" });
    const entry = useSessionStore.getState().transcript[0];
    expect(entry).toMatchObject({ text: "fixed", score: 3.4, promptVersion: "judge-v2" });
  });

  it("finishTurn flushes the caption to the transcript and ends", () => {
    const s = fresh();
    s.appendDelta("A final question?");
    s.finishTurn("Thanks for your time.");
    const next = useSessionStore.getState();
    expect(next.status).toBe("done");
    expect(next.closingText).toBe("Thanks for your time.");
    expect(next.caption).toBe("");
    expect(next.transcript.at(-1)).toMatchObject({
      speaker: "ai",
      text: "A final question?",
    });
  });

  it("reset returns to the initial state", () => {
    const s = fresh();
    s.appendDelta("x");
    s.setLevel(4);
    s.reset();
    const next = useSessionStore.getState();
    expect(next.caption).toBe("");
    expect(next.level).toBeNull();
    expect(next.status).toBe("connecting");
  });
});
