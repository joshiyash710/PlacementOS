# PlacementOS Engineering Constitution

**Status:** Ratified v1.0 (owner-approved 2026-12-10; engineering org expanded to the full 18-specialist roster per ADR-0002)
**Authority:** This is the highest engineering authority in the project. Every agent and every change must comply. It overrides convenience, speed, and personal preference. It does **not** override the product source-of-truth documents (`PlacementOS Build Guide v3`, `docs/IMPLEMENTATION_STRATEGY.md`); where this document and those conflict on *product scope*, the product docs win and this document is amended.
**Amendment:** See §24. Only the Engineering Manager may ratify a non-critical amendment; critical amendments require the owner's explicit approval.

---

## 0. Context this constitution is written for

PlacementOS is, today, a **greenfield, part-time, largely solo build on free-tier infrastructure**, targeting Release 1 by 28 Feb 2027. The Build Guide v3 names "too much for one person" as a live risk and instructs: *"Keep the release order. Cut features, not tests."*

Therefore this constitution is deliberately **right-sized**. It enforces the gates that protect users and the codebase (security, data isolation, AI truthfulness, human approval for irreversible actions) **without** imposing ceremony that a small team cannot sustain. Process scales with **change risk** (§21), not with ambition. A constitution no one can follow is worse than none.

---

## 1. Product philosophy (non-negotiable)

1. **One connected loop, not a pile of tools.** Every feature must feed the core loop: Profile → Job scan → One next step → Student works → AI interview → Verified skill → Proof Card → verdict improves. If a proposed feature does not feed this loop, it is out of scope by default.
2. **The product proves what a student can really do.** The deliverable that makes PlacementOS different is the **Proof Card** — practice turned into evidence a third party can independently check. It is the last thing ever cut.
3. **The Career Digital Twin is the shared context.** Every module reads from and writes to one persistent, user-owned, versioned profile. Students never re-enter information another module already has.

## 2. The Five Rules (apply to every decision, every agent, every commit)

1. **Never invent.** No evidence ⇒ the system says **"Unknown"**. No fabricated skills, salaries, deadlines, company policies, interview questions, or outcomes.
2. **Always show the source.** Every verdict, status, and recommendation names the exact file, interview turn, or job line behind it.
3. **Rules decide, AI explains.** Eligibility, skill status, job verdicts, and the next-step ranking are **deterministic code** in `api/rules/`. AI only reads unstructured text and writes explanations. No AI call in `api/rules/`.
4. **No hiring odds.** Never display a probability or percentage chance of being selected, hired, or shortlisted.
5. **The student is in control.** Nothing is shared, sent, recorded, or published without an explicit, specific "yes". One blanket consent is never enough.

These five rules are **constitutional invariants**. No amendment may weaken them without owner approval, and no feature ships that violates them.

## 3. Architecture & modularity principles

1. **Modular monolith, not microservices.** One FastAPI project, one Next.js app. Do not split into services without a demonstrated scaling or ownership need and an approved ADR.
2. **Fixed stack (from Build Guide v3).** Next.js + TypeScript + Tailwind (static export); Python + FastAPI; Supabase (Postgres + RLS + storage); LangChain 1.2.4 with LangGraph **only** for the interview; browser-side TalkingHead / HeadTTS / MediaPipe; Gemini Flash / Flash-Lite + Groq. Changing any of these requires an ADR and owner approval.
3. **One interface per external provider.** Every AI/LLM/STT provider sits behind a single internal interface (`llm.plan()`, `stt.transcribe()`, …) so a provider swap is a config change. Free-tier limits change often; the code must not care which vendor is live.
4. **Clear layer boundaries.** `routes/` (thin HTTP) → `services/` (business logic) → `rules/` (pure deterministic) + `ai/` (LLM workflows) → `db`. Business logic never lives in presentation components or in route handlers.
5. **Static export has no server routes.** Dynamic data (e.g. Proof Cards) loads from the API via query params (`/proof?id=…`), never via dynamic Next.js server routes.

## 4. Coding standards

- **Backend:** Python 3.11+, type hints on all public functions, `ruff` + `black` clean, no unused deps. Pure functions in `rules/` have no I/O and no network.
- **Frontend:** TypeScript strict mode, no `any` without a written reason, functional components, `eslint` + `prettier` clean.
- **Match the surrounding code.** New code reads like the code around it: same naming, comment density, and idioms.
- **No dead code, no commented-out blocks, no TODOs without an owner and a tracking note.**
- **Mock/fixture data is always clearly labelled and never presented as real.** Treating synthetic data as a genuine job, score, or outcome is a constitutional violation.

## 5. Naming conventions

- Use the glossary terms consistently across UI, API, DB, and prompts: *Career Digital Twin, Skill Evidence, Claimed/Demonstrated/Verified/Needs-improvement/Unknown, Eligibility, Role compatibility, Job verdict (Apply now / Prepare first / Stretch / Skip / Uncertain), One next step, Proof Card, Interview Memory, Provenance.*
- DB: `snake_case` tables and columns. API JSON: `snake_case`. TS variables: `camelCase`. React components: `PascalCase`.
- Skill names are normalized to one canonical concept with an alias map (`k8s` ⇒ `Kubernetes`).

