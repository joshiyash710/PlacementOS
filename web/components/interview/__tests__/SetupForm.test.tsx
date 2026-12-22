import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { SetupForm } from "../SetupForm";
import { ApiError, type SessionResponse } from "@/lib/interview";

const SESSION: SessionResponse = {
  session_id: "s1",
  status: "grounding",
  remaining_today: 3,
  remaining_source: "free-tier quota",
};

function setup(
  overrides: {
    createInterviewFn?: jest.Mock;
    runPlanFn?: jest.Mock;
    submitConsentsFn?: jest.Mock;
  } = {},
) {
  const onReady = jest.fn();
  const createInterviewFn =
    overrides.createInterviewFn ?? jest.fn(async () => SESSION);
  const runPlanFn = overrides.runPlanFn ?? jest.fn(async () => undefined);
  const submitConsentsFn =
    overrides.submitConsentsFn ?? jest.fn(async () => undefined);

  render(
    <SetupForm
      onReady={onReady}
      createInterviewFn={createInterviewFn as never}
      runPlanFn={runPlanFn as never}
      submitConsentsFn={submitConsentsFn as never}
    />,
  );
  return { onReady, createInterviewFn, runPlanFn, submitConsentsFn };
}

describe("SetupForm (T-FE-3, spec §8.1)", () => {
  it("disables Begin until a grounding source is provided (FR-A1)", async () => {
    setup();
    expect(screen.getByRole("button", { name: "Begin" })).toBeDisabled();
    expect(
      screen.getByText(/add your github or paste project notes/i),
    ).toBeInTheDocument();
  });

  it("enables Begin once project notes are pasted", async () => {
    const user = userEvent.setup();
    setup();
    await user.type(
      screen.getByLabelText(/paste notes about your project/i),
      "Built a RAG pipeline",
    );
    expect(screen.getByRole("button", { name: "Begin" })).toBeEnabled();
  });

  it("records consent, creates the session, plans, then enters the room", async () => {
    const user = userEvent.setup();
    const { onReady, createInterviewFn, runPlanFn, submitConsentsFn } = setup();

    await user.type(
      screen.getByLabelText(/paste notes about your project/i),
      "Built a RAG pipeline",
    );
    await user.click(screen.getByRole("button", { name: "Begin" }));

    expect(submitConsentsFn).toHaveBeenCalledTimes(1);
    expect(createInterviewFn).toHaveBeenCalledTimes(1);
    expect(runPlanFn).toHaveBeenCalledWith("s1", expect.anything());
    expect(onReady).toHaveBeenCalledWith("s1");

    // Consent is recorded BEFORE the session is created (AC-15).
    expect(submitConsentsFn.mock.invocationCallOrder[0]).toBeLessThan(
      createInterviewFn.mock.invocationCallOrder[0],
    );
  });

  it("shows the quota-exhausted state and hides Begin on cap_reached", async () => {
    const user = userEvent.setup();
    const { onReady } = setup({
      createInterviewFn: jest.fn(async () => {
        throw new ApiError("cap_reached", 409, "full today");
      }),
    });

    await user.type(
      screen.getByLabelText(/paste notes about your project/i),
      "notes",
    );
    await user.click(screen.getByRole("button", { name: "Begin" }));

    expect(
      await screen.findByText(/no interviews remaining today/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Begin" })).not.toBeInTheDocument();
    expect(onReady).not.toHaveBeenCalled();
  });

  it("shows an inline error card when the planner fails", async () => {
    const user = userEvent.setup();
    setup({
      runPlanFn: jest.fn(async () => {
        throw new Error("planner timed out");
      }),
    });

    await user.type(
      screen.getByLabelText(/paste notes about your project/i),
      "notes",
    );
    await user.click(screen.getByRole("button", { name: "Begin" }));

    expect(
      await screen.findByText(/could not prepare your interview plan/i),
    ).toBeInTheDocument();
    // Begin stays available to retry.
    expect(screen.getByRole("button", { name: "Begin" })).toBeInTheDocument();
  });

  it("falls back to paste-only when GitHub is unavailable (FR-A6)", async () => {
    const user = userEvent.setup();
    setup({
      runPlanFn: jest.fn(async () => {
        throw new ApiError("github_unavailable", 502, "gh down");
      }),
    });

    await user.type(
      screen.getByLabelText(/paste notes about your project/i),
      "notes",
    );
    await user.click(screen.getByRole("button", { name: "Begin" }));

    expect(
      await screen.findByText(/couldn't read that github account/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/github is optional/i)).toBeInTheDocument();
  });

  it("has no a11y violations at 390px", async () => {
    const { container } = render(
      <div style={{ width: 390 }}>
        <SetupForm onReady={() => {}} />
      </div>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });
});
