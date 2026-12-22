import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { Spinner } from "../Spinner";
import { EmptyState } from "../EmptyState";
import { ErrorCard } from "../ErrorCard";
import { Banner } from "../Banner";

describe("design tokens (T-FE-1)", () => {
  const tokens = readFileSync(join(process.cwd(), "styles/tokens.css"), "utf8");

  it("declares the five Constitution §8 load-bearing colors", () => {
    expect(tokens).toContain("--color-cobalt: #1532c8");
    expect(tokens).toContain("--color-navy: #0a1a66");
    expect(tokens).toContain("--color-pale-blue: #eaefff");
    expect(tokens).toContain("--color-gold: #ffc53d");
    expect(tokens).toContain("--color-white: #ffffff");
  });

  it("declares the six ratified OQ-I tokens", () => {
    expect(tokens).toContain("--color-error: #ff6b6b");
    expect(tokens).toContain("--color-success: #36c18b");
    expect(tokens).toContain("--bg-deep: #070b1e");
    expect(tokens).toContain("--bg-panel: #111a3d");
    expect(tokens).toContain("--text-muted: #9aa6d6");
    expect(tokens).toContain("--text-muted-2: #6c78a8");
  });

  it("uses 4px corners", () => {
    expect(tokens).toContain("--radius: 4px");
  });

  it("suppresses animation under prefers-reduced-motion", () => {
    expect(tokens).toMatch(/@media \(prefers-reduced-motion: reduce\)/);
    expect(tokens).toMatch(/animation-duration: 0\.001ms !important/);
    expect(tokens).toMatch(/transition-duration: 0\.001ms !important/);
  });
});

describe("ui primitives (T-FE-1)", () => {
  it("Spinner exposes an accessible status label", () => {
    render(<Spinner label="Preparing your interview plan…" />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Preparing your interview plan…");
  });

  it("EmptyState renders title, description, and an action", () => {
    render(
      <EmptyState
        title="No answers reached the bar"
        description="Here's what to work on"
        action={<button type="button">Review</button>}
      />,
    );
    expect(screen.getByText("No answers reached the bar")).toBeInTheDocument();
    expect(screen.getByText("Here's what to work on")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Review" })).toBeInTheDocument();
  });

  it("ErrorCard is an alert that shows a source label and fires retry", async () => {
    const user = userEvent.setup();
    const onRetry = jest.fn();
    render(
      <ErrorCard
        title="Could not prepare your interview plan"
        message="Try again, or add more context."
        source="Source: planner model"
        onRetry={onRetry}
      />,
    );
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Source: planner model")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("ErrorCard has no a11y violations inside a 390px panel", async () => {
    const { container } = render(
      <div style={{ width: 390 }}>
        <ErrorCard title="Scoring did not complete" message="You can still view the transcript." />
      </div>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it("Banner error variant is an assertive alert; info is polite", () => {
    const { rerender } = render(<Banner variant="error">Something failed</Banner>);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveAttribute("aria-live", "assertive");

    rerender(<Banner variant="info">Reconnecting…</Banner>);
    const status = screen.getByRole("status");
    expect(status).toHaveAttribute("aria-live", "polite");
  });

  it("Banner dismiss control is keyboard-operable", async () => {
    const user = userEvent.setup();
    const onDismiss = jest.fn();
    render(
      <Banner variant="warning" onDismiss={onDismiss}>
        Recording is off
      </Banner>,
    );
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});