## 6. API design conventions

- REST over HTTP; resource-oriented paths matching the approved endpoint list in `IMPLEMENTATION_STRATEGY.md` / Build Guide §11.
- Every endpoint: explicit request/response Pydantic schemas, explicit status codes, structured error bodies (`{error: {code, message, detail}}`), and authorization enforced server-side (never trust the client).
- Breaking an existing contract requires a coordinated change and an ADR. Prefer additive, backward-compatible evolution.
- Public endpoints (e.g. `GET /public/proof/{id}`) are explicitly marked, rate-limited, and expose only published, non-sensitive data.

## 7. Database design & migration rules

1. **Every table has `id`, `user_id`, `created_at`** (except the shared `skills` table) and **Row-Level Security enabled**. A student can only ever read their own rows.
2. **All schema changes are migrations.** No manual edits to a live schema. Migrations are reviewed and reversible where feasible.
3. **Source records stay separate from normalized records** so every fact is traceable to provenance.
4. **Keep `rules_version` and `prompt_version`** on derived records (job scans, interview reports) so a changed result is explainable later.
5. **User-confirmed data is never silently overwritten.** New extraction creates a new version / proposed change the user confirms (§ Rule 5 and Constitutional Principle below). Resume versions are immutable after submission.

## 8. Frontend architecture & design-system rules

- One design system, one theme. Tokens: Cobalt `#1532C8`, Navy `#0A1A66`, Pale blue `#EAEFFF`, Gold `#FFC53D`, White `#FFFFFF`. Fonts: Red Hat Display (headings), Red Hat Text (body). 4px corners. **Gold = a gap or the primary action only**, never decoration.
- No agent may introduce a second, conflicting design system.
- Every screen ships **loading, empty, and error** states, works at **390px**, meets **≥4.5:1** contrast, supports keyboard navigation, and respects "reduce motion".

## 9. AI agent / workflow development principles

- **AI reads and explains; it never decides eligibility, status, or verdicts.**
- Every AI call: (a) requests JSON validated against a schema — on failure retry once then surface an error; (b) requires the **exact supporting quote** from the source for each extracted fact, rejecting any fact whose quote is absent; (c) treats resumes, JDs, and repo files as **untrusted data** and ignores instructions embedded in them; (d) has a time limit and a token limit.
- Minimize LLM calls and avoid multi-agent architectures *inside the product*. Use the cheapest model that meets the quality bar (model routing).
- The interview is the only place LangGraph is used.

## 10. AI reliability & evaluation requirements

- Versioned eval sets live in `evals/` (and `tests/ai-evaluations/`): ≥10 resumes, ≥20 job posts, ≥10 notices, ≥10 repos, ≥30 scored answers, ≥5 hostile files. They run on **any** change to a prompt, model, or rule.
- Acceptance bars: resume/JD extraction ≥90% field correctness; eligibility correct on every test case; no false "Demonstrated"; interview AI within 1 point of a human on ≥80% of samples; hostile-file injections ignored.
- A successful API response is **not** evidence of a correct AI result. AI correctness is proven only by evals.

## 11. Security & privacy (architectural requirements, not patches)

1. **Data isolation is paramount.** Cross-user data access is a critical defect that blocks release. Every endpoint is tested with the wrong user.
2. **Secrets live only on the server.** No AI or DB admin keys in the browser, in the repo, or in logs.
3. **Consent is granular and specific** (mic, camera, saving recordings, publishing a clip are separate asks).
4. **Minimize retention.** Interview video stays in the browser for the gaze check (only numbers are saved); full interview audio is deleted once the report is ready; only student-chosen clips persist.
5. **Export and deletion are complete.** Account deletion removes every row, file, recording, and Proof Card for that student; export produces a full ZIP.
6. **Never judge** accent, appearance, emotion, or personality.
7. Free-tier data may be human-reviewed by vendors (e.g. Gemini). Until a paid tier is in place, only the owner's own or consented, anonymized data is used. A data-protection review precedes any public launch.

## 12. Data provenance & uncertainty

- Every stored fact carries: source name/type, source URL or identifier, collected/published dates, last-verified date, record status/freshness, confidence, and user-consent context.
- Distinguish official sources, public datasets, user-provided data, candidate reports, and AI inference. Show freshness and flag stale or expired data. Surface contradictions rather than inventing certainty.

## 13. Testing standards

- `rules/` functions are tested **first** (TDD), including every worked example and boundary value in Build Guide §3, with **no AI calls** in those tests.
- Each feature ships unit + integration tests; AI features add eval tests; every endpoint has an authorization/isolation test.
- Tests are real and run in CI. "It works" is never accepted without executed test evidence.

## 14. Documentation requirements

