import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Reveal } from "@/components/ui/Reveal";
import { HeroIllustration } from "@/components/marketing/HeroIllustration";

/**
 * Dashboard — the signed-in "Today" home screen, built pixel-faithfully to the
 * locked "command center" design (owner PDF, page 5) per
 * specs/design/command-center-design-spec.md §5.2. It renders INSIDE the
 * existing AppShell cobalt sidebar (AppShell wraps every page), so this file
 * owns only the main content column.
 *
 * Presentational only — every value below is SAMPLE DATA, verbatim from the PDF
 * (which labels the whole product surface "Sample data" in the sidebar footer).
 * No backend, AI, or data calls (Rule 1/4: no invented facts, no hiring odds —
 * the job advice is rules-style Apply/Prepare/Stretch, not a probability).
 *
 * Palette discipline (Constitution §8): cobalt hero + cobalt progress bar;
 * GOLD reserved for the single primary CTA ("Start, 60 min") and the gap signal
 * ("Prepare first" advice badge) only.
 *
 * Anatomy (PDF p5): header ("Today" + date/time + outline "Add a job
 * description") · next-step hero card (cobalt) · two-column row ("Today's plan"
 * checklist + "Coming up" dated rows) · "Jobs worth your time" table.
 */

/** "Today's plan" checklist rows (PDF p5). The last is already done. */
const PLAN = [
  {
    title: "Containerize your RAG project",
    subtitle: "Closes the Docker gap for Northlane AI",
    duration: "60 min",
    done: false,
  },
  {
    title: "Mock interview: deployment trade-offs",
    subtitle: "Came up short in 2 sessions",
    duration: "20 min",
    done: false,
  },
  {
    title: "Revise OS scheduling and memory",
    subtitle: "Kestrel Labs assessment on 16 Dec",
    duration: "25 min",
    done: false,
  },
  {
    title: "Confirm your cloud certification",
    subtitle: "Adds evidence to your profile",
    duration: "5 min",
    done: true,
  },
] as const;

/** "Coming up" date-stamped rows (PDF p5). */
const COMING_UP = [
  { date: "14 Dec", title: "Northlane AI", subtitle: "Application closes" },
  { date: "16 Dec", title: "Kestrel Labs", subtitle: "Online assessment, 10:00 am" },
  { date: "18 Dec", title: "Meridian Data", subtitle: "Campus drive registration" },
  { date: "20 Dec", title: "Tidepool Systems", subtitle: "Application ready to send" },
] as const;

/** "Jobs worth your time" table rows (PDF p5). Advice is rules-style, not odds. */
const JOBS = [
  {
    role: "AI Engineer Intern",
    company: "Tidepool Systems, remote",
    eligibility: "Eligible",
    advice: "Apply now",
    adviceTone: "apply-now" as const,
    gap: "None",
    closes: "20 Dec",
  },
  {
    role: "GenAI Engineer Intern",
    company: "Northlane AI, Pune, hybrid",
    eligibility: "Eligible",
    advice: "Prepare first",
    adviceTone: "prepare" as const,
    gap: "Docker",
    closes: "14 Dec",
  },
  {
    role: "Graduate ML Engineer",
    company: "Meridian Data, campus drive",
    eligibility: "Uncertain",
    advice: "Stretch",
    adviceTone: "stretch" as const,
    gap: "LLM evaluation",
    closes: "18 Dec",
  },
] as const;

function Checkbox({ checked, label }: { checked: boolean; label: string }) {
  // A real checkbox input so the checklist carries true checkbox semantics
  // (presentational, so it is read-only/disabled). `aria-label` names the row.
  return (
    <span className="relative inline-flex h-5 w-5 shrink-0 items-center justify-center">
      <input
        type="checkbox"
        checked={checked}
        readOnly
        disabled
        aria-label={label}
        className="peer h-5 w-5 appearance-none rounded-[4px] border border-line-strong bg-white checked:border-cobalt checked:bg-cobalt disabled:opacity-100"
      />
      {checked ? (
        <svg
          viewBox="0 0 24 24"
          aria-hidden="true"
          className="pointer-events-none absolute h-3.5 w-3.5 text-white"
        >
          <path
            d="M5 13l4 4L19 7"
            fill="none"
            stroke="currentColor"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      ) : null}
    </span>
  );
}

