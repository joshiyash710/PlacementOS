import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { ProofCardPublic } from "../ProofCardPublic";
import type { PublicCard } from "@/lib/proofCard";

const card: PublicCard = {
  display_label: "RAG retrieval",
  claim: "Built a retrieval pipeline over project docs.",
  question: "How does your retrieval step work?",
  answer: "I set up retrieval over the project documentation.",
  evidence_quote: "queried a FAISS index",
  score: 3.8,
  status: "Verified",
  clip_ref: "https://storage.example.com/clip.wav",
  how_to_check: "Open the repo and run the retrieval tests.",
  provenance_line: "Issued by PlacementOS · rules-v1",
  footer: "This card shows demonstrated skill, not a hiring prediction.",
  public_id: "pub-123",
};

describe("ProofCardPublic (T-FE-11, spec §8.7 / FR-F3 / AC-6)", () => {
  it("renders the FR-F3 fields incl. score+status, how-to-check, and the Rule-4 footer", () => {
    render(<ProofCardPublic card={card} />);
    expect(screen.getByRole("heading", { name: "RAG retrieval" })).toBeInTheDocument();
    expect(screen.getByText(/3\.8\/5 · Verified/)).toBeInTheDocument();
    expect(screen.getByText(/how does your retrieval step work\?/i)).toBeInTheDocument();
    expect(screen.getByText(/queried a FAISS index/)).toBeInTheDocument();
    expect(screen.getByText(/open the repo and run the retrieval tests/i)).toBeInTheDocument();
    expect(screen.getByText(/not a hiring prediction/i)).toBeInTheDocument();
  });

  it("plays the clip when present", () => {
    render(<ProofCardPublic card={card} />);
    expect(screen.getByLabelText(/recorded answer clip/i)).toBeInTheDocument();
  });

  it("omits the clip player when no clip was kept", () => {
    render(<ProofCardPublic card={{ ...card, clip_ref: null }} />);
    expect(screen.queryByLabelText(/recorded answer clip/i)).not.toBeInTheDocument();
  });

  it("has no a11y violations at 390px", async () => {
    const { container } = render(
      <div style={{ width: 390 }}>
        <ProofCardPublic card={card} />
      </div>,
    );
    expect(await axe(container)).toHaveNoViolations();
  }, 15000);
});
