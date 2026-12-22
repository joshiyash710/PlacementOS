import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EquipmentCheck } from "../EquipmentCheck";

describe("EquipmentCheck (T-FE-3, spec §8.1)", () => {
  it("reports the mic ready after a successful check", async () => {
    const user = userEvent.setup();
    const checkMic = jest.fn(async () => "ok" as const);
    render(<EquipmentCheck checkMic={checkMic} online />);

    await user.click(screen.getByRole("button", { name: /check microphone/i }));
    expect(await screen.findByText(/microphone ready/i)).toBeInTheDocument();
    expect(checkMic).toHaveBeenCalledTimes(1);
  });

  it("offers typed answers when the mic is blocked (not an error)", async () => {
    const user = userEvent.setup();
    const checkMic = jest.fn(async () => "blocked" as const);
    render(<EquipmentCheck checkMic={checkMic} online />);

    await user.click(screen.getByRole("button", { name: /check microphone/i }));
    expect(await screen.findByText(/answer by typing/i)).toBeInTheDocument();
  });

  it("warns when offline", () => {
    render(<EquipmentCheck online={false} />);
    expect(screen.getByText(/offline/i)).toBeInTheDocument();
  });
});