export function Dashboard() {
  const minsLeft = PLAN.filter((p) => !p.done).reduce(
    (sum, p) => sum + parseInt(p.duration, 10),
    0,
  );

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-8 sm:py-8">
      {/* ───────────── Header ───────────── */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="font-display text-3xl font-extrabold leading-[1.1] text-ink-strong">
            Today
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Thursday 10 December, 2 hours set aside
          </p>
        </div>
        <Button href="/login" variant="outline" className="self-start">
          Add a job description
        </Button>
      </header>

      {/* ───────────── Next-step hero card (cobalt, feature radius) ───────────── */}
      <Reveal>
        <Card
          variant="brand"
          size="feature"
          className="mt-6 grid gap-8 overflow-hidden p-7 sm:p-10 lg:grid-cols-[1.1fr_1fr] lg:items-center"
        >
          <div>
            <p className="text-[13px] font-bold uppercase tracking-[0.06em] text-gold">
              Your next step
            </p>
            <h2 className="mt-3 font-display text-[28px] font-extrabold leading-[1.1]">
              Containerize your RAG project with Docker
            </h2>
            <p className="mt-4 max-w-xl text-base leading-relaxed text-on-brand-muted">
              It is the missing piece for Northlane AI, which closes on Monday. 5
              of your 8 saved jobs ask for it too.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-6">
              <Button href="/login" variant="primary-gold" size="lg">
                Start, 60 min
              </Button>
              <Button
                href="/login"
                variant="link"
                className="text-white"
              >
                See it on my route
              </Button>
            </div>
          </div>

          {/* The signature exploded resume-stack illustration (reused). */}
          <HeroIllustration className="mx-auto w-full max-w-md lg:max-w-none" />
        </Card>
      </Reveal>

      {/* ───────────── Two-column row: Today's plan · Coming up ───────────── */}
      <Reveal className="mt-10 grid gap-10 lg:grid-cols-2 lg:gap-16">
        {/* Today's plan */}
        <section aria-labelledby="todays-plan-heading">
          <div className="flex items-end justify-between">
            <h3
              id="todays-plan-heading"
              className="font-display text-xl font-bold text-ink-strong"
            >
              Today&apos;s plan
            </h3>
            <span className="text-sm text-ink-muted">{minsLeft} min left</span>
          </div>

          {/* Thin cobalt progress bar (done share of total minutes). */}
          <div
            className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-line"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={25}
            aria-label="Today's plan progress"
          >
            <div className="h-full w-1/4 rounded-full bg-cobalt" />
          </div>

          <ul className="mt-4">
            {PLAN.map((item, i) => (
              <li
                key={item.title}
                className={`flex items-start gap-4 py-4 ${i > 0 ? "border-t border-line" : ""}`}
              >
                <Checkbox checked={item.done} label={item.title} />
                <div className="min-w-0 flex-1">
                  <p
                    className={`font-semibold ${
                      item.done
                        ? "text-ink-muted line-through"
                        : "text-ink-strong"
                    }`}
                  >
                    {item.title}
                  </p>
                  <p className="mt-0.5 text-sm text-ink-muted">
                    {item.subtitle}
                  </p>
                </div>
                <span className="shrink-0 text-sm text-ink-muted">
                  {item.duration}
                </span>
              </li>
            ))}
          </ul>
        </section>

        {/* Coming up */}
        <section aria-labelledby="coming-up-heading">
          <h3
            id="coming-up-heading"
            className="font-display text-xl font-bold text-ink-strong"
          >
            Coming up
          </h3>

          <ul className="mt-4">
            {COMING_UP.map((item, i) => (
              <li
                key={item.date + item.title}
                className={`flex items-start gap-5 py-4 ${i > 0 ? "border-t border-line" : ""}`}
              >
                <span className="w-16 shrink-0 text-sm font-medium text-ink-muted">
                  {item.date}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-ink-strong">{item.title}</p>
                  <p className="mt-0.5 text-sm text-ink-muted">
                    {item.subtitle}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </Reveal>

      {/* ───────────── Jobs worth your time ───────────── */}
      <Reveal className="mt-12">
        <h3 className="font-display text-xl font-bold text-ink-strong">
          Jobs worth your time
        </h3>

        {/* Desktop/tablet: a real semantic table with column headers. */}
        <div className="mt-4 hidden sm:block">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="py-3 pr-4 text-sm font-semibold text-ink-muted">
                  Role
                </th>
                <th scope="col" className="py-3 pr-4 text-sm font-semibold text-ink-muted">
                  Eligibility
                </th>
                <th scope="col" className="py-3 pr-4 text-sm font-semibold text-ink-muted">
                  Our advice
                </th>
                <th scope="col" className="py-3 pr-4 text-sm font-semibold text-ink-muted">
                  Main gap
                </th>
                <th scope="col" className="py-3 text-sm font-semibold text-ink-muted">
                  Closes
                </th>
              </tr>
            </thead>
            <tbody>
              {JOBS.map((job) => (
                <tr key={job.role} className="border-b border-line align-middle">
                  <th scope="row" className="py-5 pr-4 font-normal">
                    <span className="block font-semibold text-ink-strong">
                      {job.role}
                    </span>
                    <span className="mt-0.5 block text-sm font-normal text-ink-muted">
                      {job.company}
                    </span>
                  </th>
                  <td className="py-5 pr-4 text-sm text-ink">{job.eligibility}</td>
                  <td className="py-5 pr-4">
                    <Badge tone={job.adviceTone}>{job.advice}</Badge>
                  </td>
                  <td className="py-5 pr-4 text-sm text-ink">{job.gap}</td>
                  <td className="py-5 text-sm text-ink">{job.closes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Mobile: a card list carrying the same fields (responsive, §5.2). */}
        <ul className="mt-4 flex flex-col gap-3 sm:hidden">
          {JOBS.map((job) => (
            <li key={job.role}>
              <Card variant="surface" className="flex flex-col gap-3 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-semibold text-ink-strong">{job.role}</p>
                    <p className="mt-0.5 text-sm text-ink-muted">
                      {job.company}
                    </p>
                  </div>
                  <Badge tone={job.adviceTone}>{job.advice}</Badge>
                </div>
                <dl className="grid grid-cols-3 gap-2 text-sm">
                  <div>
                    <dt className="text-xs text-ink-muted">Eligibility</dt>
                    <dd className="text-ink">{job.eligibility}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-ink-muted">Main gap</dt>
                    <dd className="text-ink">{job.gap}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-ink-muted">Closes</dt>
                    <dd className="text-ink">{job.closes}</dd>
                  </div>
                </dl>
              </Card>
            </li>
          ))}
        </ul>
      </Reveal>
    </div>
  );
}
