// JobScan (command-center spec §5.3, PDF p7). Presentational job-scan detail:
// one H1, a cobalt job card with highlighted terms + legend, a gold "Prepare
// first" card, the evidence list (verdict + source per Rule 2), action buttons,
// and the mandatory Rule-4 disclaimer. Status is conveyed in text (not color
// alone), so queries assert on text; axe guards a11y at the component level.

import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";

import { JobScan } from "../JobScan";

describe("JobScan (opportunity / job scan, PDF p7)", () => {
  it("renders exactly one H1 with the role, and the company/closes line", () => {
    render(<JobScan />);
    const h1s = screen.getAllByRole("heading", { level: 1 });
    expect(h1s).toHaveLength(1);
    expect(h1s[0]).toHaveTextContent("GenAI Engineer Intern");
    expect(
      screen.getByText(/Northlane AI, Pune, hybrid\. Closes 14 December\./),
    ).toBeInTheDocument();
  });

  it("shows the header actions, Prepare-first card, and eligibility", () => {
    render(<JobScan />);
    expect(screen.getByText("Scan again")).toBeInTheDocument();
    expect(screen.getByText("Save job")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /prepare first/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /eligible to apply/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Checked against your profile/)).toBeInTheDocument();
  });

  it("lists every evidence row with its skill, source, and verdict (Rule 2)", () => {
    render(<JobScan />);
    // Skills (each also appears as a highlighted term in the job card, so the
    // skill name resolves to >= 1 node).
    for (const skill of ["RAG pipelines", "Python", "LangGraph", "Docker", "CI/CD"]) {
      expect(screen.getAllByText(skill).length).toBeGreaterThan(0);
    }
    // Sources (shown beside every verdict)
    expect(screen.getByText("Project and mock interview")).toBeInTheDocument();
    expect(screen.getByText("3 repositories")).toBeInTheDocument();
    expect(screen.getByText("On your resume only")).toBeInTheDocument();
    expect(screen.getByText("Practice lab, 2 Dec")).toBeInTheDocument();
    expect(screen.getByText("Nothing to go on yet")).toBeInTheDocument();
    // Verdicts (status carried in text)
    expect(screen.getAllByText("Demonstrated")).toHaveLength(2);
    expect(screen.getByText("Claimed")).toBeInTheDocument();
    expect(screen.getByText("Needs improvement")).toBeInTheDocument();
    expect(screen.getByText("No evidence")).toBeInTheDocument();
  });

  it("renders the legend and the Rule-4 disclaimer (no hiring odds)", () => {
    render(<JobScan />);
    expect(screen.getByText("You can prove it")).toBeInTheDocument();
    expect(screen.getByText("Claimed only")).toBeInTheDocument();
    expect(screen.getByText("Missing or weak")).toBeInTheDocument();
    expect(
      screen.getByText(/It does not predict whether you will be hired\./),
    ).toBeInTheDocument();
  });

  it("offers the two actions", () => {
    render(<JobScan />);
    expect(screen.getByText("Add Docker to my plan")).toBeInTheDocument();
    expect(screen.getByText("See it on my route")).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(<JobScan />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
