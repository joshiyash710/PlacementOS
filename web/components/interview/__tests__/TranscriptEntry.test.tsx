import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TranscriptEntry } from "../TranscriptEntry";
import type { TranscriptEntry as Entry } from "@/stores/sessionStore";

// Harness mirrors how InterviewRoom owns the entry: onRescore persists and then
// patches the entry with the SERVER's score (never a client guess).
function Harness({ initial, spy }: { initial: Entry; spy: jest.Mock }) {
  const [entry, setEntry] = useState<Entry>(initial);
  const onRescore = async (turnId: string, text: string) => {
    spy(turnId, text);
    setEntry((e) => ({ ...e, text, score: 3.4, promptVersion: "judge-v2" }));
  };
  return (
    <ul>
      <TranscriptEntry entry={entry} onRescore={onRescore} />
    </ul>
  );
}

const studentEntry: Entry = {
  id: "e1",
  speaker: "student",
  text: "I used embeddings",
  score: 2,
  turnId: "t1",
};

describe("TranscriptEntry (T-FE-7, spec §8.3 / AC-7)", () => {
  it("edits a student turn and swaps in the server re-score", async () => {
    const user = userEvent.setup();
    const spy = jest.fn();
    render(<Harness initial={studentEntry} spy={spy} />);

    expect(screen.getByText("2.0/5")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit" }));
    const box = screen.getByLabelText(/correct your answer/i);
    await user.clear(box);
    await user.type(box, "I used a FAISS vector store with retrieval");
    await user.click(screen.getByRole("button", { name: "Save" }));

    // Correction is POSTed (not a silent client overwrite).
    expect(spy).toHaveBeenCalledWith("t1", "I used a FAISS vector store with retrieval");
    expect(await screen.findByText(/correction saved/i)).toBeInTheDocument();

    // Server-returned score + prompt_version replace the old values.
    expect(await screen.findByText("3.4/5")).toBeInTheDocument();
    expect(screen.getByText(/scored by judge-v2/i)).toBeInTheDocument();
  });

  it("shows a loading chip while a score is pending", () => {
    render(
      <ul>
        <TranscriptEntry entry={{ ...studentEntry, score: null }} />
      </ul>,
    );
    expect(screen.getByText("Scoring…")).toBeInTheDocument();
  });

  it("is not editable without a server turn id", () => {
    render(
      <ul>
        <TranscriptEntry entry={{ ...studentEntry, turnId: null }} onRescore={async () => {}} />
      </ul>,
    );
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("renders interviewer turns without a score chip or edit control", () => {
    render(
      <ul>
        <TranscriptEntry
          entry={{ id: "q1", speaker: "ai", text: "What did you build?", score: null }}
          onRescore={async () => {}}
        />
      </ul>,
    );
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByText("Scoring…")).not.toBeInTheDocument();
  });
});
