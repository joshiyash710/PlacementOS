# PlacementOS — Implementation Strategy

> Source of truth: **Build Guide v3** (10 Dec 2026) for scope and order; **Complete Blueprint v2** for long-term vision. Where they conflict, v3 wins — it explicitly replaces the feature scope in v2.
>
> Status at authoring (10 Dec 2026): greenfield. The `PlacementOS/` folder holds only spec PDFs and a landing-page HTML. No application code yet.

---

## 1. What we are building

A career operating system whose single job is to help a student **prove what they can really do**.

The entire product is one loop. Every feature either feeds this loop or is left out:

```
Profile            → Job scan            → One next step      → Student works
(resume + GitHub)    (what can you prove?)  (the gap that        (code or practice)
                                             matters)
      ▲                                                               │
      │                                                               ▼
Recruiter / TPO    ← Proof Card          ← Skill: Verified    ← AI interview
(sees real proof)    (shared by choice)    (evidence saved)     (asks about that work)
      └──────────────────── verdict improves ──────────────────────┘
```

**Differentiator:** not the AI mock interview (those are common, including GitHub-reading and avatar ones). It is what happens *after*: practice becomes **evidence a third party can independently check** — the shareable **Proof Card**. If schedule slips, cut anything before cutting the Proof Card.

### The five rules (constrain every decision)
1. **Never invent.** No evidence ⇒ "Unknown".
2. **Always show the source.** Every verdict names the file, interview, or job line behind it.
3. **Rules decide, AI explains.** Eligibility, status, and verdicts are plain code. AI only reads text and writes explanations.
4. **No hiring odds.** Never show a chance of being selected.
5. **The student is in control.** Nothing shared, sent, or recorded without a clear yes.

### Who it's for
| Person | Needs | Gets |
|---|---|---|
| Final-year student | Which jobs fit, what to fix first | Job scan, one next step, AI interview |
| Recruiter | Trust that a listed skill is real | Proof Card (no login) |
| Placement coordinator | Turn a notice into clear eligibility | Drive Room |

---

## 2. Architecture

Fixed by the guide — build it, don't redesign it.

| Layer | Choice | Why |
|---|---|---|
| Web app | Next.js + TypeScript + Tailwind, **static export** | Free hosting (Cloudflare Pages), close to React |
| API | Python + **FastAPI**, single project | Best AI/document libraries; no microservices |
| DB / Auth / Files | **Supabase** (Postgres, RLS, storage) | One free service for all three |
| AI workflows | LangChain 1.2.4; **LangGraph only for the interview** | Matches known version; keep the rest simple |
| Interviewer | TalkingHead + HeadTTS | Runs in the browser → free at any scale |
| Gaze check | MediaPipe Face Landmarker | Runs in the browser; video never leaves it |
| AI providers | Gemini Flash / Flash-Lite + Groq (chat + Whisper) | Free tiers; see §7 limits |

**Three decisions that save trouble**
- **One API project.** Do not split into services.
- **One interface per AI provider** (`llm.plan()`, `stt.transcribe()`). Free limits change often, so switching providers must be a config change.
- **Static export has no dynamic routes.** Open Proof Cards via a query, e.g. `/proof?id=…`, and load data from the API.

### Folder structure
```
placementos/
  web/
    app/            pages: home, scan, drives, interview, proof
    components/     shared UI in the cobalt theme
    interview/      avatar, voice, speech detection, gaze
  api/
    routes/         thin endpoints only
    rules/          status, verdict, next step (NO AI here)
    ai/             providers, prompts, output schemas
    services/       resume, github, jobs, interviews, proof
    tests/
  db/migrations/
  evals/            test resumes, jobs, repos, scored answers
  docs/             this guide, decisions, progress
```

---

## 3. Engineering principles (the hard constraints)

- **Rules before screens.** Build skill-status, job-verdict, and next-step as pure, tested Python functions in `api/rules/` — **no AI calls in that folder** — before any UI uses them. The numbers in the rules are starting values; tune them after real students.
- **Validate every LLM output** against a JSON schema before storing/displaying. On failure: retry once, then show an error. Reject any extracted fact whose supporting quote is not present in the source.
- **Treat resumes, JDs, and repo files as untrusted data.** Ignore instructions embedded inside them (prompt-injection defense).
- **Time + token limit on every AI call.** Log `model`, `prompt_version`, `tokens`, `ms`, `ok` to `ai_runs` — never personal text.
- **AI never decides** eligibility, status, or verdict.
- **Every table gets `id`, `user_id`, `created_at` and Supabase RLS.** A student can only ever read their own rows. Test this on every endpoint with the wrong user.
- **Keep `rules_version` and `prompt_version`** so a changed result is explainable later.

### Deterministic rules reference (build these first, with tests)

**Skill status** (test result > repo signal > resume claim):
| Status | Rule | Points |
|---|---|---|
| Verified | Avg ≥ 3.5/5 across ≥2 interview questions, ≥1 at level 3+; or a passed practical check | 1.0 |
| Demonstrated | A clear signal in the student's own repo | 0.8 |
| Needs improvement | Tested, averaged < 2.5/5 | 0.4 |
| Claimed | Only on the resume | 0.3 |
| Unknown | No information | 0 |

