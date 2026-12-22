import { act, fireEvent, render, screen } from "@testing-library/react";
import { ConversationStage } from "../ConversationStage";

describe("ConversationStage (T-FE-8, spec §8.2/§16, FR-B7)", () => {
  it("shows the caption and an always-visible source chip when not thinking", () => {
    render(
      <ConversationStage caption="What did you build?" level={2} sourcePath={null} />,
    );
    expect(screen.getByText("What did you build?")).toBeInTheDocument();
    expect(screen.getByText(/source:\s*unknown/i)).toBeInTheDocument();
    expect(screen.getByText(/level 2 · justify/i)).toBeInTheDocument();
  });

  it("runs the waiting ladder: filler at 800ms, processing at 2s, Skip at 5s", () => {
    jest.useFakeTimers();
    try {
      const speakFiller = jest.fn();
      const onSkip = jest.fn();
      render(
        <ConversationStage
          caption=""
          level={null}
          sourcePath={null}
          thinking
          speakFiller={speakFiller}
          onSkip={onSkip}
        />,
      );

      act(() => jest.advanceTimersByTime(800));
      expect(speakFiller).toHaveBeenCalledTimes(1);

      act(() => jest.advanceTimersByTime(1200)); // 2.0s total
      expect(screen.getByText(/still processing/i)).toBeInTheDocument();

      act(() => jest.advanceTimersByTime(3000)); // 5.0s total
      expect(screen.getByText(/taking longer than usual/i)).toBeInTheDocument();

      const skip = screen.getByRole("button", { name: /skip this question/i });
      fireEvent.click(skip);
      expect(onSkip).toHaveBeenCalledTimes(1);
    } finally {
      jest.useRealTimers();
    }
  });

  it("clears the waiting timers once thinking ends (no late filler)", () => {
    jest.useFakeTimers();
    try {
      const speakFiller = jest.fn();
      const { rerender } = render(
        <ConversationStage caption="" level={null} sourcePath={null} thinking speakFiller={speakFiller} />,
      );
      rerender(
        <ConversationStage
          caption="Here is the next question."
          level={null}
          sourcePath={null}
          thinking={false}
          speakFiller={speakFiller}
        />,
      );
      act(() => jest.advanceTimersByTime(1000));
      expect(speakFiller).not.toHaveBeenCalled();
      expect(screen.getByText("Here is the next question.")).toBeInTheDocument();
    } finally {
      jest.useRealTimers();
    }
  });
});
