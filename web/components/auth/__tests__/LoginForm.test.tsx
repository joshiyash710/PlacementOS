// T-AUTH-TEST-4 (red): LoginForm — submit disabled until email+password are
// non-empty, sign-in/sign-up toggle, calls the injected auth fn, shows the §16
// non-leaky error (role=alert, focus moves to it), shows the sign-up
// "check your email" banner, and is axe-clean. Auth fns are injected so no
// Supabase/network is touched.

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";

import { LoginForm } from "../LoginForm";
import { AuthError, type AuthData } from "@/lib/auth";

const SESSION = { access_token: "jwt", user: { id: "u1", email: "a@b.co" } };
const OK = { session: SESSION, user: SESSION.user } as unknown as AuthData;

function setup(
  overrides: {
    signInFn?: jest.Mock;
    signUpFn?: jest.Mock;
    onSignedIn?: jest.Mock;
  } = {},
) {
  const signInFn = overrides.signInFn ?? jest.fn(async () => OK);
  const signUpFn = overrides.signUpFn ?? jest.fn(async () => OK);
  const onSignedIn = overrides.onSignedIn ?? jest.fn();
  const utils = render(
    <LoginForm signInFn={signInFn} signUpFn={signUpFn} onSignedIn={onSignedIn} />,
  );
  return { signInFn, signUpFn, onSignedIn, ...utils };
}

describe("LoginForm (T-AUTH-4)", () => {
  it("disables submit until email AND password are non-empty", async () => {
    const user = userEvent.setup();
    setup();
    const submit = screen.getByRole("button", { name: /sign in/i });
    expect(submit).toBeDisabled();

    await user.type(screen.getByLabelText(/email/i), "a@b.co");
    expect(submit).toBeDisabled();

    await user.type(screen.getByLabelText(/password/i), "secret");
    expect(submit).toBeEnabled();
  });

  it("calls the injected signIn fn with the entered credentials", async () => {
    const user = userEvent.setup();
    const { signInFn, onSignedIn } = setup();

    await user.type(screen.getByLabelText(/email/i), "a@b.co");
    await user.type(screen.getByLabelText(/password/i), "secret");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(signInFn).toHaveBeenCalledWith("a@b.co", "secret");
    await waitFor(() => expect(onSignedIn).toHaveBeenCalled());
  });

  it("switches to the Sign up tab and calls signUp instead", async () => {
    const user = userEvent.setup();
    const { signUpFn, signInFn } = setup();

    await user.click(screen.getByRole("tab", { name: /sign up/i }));
    await user.type(screen.getByLabelText(/full name/i), "Ada Lovelace");
    await user.type(screen.getByLabelText(/email/i), "new@b.co");
    await user.type(screen.getByLabelText(/^password$/i), "secret");
    await user.type(screen.getByLabelText(/confirm password/i), "secret");
    await user.click(screen.getByRole("button", { name: /^create account$/i }));

    expect(signUpFn).toHaveBeenCalledWith("new@b.co", "secret", "Ada Lovelace");
    expect(signInFn).not.toHaveBeenCalled();
  });

  it("switches back to the Sign in tab (round trip)", async () => {
    const user = userEvent.setup();
    setup();

    await user.click(screen.getByRole("tab", { name: /sign up/i }));
    expect(screen.getByLabelText(/full name/i)).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /sign in/i }));
    // Full name / confirm fields are gone in sign-in mode.
    expect(screen.queryByLabelText(/full name/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/confirm password/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^sign in$/i })).toBeInTheDocument();
  });

  it("requires full name before sign-up submit is enabled", async () => {
    const user = userEvent.setup();
    setup();

    await user.click(screen.getByRole("tab", { name: /sign up/i }));
    const submit = screen.getByRole("button", { name: /^create account$/i });

    await user.type(screen.getByLabelText(/email/i), "new@b.co");
    await user.type(screen.getByLabelText(/^password$/i), "secret");
    await user.type(screen.getByLabelText(/confirm password/i), "secret");
    // Still disabled — full name is empty.
    expect(submit).toBeDisabled();

    await user.type(screen.getByLabelText(/full name/i), "Ada");
    expect(submit).toBeEnabled();
  });

  it("blocks sign-up with a role=alert error when passwords don't match", async () => {
    const user = userEvent.setup();
    const { signUpFn } = setup();

    await user.click(screen.getByRole("tab", { name: /sign up/i }));
    await user.type(screen.getByLabelText(/full name/i), "Ada Lovelace");
    await user.type(screen.getByLabelText(/email/i), "new@b.co");
    await user.type(screen.getByLabelText(/^password$/i), "secret1");
    await user.type(screen.getByLabelText(/confirm password/i), "secret2");
    await user.click(screen.getByRole("button", { name: /^create account$/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/passwords don't match/i);
    expect(signUpFn).not.toHaveBeenCalled();
  });

  it("shows the non-leaky §16 error (role=alert) and moves focus to it", async () => {
    const user = userEvent.setup();
    const signInFn = jest.fn(async () => {
      throw new AuthError("invalid_credentials", "Email or password is incorrect.");
    });
    setup({ signInFn });

    await user.type(screen.getByLabelText(/email/i), "a@b.co");
    await user.type(screen.getByLabelText(/password/i), "wrong");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Email or password is incorrect.");
    // Focus moves to the error region so screen-reader users are taken to it.
    await waitFor(() => expect(alert).toHaveFocus());
  });

  it("shows the sign-up confirmation banner when no session is returned", async () => {
    const user = userEvent.setup();
    const signUpFn = jest.fn(
      async () => ({ session: null, user: { id: "u1", email: "new@b.co" } }) as unknown as AuthData,
    );
    const { onSignedIn } = setup({ signUpFn });

    await user.click(screen.getByRole("tab", { name: /sign up/i }));
    await user.type(screen.getByLabelText(/full name/i), "Ada Lovelace");
    await user.type(screen.getByLabelText(/email/i), "new@b.co");
    await user.type(screen.getByLabelText(/^password$/i), "secret");
    await user.type(screen.getByLabelText(/confirm password/i), "secret");
    await user.click(screen.getByRole("button", { name: /^create account$/i }));

    expect(await screen.findByText(/confirmation link/i)).toHaveTextContent("new@b.co");
    expect(onSignedIn).not.toHaveBeenCalled();
  });

  it("has no axe violations", async () => {
    const { container } = setup();
    expect(await axe(container)).toHaveNoViolations();
  });
});