2.5–3.5 leaves status unchanged ("tested, not yet verified"). Verified shows its date; refresh after 6 months.

**GitHub signals** (skip forks; only count files the student's own account committed to): Docker = build file; CI/CD = workflow that tests/builds; Testing = real assertions; Python = ≥200 own lines; RAG = embeddings + vector store + retrieval used in code; LangGraph = installed + graph defined/run; SQL = migrations/schema/queries; React = installed + components written. A repo signal only earns **Demonstrated** — explaining it out loud in the interview earns **Verified**.

**Job verdict** (eligibility first, then average must-have points; a must-have < 0.5 is a gap):
- Fails a stated rule (CGPA, batch…) → **Skip**, name the rule
- Avg ≥ 0.60 with ≤1 gap → **Apply now**
- Avg ≥ 0.35 → **Prepare first**
- Lower → **Stretch**
- Unclear rule → **Uncertain**, keep verdict, ask student to confirm

**One next step:** `Priority = (1 − points) × (share of saved jobs asking) × weight × urgency ÷ √hours`, where weight = 1 must-have / 0.5 nice-to-have; urgency = `1 + (14 − days_left)/14`, floor 1. Show the reason beside it.

---

## 4. Release roadmap

| Release | Theme | Target | Features |
|---|---|---|---|
| **1** | Know where you stand | 28 Feb 2027 | sign-up + target role, resume upload/review, career profile, GitHub check, skill evidence, job scan, Drive Room (basic), one next step, job status, privacy controls |
| **2** | Prove it | 30 Apr 2027 | AI project interview, interview report, **Proof Card**, partner interviews |
| **3** | Keep improving | after real usage | explain-back, interview memory, Drive Room (full), Career GPS |

**Explicitly out for now:** job-discovery feed, full daily planner, separate HR/coding interviews, learning-from-results, mentors/networking/salary data, full college dashboard, native mobile apps, unattended auto-apply.

**If time runs short:** delay Partner interviews first. Never cut the Proof Card.

### Build plan (steady part-time; shift later blocks if exams collide)
| Dates | Build | Demo |
|---|---|---|
| 11–17 Dec | Interview spike + mock Proof Card | 5-min live conversation |
| 18–31 Dec | Project setup, sign-in, theme, DB | Signed-in themed app |
| 1–14 Jan | Resume review + profile | Resume → checked profile |
| 15–28 Jan | GitHub check + skill evidence | Skills linked to real code |
| 29 Jan–14 Feb | Job scan + next step | Real job, verdict, one action |
| 15–28 Feb | Drive Room, job status, privacy, testing | **Release 1** w/ 5 batchmates |
| 1–21 Mar | AI interview | Full 20-min interview |
| 22 Mar–4 Apr | Interview report | Scores w/ quotes, updated skills |
| 5–18 Apr | Proof Card | Live recruiter link |
| 19–30 Apr | Partner interviews + fixes | **Release 2** w/ 20 students |
| From May | Release 3, by what students use | Improvements from real use |

**A feature is done when:** its "Done when" points pass, it works on laptop and at 390px, it has loading/empty/error states, its rules have tests, and another student used it without help.

---

## 5. The sequencing insight (why the spike comes first)

The riskiest, highest-uncertainty piece — the real-time AI interview — is validated **first as a throwaway spike**, before any scaffolding, DB, or auth. The one question it answers: *does a free AI interview feel real enough to build the product around?*

**Week-one plan** (own RAG project, no DB): Fri avatar speaks typed text → Sat voice→Whisper text → Sun Groq live conversation streamed to avatar → Mon Gemini plans 2 topics grounded in own code → Tue interruption + follow-ups + measure reply time → Wed mock Proof Card page → Thu test with 5 batchmates + show recruiters.

**Pass marks:** 3/5 batchmates say it feels real; median reply < 1.5 s; ≥80% of 25 tech words transcribed; ≥4/5 questions un-askable to another student; 2/3 recruiters would open a Proof Card. If conversation fails but questions are good → still image + voice, or move Partner interviews earlier. If recruiters ignore the card → ask what proof they'd trust, change it before building.

So the overall strategy is: **spike → validate → scaffold → rules engine → vertical slices in release order.**

---

## 6. The AI interview (hardest module — three stages)

| Stage | What happens | Runs on |
|---|---|---|
| Before (1–2 min) | Read project/resume/job/weak-topics; plan 5 topics × 4 levels | Gemini Flash |
| During (20 min) | Listen, STT, choose follow-up, speak | Browser + Groq |
| After (1–2 min) | Score each answer, write report, update skill evidence | Gemini Flash |

- **Questions must be student-specific** — each names something from their own code/resume/job; if it could be asked of anyone, discard it. Planner must return a real `source` (file + commit) that code verifies exists in the saved scan.
- **Levels:** 1 Explain, 2 Justify, 3 Break it, 4 Scale it. Start at 2; up on strong answers, down on weak; ≤3 follow-ups per topic. Stuck 15 s → offer a smaller question, note that help was given.
- **Feel live:** target reply < 1.5 s; stream reply and speak the first sentence early; interrupt avatar when student talks; filler sounds while loading; earphones; pre-open the API connection on the setup screen.
- **Scoring (0–5 each, AI must quote supporting words or it can't score):** Technical accuracy 35%, Depth 25%, Problem-solving 20%, Practical knowledge 20%.
- **Report:** technical score with transcript quotes; delivery notes (pace, pauses, fillers, gaze) kept **separate** and never a confidence score; student can correct the transcript and re-score.
- **Failure modes** each have a defined fallback (mic blocked → typing option; mishear → editable transcript; drop → resume within 10 min; limit reached → booking; slow 3D → still image + voice).

---

## 7. Free-tier limits & guardrails (checked 10 Dec 2026 — re-verify before depending)

- **Supabase:** 500 MB DB, 1 GB files, 50 MB/file, 2 projects; pauses after a week idle.
- **Groq chat:** ~200k tokens/day; plan for a possible cut to ~100 requests/day.
- **Groq Whisper:** 20/min, 2000/day.
- **Gemini Flash:** ~20 req/day; **Flash-Lite:** ~500/day (free data may be human-reviewed).
- **Cloudflare Pages:** 500 builds/month. **Render (API):** sleeps after 15 min idle.
- Browser libs (TalkingHead/HeadTTS/MediaPipe): no usage fee; HeadTTS best in desktop Chrome/Edge.

**Interview token budget:** send current topic + last 3 exchanges + short summary (not the full transcript) → ~2.5k tokens/exchange, ~50k/interview → ~4 interviews/day/model on Groq. **Limit interviews/day and show the remaining count.** Start paying only when students are turned away (charge first via a few Pro users or a college pilot).

---

## 8. Privacy & trust (build in from day one)

Ask **separately** for mic, camera, saving recordings, and publishing a clip — one blanket "I agree" is not enough. Video stays in the browser for the gaze check (save only numbers). Delete full interview audio once the report is ready; keep only student-chosen clips. Never judge accent/appearance/emotion/personality. AI and DB admin keys live only on the server. Get permission before testing with college notices or batchmates' resumes. **Gemini free tier may be human-reviewed** — spike only with your own or consented, anonymized data; move to paid before real students join; have someone who knows Indian data-protection law review the policy before public launch. Account deletion must remove every row, file, recording, and Proof Card for that student.

---

## 9. Design system

Theme (saved canvas: `claude.ai/artifact/HXEsK67SAT7CinybZjT2FX`):
Cobalt `#1532C8`, Navy `#0A1A66`, Pale blue `#EAEFFF`, Gold `#FFC53D`, White `#FFFFFF`.
Fonts: **Red Hat Display** (headings), **Red Hat Text** (body). Gold = a gap or the primary button only, never decoration. 4px corners, ≥4.5:1 contrast, works at 390px, every screen has loading/empty/error states, respect "reduce motion".

Landing page, Home, Job scan, and Career GPS are already designed; the rest are to design (Proof Card public page + editor first within Release 2).

---

## 10. Testing & evals

Keep versioned eval sets in `evals/`, re-run on any prompt/model/rule change:
| Set | Size | Checks |
|---|---|---|
| Resumes | 10 | skills/projects/dates read correctly (≥90%) |
| Job posts | 20 | must-have skills + eligibility found (≥90%) |
| Placement notices | 10 | CGPA/branch/batch/dates right or marked unclear |
| Repositories | 10 | right signals, no false "Demonstrated" |
| Scored answers | 30 | AI within 1 point of a human on ≥80% |
| Hostile files | 5 | hidden instructions in resume/README ignored |

Plus standard unit/integration/API/migration tests and the cross-user data-isolation test on every endpoint.

---

## 11. Open decisions (need the owner)

1. **Portfolio or business?** Releases 1–2 suffice for a portfolio; a business means engaging the placement cell now.
2. **Which 3D avatar** with a commercial licence — TalkingHead's example avatar is non-commercial (fine for the spike, must be replaced before launch; Ready Player Me shut down 31 Jan 2026).
3. **Are the §3 rule numbers right?** Review after ~5 students and ~20 real jobs.
4. **Who can see Drive Room notices?** Agree with the placement cell.

---

## 12. Immediate next steps (when build is approved)

1. Save `PlacementOS Build Guide v3.pdf` into `docs/`; create the folder structure in §2.
2. Build the week-one **interview spike** in `spike/` (no login, no DB) and run it against the §5 pass marks.
3. On pass: project setup (auth + RLS + theme + first migration), then the `api/rules/` functions with tests (including both §3 worked examples and boundary values), then Release 1 features as individual vertical slices.
4. Meanwhile (no code needed): start collecting senior interview questions with a consent form while memories are fresh.

Recommended coding cadence: give Claude Code **one step at a time**, review, then proceed. For the rules folder, write tests first and call no AI model.
