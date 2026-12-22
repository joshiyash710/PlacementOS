import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CoachingSheet } from "../CoachingSheet";
import type { CoachingSheet as Sheet } from "@/lib/coaching";

const sheet: Sheet = {
  introduction: "I'm a final-year student who built a RAG service.",
  coaching: [
    {
      question: "How does retrieval work?",
      model_answer_covers: ["chunking", "embeddings"],
      improvements: ["name the vector store"],
      practice: "Explain retrieval in 60 seconds.",
    },
  ],
};

describe("CoachingSheet (T-FE-10, spec §8.5 / FR-G3/G4)", () => {
  it("generates on demand and shows the sheet", async () => {
    const user = userEvent.setup();
    const generateFn = jest.fn(async () => sheet);
    render(
      <CoachingSheet sessionId="s1" generateFn={generateFn as never} downloadFn={() => {}} />,
    );

    await user.click(screen.getByRole("button", { name: /generate my prep sheet/i }));

    expect(generateFn).toHaveBeenCalledWith("s1", expect.anything());
    expect(await screen.findByText(/i'm a final-year student/i)).toBeInTheDocument();
    expect(screen.getByText("How does retrieval work?")).toBeInTheDocument();
    expect(screen.getByText("chunking")).toBeInTheDocument();
    expect(screen.getByText(/explain retrieval in 60 seconds/i)).toBeInTheDocument();
  });

  it("always shows the private banner and uses no hiring language", () => {
    render(<CoachingSheet sessionId="s1" generateFn={jest.fn() as never} downloadFn={() => {}} />);
    expect(screen.getByText(/never shown on your proof card/i)).toBeInTheDocument();
    // UI chrome must not promise a hiring outcome (FR-G4 / Rule 4).
    expect(screen.queryByText(/hired|hiring|odds|chance of/i)).not.toBeInTheDocument();
  });

  it("downloads a Markdown prep sheet", async () => {
    const user = userEvent.setup();
    const downloadFn = jest.fn();
    render(
      <CoachingSheet sessionId="s1" generateFn={jest.fn(async () => sheet) as never} downloadFn={downloadFn} />,
    );
    await user.click(screen.getByRole("button", { name: /generate my prep sheet/i }));
    await screen.findByText(/i'm a final-year student/i);

    await user.click(screen.getByRole("button", { name: /download prep sheet/i }));
    expect(downloadFn).toHaveBeenCalledTimes(1);
    const [filename, markdown] = downloadFn.mock.calls[0];
    expect(filename).toBe("prep-sheet.md");
    expect(markdown).toContain("Suggested introduction");
  });

  it("shows an error state that leaves the report unaffected", async () => {
    const user = userEvent.setup();
    const generateFn = jest.fn(async () => {
      throw new Error("boom");
    });
    render(
      <CoachingSheet sessionId="s1" generateFn={generateFn as never} downloadFn={() => {}} />,
    );
    await user.click(screen.getByRole("button", { name: /generate my prep sheet/i }));
    expect(await screen.findByText(/could not generate coaching/i)).toBeInTheDocument();
  });
});
