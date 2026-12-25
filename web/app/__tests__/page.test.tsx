// Home / landing (`/`, public) — design-system alignment. Verifies the key
// locked sections render (hero headline + gold primary CTA, the "Paste a job"
// section with the labelled sample job, the four-column "Honest by design"
// row, and the footer CTA band) and that the page is axe-clean with a correct
// heading order.

import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";

import HomePage from "../page";

describe("HomePage (landing, signed-out)", () => {
  it("renders the hero headline and the gold primary CTA to sign-up", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { level: 1, name: /know where you stand/i })
    ).toBeInTheDocument();
    const cta = screen.getAllByRole("link", { name: /build your profile/i });
    expect(cta.length).toBeGreaterThan(0);
    cta.forEach((link) => expect(link).toHaveAttribute("href", "/login"));
  });

  it("shows the paste-a-job section with the labelled sample job and the gap chip", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { name: /paste a job\. see what you can prove/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/we are hiring a genai intern/i)).toBeInTheDocument();
    expect(screen.getByText(/prepare first/i)).toBeInTheDocument();
    // Sample data is labelled (honest fixtures).
    expect(screen.getByText(/sample data/i)).toBeInTheDocument();
  });

  it("renders the four Honest-by-design columns", () => {
    render(<HomePage />);
    ["Sources on every answer", "You own your data", "You approve every action", "No hiring odds"].forEach(
      (title) => expect(screen.getByRole("heading", { name: title })).toBeInTheDocument()
    );
  });

  it("labels the decorative hero illustration for assistive tech", () => {
    render(<HomePage />);
    expect(screen.getByRole("img", { name: /layered illustration/i })).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(<HomePage />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
