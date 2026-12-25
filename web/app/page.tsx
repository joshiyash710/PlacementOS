import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Reveal } from "@/components/ui/Reveal";
import { HeroIllustration } from "@/components/marketing/HeroIllustration";
import { StatCard } from "@/components/marketing/StatCard";
import { TransitMap } from "@/components/marketing/TransitMap";

/**
 * Home / landing (`/`, public). Built pixel-faithfully to the locked
 * "command center" design (owner PDF, pages 1–4) per
 * specs/design/command-center-design-spec.md §5.1. Presentational only — no
 * data, no AI. Public route, never guarded (auth & app-shell FR-7).
 *
 * Palette discipline (Constitution §8): Cobalt/Navy filled bands, white/ink
 * text on light, and GOLD reserved for the single primary CTA per band plus the
 * "Prepare first" gap chip / "Docker — you are here" marker — never decoration.
 *
 * Bands (PDF order): Hero (cobalt) · Paste-a-job (white) · Career-GPS route
 * (lavender) · Interview (navy) · Honest-by-design (white) · Start-free pricing
 * (white) · Footer CTA (cobalt). Sample content is labelled in the footer line.
 */

/** The stat row under the sample job description (PDF p1 lower). */
const PROVE_STATS = [
  { value: "2", label: "you can prove", sub: "RAG pipelines, Python" },
  { value: "1", label: "claimed only", sub: "LangGraph" },
  { value: "2", label: "to close first", sub: "Docker, CI/CD" },
] as const;

/** The three chat bubbles of the interview band (PDF p3 top). */
const CHAT = [
  {
    who: "Interviewer, from your RAG project",
    side: "in" as const,
    body: "Your retriever splits documents with an overlap. What breaks if you remove it?",
  },
  {
    who: "You",
    side: "out" as const,
    body: "Answers near a chunk boundary lose half their context, so retrieval misses them.",
  },
  {
    who: "Follow-up",
    side: "in" as const,
    body: "Right. How would you measure that before shipping the change?",
  },
] as const;

/** The four "Honest by design" columns (PDF p3). */
const HONEST = [
  {
    title: "Sources on every answer",
    body: "Official, candidate-reported and AI-inferred information are labelled apart, with their age.",
  },
  {
    title: "You own your data",
    body: "Export or delete your career data at any time, and choose what mentors can see.",
  },
  {
    title: "You approve every action",
    body: "PlacementOS prepares applications and messages. It never sends them for you.",
  },
  {
    title: "No hiring odds",
    body: "We show what you can prove and what is missing. We never invent a chance of being hired.",
  },
] as const;

/** The three pricing cards (PDF p3). */
const PRICING = [
  {
    name: "Free",
    tagline: "Find your direction",
    price: "0",
    period: null as string | null,
    features: [
      "Career profile",
      "3 job scans a month",
      "Application tracker",
      "Basic assessments",
    ],
    cta: "Start free",
    featured: false,
  },
  {
    name: "Pro",
    tagline: "For active applicants",
    price: "₹299",
    period: "a month",
    features: [
      "Unlimited scans",
      "Career GPS and daily plan",
      "Voice mock interviews",
      "Project defence practice",
    ],
    cta: "Go Pro",
    featured: true,
  },
  {
    name: "Campus",
    tagline: "For placement cells",
    price: "Custom",
    period: null,
    features: [
      "Everything in Pro",
      "Drives from official notices",
      "Cohort readiness, in aggregate",
      "Placement office dashboard",
    ],
    cta: "Talk to us",
    featured: false,
  },
] as const;

