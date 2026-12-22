import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { InterviewRoom } from "../InterviewRoom";
import { useSessionStore } from "@/stores/sessionStore";
import type { LiveHandlers } from "@/lib/liveClient";

function makeConnect() {
  const ref: { handlers: LiveHandlers | null } = { handlers: null };
  const sent: unknown[] = [];
  const close = jest.fn();
  const connect = jest.fn((_sessionId: string, handlers: LiveHandlers) => {
    ref.handlers = handlers;
    return { send: (f: unknown) => sent.push(f), close };
  });
  return { connect, ref, sent, close };
}

beforeEach(() => {
  useSessionStore.getState().reset();
});

describe("InterviewRoom (T-FE-4, spec §8.2)", () => {
  it("connects to the live socket on mount", () => {
    const { connect } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);
    expect(connect).toHaveBeenCalledTimes(1);
    expect(connect.mock.calls[0][0]).toBe("s1");
  });

  it("renders streamed delta fragments in the caption", () => {
    const { connect, ref } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);
    act(() => {
      ref.handlers!.onFrame({ type: "delta", text: "Tell me about " });
      ref.handlers!.onFrame({ type: "delta", text: "your RAG pipeline." });
    });
    expect(
      screen.getByText("Tell me about your RAG pipeline."),
    ).toBeInTheDocument();
  });

  it("always shows the source chip — Unknown until a source frame arrives", () => {
    const { connect, ref } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);
    expect(screen.getByText(/source:\s*unknown/i)).toBeInTheDocument();
    act(() => ref.handlers!.onFrame({ type: "source", path: "app/rag.py" }));
    expect(screen.getByText(/source:\s*app\/rag\.py/i)).toBeInTheDocument();
  });

  it("marks the AI caption aria-live=off and the status line aria-live=polite", () => {
    const { connect } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);
    const caption = screen.getByText(/preparing the interview room/i);
    expect(caption).toHaveAttribute("aria-live", "off");
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
  });

  it("gives the mic button a 48x48 touch target", () => {
    const { connect } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);
    const mic = screen.getByRole("button", { name: /microphone/i });
    expect(mic.className).toContain("h-12");
    expect(mic.className).toContain("w-12");
  });

  it("sends a typed answer frame and records both turns in the transcript", async () => {
    const user = userEvent.setup();
    const { connect, ref, sent } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);

    act(() => ref.handlers!.onFrame({ type: "delta", text: "What did you build?" }));
    await user.click(screen.getByRole("button", { name: "Type my answer" }));
    await user.type(screen.getByLabelText(/type your answer/i), "A RAG service");
    await user.click(screen.getByRole("button", { name: "Send answer" }));

    expect(sent).toContainEqual({ type: "typed-answer", text: "A RAG service" });
    // Both the question and the answer are now in the transcript.
    const transcript = screen.getByRole("list", { name: "Transcript" });
    expect(transcript).toHaveTextContent("What did you build?");
    expect(transcript).toHaveTextContent("A RAG service");
  });

  it("attaches a turn-saved id to the student turn (enables re-score)", async () => {
    const user = userEvent.setup();
    const { connect, ref } = makeConnect();
    render(<InterviewRoom sessionId="s1" connect={connect as never} />);

    act(() => ref.handlers!.onFrame({ type: "delta", text: "What did you build?" }));
    await user.click(screen.getByRole("button", { name: "Type my answer" }));
    await user.type(screen.getByLabelText(/type your answer/i), "A RAG service");
    await user.click(screen.getByRole("button", { name: "Send answer" }));

    // No Edit control yet (no server turn id).
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();

    act(() => ref.handlers!.onFrame({ type: "turn-saved", turn_id: "t-123" }));

    // Now the student turn is editable.
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
  });

  it("closes the socket and calls onEnd when End is pressed", async () => {
    const user = userEvent.setup();
    const { connect, close } = makeConnect();
    const onEnd = jest.fn();
    render(<InterviewRoom sessionId="s1" connect={connect as never} onEnd={onEnd} />);
    await user.click(screen.getByRole("button", { name: "End" }));
    expect(close).toHaveBeenCalled();
    expect(onEnd).toHaveBeenCalledTimes(1);
  });
});
