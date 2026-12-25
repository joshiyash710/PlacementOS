# PlacementOS — Command Center Design Spec (precise)

**Source of truth:** `PlacementOS command center - PlacementOS.pdf` (repo root), examined page-by-page. This document captures the **exact** design so implementation is pixel-faithful, not approximate. Every screen must be built to match the PDF. Author: uiux-design-engineer capture. Date: 2026-12-26.

**Status:** this supersedes the earlier "loose" retheme. Where current code deviates from this spec, the spec wins.

---

## 1. Color tokens (exact)
| Token | Hex | Use |
|-------|-----|-----|
| `--cobalt` | `#1B37E0` | PRIMARY brand — hero bands, sidebar (dashboard), filled job/next-step cards, primary buttons on light, active-nav pill text, "Demonstrated" square |
| `--cobalt-700` | `#1430B8` | cobalt hover/pressed |
| `--navy` | `#0A1A66` | deep panels (interview band, Career-GPS mobile header, Pro pricing card), all headings on light, route "covered" lines, body-emphasis |
| `--navy-ink` | `#0D1B4B` | darkest text / terminal station |
| `--gold` | `#FFC53D` | THE single primary CTA + gap/attention only — "Build your profile", "Go Pro", "Start 60 min", "Add Docker to my plan", "Prepare first" cards, "Docker/you are here", "Needs improvement"/"No evidence" square |
| `--white` | `#FFFFFF` | content surfaces, cards, top-nav "Get started" btn |
| `--lavender` | `#E8ECFF` | tinted section bg (Career-GPS marketing band, Free/Campus pricing cards, light rows) |
| `--lavender-50` | `#F4F6FF` | faintest tint (hover rows, subtle cards) |
| `--ink` | `#2A3566` | body text on light |
| `--ink-muted` | `#5B6796` | secondary/caption text on light (meets 4.5:1 on white) |
| `--on-cobalt-muted` | `rgba(255,255,255,.82)` | body text on cobalt/navy |
| `--line` | `#DBE1F7` | dividers, card borders, input borders |
| `--line-strong` | `#B9C4EE` | emphasized borders, unfilled toggle |

Status accents reuse the above: Demonstrated = cobalt, Claimed = white w/ cobalt outline, Needs-improvement/No-evidence = gold, Unknown = `--ink-muted`.

## 2. Typography (Red Hat Display headings / Red Hat Text body)
| Role | Font | Size (desktop) | Weight | Leading | Notes |
|------|------|----------------|--------|---------|-------|
| Hero H1 (landing) | Display | 72px (`clamp(44px,6vw,72px)`) | 800 | 1.02 | very tight; wraps to 4 short lines |
| Section H2 ("Paste a job", "Honest by design", "Start free") | Display | 44px | 800 | 1.05 | navy |
| Card/next-step H2 | Display | 28px | 800 | 1.1 | white on cobalt |
| Page H1 (dashboard "Today", "GenAI Engineer Intern") | Display | 30px | 800 | 1.1 | navy |
| H3 (section titles: "Today's plan", "Coming up", "Jobs worth your time") | Display | 20px | 700 | — | navy |
| Eyebrow ("Your next step", "Career GPS") | Text | 13px | 700 | — | UPPERCASE, +0.06em tracking; gold on cobalt card, muted on light |
| Body | Text | 16px | 400 | 1.5 | ink |
| Body-small / caption | Text | 13–14px | 400 | 1.45 | ink-muted |
| Button label | Text | 14–15px | 600 | — | — |
| Stat number | Display | 40px | 800 | — | navy ("2", "₹299") |

**IMPORTANT deviations to fix in current code:** the landing hero must NOT have an "AI CAREER INTELLIGENCE" eyebrow — the PDF goes straight from the top-nav to the H1. Headline is "Know where you stand. Know what's next." Sub-copy: "PlacementOS compares your real projects and practice with real job descriptions, then gives you the one step that matters today." Buttons: gold "Build your profile" + white-underline "See how it works".

