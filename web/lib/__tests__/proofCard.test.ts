import { apiUrl } from "../config";
import { ApiError } from "../interview";
import {
  buildStandaloneCardHtml,
  fetchPublicCard,
  isEligible,
  publishCard,
  type PublicCard,
} from "../proofCard";

function resp(ok: boolean, status: number, body?: unknown): Response {
  return { ok, status, json: async () => body } as unknown as Response;
}

const publicCard: PublicCard = {
  display_label: "RAG retrieval",
  claim: "Built a retrieval pipeline over project docs.",
  question: "How does retrieval work?",
  answer: "I embedded chunks and queried a FAISS index.",
  evidence_quote: "queried a FAISS index",
  score: 3.8,
  status: "Verified",
  clip_ref: "https://storage.example.com/clip.wav",
  how_to_check: "Open the repo and run the retrieval tests.",
  provenance_line: "Issued by PlacementOS · rules-v1",
  footer: "This card shows demonstrated skill, not a hiring prediction.",
  public_id: "pub-123",
};

describe("isEligible (T-FE-11, FR-F1)", () => {
  it("requires weighted ≥ 3.5 AND a clip", () => {
    expect(isEligible(3.5, true)).toBe(true);
    expect(isEligible(3.9, false)).toBe(false); // no clip
    expect(isEligible(3.4, true)).toBe(false); // below bar
  });
});

describe("publishCard (T-FE-11 / T-API-11)", () => {
  it("POSTs with publish_consent true and the chosen label", async () => {
    const fetchMock = jest.fn(async (_url: RequestInfo | URL, _init?: RequestInit) =>
      resp(true, 201, {
        card_id: "pub-123",
        public_url: "https://app/proof?id=pub-123",
        qr_png_ref: "data:image/png;base64,AAAA",
        status: "Verified",
        score: 3.8,
      }),
    );
    const out = await publishCard("s1", "t1", {
      displayLabel: "RAG retrieval",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    expect(out.qr_png_ref.startsWith("data:image")).toBe(true);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(apiUrl("/api/proof-card/publish"));
    const body = JSON.parse(init?.body as string);
    expect(body).toMatchObject({
      session_id: "s1",
      turn_id: "t1",
      display_label: "RAG retrieval",
      publish_consent: true,
    });
  });

  it("throws ApiError when ineligible (403)", async () => {
    const fetchMock = jest.fn(async () =>
      resp(false, 403, { error: { code: "proof_card_ineligible", message: "no" } }),
    );
    const err = await publishCard("s1", "t1", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("proof_card_ineligible");
  });
});

describe("fetchPublicCard (T-FE-11 / T-API-13)", () => {
  it("GETs the public projection without auth", async () => {
    const fetchMock = jest.fn(async () => resp(true, 200, publicCard));
    const out = await fetchPublicCard("pub-123", {
      fetchImpl: fetchMock as unknown as typeof fetch,
    });
    expect(out.display_label).toBe("RAG retrieval");
  });
});

describe("buildStandaloneCardHtml (T-FE-11, FR-F6)", () => {
  it("embeds the card fields and a noindex meta, escaping HTML", () => {
    const html = buildStandaloneCardHtml({
      ...publicCard,
      answer: "I used <script>alert(1)</script> safely",
    });
    expect(html).toContain('<meta name="robots" content="noindex" />');
    expect(html).toContain("RAG retrieval");
    expect(html).toContain("3.8/5 · Verified");
    expect(html).toContain("&lt;script&gt;"); // escaped, not executable
    expect(html).not.toContain("<script>alert(1)</script>");
  });
});
