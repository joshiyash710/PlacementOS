// T-AUTH-6: the GitHub Check page is protected. Signed-out visitors are
// redirected to /login and never see the scan UI; signed-in visitors do.
// useAuth + next/navigation are mocked (RequireAuth's behavior is exercised
// through the real page wiring).

import { render, screen } from "@testing-library/react";

import GitHubCheckPage from "../page";

const replace = jest.fn();
let authStatus: "loading" | "signed_in" | "signed_out" = "signed_out";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: jest.fn() }),
  usePathname: () => "/github-check",
}));

jest.mock("@/context/AuthProvider", () => ({
  useAuth: () => ({ status: authStatus }),
}));

beforeEach(() => replace.mockClear());

describe("GitHubCheckPage guard (T-AUTH-6)", () => {
  it("redirects signed-out users to /login and hides the scan UI", () => {
    authStatus = "signed_out";
    render(<GitHubCheckPage />);
    expect(replace).toHaveBeenCalledWith("/login?redirect=%2Fgithub-check");
    expect(screen.queryByRole("heading", { name: /check your github/i })).not.toBeInTheDocument();
  });

  it("renders the scan UI when signed in", () => {
    authStatus = "signed_in";
    render(<GitHubCheckPage />);
    expect(screen.getByRole("heading", { name: /check your github/i })).toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });
});