## 3. Shape / spacing / elevation
- Radii: buttons `8px`; cards `14px`; large feature cards (next-step, job card) `16px`; pills/badges `6px`; chips `full`.
- Card shadow: subtle — `0 1px 2px rgba(10,26,102,.06), 0 8px 24px rgba(10,26,102,.06)`. Cobalt/navy filled cards: no shadow or a soft one.
- Section vertical padding: marketing bands `80–96px`; app content padding `32px`.
- Content max-width: marketing `1152px` (72rem); app main inner uses full minus sidebar.
- Grid gaps: feature grids `32px`; card inner `16–24px`.

## 4. Component library (build these as reusable React components, exact)
1. **Button** variants: `primary-gold` (gold bg / navy text — the one hero CTA), `primary` (cobalt bg / white text), `outline` (transparent / cobalt border+text), `ghost-on-cobalt` (white bg / cobalt text, e.g. top-nav "Get started"), `link` (cobalt or white underline). Sizes sm/md/lg. Radius 8px, weight 600.
2. **Card**: `surface` (white + `--line` border + shadow), `brand` (cobalt fill, white text), `brand-deep` (navy fill), `accent` (gold fill, navy text — "Prepare first"), `tint` (lavender). Radius 14–16px.
3. **Badge / advice pill**: `Apply now` (cobalt/white), `Prepare first` (gold/navy), `Stretch` (outline cobalt), `Eligible`/`Uncertain` plain text. Radius 6px, 13px/600, px-3 py-1.
4. **StatusSquare + StatusLabel**: a 16px rounded square + text — Demonstrated (cobalt filled, white ✓), Claimed (white, cobalt border, − ), Needs improvement / No evidence (gold filled, ⚠/navy), Unknown (muted). Used in job-scan evidence list + mobile.
5. **EvidenceRow**: icon(check/minus/warn) + skill(bold navy) + source(muted) + right-aligned status label; divider below.
6. **StatCard** (landing stats): big number (40px navy) + label(bold) + sub(muted), with a 2px top rule (cobalt; gold for the "Prepare first" variant which is a full gold card).
7. **SidebarNav** (app): cobalt bg, white logo, items = icon+label; **active = white pill, cobalt text**; optional sub-items; pinned footer "Target role / <role> / Sample data". Width ~232px.
8. **TopNav** (marketing, signed-out): cobalt bar, white logo left; links (Job scan, Career GPS, Interviews, Pricing); right "Sign in" (white text) + "Get started" (white-bg pill).
9. **BottomTabBar** (mobile): white, 5 icon+label tabs, active cobalt.
10. **TransitMap** (Career GPS): SVG — navy/cobalt/light-blue poly-lines, station nodes (filled=covered, ring=to-do), gold "you are here" node + callout, oval junction "Ready to apply", terminal ring "GenAI Engineer".
11. **HeroIllustration**: the exploded isometric resume-stack (already built — refine to match: white GenAI-Engineer card w/ "Requirements covered / Evidence behind them / Apply now" bars, cobalt skill layer OS/RAG/SQL/Python + gold Docker tile, pixel-grid résumé base, dashed guides + right labels Career profile/Practice labs/Repositories/Résumé).

## 5. Screen anatomy (match exactly)

