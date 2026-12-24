// T-AUTH-TEST-5 (red): AppShell renders the signed-in state (email + nav to
// /github-check and /interview + Sign out) and the signed-out state (Sign in),
// keeps the brand in both, calls signOut, and is axe-clean. useAuth is mocked so
// the shell is tested in isolation.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";

import { AppShell } from "../AppShell";

const signOut = jest.fn();
let authValue: { status: string; user: { email?: string } | null };

jest.mock("@/context/AuthProvider", () => ({
  useAuth: () => ({ ...authValue, signOut }),
}));

beforeEach(() => {
  signOut.mockReset();
});

describe("AppShell (T-AUTH-5)", () => {
  it("shows email, primary nav, and Sign out when signed in", () => {
    authValue = { status: "signed_in", user: { email: "a@b.co" } };
    render(<AppShell />);

    expect(screen.getByText("a@b.co")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /github check/i })).toHaveAttribute(
      "href",
      "/github-check",
    );
    expect(screen.getByRole("link", { name: /interview/i })).toHaveAttribute("href", "/interview");
    expect(screen.getByRole("button", { name: /sign out/i })).toBeInTheDocument();
    // The signed-out affordance is absent.
    expect(screen.queryByRole("link", { name: /sign in/i })).not.toBeInTheDocument();
  });

  it("shows only a Sign in link when signed out (no nav/email/sign-out)", () => {
    authValue = { status: "signed_out", user: null };
    render(<AppShell />);

    expect(screen.getByRole("link", { name: /sign in/i })).toHaveAttribute("href", "/login");
    expect(screen.queryByRole("button", { name: /sign out/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /github check/i })).not.toBeInTheDocument();
  });

  it("always renders the brand, linking home", () => {
    authValue = { status: "loading", user: null };
    render(<AppShell />);
    expect(screen.getByRole("link", { name: /placementos/i })).toHaveAttribute("href", "/");
  });

  it("calls signOut when Sign out is clicked", async () => {
    const user = userEvent.setup();
    authValue = { status: "signed_in", user: { email: "a@b.co" } };
    render(<AppShell />);
    await user.click(screen.getByRole("button", { name: /sign out/i }));
    expect(signOut).toHaveBeenCalled();
  });

  it("has no axe violations in either state", async () => {
    authValue = { status: "signed_in", user: { email: "a@b.co" } };
    const signedIn = render(<AppShell />);
    expect(await axe(signedIn.container)).toHaveNoViolations();
    signedIn.unmount();

    authValue = { status: "signed_out", user: null };
    const signedOut = render(<AppShell />);
    expect(await axe(signedOut.container)).toHaveNoViolations();
  });
});
