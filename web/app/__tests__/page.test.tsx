// Home (`/`, public) — now auth-aware (design-system alignment, locked PDF).
// Signed-out/loading renders the marketing landing (PDF p1–4); signed-in renders
// the "Today" dashboard (PDF p5). `useAuth` is mocked so the branch is driven
// directly. The landing suite verifies the seven bands render (hero headline +
// gold primary CTA; "Paste a job" with the labelled sample job + gold gap chip;
// the Career-GPS route map; the three interview chat bubbles; the four
// "Honest by design" columns; the three pricing cards incl. the featured Pro
// "Go Pro"; the footer CTA band) and that the page is axe-clean with a correct
// heading order.

import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";

import HomePage from "../page";

let authStatus: string;

jest.mock("@/context/AuthProvider", () => ({
  useAuth: () => ({ status: authStatus }),
}));

describe("HomePage (landing, signed-out)", () => {
  beforeEach(() => {
    authStatus = "signed_out";
  });

  it("renders the hero headline and the gold primary CTA to sign-up (no eyebrow)", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { level: 1, name: /know where you stand/i })
    ).toBeInTheDocument();
    // The PDF hero has NO "AI CAREER INTELLIGENCE" eyebrow.
    expect(screen.queryByText(/ai career intelligence/i)).not.toBeInTheDocument();
    const cta = screen.getAllByRole("link", { name: /build your profile/i });
    expect(cta.length).toBeGreaterThan(0);
    cta.forEach((link) => expect(link).toHaveAttribute("href", "/login"));
  });

  it("shows the paste-a-job section with the labelled sample job and the gap chip", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { name: /paste a job\. see what you can prove/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/we are hiring a genai intern/i)).toBeInTheDocument();
    expect(screen.getByText(/prepare first/i)).toBeInTheDocument();
    expect(screen.getByText(/close docker in 60 minutes/i)).toBeInTheDocument();
    // Sample data is labelled (honest fixtures).
    expect(screen.getByText(/sample data/i)).toBeInTheDocument();
  });

  it("renders the Career-GPS route band with the labelled TransitMap and CTA", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { name: /every gap becomes a stop on your route/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /sample career-gps route to genai engineer/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /open career gps/i })
    ).toBeInTheDocument();
  });

  it("renders the interview band with the three chat bubbles", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { name: /an interviewer that has read your code/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/your retriever splits documents/i)).toBeInTheDocument();
    expect(screen.getByText(/answers near a chunk boundary/i)).toBeInTheDocument();
    expect(screen.getByText(/how would you measure that/i)).toBeInTheDocument();
  });

  it("renders the four Honest-by-design columns", () => {
    render(<HomePage />);
    ["Sources on every answer", "You own your data", "You approve every action", "No hiring odds"].forEach(
      (title) => expect(screen.getByRole("heading", { name: title })).toBeInTheDocument()
    );
  });

  it("renders the three pricing cards including the featured Pro plan", () => {
    render(<HomePage />);
    expect(screen.getByRole("heading", { name: /start free\./i })).toBeInTheDocument();
    ["Free", "Pro", "Campus"].forEach((name) =>
      expect(screen.getByText(name)).toBeInTheDocument()
    );
    // The featured Pro plan's gold CTA.
    expect(screen.getByRole("link", { name: /go pro/i })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: /talk to us/i })).toBeInTheDocument();
    expect(screen.getByText(/₹299/)).toBeInTheDocument();
  });

  it("labels the decorative hero illustration for assistive tech", () => {
    render(<HomePage />);
    expect(screen.getByRole("img", { name: /layered illustration/i })).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(<HomePage />);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("HomePage (dashboard, signed-in)", () => {
  beforeEach(() => {
    authStatus = "signed_in";
  });

  it("renders the Today dashboard with its next-step hero", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { level: 1, name: /^today$/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/your next step/i)).toBeInTheDocument();
    // The marketing landing's hero headline must NOT appear when signed in.
    expect(
      screen.queryByRole("heading", { name: /know where you stand/i })
    ).not.toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(<HomePage />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
