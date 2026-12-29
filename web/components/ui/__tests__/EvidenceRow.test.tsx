// EvidenceRow (spec §4.5). A skill, its source, and a right-aligned status
// label. The status marker is decorative (aria-hidden) — meaning is in the text,
// so the verdict must be readable without color. axe guards contrast/semantics.

import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";

import { EvidenceRow } from "../EvidenceRow";

describe("EvidenceRow", () => {
  it("renders the skill, source, and the verdict text", () => {
    render(
      <EvidenceRow
        skill="Docker"
        source="Practice lab, 2 Dec"
        status="needs-improvement"
      />,
    );
    expect(screen.getByText("Docker")).toBeInTheDocument();
    expect(screen.getByText("Practice lab, 2 Dec")).toBeInTheDocument();
    expect(screen.getByText("Needs improvement")).toBeInTheDocument();
  });

  it("carries the verdict in text for each status (not color alone)", () => {
    const { rerender } = render(
      <EvidenceRow skill="RAG" source="Project" status="demonstrated" />,
    );
    expect(screen.getByText("Demonstrated")).toBeInTheDocument();

    rerender(<EvidenceRow skill="CI/CD" source="None" status="no-evidence" />);
    expect(screen.getByText("No evidence")).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(
      <EvidenceRow skill="Python" source="3 repositories" status="claimed" />,
    );
    expect(await axe(container)).toHaveNoViolations();
  });
});
