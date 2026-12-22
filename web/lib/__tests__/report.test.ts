import { apiUrl } from "../config";
import { ApiError } from "../interview";
import { fetchReport } from "../report";

function resp(status: number, body?: unknown): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

describe("fetchReport (T-FE-9 / T-API-8)", () => {
  it("returns the report when ready (200)", async () => {
    const payload = {
      answers: [],
      skill_updates: [],
      closing_text: "Thanks.",
      prompt_version: "judge-v2",
      rules_version: "rules-v1",
    };
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      resp(200, payload),
    );
    const result = await fetchReport("s1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    expect(result).toEqual({ status: "ready", report: payload });
    expect(fetchMock.mock.calls[0][0]).toBe(apiUrl("/api/interviews/s1/report"));
  });

  it("reports 'preparing' on 202 (still scoring)", async () => {
    const fetchMock = jest.fn(async () => resp(202));
    const result = await fetchReport("s1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    expect(result).toEqual({ status: "preparing" });
  });

  it("throws a typed ApiError on failure", async () => {
    const fetchMock = jest.fn(async () =>
      resp(500, { error: { code: "scoring_failed", message: "boom" } }),
    );
    const err = await fetchReport("s1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("scoring_failed");
  });
});