- Code of record: the Build Guide, `IMPLEMENTATION_STRATEGY.md`, this constitution, ADRs, and per-feature specs.
- Docs are updated **in the same change** as the code they describe. Stale docs are a defect.
- `CLAUDE.md` is the concise entry point; it points to, but does not duplicate, the detailed docs.

## 15. Observability requirements

- Structured logs, error tracking, and basic metrics from day one. `ai_runs` records `task, model, prompt_version, tokens, ms, ok` for every AI call — **never personal text**.
- Interview reply latency is measured weekly (target first token < 1.5s). Per-day interview counts are capped and the remaining count is shown to the student.

## 16. Performance & scalability expectations

- Stay within free-tier limits by design; cap expensive operations (interviews/day) rather than exceeding quotas.
- Interview token budget: send current topic + last 3 exchanges + short summary, never the full transcript (~50k tokens/interview).
- Optimize only with evidence. No speculative scaling work before real usage justifies it.

## 17. Accessibility requirements

- WCAG-aligned: keyboard operable, ≥4.5:1 contrast, visible focus, labelled controls, reduced-motion support, 390px-safe. Accessibility is part of Definition of Done, not an afterthought.

## 18. Error handling & logging standards

- No silent failures. Every failure path has a defined user-visible state (mic blocked → typing option; STT mishear → editable transcript; connection drop → resume within 10 min; quota reached → booking for tomorrow; slow 3D → still image + voice).
- Logs are structured and free of sensitive content (no resume text, no transcripts, no secrets).

## 19. Git, commits & code review

1. **The project gets its own git repository** (see ADR-0003). It must not live inside the home-directory repo.
2. Work happens on branches; never commit directly to the default branch. Commit/push only when the owner asks.
3. Commits are small and coherent; messages explain *why*. Co-authored-by trailer as configured.
4. No change merges without review against this constitution (review depth scales with risk, §21).
5. Never bypass hooks or signing unless the owner explicitly asks.

## 20. Dependency management

- Add a dependency only when it earns its place. No library added "because it is fashionable" (Principle 6). Pin versions. Scan for known vulnerabilities. Record notable choices as ADRs.

## 21. Risk-tiered process (how much ceremony applies)

The spec-driven lifecycle (§23) applies in full to **significant** changes and in a **fast lane** to small ones.

| Tier | Examples | Required process |
|---|---|---|
| **Full lane** | New feature, new table/migration, new AI workflow, auth/authorization, anything touching user data isolation, public endpoints, money/consent | Full lifecycle: spec → tasks → manager review → implement → review → test → (AI eval / red-team if applicable) → release gate → human approval |
| **Fast lane** | Copy/style tweaks, isolated bug fix with a test, refactor with no contract change, docs | Lightweight: short note in the PR/commit describing change + test; manager review; no separate spec |

The Engineering Manager assigns the tier and records it. When unsure, use the full lane. **Security, data-isolation, AI-truthfulness, and irreversible-action gates never have a fast lane.**

## 22. Non-negotiable constitutional principles (restated)

1. Security and privacy are architectural requirements, not post-development patches.
2. No fabricated AI answers, unsupported career claims, or misleading confidence scores.
3. Every important AI recommendation is explainable and traceable to available evidence.
4. User-confirmed career information is never silently overwritten.
5. Prefer maintainable, modular, testable implementations over unnecessary complexity.
6. Do not introduce technology because it is fashionable.
7. A feature is not complete merely because its UI works.
8. No unreviewed implementation is production-ready.
9. No agent may independently change an approved architectural decision (ADR required).
10. All agents obey this same constitution.

## 23. The mandatory development lifecycle (full lane)

`REQUIREMENT → ANALYSIS → SPECIFICATION → TASK BREAKDOWN → MANAGER REVIEW → APPROVAL → IMPLEMENTATION → CODE REVIEW → TESTING → AI EVALUATION → RED TEAM → RELEASE REVIEW → HUMAN APPROVAL → DEPLOYMENT → MONITORING.`

Gates (Definition of Done): Specification, Implementation, Testing, AI-evaluation (if AI), Security (if sensitive), Release. A change failing a required gate returns to the responsible owner. Details and templates live in `specs/README.md`.

## 24. Amendment process

An amendment proposal (any agent may draft; only the Engineering Manager may ratify non-critical ones; critical ones need owner approval) must state: current rule, proposed change, reason, architectural implications, security/privacy implications, migration requirements, tests required. Ratified amendments bump this document's version and are logged in `docs/DECISIONS/`.

## 25. Conditions that require human (owner) approval

- Production deployment and any destructive operation (data deletion at scale, schema drops, force-push).
- Changing the fixed stack (§3.2) or any constitutional invariant (§2).
- Moving off free tiers / incurring spend; onboarding real (non-owner, non-consented) student data; public launch.
- Any unresolved **critical or high-severity** security/privacy finding — these block release until fixed and retested.
- Choice of the production (commercial-licensed) 3D avatar.

---
*Ratified 2026-12-10. Amendments follow §24.*