export default function HomePage() {
  return (
    <>
      {/* ───────────── (b) Hero — Cobalt band ───────────── */}
      <section className="bg-surface-brand text-on-brand">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-20 sm:py-24 lg:grid-cols-[1fr_1.1fr] lg:gap-8">
          {/* Left: copy + actions (no eyebrow — PDF goes nav → H1 directly) */}
          <div>
            <h1 className="font-display text-[44px] font-extrabold leading-[1.02] sm:text-6xl lg:text-[72px]">
              Know where you stand. Know what&apos;s next.
            </h1>
            <p className="mt-6 max-w-xl text-lg text-on-brand-muted">
              PlacementOS compares your real projects and practice with real job
              descriptions, then gives you the one step that matters today.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-6">
              <Button href="/login" variant="primary-gold" size="lg">
                Build your profile
              </Button>
              <Button href="#how-it-works" variant="link" className="text-white">
                See how it works
              </Button>
            </div>
          </div>

          {/* Right: the signature isometric illustration — sized to balance the
              big headline (slightly wider column + full-bleed on large screens). */}
          <HeroIllustration className="mx-auto w-full max-w-lg lg:max-w-none lg:scale-105" />
        </div>
      </section>

      {/* ───────────── (c) Paste a job. See what you can prove. (white) ───────────── */}
      <section id="how-it-works" className="bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:py-24">
          <div className="flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
            <h2 className="max-w-md font-display text-4xl font-extrabold leading-[1.05] text-ink-strong">
              Paste a job. See what you can prove.
            </h2>
            <p className="max-w-sm text-base text-ink-muted">
              Every requirement is checked against your projects, practice and
              résumé. No keyword score, just what holds up.
            </p>
          </div>

          {/* Sample job-description card (cobalt). White box = provable;
              gold box = missing (the one gold accent — a gap marker, §8). */}
          <Card variant="brand" size="feature" className="mt-10 p-7 sm:p-10">
            <p className="text-lg leading-relaxed sm:text-xl">
              We are hiring a GenAI intern for our applied ML team in Pune. You
              have built{" "}
              <span className="rounded-[4px] bg-white px-1.5 py-0.5 font-semibold text-ink-strong">
                RAG pipelines
              </span>{" "}
              in{" "}
              <span className="rounded-[4px] bg-white px-1.5 py-0.5 font-semibold text-ink-strong">
                Python
              </span>{" "}
              and can ship them with{" "}
              <span className="rounded-[4px] bg-gold px-1.5 py-0.5 font-semibold text-on-accent">
                Docker
              </span>{" "}
              and{" "}
              <span className="rounded-[4px] bg-gold px-1.5 py-0.5 font-semibold text-on-accent">
                CI/CD
              </span>
              . Experience with{" "}
              <span className="rounded-[4px] bg-white px-1.5 py-0.5 font-semibold text-ink-strong">
                LangGraph
              </span>{" "}
              is a plus. Open to the 2027 batch with a CGPA of 7.5 or higher.
            </p>
          </Card>

          {/* Stat row: 3 StatCards + the gold "Prepare first" accent card */}
          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {PROVE_STATS.map((stat) => (
              <StatCard
                key={stat.label}
                value={stat.value}
                label={stat.label}
                sub={stat.sub}
              />
            ))}
            <StatCard
              variant="accent"
              label="Prepare first"
              sub="Close Docker in 60 minutes, then apply."
            />
          </div>
        </div>
      </section>

      {/* ───────────── (d) Career-GPS route (lavender band) ───────────── */}
      <section id="career-gps" className="bg-surface-muted">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:py-24">
          <div className="flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
            <h2 className="max-w-md font-display text-4xl font-extrabold leading-[1.05] text-ink-strong">
              Every gap becomes a stop on your route.
            </h2>
            <p className="max-w-sm text-base text-ink-muted">
              Career GPS maps the shortest path from what you can do today to the
              role you want, and moves as you do.
            </p>
          </div>

          <Card variant="surface" size="feature" className="mt-10 p-4 sm:p-8">
            <TransitMap className="w-full" />
          </Card>

          <div className="mt-8">
            <Button href="/login" variant="primary" size="lg">
              Open Career GPS
            </Button>
          </div>
        </div>
      </section>

      {/* ───────────── (e) Interview band (navy) ───────────── */}
      <section id="interviews" className="bg-surface-brand-deep text-on-brand">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:py-24">
          <div className="grid gap-10 lg:grid-cols-2 lg:gap-12">
            <div>
              <h2 className="max-w-md font-display text-4xl font-extrabold leading-[1.05]">
                An interviewer that has read your code.
              </h2>
              <p className="mt-6 max-w-md text-base text-on-brand-muted">
                Questions come from your own projects and the job you picked.
                Weak answers get a follow-up, and come back next time.
              </p>
            </div>

            {/* Chat bubbles: cobalt incoming, white "You" outgoing, cobalt follow-up */}
            <div className="flex flex-col gap-4">
              {CHAT.map((msg, i) => (
                <div
                  key={i}
                  className={`flex ${msg.side === "out" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[88%] rounded-card px-5 py-4 ${
                      msg.side === "out"
                        ? "bg-white text-ink"
                        : "bg-surface-brand text-on-brand"
                    }`}
                  >
                    <p
                      className={`text-[11px] font-semibold uppercase tracking-[0.06em] ${
                        msg.side === "out" ? "text-ink-muted" : "text-gold"
                      }`}
                    >
                      {msg.who}
                    </p>
                    <p className="mt-1.5 text-base leading-snug">{msg.body}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ───────────── (f) Honest by design — four columns (white) ───────────── */}
      <section className="bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:py-24">
          <h2 className="font-display text-4xl font-extrabold leading-[1.05] text-ink-strong">
            Honest by design.
          </h2>
          <Reveal className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
            {HONEST.map((card) => (
              <div
                key={card.title}
                className="flex flex-col gap-3 border-t-2 border-cobalt pt-4"
              >
                <h3 className="font-display text-xl font-bold text-ink-strong">
                  {card.title}
                </h3>
                <p className="text-base text-ink-muted">{card.body}</p>
              </div>
            ))}
          </Reveal>
        </div>
      </section>

      {/* ───────────── (g) Start free — three pricing cards (white) ───────────── */}
      <section id="pricing" className="bg-surface">
        <div className="mx-auto max-w-6xl px-4 pb-20 sm:pb-24">
          <h2 className="font-display text-4xl font-extrabold leading-[1.05] text-ink-strong">
            Start free.
          </h2>
          <Reveal className="mt-10 grid gap-6 lg:grid-cols-3">
            {PRICING.map((plan) => {
              const featured = plan.featured;
              return (
                <Card
                  key={plan.name}
                  variant={featured ? "brand" : "tint"}
                  size="feature"
                  hover
                  className="flex flex-col gap-5 p-7"
                >
                  <div className="flex flex-col gap-1">
                    <span
                      className={`font-display text-xl font-extrabold ${featured ? "text-on-brand" : "text-ink-strong"}`}
                    >
                      {plan.name}
                    </span>
                    <span
                      className={`text-sm ${featured ? "text-on-brand-muted" : "text-ink-muted"}`}
                    >
                      {plan.tagline}
                    </span>
                  </div>

                  <div className="flex items-baseline gap-1">
                    <span
                      className={`font-display text-[40px] font-extrabold leading-none ${featured ? "text-on-brand" : "text-ink-strong"}`}
                    >
                      {plan.price}
                    </span>
                    {plan.period ? (
                      <span
                        className={`text-sm ${featured ? "text-on-brand-muted" : "text-ink-muted"}`}
                      >
                        {plan.period}
                      </span>
                    ) : null}
                  </div>

                  <ul className="flex flex-col">
                    {plan.features.map((feat, i) => (
                      <li
                        key={feat}
                        className={`py-2.5 text-sm ${
                          i > 0
                            ? featured
                              ? "border-t border-white/15"
                              : "border-t border-line"
                            : ""
                        } ${featured ? "text-on-brand" : "text-ink"}`}
                      >
                        {feat}
                      </li>
                    ))}
                  </ul>

                  <div className="mt-auto pt-2">
                    <Button
                      href="/login"
                      variant={featured ? "primary-gold" : "outline"}
                      className="w-full"
                    >
                      {plan.cta}
                    </Button>
                  </div>
                </Card>
              );
            })}
          </Reveal>
        </div>
      </section>

      {/* ───────────── (h) Footer CTA band (cobalt) ───────────── */}
      <section className="bg-surface-brand text-on-brand">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-16 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="font-display text-4xl font-extrabold leading-[1.05] sm:text-5xl">
            Find today&apos;s step.
          </h2>
          <Button
            href="/login"
            variant="primary-gold"
            size="lg"
            className="self-start sm:self-auto"
          >
            Build your profile
          </Button>
        </div>
        <div className="border-t border-white/15">
          <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-5 text-xs text-on-brand-muted sm:flex-row sm:items-center sm:justify-between">
            {/*
              The PDF footer line lists Privacy · Terms · Contact. Those pages
              are not built yet, so we render the labels as plain text (not links
              to invented routes) — honest nav. Wire them when the pages exist.
            */}
            <p>
              PlacementOS. Companies and results shown are sample data.
              <span aria-hidden="true"> · </span>
              <span className="text-white/60">Privacy · Terms · Contact</span>
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
