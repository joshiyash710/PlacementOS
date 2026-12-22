import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { TypeAnswerPanel } from "../TypeAnswerPanel";

describe("TypeAnswerPanel (T-FE-6, FR-C6)", () => {
  it("submits on Enter and clears the field", async () => {
    const user = userEvent.setup();
    const onSubmit = jest.fn();
    render(<TypeAnswerPanel onSubmit={onSubmit} />);

    const field = screen.getByLabelText(/type your answer/i);
    await user.type(field, "I used a vector store{Enter}");

    expect(onSubmit).toHaveBeenCalledWith("I used a vector store");
    expect(field).toHaveValue("");
  });

  it("inserts a newline on Shift+Enter instead of submitting", async () => {
    const user = userEvent.setup();
    const onSubmit = jest.fn();
    render(<TypeAnswerPanel onSubmit={onSubmit} />);

    const field = screen.getByLabelText(/type your answer/i);
    await user.type(field, "line one{Shift>}{Enter}{/Shift}line two");

    expect(onSubmit).not.toHaveBeenCalled();
    expect(field).toHaveValue("line one\nline two");
  });

  it("submits via the Send button and ignores empty/whitespace input", async () => {
    const user = userEvent.setup();
    const onSubmit = jest.fn();
    render(<TypeAnswerPanel onSubmit={onSubmit} />);

    const send = screen.getByRole("button", { name: /send answer/i });
    expect(send).toBeDisabled();

    await user.type(screen.getByLabelText(/type your answer/i), "   ");
    expect(send).toBeDisabled();

    await user.type(screen.getByLabelText(/type your answer/i), "real answer");
    await user.click(send);
    expect(onSubmit).toHaveBeenCalledWith("real answer");
  });

  it("surfaces a notice prominently when the mic is blocked", () => {
    render(<TypeAnswerPanel onSubmit={() => {}} prominent />);
    expect(screen.getByText(/microphone unavailable/i)).toBeInTheDocument();
  });

  it("has no a11y violations at 390px", async () => {
    const { container } = render(
      <div style={{ width: 390 }}>
        <TypeAnswerPanel onSubmit={() => {}} prominent />
      </div>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });
});
