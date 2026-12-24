import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";

import { GitHubCheck } from "../GitHubCheck";
import type { ScanResult } from "@/lib/githubCheck";

const SCAN: ScanResult = {
  scan_id: "scan-1",
  scanned_repo_count: 3,
  skills: [
    {
      skill: "Docker",
      status: "Demonstrated",
      points: 0.8,
      verified: false,
      evidence: [{ repo: "octocat/api", detail: "Dockerfile" }],
    },
  ],
  rules_version: "r1-rules-v1",
  scanned_at: "2026-12-23T00:00:00Z",
};

function setup(
  overrides: {
    runScanFn?: jest.Mock;
    submitConsentFn?: jest.Mock;
    deleteFn?: jest.Mock;
  } = {},
) {
  const runScanFn = overrides.runScanFn ?? jest.fn(async () => SCAN);
  const submitConsentFn = overrides.submitConsentFn ?? jest.fn(async () => undefined);
  const deleteFn = overrides.deleteFn ?? jest.fn(async () => undefined);
  render(
    <GitHubCheck
      runScanFn={runScanFn as never}
      submitConsentFn={submitConsentFn as never}
      deleteFn={deleteFn as never}
    />,
  );
  return { runScanFn, submitConsentFn, deleteFn };
}

const scanButton = () => screen.getByRole("button", { name: "Scan" });
const consentSwitch = () => screen.getByRole("switch", { name: /scan my public github/i });

describe("GitHubCheck (T-GC-FE-2, spec §8/§9)", () => {
  it("disables Scan until consent is on AND a username is entered", async () => {
    const user = userEvent.setup();
    setup();
    expect(scanButton()).toBeDisabled();

    await user.type(screen.getByLabelText(/github username/i), "octocat");
    expect(scanButton()).toBeDisabled(); // still no consent

    await user.click(consentSwitch());
    expect(scanButton()).toBeEnabled();
  });

  it("submits github_scan consent BEFORE scanning (consent-before-action)", async () => {
    const user = userEvent.setup();
    const order: string[] = [];
    const submitConsentFn = jest.fn(async () => {
      order.push("consent");
    });
    const runScanFn = jest.fn(async () => {
      order.push("scan");
      return SCAN;
    });
    setup({ submitConsentFn, runScanFn });

    await user.type(screen.getByLabelText(/github username/i), "octocat");
    await user.click(consentSwitch());
    await user.click(scanButton());

    await waitFor(() => expect(runScanFn).toHaveBeenCalled());
    expect(submitConsentFn).toHaveBeenCalledWith(true, expect.anything());
    expect(order).toEqual(["consent", "scan"]);
    expect(runScanFn).toHaveBeenCalledWith("octocat", expect.anything());
  });

  it("renders each signal as unverified with its source (C-1 / Rule 2)", async () => {
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText(/github username/i), "octocat");
    await user.click(consentSwitch());
    await user.click(scanButton());

    expect(await screen.findByText("Docker")).toBeInTheDocument();
    expect(screen.getByText(/unverified — verify in an interview/i)).toBeInTheDocument();
    expect(screen.getByText(/seen in octocat\/api \(Dockerfile\)/i)).toBeInTheDocument();
    // The self-asserted banner is shown.
    expect(screen.getByText(/haven't confirmed it's yours/i)).toBeInTheDocument();
  });

  it("shows an honest empty state (not a judgment) when no signals", async () => {
    const user = userEvent.setup();
    const runScanFn = jest.fn(async () => ({ ...SCAN, skills: [] }));
    setup({ runScanFn });
    await user.type(screen.getByLabelText(/github username/i), "octocat");
    await user.click(consentSwitch());
    await user.click(scanButton());

    expect(await screen.findByText(/no clear signal yet/i)).toBeInTheDocument();
    expect(screen.getByText(/isn't a judgment/i)).toBeInTheDocument();
  });

  it("shows an ErrorCard with the backend message and can retry", async () => {
    const user = userEvent.setup();
    const { ApiError } = jest.requireActual("@/lib/githubCheck");
    const runScanFn = jest
      .fn()
      .mockRejectedValueOnce(new ApiError("rate_limited", 503, "GitHub rate limit reached"))
      .mockResolvedValueOnce(SCAN);
    setup({ runScanFn });

    await user.type(screen.getByLabelText(/github username/i), "octocat");
    await user.click(consentSwitch());
    await user.click(scanButton());

    expect(await screen.findByRole("alert")).toHaveTextContent("GitHub rate limit reached");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Docker")).toBeInTheDocument();
  });

  it("removes GitHub data via the explicit delete action (revoke ≠ delete, C-6)", async () => {
    const user = userEvent.setup();
    const deleteFn = jest.fn(async () => undefined);
    setup({ deleteFn });
    await user.type(screen.getByLabelText(/github username/i), "octocat");
    await user.click(consentSwitch());
    await user.click(scanButton());
    await screen.findByText("Docker");

    await user.click(screen.getByRole("button", { name: /remove my github data/i }));
    await waitFor(() => expect(deleteFn).toHaveBeenCalled());
    expect(await screen.findByText(/data has been removed/i)).toBeInTheDocument();
  });

  it("routes every lib call through the injected fetchImpl (authedFetch path, FR-9)", async () => {
    const user = userEvent.setup();
    const fetchImpl = jest.fn() as unknown as typeof fetch;
    const runScanFn = jest.fn(async () => SCAN);
    const submitConsentFn = jest.fn(async () => undefined);
    const deleteFn = jest.fn(async () => undefined);
    render(
      <GitHubCheck
        fetchImpl={fetchImpl}
        runScanFn={runScanFn as never}
        submitConsentFn={submitConsentFn as never}
        deleteFn={deleteFn as never}
      />,
    );

    await user.type(screen.getByLabelText(/github username/i), "octocat");
    await user.click(consentSwitch());
    await user.click(scanButton());
    await screen.findByText("Docker");
    await user.click(screen.getByRole("button", { name: /remove my github data/i }));
    await waitFor(() => expect(deleteFn).toHaveBeenCalled());

    expect(submitConsentFn).toHaveBeenCalledWith(true, { fetchImpl });
    expect(runScanFn).toHaveBeenCalledWith("octocat", { fetchImpl });
    expect(deleteFn).toHaveBeenCalledWith({ fetchImpl });
  });

  it("has no a11y violations at 390px", async () => {
    const { container } = render(
      <div style={{ width: 390 }}>
        <GitHubCheck
          runScanFn={jest.fn(async () => SCAN) as never}
          submitConsentFn={jest.fn(async () => undefined) as never}
          deleteFn={jest.fn(async () => undefined) as never}
        />
      </div>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });
});
