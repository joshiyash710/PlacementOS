import { apiUrl } from "../config";
import { ApiError } from "../interview";
import { submitCorrection } from "../rescore";

function resp(ok: boolean, status: number, body?: unknown): Response {
  return { ok, status, json: async () => body } as unknown as Response;
}

describe("submitCorrection (T-FE-7 / T-API-6)", () => {
  it("POSTs the corrected text to the turn transcript route", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) =>
      resp(true, 200, {
        turn_id: "t1",
        scores: { technical: 4, depth: 3, problem_solving: 3, practical: 3, weighted: 3.35 },
        prompt_version: "judge-v2",
      }),
    );

    const out = await submitCorrection("s1", "t1", "my corrected answer", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/interviews/s1/turns/t1/transcript"));
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ corrected_text: "my corrected answer" });
    expect(out.scores.weighted).toBe(3.35);
    expect(out.prompt_version).toBe("judge-v2");
  });

  it("throws a typed ApiError on 403 wrong-user", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 403, { error: { code: "forbidden", message: "not your turn" } }),
    );
    const err = await submitCorrection("s1", "t1", "x", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(403);
  });
});
