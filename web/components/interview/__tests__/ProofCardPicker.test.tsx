import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ProofCardPicker } from "../ProofCardPicker";
import type { ProofCandidate, PublicCard } from "@/lib/proofCard";

const candidates: ProofCandidate[] = [
  { turnId: "t1", skill: "RAG", score: 3.8, status: "Verified", hasClip: true }, // eligible
  { turnId: "t2", skill: "SQL", score: 3.9, status: "Verified", hasClip: false }, // no clip
  { turnId: "t3", skill: "React", score: 3.1, status: "Demonstrated", hasClip: true }, // below bar
];

const publishedCard: PublicCard = {
  display_label: "RAG",
  claim: "c",
  question: "q",
  answer: "a",
  evidence_quote: "e",
  score: 3.8,
  status: "Verified",
  how_to_check: "h",
  provenance_line: "p",
  footer: "f",
  public_id: "pub-1",
};

function makeFns() {
  const publishFn = jest.fn(async () => ({
    card_id: "pub-1",
    public_url: "https://app/proof?id=pub-1",
    qr_png_ref: "data:image/png;base64,AAAA",
    status: "Verified",
    score: 3.8,
  }));
  const fetchPublicCardFn = jest.fn(async () => publishedCard);
  const downloadFn = jest.fn();
  return { publishFn, fetchPublicCardFn, downloadFn };
}

describe("ProofCardPicker (T-FE-11, spec §8.7 / AC-6)", () => {
  it("lists only eligible answers (≥3.5 + clip) with nothing pre-selected", () => {
    const fns = makeFns();
    render(<ProofCardPicker sessionId="s1" candidates={candidates} {...fns} />);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(1); // only t1 is eligible
    expect(radios[0]).not.toBeChecked();
    expect(screen.getByText(/RAG — 3\.8\/5 · Verified/)).toBeInTheDocument();
    expect(screen.queryByText(/SQL/)).not.toBeInTheDocument();
    expect(screen.queryByText(/React/)).not.toBeInTheDocument();
  });

  it("requires a selection AND the publish-consent tick before Create", async () => {
    const user = userEvent.setup();
    const fns = makeFns();
    render(<ProofCardPicker sessionId="s1" candidates={candidates} {...fns} />);

    const create = screen.getByRole("button", { name: /create proof card/i });
    expect(create).toBeDisabled();

    await user.click(screen.getByRole("radio"));
    expect(create).toBeDisabled(); // selected but not consented

    await user.click(screen.getByRole("checkbox", { name: /i choose to publish/i }));
    expect(create).toBeEnabled();
  });

  it("publishes and shows the link + a server QR (data URI, not external)", async () => {
    const user = userEvent.setup();
    const fns = makeFns();
    render(<ProofCardPicker sessionId="s1" candidates={candidates} {...fns} />);

    await user.click(screen.getByRole("radio"));
    await user.click(screen.getByRole("checkbox", { name: /i choose to publish/i }));
    await user.click(screen.getByRole("button", { name: /create proof card/i }));

    expect(await screen.findByText(/your proof card is live/i)).toBeInTheDocument();
    expect(fns.publishFn).toHaveBeenCalledWith("s1", "t1", expect.objectContaining({ displayLabel: "RAG" }));
    const qr = screen.getByRole("img", { name: /qr code/i });
    expect(qr.getAttribute("src")).toMatch(/^data:image/);

    await user.click(screen.getByRole("button", { name: /download card file/i }));
    expect(fns.downloadFn).toHaveBeenCalledWith("proof-card.html", expect.stringContaining("RAG"));
  });

  it("shows an honest empty state (no inflated score) with a coaching link", () => {
    const fns = makeFns();
    render(
      <ProofCardPicker
        sessionId="s1"
        candidates={[{ turnId: "t3", skill: "React", score: 3.1, status: "Demonstrated", hasClip: true }]}
        {...fns}
      />,
    );
    expect(screen.getByText(/no answers reached the proof-card bar/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /coaching/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /create proof card/i })).not.toBeInTheDocument();
  });
});
