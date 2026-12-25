// Component library (spec §4): Button / Card / Badge / Status. Verifies the
// variant surface, the button-as-link vs button-as-button behavior, the gold
// discipline, and that compositions are axe-clean.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";

import { Button } from "../Button";
import { Card } from "../Card";
import { Badge } from "../Badge";
import { StatusTag } from "../Status";

describe("Button (spec §4.1)", () => {
  it("renders an anchor when href is given and fires onClick when a button", async () => {
    const user = userEvent.setup();
    const onClick = jest.fn();
    const { rerender } = render(
      <Button href="/login" variant="primary-gold">
        Build your profile
      </Button>,
    );
    const link = screen.getByRole("link", { name: /build your profile/i });
    expect(link).toHaveAttribute("href", "/login");
    expect(link.className).toContain("bg-gold");

    rerender(
      <Button variant="primary" onClick={onClick}>
        Go
      </Button>,
    );
    const btn = screen.getByRole("button", { name: "Go" });
    expect(btn).toHaveAttribute("type", "button");
    expect(btn.className).toContain("bg-cobalt");
    await user.click(btn);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("outline + link variants carry their expected classes", () => {
    const { rerender } = render(<Button variant="outline">Scan again</Button>);
    expect(screen.getByRole("button").className).toContain("border-cobalt");
    rerender(<Button variant="link">See how it works</Button>);
    expect(screen.getByRole("button").className).toContain("underline");
  });
});

describe("Card (spec §4.2)", () => {
  it("applies the variant surface and large radius for feature size", () => {
    const { container } = render(
      <Card variant="brand" size="feature">
        hi
      </Card>,
    );
    const el = container.firstChild as HTMLElement;
    expect(el.className).toContain("bg-surface-brand");
    expect(el.className).toContain("rounded-lg");
  });
});

describe("Badge (spec §4.3)", () => {
  it("prepare tone is gold (gap signal); apply-now is cobalt", () => {
    const { rerender } = render(<Badge tone="prepare">Prepare first</Badge>);
    expect(screen.getByText("Prepare first").className).toContain("bg-gold");
    rerender(<Badge tone="apply-now">Apply now</Badge>);
    expect(screen.getByText("Apply now").className).toContain("bg-cobalt");
  });
});

describe("Status (spec §4.4)", () => {
  it("StatusTag shows the readable label and is axe-clean", async () => {
    const { container } = render(
      <ul>
        <li>
          <StatusTag status="demonstrated" />
        </li>
        <li>
          <StatusTag status="no-evidence" />
        </li>
      </ul>,
    );
    expect(screen.getByText("Demonstrated")).toBeInTheDocument();
    expect(screen.getByText("No evidence")).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });
});
