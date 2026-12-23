import { apiUrl } from "../config";
import {
  ApiError,
  ERROR_CODES,
  deleteGithubData,
  fetchLatest,
  runScan,
  submitGithubScanConsent,
} from "../githubCheck";

function resp(ok: boolean, status: number, body?: unknown): Response {
  return { ok, status, json: async () => body } as unknown as Response;
}

const SCAN_BODY = {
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

describe("runScan (T-GC-FE-1 / T-GC-API-1)", () => {
  it("POSTs the username and returns the scan result", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 200, SCAN_BODY));
    const out = await runScan("octocat", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/github-check/scan"));
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ username_or_url: "octocat" });

    expect(out.scan_id).toBe("scan-1");
    expect(out.skills[0].skill).toBe("Docker");
    // C-1: every github signal is unverified.
    expect(out.skills[0].verified).toBe(false);
  });

  it("sends the Bearer token when given", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 200, SCAN_BODY));
    await runScan("octocat", {
      authToken: "jwt-abc",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer jwt-abc");
  });

  it("throws ApiError('consent_required') on 409", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 409, { error: { code: "consent_required", message: "grant first" } }),
    );
    const err = await runScan("x", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe(ERROR_CODES.consentRequired);
    expect(err.status).toBe(409);
  });

  it("throws ApiError('rate_limited_local') on 429 and carries the message", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 429, {
        error: { code: "rate_limited_local", message: "try again in 12 min" },
      }),
    );
    const err = await runScan("x", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err.code).toBe(ERROR_CODES.rateLimitedLocal);
    expect(err.message).toBe("try again in 12 min");
  });

  it("surfaces each GithubUnavailable reason as the ApiError code", async () => {
    for (const reason of [
      "rate_limited",
      "no_public_repos",
      "user_not_found",
      "network_error",
    ]) {
      const fetchMock = jest.fn(async () =>
        resp(false, 502, { error: { code: reason, message: "gh issue" } }),
      );
      const err = await runScan("x", {
        fetchImpl: fetchMock as unknown as typeof fetch,
      }).catch((e) => e);
      expect(err.code).toBe(reason);
    }
  });
});

describe("submitGithubScanConsent (T-GC-FE-1 / §9)", () => {
  it("POSTs a profile-scoped github_scan grant (session_id null)", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 201, {}));
    await submitGithubScanConsent(true, {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/consents"));
    expect(JSON.parse(init.body as string)).toEqual({
      scope: "github_scan",
      granted: true,
      session_id: null,
    });
  });

  it("can revoke (granted=false) and throws on failure", async () => {
    const okMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 201, {}));
    await submitGithubScanConsent(false, { fetchImpl: okMock as unknown as typeof fetch });
    expect(JSON.parse(okMock.mock.calls[0][1].body as string).granted).toBe(false);

    const failMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(false, 500, { error: { code: "x", message: "y" } }));
    await expect(
      submitGithubScanConsent(true, { fetchImpl: failMock as unknown as typeof fetch }),
    ).rejects.toBeInstanceOf(ApiError);
  });
});

describe("fetchLatest (T-GC-FE-1)", () => {
  it("GETs the latest persisted layer", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 200, SCAN_BODY));
    const out = await fetchLatest({ fetchImpl: fetchMock as unknown as typeof fetch });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/github-check/latest"));
    expect(init.method).toBe("GET");
    expect(out.skills[0].skill).toBe("Docker");
  });

  it("returns the empty shape when the student has never scanned", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 200, { scan_id: null, skills: [] }));
    const out = await fetchLatest({ fetchImpl: fetchMock as unknown as typeof fetch });
    expect(out.scan_id).toBeNull();
    expect(out.skills).toEqual([]);
  });
});

describe("deleteGithubData (T-GC-FE-1 / FR-11 / C-6)", () => {
  it("DELETEs and resolves on 204", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(true, 204, undefined));
    await deleteGithubData({ fetchImpl: fetchMock as unknown as typeof fetch });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/github-check"));
    expect(init.method).toBe("DELETE");
  });

  it("throws ApiError on failure", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) => resp(false, 500, { error: { code: "x", message: "y" } }));
    await expect(
      deleteGithubData({ fetchImpl: fetchMock as unknown as typeof fetch }),
    ).rejects.toBeInstanceOf(ApiError);
  });
});
