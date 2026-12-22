import { apiUrl } from "../config";
import { ApiError } from "../interview";
import { coachingToMarkdown, generateCoaching, type CoachingSheet } from "../coaching";

function resp(ok: boolean, status: number, body?: unknown): Response {
  return { ok, status, json: async () => body } as unknown as Response;
}

const sheet: CoachingSheet = {
  introduction: "I'm a final-year student who built a RAG service.",
  coaching: [
    {
      question: "How does your retrieval work?",
      model_answer_covers: ["chunking", "embeddings", "top-k"],
      improvements: ["name the vector store", "mention latency"],
      practice: "Explain retrieval in 60 seconds without notes.",
    },
  ],
};

describe("generateCoaching (T-FE-10 / T-API coach)", () => {
  it("POSTs to the coach route and returns the private sheet", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      resp(true, 200, sheet),
    );
    const out = await generateCoaching("s1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    expect(out).toEqual(sheet);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/interviews/s1/coach"));
    expect(init?.method).toBe("POST");
  });

  it("throws a typed ApiError when generation fails", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 502, { error: { code: "provider_error", message: "down" } }),
    );
    const err = await generateCoaching("s1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("provider_error");
  });
});

describe("coachingToMarkdown (T-FE-10, FR-G1)", () => {
  it("renders the intro, per-question coverage, improvements, and practice", () => {
    const md = coachingToMarkdown(sheet);
    expect(md).toContain("# Your interview prep sheet (private)");
    expect(md).toContain("never shown on your Proof Card");
    expect(md).toContain("I'm a final-year student");
    expect(md).toContain("How does your retrieval work?");
    expect(md).toContain("- chunking");
    expect(md).toContain("- name the vector store");
    expect(md).toContain("**Practice:** Explain retrieval in 60 seconds without notes.");
  });
});
