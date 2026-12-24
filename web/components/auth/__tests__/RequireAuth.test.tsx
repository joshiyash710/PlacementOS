// T-AUTH-TEST-3 (red): RequireAuth renders a spinner while loading, redirects
// signed-out users to /login (preserving the intended path, never flashing
// protected content), and renders children only when signed in. Router + auth
// context are mocked so the guard is tested in isolation.

import { render, screen } from "@testing-library/react";

import { RequireAuth } from "../RequireAuth";

const replace = jest.fn();
let pathname = "/github-check";
let authStatus: "loading" | "signed_in" | "signed_out" = "loading";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: jest.fn() }),
  usePathname: () => pathname,
}));

jest.mock("@/context/AuthProvider", () => ({
  useAuth: () => ({ status: authStatus }),
}));

function Protected() {
  return <div data-testid="protected">secret</div>;
}

beforeEach(() => {
  replace.mockClear();
  pathname = "/github-check";
});

describe("RequireAuth (T-AUTH-3)", () => {
  it("shows a spinner and NO protected content while loading", () => {
    authStatus = "loading";
    render(
      <RequireAuth>
        <Protected />
      </RequireAuth>,
    );
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.queryByTestId("protected")).not.toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });

  it("redirects signed-out users to /login preserving the intended path (no flash)", () => {
    authStatus = "signed_out";
    render(
      <RequireAuth>
        <Protected />
      </RequireAuth>,
    );
    // No protected child is ever rendered — no flash before the redirect.
    expect(screen.queryByTestId("protected")).not.toBeInTheDocument();
    expect(replace).toHaveBeenCalledWith("/login?redirect=%2Fgithub-check");
  });

  it("redirects to a bare /login when already on /login (no self-referential param)", () => {
    authStatus = "signed_out";
    pathname = "/login";
    render(
      <RequireAuth>
        <Protected />
      </RequireAuth>,
    );
    expect(replace).toHaveBeenCalledWith("/login");
  });

  it("renders children when signed in and never redirects", () => {
    authStatus = "signed_in";
    render(
      <RequireAuth>
        <Protected />
      </RequireAuth>,
    );
    expect(screen.getByTestId("protected")).toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });
});