### 5.1 Landing `/` (signed-out) — PDF p1–4
Bands top→bottom: (a) **TopNav** on cobalt; (b) **Hero** cobalt — left H1 + sub + gold/See-how buttons, right HeroIllustration (2-col, illustration ~50% width); (c) **"Paste a job. See what you can prove."** white — left H2, right small intro paragraph; a big **cobalt job card** (job text, highlighted terms: white-box = prove, gold-box = missing); a **stat row** of 4: three StatCards (2 you can prove / 1 claimed only / 2 to close first) + one **gold "Prepare first"** card ("Close Docker in 60 minutes, then apply."); (d) **Career-GPS marketing band** lavender — H2 "Every gap becomes a stop on your route." + intro + the TransitMap + "Open Career GPS" cobalt button; (e) **Interview band** navy — H2 "An interviewer that has read your code." + chat bubbles (cobalt incoming, white outgoing "You", cobalt follow-up); (f) **"Honest by design."** white — **4 columns** (Sources on every answer / You own your data / You approve every action / No hiring odds), each cobalt 2px top-rule + navy H3 + muted body; (g) **"Start free."** white — **3 pricing cards**: Free (lavender), **Pro (cobalt filled, white text, gold "Go Pro")**, Campus (lavender, "Custom"); each: name + tagline + price + feature list (divider rows) + button; (h) **Footer CTA band** cobalt — "Find today's step." + gold "Build your profile"; thin footer "PlacementOS. Companies and results shown are sample data. · Privacy Terms Contact".

### 5.2 Dashboard `/` (signed-in) "Today" — PDF p5  [NEW — needs the dashboard feature slice]
SidebarNav(Home active) + main: header "Today" H1 + "Thursday 10 December, 2 hours set aside" + right "Add a job description" outline btn. **Next-step hero card** (cobalt): gold eyebrow "Your next step", H2 "Containerize your RAG project with Docker", body, gold "Start, 60 min" + "See it on my route" link, right HeroIllustration. Two columns: **Today's plan** (progress bar + checklist rows: checkbox/title/subtitle/duration, last checked=strikethrough) · **Coming up** (date + title + subtitle rows). **Jobs worth your time** table: Role/Eligibility/Our advice(badge)/Main gap/Closes.

### 5.3 Job scan / Opportunity `/opportunities/[id]` — PDF p7  [NEW]
Sidebar(Opportunities active) + header (company line + role H1 + "Scan again" outline + "Save job" cobalt). Left **cobalt job card** w/ highlighted terms + legend. Right **gold "Prepare first" card** + "Eligible to apply" + EvidenceRow list (RAG/Python=Demonstrated, LangGraph=Claimed, Docker=Needs improvement, CI/CD=No evidence) + "Add Docker to my plan" cobalt + "See it on my route" outline. Footer Rule-4 disclaimer.

### 5.4 Career GPS `/prepare/career-gps` — PDF p6  [NEW]
Sidebar(Prepare→Career GPS) + "Career GPS" eyebrow + H1 "Your route to GenAI Engineer" + subtitle + Covered/Still-to-do legend + **TransitMap** + **Docker detail card** (cobalt: title + gold "Needs improvement" + body + "Next step" + "Saved jobs 5 of 8" + gold "Add to my plan").

### 5.5 Mobile — PDF p8–10
BottomTabBar shell. Next-step = full cobalt hero + illustration + "Today's plan" list. Job scan = navy header + gold "Prepare first" + StatusSquare rows + cobalt "Add Docker to my plan". Career GPS = navy header + vertical TransitMap + bottom tabs.

### 5.6 Pricing (section of landing + standalone `/pricing`) — p3
Three cards as in 5.1(g).

## 6. Build order (each to exact spec, specialist-assigned)
1. **Component library** (§4) — uiux-design-engineer + frontend-engineer. The precise, tokenized primitives everything else composes from.
2. **Landing `/`** refined to §5.1 exactly (fix eyebrow, add Career-GPS + interview + pricing bands, TransitMap, pricing cards).
3. **Dashboard** (§5.2) — needs the dashboard feature slice (sample data for now).
4. **Job scan** (§5.3), **Career GPS** (§5.4) — need their feature slices (sample data).
5. **Mobile** passes (§5.5).

## 7. Fidelity rule
Every screen is reviewed against the matching PDF page before it's called done — spacing, type scale, color, and component anatomy must match. "On-brand but approximate" is not acceptance; **exact** is.
