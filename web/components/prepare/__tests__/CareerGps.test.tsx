// CareerGps (command-center spec §5.4, PDF p6). Presentational Career-GPS route
// screen: one H1, the "Career GPS" eyebrow + subtitle, a Covered / Still-to-do
// legend, the reused TransitMap (a labelled role=img), and the cobalt "Docker"
// detail card (gold "Needs improvement" marker + next step + saved-jobs row +
// gold "Add to my plan" CTA). axe guards a11y at the component level.

import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";

import { CareerGps } from "../CareerGps";

describe("CareerGps (Career GPS route, PDF p6)", () => {
  it("renders exactly one H1 with the route title, plus the eyebrow + subtitle", () => {
    render(<CareerGps />);
    const h1s = screen.getAllByRole("heading", { level: 1 });
    expect(h1s).toHaveLength(1);
    expect(h1s[0]).toHaveTextContent("Your route to GenAI Engineer");
    expect(screen.getByText("Career GPS")).toBeInTheDocument();
    expect(
      screen.getByText(/Six stops left, about 13 hours of work\./),
    ).toBeInTheDocument();
  });

  it("shows the Covered / Still-to-do legend", () => {
    render(<CareerGps />);
    expect(screen.getByText("Covered")).toBeInTheDocument();
    expect(screen.getByText("Still to do")).toBeInTheDocument();
  });

  it("renders the reused TransitMap as a single labelled image", () => {
    render(<CareerGps />);
    expect(
      screen.getByRole("img", { name: /Sample Career-GPS route to GenAI Engineer/i }),
    ).toBeInTheDocument();
  });

  it("renders the Docker detail card with its verdict, next step, and saved-jobs count", () => {
    render(<CareerGps />);
    expect(
      screen.getByRole("heading", { name: /^docker$/i }),
    ).toBeInTheDocument();
    expect(screen.getByText("Needs improvement")).toBeInTheDocument();
    expect(
      screen.getByText(/You build images, but multi-stage builds trip you up\./),
    ).toBeInTheDocument();
    expect(screen.getByText("Next step")).toBeInTheDocument();
    expect(
      screen.getByText(/Containerize your RAG project, 60 min\./),
    ).toBeInTheDocument();
    expect(screen.getByText("Saved jobs that ask for it")).toBeInTheDocument();
    expect(screen.getByText("5 of 8")).toBeInTheDocument();
  });

  it("offers the single gold primary action", () => {
    render(<CareerGps />);
    expect(screen.getByText("Add to my plan")).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(<CareerGps />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
