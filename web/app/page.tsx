import Link from "next/link";

/**
 * Home / landing (`/`, public). Aligned to the locked "command center" design:
 * a full-bleed Cobalt hero with a Gold primary CTA, then a light "Honest by
 * design" section. Public route — never guarded (auth & app-shell FR-7).
 */
export default function HomePage() {
  return (
    <>
      {/* Hero — Cobalt band, white type, Gold primary action */}
      <section className="bg-surface-brand text-on-brand">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:py-24">
          <p className="text-sm font-semibold uppercase tracking-wide text-white/70">
            AI Career Intelligence
          </p>
          <h1 className="mt-4 max-w-3xl font-display text-4xl font-bold leading-[1.05] sm:text-6xl">
            Know where you stand. Know what&apos;s next.
          </h1>
          <p className="mt-6 max-w-xl text-lg text-white/85">
            PlacementOS compares your real projects and practice with real job
            descriptions, then gives you the one step that matters today — and the
            evidence a recruiter can check.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Link
              href="/interview"
              className="rounded-[var(--radius-sm)] bg-gold px-6 py-3 text-sm font-semibold text-on-accent"
            >
              Build your profile
            </Link>
            <Link href="/github-check" className="text-sm font-semibold text-white underline underline-offset-4">
              Check your GitHub
            </Link>
          </div>
        </div>
      </section>

      {/* Honest by design — light section */}
      <section className="bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:py-20">
          <h2 className="font-display text-3xl font-bold text-ink-strong sm:text-4xl">
            Honest by design.
          </h2>
          <div className="mt-10 grid gap-8 sm:grid-cols-3">
            {[
              {
                title: "Sources on every answer",
                body: "Official, candidate-reported and AI-inferred information are labelled apart, with their age.",
              },
              {
                title: "Evidence over claims",
                body: "Skills move from Claimed to Demonstrated to Verified — always with the source shown.",
              },
              {
                title: "No hiring odds",
                body: "We show what you can prove and what is missing. We never invent a chance of being hired.",
              },
            ].map((card) => (
              <div key={card.title} className="flex flex-col gap-2 border-t-2 border-cobalt pt-4">
                <h3 className="font-display text-lg font-semibold text-ink-strong">{card.title}</h3>
                <p className="text-sm text-ink-muted">{card.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
