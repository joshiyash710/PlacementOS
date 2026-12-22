import { render, screen } from "@testing-library/react";
import { ReportView } from "../ReportView";
import type { InterviewReport } from "@/lib/report";

const baseReport: InterviewReport = {
  answers: [
    {
      turn_id: "t1",
      question: "How did you build the retrieval step?",
      answer: "I set up retrieval over my project documentation.",
      scores: {
        technical: 4,
        depth: 3,
        problem_solving: 3,
        practical: 4,
        weighted: 3.55,
      },
      quotes: {
        technical: "embedded chunks and queried a FAISS index",
        depth: null,
        problem_solving: "I tuned the top-k",
        practical: "ran it against real tickets",
      },
      verdict: "Solid, grounded explanation.",
    },
  ],
  skill_updates: [
    {
      skill: "RAG",
      old_status: "Claimed",
      new_status: "Verified",
      date: "2026-12-22",
      rules_version: "rules-v1",
    },
  ],
  closing_text: "You explained your own work clearly.",
  prompt_version: "judge-v2",
  rules_version: "rules-v1",
};

describe("ReportView (T-FE-9, spec §8.4 / AC-14 / FR-H3)", () => {
  it("renders four-part scores, evidence quotes, and skill deltas", () => {
    render(<ReportView report={baseReport} />);
    expect(screen.getByText(/technical accuracy: 4\/5/i)).toBeInTheDocument();
    expect(screen.getByText(/embedded chunks and queried a faiss index/i)).toBeInTheDocument();
    // A null quote shows an honest "not scored", not a fabricated quote.
    expect(screen.getByText(/depth: 3\/5/i)).toBeInTheDocument();
    expect(screen.getByText(/no supporting quote/i)).toBeInTheDocument();
    // Deterministic skill delta with date + rules version.
    expect(screen.getByText(/RAG/)).toBeInTheDocument();
    expect(screen.getByText(/Claimed → Verified/)).toBeInTheDocument();
    expect(screen.getByText(/2026-12-22/)).toBeInTheDocument();
    expect(screen.getByText(/scored by judge-v2 · rules rules-v1/i)).toBeInTheDocument();
  });

  it("NEVER renders an odds/probability field even if present (Rule 4 whitelist)", () => {
    const poisoned = {
      ...baseReport,
      hiring_probability: 0.87,
      answers: [{ ...baseReport.answers[0], hiring_probability: 0.91 }],
    } as unknown as InterviewReport;
    render(<ReportView report={poisoned} />);
    // The injected odds values/field are never read, so never rendered.
    expect(screen.queryByText(/0\.87|0\.91|hiring_probability/)).not.toBeInTheDocument();
  });

  it("shows an honest zero-answer state with no fabricated score", () => {
    render(
      <ReportView
        report={{ ...baseReport, answers: [], closing_text: "Too brief to assess." }}
      />,
    );
    expect(screen.getByText(/too short to assess/i)).toBeInTheDocument();
    expect(screen.queryByText(/\/5/)).not.toBeInTheDocument();
  });
});
