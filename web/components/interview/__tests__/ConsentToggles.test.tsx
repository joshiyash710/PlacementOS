import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { ConsentToggles } from "../ConsentToggles";
import { DEFAULT_CONSENT, type ConsentState } from "@/lib/consents";

// Controlled harness so aria-checked reflects interaction, mirroring how
// SetupForm (T-FE-3) will own the state.
function Harness({ initial = DEFAULT_CONSENT }: { initial?: ConsentState }) {
  const [value, setValue] = useState<ConsentState>(initial);
  return <ConsentToggles value={value} onChange={setValue} />;
}

describe("ConsentToggles (T-FE-2, spec §8.6 / FR-I1)", () => {
  it("renders four independent switches, never a blanket checkbox", () => {
    render(<Harness />);
    expect(screen.getAllByRole("switch")).toHaveLength(4);
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
  });

  it("defaults to mic ON and the other three OFF", () => {
    render(<Harness />);
    expect(screen.getByRole("switch", { name: /microphone/i })).toBeChecked();
    expect(
      screen.getByRole("switch", { name: /save full session recording/i }),
    ).not.toBeChecked();
    expect(
      screen.getByRole("switch", { name: /keep a specific clip/i }),
    ).not.toBeChecked();
    expect(
      screen.getByRole("switch", { name: /publish a clip/i }),
    ).not.toBeChecked();
  });

  it("gives every switch an accessible description", () => {
    render(<Harness />);
    for (const sw of screen.getAllByRole("switch")) {
      const descId = sw.getAttribute("aria-describedby");
      expect(descId).toBeTruthy();
      expect(document.getElementById(descId as string)).toHaveTextContent(/\S/);
    }
  });

  it("is keyboard-operable: Space on a focused switch toggles it", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const save = screen.getByRole("switch", {
      name: /save full session recording/i,
    });
    expect(save).not.toBeChecked();

    save.focus();
    expect(save).toHaveFocus();
    await user.keyboard(" ");
    expect(save).toBeChecked();
  });

  it("toggles independently — flipping one does not change the others", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const publish = screen.getByRole("switch", { name: /publish a clip/i });
    const mic = screen.getByRole("switch", { name: /microphone/i });

    await user.click(publish);
    expect(publish).toBeChecked();
    expect(mic).toBeChecked(); // unchanged
    expect(
      screen.getByRole("switch", { name: /keep a specific clip/i }),
    ).not.toBeChecked();
  });

  it("has no a11y violations inside a 390px panel", async () => {
    const { container } = render(
      <div style={{ width: 390 }}>
        <Harness />
      </div>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it("uses only Navy (off) / Cobalt (on) for the track — never Gold", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const mic = screen.getByRole("switch", { name: /microphone/i });
    // ON by default → cobalt, not gold.
    expect(mic.className).toContain("bg-cobalt");
    expect(mic.className).not.toContain("gold");
    await user.click(mic); // turn OFF → neutral track (not cobalt, not gold)
    expect(mic.className).toContain("bg-line-strong");
    expect(mic.className).not.toContain("bg-cobalt");

    const off = screen.getByRole("switch", { name: /keep a specific clip/i });
    expect(off.className).toContain("bg-line-strong");
  });
});
