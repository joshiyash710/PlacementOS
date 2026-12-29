import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Reveal } from "@/components/ui/Reveal";
import { TransitMap } from "@/components/marketing/TransitMap";

/**
 * CareerGps — the signed-in "Career GPS" route screen, built pixel-faithfully to
 * the locked "command center" design (owner PDF, page 6) per
 * specs/design/command-center-design-spec.md §5.4. It renders INSIDE the existing
 * AppShell cobalt sidebar (AppShell wraps every page), so this file owns only the
 * main content column.
 *
 * Presentational only — every value below is SAMPLE DATA, verbatim from the PDF
 * (which labels the whole product surface "Sample data" in the sidebar footer).
 * No backend, AI, or data calls (Rule 1: no invented facts). No hiring odds
 * (Rule 4) — the route only shows what is covered vs still to do.
 *
 * Palette discipline (Constitution §8): cobalt Docker detail card; GOLD reserved
 * for the single primary CTA ("Add to my plan"), the "Needs improvement" gap
 * marker, and the TransitMap's "you are here" node — nothing else.
 *
 * Anatomy (PDF p6): "Career GPS" eyebrow + H1 "Your route to GenAI Engineer" +
 * subtitle + Covered / Still-to-do legend · the reused <TransitMap/> route
 * diagram · a cobalt "Docker" detail card (title + gold "Needs improvement" +
 * body + "Next step" + "Saved jobs 5 of 8" + gold "Add to my plan").
 */
export function CareerGps() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-8 sm:py-8">
      {/* ───────────── Header: eyebrow · H1 · subtitle · legend ───────────── */}
      <header>
        <p className="text-[13px] font-bold uppercase tracking-[0.06em] text-ink-muted">
          Career GPS
        </p>
        <h1 className="mt-1 font-display text-3xl font-extrabold leading-[1.1] text-ink-strong">
          Your route to GenAI Engineer
        </h1>
        <p className="mt-2 max-w-xl text-base leading-relaxed text-ink-muted">
          Six stops left, about 13 hours of work. Choose a stop to see what it
          takes.
        </p>

        {/* Legend — maps the route shapes to their meaning (PDF p6). */}
        <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
          <span className="inline-flex items-center gap-2 text-sm text-ink">
            {/* Covered = filled cobalt disc/pill */}
            <span
              aria-hidden="true"
              className="inline-block h-3 w-6 shrink-0 rounded-full bg-navy"
            />
            Covered
          </span>
          <span className="inline-flex items-center gap-2 text-sm text-ink">
            {/* Still to do = hollow ring/pill */}
            <span
              aria-hidden="true"
              className="inline-block h-3 w-6 shrink-0 rounded-full border-2 border-line-strong bg-white"
            />
            Still to do
          </span>
        </div>
      </header>

      {/* ───────────── Map + Docker detail card ─────────────
          Desktop: route diagram and the detail card sit side by side; mobile:
          they stack (the map is an SVG with its own viewBox, so w-full scales
          and it scrolls horizontally inside its wrapper if the row is tight). */}
      <div className="mt-8 grid gap-8 lg:grid-cols-[1.6fr_1fr] lg:items-end">
        {/* The reused route diagram (TransitMap already draws the covered vs
            to-do stations, the gold "you are here" Docker node, the "Ready to
            apply" junction, and the "GenAI Engineer" terminal). */}
        <Reveal>
          <div className="overflow-x-auto">
            <TransitMap className="min-w-[640px]" />
          </div>
        </Reveal>

        {/* Docker detail card (cobalt — the station currently selected). */}
        <Reveal>
          <Card variant="brand" className="p-6">
            <div className="flex items-baseline justify-between gap-3">
              <h2 className="font-display text-2xl font-extrabold leading-[1.1] text-white">
                Docker
              </h2>
              {/* Gold gap marker (§8) — right-aligned. */}
              <span className="shrink-0 text-sm font-bold text-gold">
                Needs improvement
              </span>
            </div>

            <p className="mt-3 text-[15px] leading-relaxed text-on-brand-muted">
              You build images, but multi-stage builds trip you up.
            </p>

            {/* Next step. */}
            <div className="mt-6 border-t border-white/20 pt-5">
              <p className="text-[13px] font-semibold text-on-brand-muted">
                Next step
              </p>
              <p className="mt-1 font-semibold text-white">
                Containerize your RAG project, 60 min.
              </p>
            </div>

            {/* Saved-jobs divided row. */}
            <div className="mt-5 flex items-center justify-between border-t border-white/20 pt-5 text-[15px]">
              <span className="text-on-brand-muted">
                Saved jobs that ask for it
              </span>
              <span className="font-semibold text-white">5 of 8</span>
            </div>

            {/* The single gold primary CTA for this screen (§8). */}
            <Button variant="primary-gold" className="mt-6 w-full">
              Add to my plan
            </Button>
          </Card>
        </Reveal>
      </div>
    </div>
  );
}
