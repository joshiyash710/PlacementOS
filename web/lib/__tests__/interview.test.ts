import { apiUrl } from "../config";
import { ApiError, createInterview, runPlan } from "../interview";
import { DEFAULT_CONSENT } from "../consents";

function resp(ok: boolean, status: number, body?: unknown): Response {
  return { ok, status, json: async () => body } as unknown as Response;
}

describe("createInterview (T-FE-3 / T-API-1)", () => {
  it("POSTs grounding sources + consents and returns the session", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) =>
      resp(true, 201, {
        session_id: "s1",
        status: "grounding",
        remaining_today: 3,
        remaining_source: "free-tier quota",
      }),
    );
    const out = await createInterview(
      { github: "you", resumeText: "notes", targetRole: "Backend", consents: DEFAULT_CONSENT },
      { fetchImpl: fetchMock as unknown as typeof fetch },
    );

    expect(out.session_id).toBe("s1");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/interviews"));
    expect(init.method).toBe("POST");

    const body = JSON.parse(init.body as string);
    expect(body.github).toBe("you");
    expect(body.resume_text).toBe("notes");
    expect(body.target_role).toBe("Backend");
    expect(body.repo_url).toBeNull();
    expect(body.consents).toEqual(DEFAULT_CONSENT);
  });

  it("throws a typed ApiError('cap_reached') on 409", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 409, { error: { code: "cap_reached", message: "full today" } }),
    );
    await expect(
      createInterview(
        { github: "x", consents: DEFAULT_CONSENT },
        { fetchImpl: fetchMock as unknown as typeof fetch },
      ),
    ).rejects.toMatchObject({ code: "cap_reached", status: 409 });
  });
});

describe("runPlan (T-FE-3 / T-API-2)", () => {
  it("POSTs to the session's plan route", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) =>
      resp(true, 200, {}),
    );
    await runPlan("s1", { fetchImpl: fetchMock as unknown as typeof fetch });
    expect(fetchMock.mock.calls[0][0]).toBe(apiUrl("/api/interviews/s1/plan"));
  });

  it("throws ApiError('github_unavailable') on 502 so the UI can fall back", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 502, { error: { code: "github_unavailable", message: "gh down" } }),
    );
    const err = await runPlan("s1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("github_unavailable");
  });
});
