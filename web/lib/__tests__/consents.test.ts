import { apiUrl } from "../config";
import {
  CONSENT_SCOPES,
  DEFAULT_CONSENT,
  submitConsents,
  type ConsentState,
} from "../consents";

describe("submitConsents (T-FE-2, AC-15 / FR-I1)", () => {
  function okFetch() {
    return jest.fn(
      async (_url: RequestInfo | URL, _init: RequestInit) =>
        ({ ok: true, status: 201 }) as Response,
    );
  }

  it("POSTs one grant per scope, each with its granted flag", async () => {
    const fetchMock = okFetch();
    await submitConsents(DEFAULT_CONSENT, {
      fetchImpl: fetchMock as unknown as typeof fetch,
      sessionId: "sess-1",
    });

    expect(fetchMock).toHaveBeenCalledTimes(4);

    const bodies = fetchMock.mock.calls.map(([, init]) =>
      JSON.parse((init as RequestInit).body as string),
    );

    // Exactly one grant per scope, no blanket row.
    expect(new Set(bodies.map((b) => b.scope))).toEqual(new Set(CONSENT_SCOPES));
    expect(bodies.find((b) => b.scope === "mic").granted).toBe(true);
    expect(bodies.find((b) => b.scope === "save_recording").granted).toBe(false);
    expect(bodies.find((b) => b.scope === "keep_clip").granted).toBe(false);
    expect(bodies.find((b) => b.scope === "publish_clip").granted).toBe(false);
    // session_id threaded through when supplied.
    bodies.forEach((b) => expect(b.session_id).toBe("sess-1"));
  });

  it("hits POST /api/consents with JSON content type", async () => {
    const fetchMock = okFetch();
    await submitConsents(DEFAULT_CONSENT, {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    for (const [url, init] of fetchMock.mock.calls) {
      expect(url).toBe(apiUrl("/api/consents"));
      expect((init as RequestInit).method).toBe("POST");
      expect((init as RequestInit).headers).toMatchObject({
        "Content-Type": "application/json",
      });
    }
    // No session → session_id is null.
    const body = JSON.parse(
      (fetchMock.mock.calls[0][1] as RequestInit).body as string,
    );
    expect(body.session_id).toBeNull();
  });

  it("sends a Bearer token when provided", async () => {
    const fetchMock = okFetch();
    await submitConsents(DEFAULT_CONSENT, {
      fetchImpl: fetchMock as unknown as typeof fetch,
      authToken: "jwt-abc",
    });
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Record<
      string,
      string
    >;
    expect(headers.Authorization).toBe("Bearer jwt-abc");
  });

  it("rejects if any grant fails so Begin can block entry", async () => {
    const fetchMock = jest.fn(async () => {
      // keep_clip fails, the rest succeed.
      return { ok: false, status: 500 } as Response;
    });
    const state: ConsentState = { ...DEFAULT_CONSENT, keep_clip: true };
    await expect(
      submitConsents(state, { fetchImpl: fetchMock as unknown as typeof fetch }),
    ).rejects.toThrow(/Consent grant failed/);
  });
});
