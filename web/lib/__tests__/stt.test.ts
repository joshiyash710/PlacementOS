import { apiUrl } from "../config";
import { ApiError } from "../interview";
import { uploadAnswerAudio } from "../stt";

function resp(ok: boolean, status: number, body?: unknown): Response {
  return { ok, status, json: async () => body } as unknown as Response;
}

describe("uploadAnswerAudio (T-FE-5 / T-API-4)", () => {
  it("POSTs multipart audio (+ vocab) to the session STT route", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init: RequestInit) =>
      resp(true, 200, { text: "I built a RAG pipeline", low_confidence: false }),
    );
    const blob = new Blob(["audio"], { type: "audio/webm" });

    const out = await uploadAnswerAudio("s1", blob, {
      vocab: ["RAG", "LangGraph"],
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    expect(out).toEqual({ text: "I built a RAG pipeline", low_confidence: false });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/interviews/s1/stt"));
    expect(init.method).toBe("POST");
    const form = init.body as FormData;
    expect(form.get("audio")).toBeInstanceOf(Blob);
    expect(form.get("vocab")).toBe("RAG,LangGraph");
    // The browser must set the multipart boundary itself.
    expect((init.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
  });

  it("throws a typed ApiError on no_speech_detected (422)", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 422, { error: { code: "no_speech_detected", message: "silence" } }),
    );
    const err = await uploadAnswerAudio("s1", new Blob([]), {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("no_speech_detected");
  });
});
