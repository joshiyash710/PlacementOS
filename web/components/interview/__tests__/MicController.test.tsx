import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MicController } from "../MicController";
import type { MicEngine } from "@/lib/micEngine";

function fakeEngine() {
  let onSample: ((rms: number, at: number) => void) | null = null;
  const blob = new Blob(["audio"], { type: "audio/webm" });
  const engine: MicEngine = {
    start: jest.fn(async (cb) => {
      onSample = cb;
    }),
    stop: jest.fn(async () => blob),
    dispose: jest.fn(),
  };
  return { engine, emit: (rms: number, at: number) => onSample?.(rms, at), blob };
}

/** Drive the VAD through a real-speech segment that ends after the pause. */
async function speakRealAnswer(emit: (rms: number, at: number) => void) {
  await act(async () => {
    emit(0.05, 0); // onset (speech-start)
    emit(0.03, 800); // still talking
    emit(0.005, 2700); // 1.9s silence → speech-end (800ms ≥ 600ms gate)
  });
}

describe("MicController (T-FE-5, AC-9)", () => {
  it("uploads and reports a transcript after real speech", async () => {
    const user = userEvent.setup();
    const { engine, emit } = fakeEngine();
    const uploadFn = jest.fn(async () => ({ text: "I built a RAG service", low_confidence: false }));
    const onAnswer = jest.fn();

    render(
      <MicController
        sessionId="s1"
        onAnswer={onAnswer}
        onMicBlocked={() => {}}
        createEngine={() => engine}
        uploadFn={uploadFn as never}
      />,
    );
    await user.click(screen.getByRole("button", { name: /microphone/i }));
    await speakRealAnswer(emit);

    await waitFor(() =>
      expect(onAnswer).toHaveBeenCalledWith({
        text: "I built a RAG service",
        low_confidence: false,
      }),
    );
    expect(uploadFn).toHaveBeenCalledWith("s1", expect.any(Blob), expect.anything());
  });

  it("never uploads near-silence", async () => {
    const user = userEvent.setup();
    const { engine, emit } = fakeEngine();
    const uploadFn = jest.fn();
    const onAnswer = jest.fn();

    render(
      <MicController
        sessionId="s1"
        onAnswer={onAnswer}
        onMicBlocked={() => {}}
        createEngine={() => engine}
        uploadFn={uploadFn as never}
      />,
    );
    await user.click(screen.getByRole("button", { name: /microphone/i }));
    await act(async () => {
      for (let t = 0; t <= 3000; t += 100) emit(0.005, t);
    });

    expect(uploadFn).not.toHaveBeenCalled();
    expect(onAnswer).not.toHaveBeenCalled();
  });

  it("pauses silence auto-advance while the type panel is active (FR-C6)", async () => {
    const user = userEvent.setup();
    const { engine, emit } = fakeEngine();
    const uploadFn = jest.fn();
    const onAnswer = jest.fn();

    render(
      <MicController
        sessionId="s1"
        paused
        onAnswer={onAnswer}
        onMicBlocked={() => {}}
        createEngine={() => engine}
        uploadFn={uploadFn as never}
      />,
    );
    await user.click(screen.getByRole("button", { name: /microphone/i }));
    await speakRealAnswer(emit);

    // Real speech ended, but typing is active → no auto-upload.
    expect(uploadFn).not.toHaveBeenCalled();
    expect(onAnswer).not.toHaveBeenCalled();
  });

  it("barges in — cancels TTS on speech onset while the AI is speaking", async () => {
    const user = userEvent.setup();
    const { engine, emit } = fakeEngine();
    const cancelSpeech = jest.fn();
    const onBargeIn = jest.fn();

    render(
      <MicController
        sessionId="s1"
        aiSpeaking
        onAnswer={() => {}}
        onMicBlocked={() => {}}
        createEngine={() => engine}
        cancelSpeech={cancelSpeech}
        onBargeIn={onBargeIn}
      />,
    );
    await user.click(screen.getByRole("button", { name: /microphone/i }));
    await act(async () => {
      emit(0.05, 0); // speech onset
    });

    expect(cancelSpeech).toHaveBeenCalledTimes(1);
    expect(onBargeIn).toHaveBeenCalledTimes(1);
  });

  it("falls back to typed answers when the mic is blocked", async () => {
    const user = userEvent.setup();
    const engine: MicEngine = {
      start: jest.fn(async () => {
        throw new Error("NotAllowedError");
      }),
      stop: jest.fn(),
      dispose: jest.fn(),
    };
    const onMicBlocked = jest.fn();

    render(
      <MicController
        sessionId="s1"
        onAnswer={() => {}}
        onMicBlocked={onMicBlocked}
        createEngine={() => engine}
      />,
    );
    await user.click(screen.getByRole("button", { name: /microphone/i }));
    await waitFor(() => expect(onMicBlocked).toHaveBeenCalledTimes(1));
  });

  it("is a 48x48 target; Gold ring appears only while listening (OQ-J)", async () => {
    const user = userEvent.setup();
    const { engine } = fakeEngine();
    render(
      <MicController
        sessionId="s1"
        onAnswer={() => {}}
        onMicBlocked={() => {}}
        createEngine={() => engine}
      />,
    );
    const idle = screen.getByRole("button", { name: /microphone/i });
    expect(idle.className).toContain("h-12");
    expect(idle.className).toContain("w-12");
    expect(idle.className).not.toContain("ring-gold");

    await user.click(idle);
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /stop and send/i }).className,
      ).toContain("ring-gold"),
    );
  });
});
