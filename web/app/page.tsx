import Link from "next/link";

import { HeroIllustration } from "@/components/marketing/HeroIllustration";

/**
 * Home / landing (`/`, public). Aligned to the locked "command center" design
 * (owner PDF, page 1 + the page-3 "Honest by design" row + the page-4 footer
 * CTA band). Presentational only — no data, no AI. Public route, never guarded
 * (auth & app-shell FR-7).
 *
 * Palette discipline (Constitution §8): Cobalt/Navy filled bands, white/ink
 * text on light, and GOLD reserved for the single primary CTA plus the
 * "Prepare first" gap chip — never decoration.
 *
 * Sample content is clearly labelled as sample data in the footer line.
 */

/** The stat row under the sample job description (page 1 lower). */
const PROVE_STATS = [
  { value: "2", label: "you can prove", sub: "RAG pipelines, Python" },
  { value: "1", label: "claimed only", sub: "LangGraph" },
  { value: "2", label: "to close first", sub: "Docker, CI/CD" },
] as const;

/** The four "Honest by design" columns (page 3). */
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

export default function HomePage() {
  return (
    <>
      {/* ───────────── Hero — Cobalt band ───────────── */}
      <section className="bg-surface-brand text-on-brand">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-16 sm:py-20 lg:grid-cols-2 lg:gap-8">
          {/* Left: copy + actions */}
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-white/70">
              AI Career Intelligence
            </p>
            <h1 className="mt-4 font-display text-4xl font-bold leading-[1.05] sm:text-6xl">
              Know where you stand. Know what&apos;s next.
            </h1>
            <p className="mt-6 max-w-xl text-lg text-white/85">
              PlacementOS compares your real projects and practice with real job
              descriptions, then gives you the one step that matters today — and
              the evidence a recruiter can check.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-5">
              <Link
                href="/login"
                className="rounded-[var(--radius-sm)] bg-gold px-6 py-3 text-sm font-semibold text-on-accent"
              >
                Build your profile
              </Link>
              <Link
                href="#how-it-works"
                className="text-sm font-semibold text-white underline underline-offset-4"
              >
                See how it works
              </Link>
            </div>
          </div>

          {/* Right: the signature isometric illustration */}
          <HeroIllustration className="mx-auto w-full max-w-md lg:max-w-none" />
        </div>
      </section>

      {/* ───────────── Paste a job. See what you can prove. ───────────── */}
      <section id="how-it-works" className="bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:py-20">
          <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
            <h2 className="font-display text-3xl font-bold text-ink-strong sm:text-4xl">
              Paste a job. See what you can prove.
            </h2>
            <p className="max-w-sm text-sm text-ink-muted">
              Every requirement is checked against your projects, practice and
              résumé. No keyword score, just what holds up.
            </p>
          </div>

          {/* Sample job-description card (cobalt) */}
          <div className="mt-8 rounded-[var(--radius)] bg-surface-brand p-6 text-on-brand sm:p-10">
            <p className="text-lg leading-relaxed sm:text-xl">
              We are hiring a GenAI intern for our applied ML team in Pune. You
              have built{" "}
              <span className="rounded-sm bg-white/15 px-1.5 py-0.5 font-semibold">
                RAG pipelines
              </span>{" "}
              in{" "}
              <span className="rounded-sm bg-white/15 px-1.5 py-0.5 font-semibold">
                Python
              </span>{" "}
              and can ship them with{" "}
              <span className="rounded-sm bg-white/15 px-1.5 py-0.5 font-semibold ring-1 ring-white/40">
                Docker
              </span>{" "}
              and{" "}
              <span className="rounded-sm bg-white/15 px-1.5 py-0.5 font-semibold ring-1 ring-white/40">
                CI/CD
              </span>
              . Experience with{" "}
              <span className="rounded-sm bg-white/15 px-1.5 py-0.5 font-semibold">
                LangGraph
              </span>{" "}
              is a plus. Open to the 2027 batch with a CGPA of 7.5 or higher.
            </p>
          </div>

          {/* Stat row */}
          <div className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {PROVE_STATS.map((stat) => (
              <div
                key={stat.label}
                className="flex flex-col gap-1 border-t-2 border-line pt-4"
              >
                <span className="font-display text-3xl font-bold text-ink-strong">
                  {stat.value}
                </span>
                <span className="text-sm font-semibold text-ink">{stat.label}</span>
                <span className="text-xs text-ink-muted">{stat.sub}</span>
              </div>
            ))}
            {/* The one gold "gap" chip — a next-step marker, not decoration. */}
            <div className="flex flex-col gap-1 rounded-[var(--radius-sm)] bg-surface-accent p-4 text-on-accent">
              <span className="font-display text-lg font-bold">Prepare first</span>
              <span className="text-xs font-medium">
                Close Docker in 60 minutes, then apply.
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* ───────────── Honest by design — four columns (page 3) ───────────── */}
      <section className="bg-surface-muted">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:py-20">
          <h2 className="font-display text-3xl font-bold text-ink-strong sm:text-4xl">
            Honest by design.
          </h2>
          <div className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
            {HONEST.map((card) => (
              <div
                key={card.title}
                className="flex flex-col gap-2 border-t-2 border-cobalt pt-4"
              >
                <h3 className="font-display text-lg font-semibold text-ink-strong">
                  {card.title}
                </h3>
                <p className="text-sm text-ink-muted">{card.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ───────────── Footer CTA band (page 4) ───────────── */}
      <section className="bg-surface-brand text-on-brand">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-14 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="font-display text-3xl font-bold sm:text-5xl">
            Find today&apos;s step.
          </h2>
          <Link
            href="/login"
            className="self-start rounded-[var(--radius-sm)] bg-gold px-6 py-3 text-sm font-semibold text-on-accent sm:self-auto"
          >
            Build your profile
          </Link>
        </div>
        <div className="border-t border-white/15">
          <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-5 text-xs text-white/70 sm:flex-row sm:items-center sm:justify-between">
            {/*
              The PDF footer line lists Privacy · Terms · Contact. Those pages
              are not built yet, so we render the labels as plain text (not
              links to invented routes) — honest nav. Wire them when the pages
              exist.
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
