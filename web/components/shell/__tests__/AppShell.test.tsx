// AppShell (design-system alignment): signed-in renders the sidebar/bottom-tab
// chrome (email + nav to Interview/GitHub Check + Sign out) around the content;
// signed-out renders the light top bar (Sign in / Get started). Nav appears in
// both the desktop sidebar and the mobile tab bar, so link assertions use
// getAllBy*. useAuth is mocked.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";

import { AppShell } from "../AppShell";

const signOut = jest.fn();
let authValue: { status: string; user: { email?: string } | null };

jest.mock("@/context/AuthProvider", () => ({
  useAuth: () => ({ ...authValue, signOut }),
}));

jest.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

beforeEach(() => {
  signOut.mockReset();
});

const child = <p data-testid="content">page body</p>;

describe("AppShell (design-system alignment)", () => {
  it("signed in: shows email, primary nav, Sign out, and the content", () => {
    authValue = { status: "signed_in", user: { email: "a@b.co" } };
    render(<AppShell>{child}</AppShell>);

    expect(screen.getByTestId("content")).toBeInTheDocument();
    expect(screen.getByText("a@b.co")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /github check/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /interview/i }).length).toBeGreaterThan(0);
    // Opportunities nav (PDF p7) → /opportunities, in sidebar + bottom tabs.
    const opportunities = screen.getAllByRole("link", { name: /opportunities/i });
    expect(opportunities.length).toBeGreaterThan(0);
    expect(opportunities[0]).toHaveAttribute("href", "/opportunities");
    // Career GPS nav (PDF p6) → /career-gps, in sidebar + bottom tabs.
    const careerGps = screen.getAllByRole("link", { name: /career gps/i });
    expect(careerGps.length).toBeGreaterThan(0);
    expect(careerGps[0]).toHaveAttribute("href", "/career-gps");
    expect(screen.getByRole("button", { name: /sign out/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^sign in$/i })).not.toBeInTheDocument();
  });

  it("signed out: shows the top bar with Sign in / Get started and the content", () => {
    authValue = { status: "signed_out", user: null };
    render(<AppShell>{child}</AppShell>);

    expect(screen.getByTestId("content")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^sign in$/i })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: /get started/i })).toHaveAttribute("href", "/login");
    expect(screen.queryByRole("button", { name: /sign out/i })).not.toBeInTheDocument();
  });

  it("always renders the brand, linking home", () => {
    authValue = { status: "loading", user: null };
    render(<AppShell>{child}</AppShell>);
    expect(screen.getAllByRole("link", { name: /placementos/i })[0]).toHaveAttribute("href", "/");
  });

  it("calls signOut when Sign out is clicked", async () => {
    const user = userEvent.setup();
    authValue = { status: "signed_in", user: { email: "a@b.co" } };
    render(<AppShell>{child}</AppShell>);
    await user.click(screen.getByRole("button", { name: /sign out/i }));
    expect(signOut).toHaveBeenCalled();
  });

  it("has no axe violations in both states", async () => {
    authValue = { status: "signed_in", user: { email: "a@b.co" } };
    const a = render(<AppShell>{child}</AppShell>);
    expect(await axe(a.container)).toHaveNoViolations();
    a.unmount();

    authValue = { status: "signed_out", user: null };
    const b = render(<AppShell>{child}</AppShell>);
    expect(await axe(b.container)).toHaveNoViolations();
  });
});
