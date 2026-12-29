import type { ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EvidenceRow } from "@/components/ui/EvidenceRow";
import { Reveal } from "@/components/ui/Reveal";
import type { EvidenceStatus } from "@/components/ui/Status";

/**
 * JobScan — the signed-in "Opportunity" / job-scan detail, built pixel-faithfully
 * to the locked "command center" design (owner PDF, page 7) per
 * specs/design/command-center-design-spec.md §5.3. It renders INSIDE the existing
 * AppShell cobalt sidebar (AppShell wraps every page), so this file owns only the
 * main content column.
 *
 * Presentational only — every value below is SAMPLE DATA, verbatim from the PDF
 * (which labels the whole product surface "Sample data" in the sidebar footer).
 * No backend, AI, or data calls (Rule 1: no invented facts). The advice is
 * rules-style ("Prepare first" / "Eligible to apply"), never a hiring
 * probability (Rule 4) — and the mandatory Rule-4 disclaimer sits in the footer.
 *
 * Palette discipline (Constitution §8): cobalt job card + cobalt primary CTAs;
 * GOLD reserved for the "Prepare first" attention card and the "Missing or weak"
 * evidence markers (Docker / CI/CD) only.
 *
 * Anatomy (PDF p7): header (company line + role H1 + "Scan again" outline +
 * "Save job" cobalt) · left cobalt job card with highlighted terms + legend ·
 * right gold "Prepare first" card + "Eligible to apply" + EvidenceRow list +
 * "Add Docker to my plan" cobalt + "See it on my route" outline · footer
 * Rule-4 disclaimer.
 */

/** How a highlighted term in the job description reads against the profile. */
type TermKind = "prove" | "claimed" | "missing";

/** The evidence list (PDF p7). Source shown beside every verdict (Rule 2). */
const EVIDENCE: ReadonlyArray<{
  skill: string;
  source: string;
  status: EvidenceStatus;
}> = [
  {
    skill: "RAG pipelines",
    source: "Project and mock interview",
    status: "demonstrated",
  },
  { skill: "Python", source: "3 repositories", status: "demonstrated" },
  { skill: "LangGraph", source: "On your resume only", status: "claimed" },
  {
    skill: "Docker",
    source: "Practice lab, 2 Dec",
    status: "needs-improvement",
  },
  { skill: "CI/CD", source: "Nothing to go on yet", status: "no-evidence" },
];

/**
 * A highlighted requirement inside the cobalt job description. Three looks,
 * matching the legend (PDF p7):
 *  - prove   → filled white box, cobalt text ("You can prove it")
 *  - claimed → white-outline box, white text ("Claimed only")
 *  - missing → gold box, navy text ("Missing or weak" — the gap signal, §8)
 */
function Term({ kind, children }: { kind: TermKind; children: ReactNode }) {
  const look =
    kind === "prove"
      ? "bg-white text-cobalt"
      : kind === "claimed"
        ? "border border-white/90 text-white"
        : "bg-gold text-on-accent";
  return (
    <span
      className={`mx-0.5 inline-block rounded-[6px] px-2 py-0.5 ${look}`}
    >
      {children}
    </span>
  );
}

/** One legend swatch + label (PDF p7, bottom of the job card). */
function LegendItem({ kind, label }: { kind: TermKind; label: string }) {
  const swatch =
    kind === "prove"
      ? "bg-white"
      : kind === "claimed"
        ? "border border-white/90"
        : "bg-gold";
  return (
    <span className="inline-flex items-center gap-2 text-sm text-on-brand-muted">
      <span
        aria-hidden="true"
        className={`inline-block h-4 w-4 shrink-0 rounded-[4px] ${swatch}`}
      />
      {label}
    </span>
  );
}

export function JobScan() {
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-8 sm:py-8">
      {/* ───────────── Header ───────────── */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-sm text-ink-muted">
            Northlane AI, Pune, hybrid. Closes 14 December.
          </p>
          <h1 className="mt-1 font-display text-3xl font-extrabold leading-[1.1] text-ink-strong">
            GenAI Engineer Intern
          </h1>
        </div>
        <div className="flex shrink-0 flex-wrap gap-3 self-start">
          <Button variant="outline">Scan again</Button>
          <Button variant="primary">Save job</Button>
        </div>
      </header>

      {/* ───────────── Two columns: job card · evidence ───────────── */}
      <div className="mt-6 grid gap-8 lg:grid-cols-[1.35fr_1fr] lg:items-start">
        {/* ── Left: the cobalt job description with highlighted terms ── */}
        <Reveal>
          <Card
            variant="brand"
            size="feature"
            className="flex h-full flex-col p-7 sm:p-9"
          >
            <p className="font-display text-[26px] font-bold leading-[1.45]">
              We are hiring a GenAI intern for our applied ML team in Pune. You
              have built <Term kind="prove">RAG pipelines</Term> in{" "}
              <Term kind="prove">Python</Term> and can ship them with{" "}
              <Term kind="missing">Docker</Term> and{" "}
              <Term kind="missing">CI/CD</Term>. Experience with{" "}
              <Term kind="claimed">LangGraph</Term> is a plus. Open to the 2027
              batch with a CGPA of 7.5 or higher.
            </p>

            {/* Legend — maps each highlight to its meaning. */}
            <div className="mt-auto flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-white/20 pt-6">
              <LegendItem kind="prove" label="You can prove it" />
              <LegendItem kind="claimed" label="Claimed only" />
              <LegendItem kind="missing" label="Missing or weak" />
            </div>
          </Card>
        </Reveal>

        {/* ── Right: Prepare-first card + eligibility + evidence list ── */}
        <Reveal className="flex flex-col gap-6">
          {/* Gold attention card (§8 — the single gold panel on this screen). */}
          <Card variant="accent" className="p-6">
            <h2 className="font-display text-2xl font-extrabold leading-[1.1]">
              Prepare first
            </h2>
            <p className="mt-2 text-[15px] leading-relaxed text-on-accent">
              Two gaps stand between you and this role. Docker is the one to
              close before Monday.
            </p>
          </Card>

          {/* Eligibility — verdict + its source (Rule 2), no hiring odds. */}
          <section aria-labelledby="eligibility-heading">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <h2
                  id="eligibility-heading"
                  className="font-semibold text-ink-strong"
                >
                  Eligible to apply
                </h2>
                <p className="mt-0.5 text-sm text-ink-muted">
                  2027 batch, CGPA above 7.5
                </p>
              </div>
              <p className="shrink-0 pt-0.5 text-right text-sm text-ink-muted">
                Checked against your profile
              </p>
            </div>

            {/* Evidence list — each skill, its source, and its verdict. */}
            <ul className="mt-4 border-t border-line">
              {EVIDENCE.map((row) => (
                <li key={row.skill}>
                  <EvidenceRow
                    skill={row.skill}
                    source={row.source}
                    status={row.status}
                  />
                </li>
              ))}
            </ul>
          </section>

          {/* Actions — cobalt primary + outline (gold stays on the gap card). */}
          <div className="flex flex-wrap gap-3">
            <Button variant="primary">Add Docker to my plan</Button>
            <Button variant="outline">See it on my route</Button>
          </div>
        </Reveal>
      </div>

      {/* ───────────── Footer: mandatory Rule-4 disclaimer ───────────── */}
      <p className="mt-8 text-sm text-ink-muted">
        This compares the job description with your evidence. It does not predict
        whether you will be hired.
      </p>
    </div>
  );
}
