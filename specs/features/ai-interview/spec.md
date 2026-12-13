# Spec: ai-interview (product)

**Status:** APPROVED — Specification gate PASS (Phase 3 manager review, 2026-12-13, see `review.md`), conditioned on owner entry decisions · **Tier:** full-lane · **Release:** 2 (Build Guide §8 — "Interview setup, room and report"; "Proof Card: public page and editor") · **Date:** 2026-12-13
**Feeds core loop?** Yes — it is the core loop's engine: Student works → **AI interview** → Verified skill → **Proof Card** → verdict improves.

> **Phase 0 (Intake).** §1–6 below are the manager-written requirements from product-analyst intake, **reconciled against Build Guide v3 §3 and §6 (the authoritative product plan, which outranks the strategy doc the analyst had to fall back on).** §7–23 contain Phase-0 notes (journey, edge cases, draft AC, dependencies, risks, open questions) that the system-architect will formalise in Phase 1. Nothing here is approved until manager review (`review.md`).
>
> **Provenance of numbers:** values cited `[BG §x]` are verbatim from `PlacementOS Build Guide v3.pdf` (read directly via pdftotext, 2026-12-13). Values cited `[IMPL §x]` come from `IMPLEMENTATION_STRATEGY.md`. Values cited `[spike]` are validated spike learnings (reference only — the spike is frozen).

## 1. Feature overview
A ~20-minute, voice-first mock technical interview that runs in the PlacementOS web app and feeds the core loop. It grounds every question in the student's real work (public GitHub repos and/or pasted resume text; later a stored Career Digital Twin), conducts a structured, difficulty-calibrated conversation `[BG §6.1]`, judges each spoken answer on four weighted parts with a required supporting quote `[BG §6.3]`, and produces three artifacts:

1. A **live, student-editable transcript** (a first-class product artifact; the student can correct a mis-hearing and re-score).
2. An **interview report**: per-answer scores + evidence quotes, a deterministic skill-status update `[BG §3.1]`, an honest closing, and an optional **private** coaching prep sheet.
3. A **Proof Card** — the student's chosen answer turned into a shareable, independently checkable page (skill label, factual claim ≤~28 words, the real question, the answer, the evidence quote, the audio clip, a "how to check this" line, integrity provenance, and a no-hiring-odds footer).

The **Proof Card is the differentiator and is never cut** (Constitution §1.2). Browser `speechSynthesis` is the interviewer voice; the 3D avatar is dropped `[spike, owner 2026-12-11]`.

## 2. Problem statement
A final-year student has a resume full of *claimed* skills but no evidence a recruiter can independently verify; recruiters cannot tell preparation from assertion. Existing mock-interview tools ask generic questions, never name the student's own code, and leave behind nothing checkable. PlacementOS closes both gaps at once: for the **student**, a grounded, honest, difficulty-ramped interview that names their real projects, gives their real score, names their weakest answer, and provides private coaching; for the **recruiter**, a Proof Card they can open without logging in, read, and verify in under two minutes. The core pain: **students can practice but cannot prove, and nothing links the two.**

## 3. Goals and non-goals

### Goals
- **G-1 — Grounding.** Every planned question names something from the student's own code/resume/job; anything askable of any student is thrown out `[BG §6.1]`. Target ≥4/5 candidate-specific `[spike pass-mark #4]`.
- **G-2 — Real-interview arc.** Start at **level 2**, go up after a strong answer and down after a weak one; at most **3 follow-ups per topic**, then move on; offer a smaller question if the student is stuck ~15s and note that help was given `[BG §6.1]`. (Spike's non-technical greeting + easy warm-up at turns 0–1 is a permitted refinement layered on top.)
- **G-3 — Accurate capture.** Server-side Groq Whisper STT with a tech-term vocab primer, VAD hysteresis + ~1.8s pause tolerance, a never-send-silence gate, and a type-answer fallback `[spike; BG §6.4]`.
- **G-4 — Editable transcript.** Live, student-editable; correcting an entry re-scores that answer and updates the Proof Card source `[IMPL §6]`.
- **G-5 — Rules decide, AI explains.** A **deterministic** rubric in `api/rules/` maps answer scores to skill status per `[BG §3.1]`; no AI call in `api/rules/` (Constitution Rule 3). The AI only supplies the per-part quote and explanation.
- **G-6 — Proof Card.** Student-chosen, consent-first, independently checkable, works off-wifi as a standalone HTML file `[spike Day 6]`.
- **G-7 — Private coaching sheet.** Per-question model-answer guidance + specific improvements + a practice item + a grounded suggested self-intro; **never on the Proof Card** `[spike]`.
- **G-8 — Honest closing.** Names a real strength, the real top weakness, and one concrete fix; no hiring odds; deterministic honest closing if zero answers `[spike; Rule 1 & 4]`.
- **G-9 — Isolation & consent.** Supabase RLS on every row; every endpoint tested with the wrong user; granular, separate consent for mic / saving recording / keeping a clip / publishing a clip (Constitution §7, §11, Rule 5).
- **G-10 — Provider abstraction.** Groq (chat + Whisper) and Gemini (planning/reports) sit behind one internal interface each; a swap is a config change (Constitution §3.3).
- **G-11 — Latency.** Time-to-first-spoken-word target **1.3s**, aim **<1.5s** `[BG §6.2]`.
- **G-12 — Caps.** Per-day interview count capped and shown; "Today's interviews are full" + booking for tomorrow when reached `[BG §6.4; IMPL §7]`.
- **G-13 — Role context.** Optional target role blends role-fundamental questions with project-grounded ones `[spike]`.

### Non-goals (each with its reason)
- **NG-1 — Facial / "confidence" scoring from webcam.** Constitution Rule 6 (never judge appearance/emotion) + §22.2 (no misleading confidence scores); owner declined `[spike]`.
- **NG-2 — Cheat-detection / proctoring / gaze-based scoring.** Same prohibition. The sanctioned gaze delivery-note (MediaPipe, numbers only, video stays in the tab) is **not** selected for this release.
- **NG-3 — Soft-skill / communication / accent scoring.** Owner deselected; Rule 6. Scoring is technical only.
- **NG-4 — Camera self-view in the interview.** Owner declined for this release.
- **NG-5 — Any hiring odds / selection probability.** Constitution Rule 4 (absolute).
- **NG-6 — Career Digital Twin / profile prefill.** Named upstream dependency; interface captured in §22, not spec'd here.
- **NG-7 — Resume upload + PDF parsing.** Named upstream dependency; paste-only is in scope here. (Note: "Resume review" is a **Release 1** screen `[BG §8]`, so parsed resume text should exist upstream by R2.)
- **NG-8 — Partner / peer interviews.** Release 2 but explicitly "delay first" `[IMPL §4]`.
- **NG-9 — Interview memory (weak topics returning next interview).** That is **Build Guide §16, Release 3** — out of scope here.
- **NG-10 — Explain-back on push.** Build Guide §15, Release 3 — out of scope.
- **NG-11 — Deeper code grounding (fetching source files/diffs/functions).** Initial spec grounds on repo descriptions, language stats, READMEs, and the saved scan's file list; fetching file bodies is a follow-on `[spike future-work #1]`.
- **NG-12 — 3D avatar.** Dropped by owner `[spike 2026-12-11]`; `speechSynthesis` is the voice. Avatar skin preserved for later; no ADR needed (it was an owner direction call).

## 4. User stories
- **US-1.** As a student, I set up an interview with my GitHub username and/or pasted project notes (and optionally a target role) so every question is about my actual work.
- **US-2.** As a student, I'm eased in (greeting → level-2 start, ramping) rather than hit with the hardest question first.
- **US-3.** As a student, difficulty rises when I answer well and falls when I struggle, so the signal is honest without being needlessly discouraging.
- **US-4.** As a student, I speak my answers and trust that technical terms are transcribed accurately.
- **US-5.** As a student, I can edit the live transcript to fix a mis-hearing and have that answer re-scored on the corrected text.
- **US-6.** As a student, I see an immediate per-answer score and evidence quote after each turn.
- **US-7.** As a student, I get an honest closing that names my real strength, real weakness, and one concrete fix.
- **US-8.** As a student, I get a **private** coaching prep sheet (model answers, specific improvements, a practice item, a suggested self-intro).
- **US-9.** As a student, I choose which eligible answer becomes a Proof Card and explicitly consent before anything is published.
- **US-10.** As a recruiter, I open a Proof Card without logging in and verify the claimed skill in under two minutes.
- **US-11.** As a student, I download my Proof Card as a standalone HTML file that opens off-wifi.
- **US-12.** As a student, I see how many interviews I have left today.
- **US-13.** As a student, I can type my answer if my mic fails or is blocked.
- **US-14.** As a student, my full interview audio is deleted once the report is ready; only clips I explicitly keep persist.
- **US-15.** As a student, I'm asked *separately* about mic use, saving the recording, keeping a clip, and publishing a clip.
- **US-16.** As a recruiter, the Proof Card shows the skill label, the real question, the answer, an evidence quote, the audio, and a "how to check this" line.
- **US-17.** As a recruiter, the card states plainly it is not a hiring recommendation and the recording is from a timed mock interview.

## 5. Functional requirements

### A — Setup & grounding
- **FR-A1.** Setup screen collects GitHub username/repo URL (optional), pasted resume/project text (optional), and target role (optional). At least one of GitHub/paste is **required** — no ungrounded interview (Rule 1: can't ask candidate-specific questions without evidence). `[BG §6.1]`
- **FR-A2.** For a GitHub username, read the student's **non-fork** repos (descriptions, language stats, READMEs, file list), spanning several projects; **only count a file the student's own account has commits touching**; skip forks `[BG §3.2]`. Depth target ~top 5 `[spike]`.
- **FR-A3.** A grounding planner (one call before the interview) returns validated JSON per the Build Guide contract: `{topic, skill, source:{type, path, commit}, questions:[{level, text, good_answer_covers:[…]}]}`, **plus optional `candidate_summary` and `unknowns` extras from the spike**. **Reject any topic without a real source, and verify in code that the cited file exists in the saved scan** `[BG §6.1]`. (OQ-A RESOLVED 2026-12-13 — Build Guide schema canonical + spike extras.)
- **FR-A4.** ≥4/5 questions candidate-specific; if the plan fails this after one retry, warn and let the student add context before starting `[spike #4]`.
- **FR-A5.** Any `unknowns`/ungrounded topic is treated as genuinely unknown; the interviewer never invents an answer to it (Rule 1).
- **FR-A6.** GitHub fetch failure (rate-limited / no public repos / network) → specific, actionable message; fall back to paste-only, never a silent empty plan `[BG §6.4; spike]`.
- **FR-A7.** Optional server-side GitHub token raises the rate limit; token lives server-side only `[spike; Constitution §11]`.
- **FR-A8.** Pre-open the API connection on the setup screen so a sleeping server is awake before turn 0 `[BG §6.2]`.

### B — Conversation arc
- **FR-B1.** Levels: **1 Explain · 2 Justify · 3 Break it · 4 Scale it** `[BG §6.1]`. Start at **level 2** `[BG §6.1]`. (Spike's non-technical greeting + easy warm-up may precede level 2.)
- **FR-B2.** Go **up** after a strong answer, **down** after a weak one, calibrated to a running average of recent scores `[BG §6.1; spike]`.
- **FR-B3.** At most **3 follow-ups per topic**, then rotate to another project; never camp on one repo `[BG §6.1]`.
- **FR-B4.** If the student is stuck ~**15 seconds**, offer a smaller question and **note in the transcript that help was given** `[BG §6.1]`.
- **FR-B5.** Optional target role → interviewer blends role-fundamental and project-grounded questions `[spike]`.
- **FR-B6.** **Stream** the reply and speak the first sentence while the rest is written; **stop the interviewer's voice as soon as the student starts talking** (barge-in; `speechSynthesis.cancel()` — Build Guide's `streamInterrupt()` applied without the avatar) `[BG §6.2]`.
- **FR-B7.** Interviewer voice = browser `speechSynthesis` `[spike]`. Short natural filler ("Right", "Okay") while a longer reply loads `[BG §6.2]`.
- **FR-B8.** Token budget per turn = current topic + last 3 exchanges + short rolling summary; never resend the full transcript; ~50k tokens/interview `[Constitution §16; IMPL §7]`.
- **FR-B9.** Max record time per answer (cap value → OQ-C) `[spike]`.

### C — Capture & STT
- **FR-C1.** Mic capture with VAD **hysteresis** (start threshold > continue threshold) and ~**1.8s** pause tolerance so thinking pauses don't cut the turn `[spike]`.
- **FR-C2.** Gate on real speech (≥~600ms); **near-silence is never sent to Whisper** (it hallucinates on silence) `[spike]`.
- **FR-C3.** STT = Groq Whisper (`whisper-large-v3-turbo` default, `whisper-large-v3` as a configurable higher-accuracy override), `language=en` `[spike]`.
- **FR-C4.** STT includes a **tech-term-only** vocab primer (base glossary + the plan's repo/library/topic terms) — CamelCase/acronyms/identifiers only, **never prose** (prose makes Whisper echo the prompt) `[spike]`.
- **FR-C5.** Filter known Whisper junk tokens; reject echo/repetitive transcripts and re-ask rather than scoring garbage `[spike]`.
- **FR-C6.** **Type-answer / type-code fallback** always available; activating it pauses the silence auto-advance; surfaced prominently when the mic is blocked `[BG §6.4; spike]`.
- **FR-C7.** STT via `stt.transcribe()` interface, never a hardcoded endpoint (Constitution §3.3).
- **FR-C8.** Mis-hearing is surfaced as "Did you say LangGraph?" with an editable transcript `[BG §6.4]`.

### D — Transcript
- **FR-D1.** Live, turn-by-turn, first-class (not hidden/collapsed) `[spike]`.
- **FR-D2.** Student-editable `[IMPL §6]`.
- **FR-D3.** Saving a correction re-scores that answer on the corrected text; the correction becomes the basis for the Proof Card claim and evidence quote `[IMPL §6]`.
- **FR-D4.** Downloadable as Markdown (Q/A + inline assessments + closing + a no-hiring-decision footer) `[spike]`.

### E — Judging (rules engine)
- **FR-E1.** Per-answer judging runs in parallel with the next question (no added turn latency) `[spike]`.
- **FR-E2.** The judge scores each answer **0–5 on each of four parts** — **Technical accuracy 35%, Depth 25%, Problem-solving 20%, Practical knowledge 20%** — and **must quote the words supporting each part; if it can't quote, it can't score that part** `[BG §6.3]`. The weighted combination yields the per-answer score feeding FR-E4. (OQ-B RESOLVED 2026-12-13 — four-part scoring is canonical, supersedes the spike's single 1–5.) Output validated against a schema; on failure retry once, then mark the answer **Unknown** (Rule 1).
- **FR-E3.** Score **substance/correctness only** — never penalise brevity, delivery, or polish; a brief correct answer is high, not "shallow" `[spike]`.
- **FR-E4.** **Deterministic status rubric in `api/rules/`** (pure, no I/O, no AI) maps per-skill interview scores to status per **`[BG §3.1]`**:
  - **Verified** — average **≥3.5/5** on that skill across **≥2 interview questions, with ≥1 at level 3+** (or a passed practical check). Verified **shows its date**; after **6 months**, prompt the student to refresh.
  - **Needs improvement** — tested and averaged **<2.5/5**.
  - **Unchanged ("tested, not yet verified")** — average **2.5–3.5**.
  - **Demonstrated is a *repository* signal, not an interview outcome** `[BG §3.1/§3.2]` — an interview never sets Demonstrated. **(Corrects the analyst's draft.)**
  - A **test result beats a repository signal beats a resume claim.** Students can **dispute** a status; the dispute is saved and reviewed.
- **FR-E5.** The AI judge never implies hiring probability; the `note` is factual and grounded (Rule 4).
- **FR-E6.** Per-answer result shown live as a small coloured indicator (per-part or aggregate score + verdict) `[spike]`.
- **FR-E7.** Aggregation for status/closing is **deterministic code**, not an AI call (Rule 3).

### F — Proof Card (the differentiator)
- **FR-F1.** Picker shown after the interview lists **only eligible answers**; nothing is auto-selected (Rule 5). **An answer is eligible when its weighted score is ≥3.5 (the `[BG §3.1]` "tested, not yet verified"-and-above line) AND it has an audio clip.** The card displays the real score and the skill's current rules-derived status, so it never overclaims. (OQ-D RESOLVED 2026-12-13.)
- **FR-F2.** Explicit consent tick ("I choose to publish this answer") before a card is created; nothing auto-shared (Rule 5).
- **FR-F3.** Card contains: (a) skill label, (b) factual claim ≤~28 words, (c) the real question verbatim, (d) the answer (corrected transcript) verbatim, (e) evidence quote verbatim, (f) score + status (rules-derived), (g) the actual audio clip, (h) a "how to check this" line naming the source repo/file, (i) integrity provenance ("Spoken live in a timed mock interview — the recording is the candidate's actual answer"), (j) a Rule-4 footer (not a hiring decision) `[spike Day 6; Rules 1,2,4,5]`.
- **FR-F4.** AI writes **only** the skill label + claim, grounded strictly in the Q&A; the prompt forbids inventing project facts, hiring language, and selection odds `[spike; Rules 1,4]`.
- **FR-F5.** Public endpoint `GET /public/proof/{id}` — no login, explicitly marked, **rate-limited**, exposes only published non-sensitive data `[Constitution §6; IMPL §2]`. Static-export page loads via `/proof?id=…` `[Constitution §3.5]`.
- **FR-F6.** Exportable as a **standalone HTML** file (audio inlined as data URI) that opens off-wifi on any device `[spike Day 6]`.
- **FR-F7.** QR is generated **locally/server-side**, not via an external service that would receive the card URL `[spike privacy note]`.
- **FR-F8.** Student may rename the card's display label before creating it `[spike]`.

### G — Coaching prep sheet
- **FR-G1.** One batched AI call → per question: what a strong answer covers, 2–3 specific improvements referencing what the student actually said, one practice item `[spike]`.
- **FR-G2.** Includes a suggested self-introduction grounded in the student's real background; prompt forbids inventing employers/roles/projects (Rule 1) `[spike]`.
- **FR-G3.** Downloadable as Markdown; **private — never on the Proof Card, never visible to anyone but the student** `[spike]`.
- **FR-G4.** No hiring language or selection odds (Rule 4).

### H — Closing
- **FR-H1.** Spoken + displayed closing naming one real strength, the real top weakness, one concrete fix `[spike]`.
- **FR-H2.** No hiring odds (Rule 4).
- **FR-H3.** If zero answers were scored, a **deterministic** honest closing from `api/rules/` (no LLM, no fabricated turns) (Rule 1) `[spike]`.

### I — Consent & persistence
- **FR-I1.** Separate explicit consent for (a) mic, (b) saving the full recording, (c) keeping a specific clip, (d) publishing a clip; one blanket consent is a violation `[Constitution §11.3, Rule 5]`.
- **FR-I2.** All session data in Supabase Postgres with **RLS** (`user_id` on every row; a student reads only their own), enforced at the DB layer `[Constitution §7, §11]`.
- **FR-I3.** Full interview audio deleted once the report is ready and the student has had the chance to pick clips; only chosen clips persist `[Constitution §11.4; spike]`.
- **FR-I4.** Account deletion removes every row/file/recording/Proof Card; export produces a full ZIP `[Constitution §11.5]`.
- **FR-I5.** Session/report records carry `rules_version` and `prompt_version` so a changed score is explainable `[Constitution §7.4]`.
- **FR-I6.** Every interview endpoint tested with the wrong `user_id`; cross-user access is a release blocker `[Constitution §11.1, §13]`.

### J — Provider & infrastructure
- **FR-J1.** All LLM calls via one internal interface (`llm.plan()/chat()/…`); all STT via `stt.transcribe()`; provider swap = config `[Constitution §3.3]`.
- **FR-J2.** Prefer **IPv4** to external APIs; IPv6 must not be the blocking default (broken IPv6 caused ~21s stalls) `[spike]`.
- **FR-J3.** Retry with backoff on 429/500/502/503 from AI providers `[spike]`.
- **FR-J4.** Per-day interview cap (value → OQ-E) enforced **server-side**; remaining count shown; "Today's interviews are full" + booking for tomorrow when reached `[BG §6.4; Constitution §15]`.
- **FR-J5.** LangGraph is used **only** for the interview conversation `[Constitution §3.2]`.
- **FR-J6.** Planner runs once before the interview, then rides in the system prompt each turn `[spike]`.
- **FR-J7.** Every AI call logs to `ai_runs` (`task, model, prompt_version, tokens, ms, ok`) with **no personal text** `[BG §ai-rules; Constitution §15]`.
- **FR-J8.** Every AI call has an explicit time + token limit `[BG §ai-rules; Constitution §9]`.
- **FR-J9.** Free-tier Gemini may be human-reviewed by Google → use only owner/consented anonymised data until a paid tier + data-protection review precede public launch `[Constitution §11.6]`.

## 6. Non-functional requirements

**Latency** — L1: time-to-first-spoken-word target **1.3s**, aim **<1.5s**, measured on a normal network, reviewed weekly `[BG §6.2; Constitution §15]`. L2: grounding plan <~15s GitHub / <~5s paste `[spike]`. L3: STT round-trip <~3s for a ~30s answer. L4: the parallel judge must finish within the next answer window (no turn-latency hit).

**Token / cost** — T1: ~50k tokens/interview; T2: ~2.5k tokens/exchange `[IMPL §7]`; T3: cap per-day interviews at/below free-tier capacity, enforced server-side.

**Free-tier limits** (from `[IMPL §7]`, re-verify against the live provider dashboards) — Groq chat ~200k tokens/day (plan for a possible cut to ~100 req/day); Groq Whisper 20/min, 2000/day; Gemini Flash ~20 req/day, Flash-Lite ~500/day; Supabase 500MB DB / 1GB files / 50MB per file (encode clips as 16kHz mono WAV `[spike Day 6]`); Supabase pauses after 1 week idle → keep-alive needed (→ OQ-G).

**Availability / failure** — resume a dropped interview within **10 min** with no data loss `[BG §6.4]`; provider outage → specific message, never a fabricated interviewer turn (Rule 1); invalid LLM JSON → retry once then surface error / mark Unknown `[Constitution §9]`.

**Accessibility** `[Constitution §8, §17; BG §8]` — fully keyboard-operable; 390px-safe; ≥4.5:1 contrast on all text using the tokens (Cobalt #1532C8 / Navy #0A1A66 / Pale-blue #EAEFFF / Gold #FFC53D / White); Gold = a gap or the main button only; 4px corners; visible focus + ARIA labels; the live transcript doubles as captions for the spoken interviewer; all animation suppressed under `prefers-reduced-motion`; loading/empty/error states on every panel.

**Privacy / retention** `[Constitution §11]` — full audio retained only during the interview + report window (≤~24h after report unless the student keeps it); only chosen clips persist; `ai_runs` never holds personal text; Proof Cards reachable by link but not indexed, deletable by the student at any time.

**Security / RLS** — `user_id` + RLS on every table; secrets server-side only; resumes/notes/transcripts are **untrusted** data (ignore embedded instructions — prompt-injection defence) `[Constitution §9]`; public Proof Card endpoint rate-limited; session IDs are random (UUIDv4), non-sequential.

**Observability** `[Constitution §15]` — `ai_runs` per AI call; per-session time-to-first-word logged, p50/p90 reviewed weekly; per-day interview counts tracked; an STT-accuracy eval harness runs on any change to STT model / vocab logic / VAD params `[spike; Constitution §10]`.

> **⚠️ Architect flags (read before Phase 2).** None of these contradict the approved §1–6; they are items the architect could not resolve without the manager/owner. All are additive.
> - **AF-1 (tooling, not a design issue).** The Build Guide PDF could not be re-read in this Phase-1 session (`pdftoppm`/Bash unavailable on this harness; `pdftotext` requires a shell this session lacks). Every `[BG §x]` value used below is inherited **verbatim from the Phase-0-approved §1–6 and §21–23**, which the Phase-0 author extracted via pdftotext on 2026-12-13, cross-checked against `IMPLEMENTATION_STRATEGY.md` §3/§6/§7. No new `[BG §x]` number is introduced here. If the manager wants a fresh PDF read to confirm §6.4's exact failure-row wording, flag it at review.
> - **AF-2 (new endpoints). ✅ RESOLVED by manager, 2026-12-13.** The canonical Build Guide §11 list was read directly and §11 is now reconciled to it: base noun **`/api/interviews`** (was `/sessions`), live channel is the approved **`WS /api/interviews/{id}/live`** (was an SSE `…/events` draft), `POST …/finish`, `GET …/report`, `POST /api/proof-card/publish` + `PUT /api/proof-card` + `DELETE /api/proof-card/publish`, `GET /api/export`, `DELETE /api/account`, `GET /public/proof/{public_id}`. Genuinely new (not on the coarse list, follow from approved FRs) and tagged [NEW]: `…/plan`, `…/stt`, `…/turns`, `…/turns/{turn_id}/transcript` (FR-D3), `…/resume` (availability §16), `…/coach` (FR-G1), `POST|GET /api/consents` (FR-I1). Consent-endpoint naming is the only remaining [NEW] item worth an owner glance.
> - **AF-3 (design doc supersession).** `docs/design/AI_INTERVIEW_ENVIRONMENT.md` predates the owner's avatar-drop (`[spike 2026-12-11]`, ASM-3). §8 below **supersedes** its avatar/camera/gaze/WebGPU content: no 3D avatar, no camera self-view, no gaze (NG-1/2/4). The design doc's **token set, consent-block copy, a11y, 390px, and failure-fallback structure are reused** where they do not assume an avatar.
> - **AF-4 (role in grounding scan).** `target_role` is optional (FR-B5). When present it influences the planner and interviewer but is **not** a grounding source — a role-fundamental question carries `source.type = "role_fundamental"` and is excluded from the "≥4/5 candidate-specific" count (G-1/FR-A4). Called out so the eval harness counts correctly.
>
> **Architect-surfaced questions for the manager/owner (additive — do not change the approved open-questions section below):**
> - **OQ-I — Ratify the six design tokens** `--color-error #FF6B6B`, `--color-success #36C18B`, `--bg-deep #070B1E`, `--bg-panel #111A3D`, `--text-muted #9AA6D6`, `--text-muted-2 #6C78A8` (from `docs/design/AI_INTERVIEW_ENVIRONMENT.md` OQ-1). §8 uses only the five Constitution §8 tokens for load-bearing color; these are needed for error/success/depth states and one (`#9AA6D6` on `#111A3D` ≈ 4.6:1) is a borderline-contrast item to confirm. Recommend ratifying or replacing with explicit palette values before frontend work.
> - **OQ-J — Gold mic-ring.** §8.2 uses Gold for the active mic ring (rationale: Gold = "the gap being filled"). If the owner prefers the strict "Gold = primary button only" reading, use a brightened Cobalt. Default: Gold ring stands.

## 7. User journey
Linear happy path; failure branches are in §16–17.

1. **Setup.** Student opens `/interview`. The app pre-warms the API connection (FR-A8) and loads today's remaining-interview count with its source label (FR-J4). Student enters a GitHub username/repo URL and/or pastes resume/project text (≥1 required, FR-A1) and an optional target role (FR-B5), then gives the **four separate consents** (FR-I1): mic (required-or-type), save full recording, keep a clip, publish a clip. Topic specifics are hidden to prevent rehearsal (design-doc G2).
2. **Grounding (one pass, before turn 0).** Backend reads non-fork repos (descriptions, language stats, READMEs, file list; student-committed files only; forks skipped — FR-A2), stores the raw scan, then the planner returns validated JSON (FR-A3). Code verifies every cited `source` exists in the saved scan and that ≥4/5 questions are candidate-specific (FR-A4); on failure it retries once, then warns and lets the student add context. The STT vocab primer is built from the base glossary + the plan's repo/library/topic terms (FR-C4).
3. **Greeting → warm-up → level-2.** The interviewer greets, asks "tell me about yourself" (turn 0), an easy project warm-up (turn 1), then the first real question at **level 2** (FR-B1). Replies stream and the first sentence is spoken while the rest writes (FR-B6).
4. **Ramping conversation (~20 min).** Student speaks; VAD captures on a ~1.8s pause with a ≥600ms speech gate (FR-C1/C2); audio → `stt.transcribe()` → live transcript entry. The judge runs in parallel (FR-E1). Difficulty goes up after a strong answer, down after a weak one, ≤3 follow-ups/topic, then rotate projects; if stuck ~15s, a smaller question is offered and help is noted (FR-B2/B3/B4). Student may edit any transcript entry → that answer re-scores (FR-D3). Barge-in cancels the interviewer's voice (FR-B6). Type-answer fallback is always available (FR-C6).
5. **Closing.** On End (or auto-end), a deterministic aggregation produces per-skill status `[BG §3.1]` and the AI writes an honest spoken+displayed closing naming one real strength, the top weakness, and one fix (FR-H1); zero scored answers → the deterministic closing from `api/rules/` (FR-H3).
6. **Report.** Per-answer four-part scores + evidence quotes, skill-status deltas, downloadable Markdown transcript (FR-D4). Full audio is scheduled for deletion once the report is ready (FR-I3).
7. **Coaching sheet (optional, private).** Student generates it (one batched call, FR-G1); downloadable Markdown; never on the card (FR-G3).
8. **Proof Card (optional).** Picker lists only eligible answers (weighted ≥3.5 + a clip, FR-F1); student renames, ticks the publish consent (FR-F2), the card is created with all FR-F3 fields, and gets a link + locally-generated QR + standalone HTML export (FR-F5/F6/F7).
9. **Recruiter.** Opens `/proof?id=…` with no login, reads/listens, verifies in <2 min (US-10).

## 8. UI/UX behavior (incl. loading/empty/error, 390px, a11y)

**Design system (all screens).** Tokens Cobalt `#1532C8`, Navy `#0A1A66`, Pale-blue `#EAEFFF`, Gold `#FFC53D`, White; Red Hat Display (headings) / Red Hat Text (body); 4px corners; **Gold only for a gap indicator or the single primary action**, never decoration (Constitution §8). Every panel ships loading / empty / error states; every screen is 390px-safe, keyboard-operable, ≥4.5:1 contrast, visible focus, labelled controls, and suppresses non-functional animation under `prefers-reduced-motion`. Screens below **supersede the avatar/camera parts of `docs/design/AI_INTERVIEW_ENVIRONMENT.md`** (AF-3); its layout zones, consent copy, a11y map, and failure fallbacks are reused.

**8.1 Setup screen** (`/interview`)
- Content: interview brief (role/project sources shown, topic specifics hidden — design-doc G2), remaining-count with source label ("Source: free-tier quota"), GitHub + paste inputs, optional role, four consent toggles (§8.6), mic/network equipment check, Gold **Begin** button.
- Loading: planner running → "Preparing your interview plan…" Cobalt pulse strip; Begin disabled. Pre-warm shows a subtle "Connecting…" that never blocks reading the brief (FR-A8).
- Empty: no GitHub and no paste → Begin disabled with inline "Add your GitHub or paste project notes so every question is about your real work" (FR-A1).
- Error: planner failed after one retry → inline card "Could not prepare your interview plan. Source: [planner model]. Try again, or add more context." (FR-A4/A6); GitHub fetch failed → specific message + auto-fallback to paste-only (FR-A6). Quota at 0 → Begin hidden, replaced by "No interviews remaining today — resets at midnight IST" + "Book for tomorrow" link (FR-J4, §16).
- 390px: single column; full-width toggles and Begin. A11y: each toggle `role="switch"`+`aria-checked`+`aria-describedby`; Begin disabled state keeps Gold at 0.45 opacity (not greyed) so the student sees what they are enabling toward.

**8.2 Interview room** (`/interview/session?id=…`)
- No 3D avatar (ASM-3). Zones: header strip (title, project, topic-progress dots, count-up timer, End), a **conversation stage** (current interviewer line as large live caption + "AI"/student attribution + a Level chip `Level 2 · Justify` with the Explain→Justify→Break→Scale ladder + a **source chip** naming the grounding file/section — "source: Unknown" shown, never hidden, per Rule 2), the **live transcript** (first-class, scrollable, each turn with its per-answer score chip), and candidate controls (mic button, status text, type-answer toggle, remaining count).
- Mic button: idle = Cobalt fill; **active = Gold ring** (the gap being filled — Gold-justified, OQ-J defers to owner); processing = 0.5 opacity; disabled while interviewer speaks. `aria-label` changes by state.
- Live caption **is the accessible caption track** for the spoken interviewer (`aria-live="off"` while the AI speaks because it is an audio aid; `aria-live="polite"` for the student's own streaming STT). Status text is an `aria-live="polite"` region.
- Loading (turn): neutral stage + three-dot pulse in the caption; filler audio after ~800ms; "Still processing…" after ~2s; "Taking longer than usual" + Skip after ~5s (FR-B7, §16). Reduce-motion: static "···".
- Empty: before turn 0, "Preparing the interview room…". Error: connection lost → non-alarming "Reconnecting…" bar, then resume banner (≤10 min) or redirect to the report with a partial note (§16).
- 390px: header collapses to logo+dots+timer+End; caption 14px, source chip drops below the stage; mic button 48×48 (≥44 touch target); transcript scrolls under controls.

**8.3 Transcript (inline in the room + on the report).**
- Each entry editable; clicking enters edit mode with a per-answer **Save** (Cobalt) and a **Re-score with correction** link (secondary — architecturally important but student-secondary). Saving shows "Correction saved" (2s) then triggers the re-score; the score chip shows a loading state until the new score returns (FR-D3, target ≤5s §21). Re-score surfaces its `prompt_version` (Rule 2). Download transcript = Markdown (FR-D4). A11y: edit fields are tab-reachable; score chips carry an `aria-label` of the aggregate score + verdict.

**8.4 Closing / report** (`/report?id=…`)
- Handoff: "Report is being prepared" Cobalt pulse (not a fake-percentage bar) while scoring finishes; "what happens next" panel states scores need quotes and that there are no hiring odds. Report shows per-answer four-part scores (Technical/Depth/Problem-solving/Practical) each with its evidence quote, the deterministic skill-status deltas with dates, and the honest closing. Empty (zero scored answers): the deterministic honest closing + "This interview was too short to assess" — never a fabricated score (FR-H3). Error (scoring failed): "Scoring did not complete. Source: [model]. You can still view the transcript." + "Try scoring again". **The frontend whitelists rendered fields** (never renders a stray probability — Rule 4, design-doc handoff #8).

**8.5 Coaching sheet** (private).
- Generated on demand: "Generate my prep sheet" → batched call (FR-G1). Shows per-question model-answer coverage, 2–3 specific improvements, a practice item, and a suggested self-intro; **Download prep sheet (.md)**. A banner states it is private and never on the Proof Card. Loading: single pulse strip. Error: "Could not generate coaching. Try again." (transcript/report unaffected). No hiring language anywhere (FR-G4).

**8.6 Granular consent UI** (reuses design-doc §8 copy).
- **Four independent `role="switch"` controls**, never one checkbox (FR-I1): (1) Microphone — ON-default, "or use typed answers", notes voice goes to Groq Whisper and is not stored permanently; (2) Save full session recording — OFF-default, "audio is deleted once your report is ready unless this is on"; (3) Keep a specific clip — OFF-default; (4) Publish a clip to a Proof Card — OFF-default, "you choose which clip, nothing is published automatically". Toggle OFF = Navy, ON = Cobalt (never Gold). Each has a visible label, an `aria-describedby` description, and is changeable in Settings outside an active session. Turning off recording shows a calm confirmation on the report, not a warning.

**8.7 Proof Card picker + public card.**
- Picker (after the interview): lists **only eligible answers** (FR-F1); nothing pre-selected (Rule 5). Each row shows the real score + the rules-derived status so nothing overclaims. Empty state (no answer ≥3.5 or no clip): honest "No answers reached the Proof-Card bar this time — here's what to work on" with a link to coaching; **never an inflated score** (§16). Student renames the display label (FR-F8), ticks "I choose to publish this answer" (FR-F2), then **Create Proof Card** (Cobalt). Result panel: link + locally/server-generated QR (FR-F7) + **Download card file** (standalone HTML, FR-F6).
- Public card `/proof?id=…` (no login): skill label, factual claim ≤~28 words, the real question verbatim, the corrected answer verbatim, the evidence quote verbatim, score + rules-derived status, the audio clip, a "How to check this" line naming the source repo/file, the integrity-provenance line, and the Rule-4 footer (FR-F3). Mobile-first, 390px-safe, ≥4.5:1, opens off-wifi as a saved file. Not indexed (robots noindex). Loading: skeleton. Error/404: "This Proof Card is not available" (no detail leak).

## 9. Frontend responsibilities
Next.js + TS + Tailwind, static export (Constitution §3.5). **No business logic in components** (Constitution §3.4) — scoring, status, eligibility, and aggregation are all server-side; the client only captures, streams, renders, and collects consent.

**9.1 Components (indicative).** `SetupForm`, `ConsentToggles`, `EquipmentCheck`, `InterviewRoom` (orchestrator), `ConversationStage` (caption + level chip + source chip), `LiveTranscript` + `TranscriptEntry` (view/edit/re-score), `MicController`, `TypeAnswerPanel`, `ReportView`, `CoachingSheet`, `ProofCardPicker`, `ProofCardPublic` (rendered by the API as standalone HTML for the public route; a thin Next page hydrates from `GET /public/proof/{id}`). State is held in a session store (current turn, topic index, level, per-turn scores, consent flags, remaining count) — not scattered in components.

**9.2 Mic capture + VAD.** `MediaRecorder` + a VAD with **hysteresis** (start threshold > continue threshold) and ~**1.8s** pause tolerance (FR-C1); a **≥600ms real-speech gate** — near-silence is never sent to STT (FR-C2); client filters obvious echo/repetition before upload and re-asks rather than scoring garbage (FR-C5). Max record per answer = OQ-C default 120s. On mic block/loss → auto-switch to `TypeAnswerPanel` with a calm banner; activating typing pauses the silence auto-advance (FR-C6).

**9.3 Streaming TTS + barge-in.** Consume the `delta` frames from the live WebSocket (§11.3); speak **sentence-by-sentence** via browser `speechSynthesis` as text arrives (FR-B6/B7); short filler ("Right", "Okay") only if the first sentence is slow. **Barge-in:** on detected speech onset, call `speechSynthesis.cancel()` immediately and switch the caption to the student's live STT (FR-B6). No avatar (ASM-3).

**9.4 Transcript edit → re-score.** Edits post to the turn's transcript endpoint; the client shows an optimistic edit, a saving state on the score chip, and the server-returned re-scored result (never a client-computed score) (FR-D3).

**9.5 Client-side clip encode.** For a kept/published clip, re-encode the chosen answer's audio to **16kHz mono WAV** in the browser (Chrome records webm/opus which iOS Safari cannot play) before upload (FR-F6, `[spike Day 6]`); keep the WAV small to stay under the 50MB/file free-tier cap.

**9.6 Consent + QR + accessibility.** Four separate consent switches captured and sent to the consent endpoint before anything is recorded/saved/published (FR-I1). QR is rendered from a locally/server-provided image, never an external QR service (FR-F7). All screens meet the §8 a11y bar; the frontend **whitelists** fields it renders from API payloads (never an odds field — design-doc handoff #8).

## 10. Backend responsibilities
FastAPI, one project. Strict layering (Constitution §3.4): `routes/` (thin HTTP, auth, validation, structured errors) → `services/` (orchestration, I/O, DB, AI calls) → `rules/` (pure, deterministic, **no AI, no I/O, no network**) + `ai/` (LLM/STT workflows behind provider interfaces) → `db` (Supabase, RLS).

**10.1 Services (`api/services/`).**
- `interview_service` — create/resume/end sessions, orchestrate the LangGraph run (§13), enforce the per-day cap server-side (FR-J4), schedule full-audio deletion after the report (FR-I3), write `ai_runs` (FR-J7).
- `grounding_service` — call GitHub integration (§14), persist the raw scan (source record), call `llm.plan()`, run the in-code source-verification + ≥4/5 candidate-specific check, build the STT vocab primer (FR-A2/A3/A4/C4).
- `stt_service` — wrap `stt.transcribe()`, apply the vocab primer, filter Whisper junk/echo, reject near-silence server-side as a backstop (FR-C3/C4/C5/C7).
- `judge_service` — call the judge (four-part), validate+retry-once, persist `answer_scores` with the per-part quotes; mark Unknown on repeated failure (FR-E2).
- `report_service` — assemble the report, call the deterministic aggregation/status rules, store `rules_version`+`prompt_version` (FR-E4/E7/I5).
- `coach_service` — one batched `llm.coach()` call; private-only persistence (FR-G1/G3).
- `proofcard_service` — eligibility check (delegates the threshold to rules), `llm.card()` for label+claim only, clip persistence, QR generation, standalone-HTML render, public-read projection (FR-F1–F8).
- `consent_service` — record each granular grant as its own row (FR-I1).
- `skill_evidence_service` — the **writeback interface** to the Career Digital Twin dependency (§22): writes `skill_evidence` via a service, never a direct route→DB write; requires student confirmation before downgrading a previously Verified skill (Constitution §7.5).
- `export_service` / `deletion_service` — full ZIP export and complete cascade delete (FR-I4).

**10.2 Rules (`api/rules/`) — pure, deterministic, tested first (TDD), zero AI/IO.**
- `skill_status.map(scores_for_skill) -> status` — the **`[BG §3.1]`** mapping: **Verified** = avg ≥3.5 across ≥2 questions with ≥1 at level 3+ (or a passed practical check), carries its date and a 6-month refresh prompt; **Needs improvement** = tested, avg <2.5; **Unchanged ("tested, not yet verified")** = avg 2.5–3.5; an interview **never** emits Demonstrated (repository-only signal); **test > repo > resume** precedence; disputes are recorded (FR-E4).
- `score_aggregate.weighted(parts) -> float` — **Technical 35% / Depth 25% / Problem-solving 20% / Practical 20%**, 0–5 each, producing the per-answer weighted score that feeds eligibility and status (FR-E2/E7, OQ-B).
- `proofcard_eligibility.is_eligible(weighted_score, has_clip) -> bool` — `weighted_score >= 3.5 and has_clip` (FR-F1, OQ-D).
- `closing_zero_answer.text(context) -> str` — the deterministic honest closing when no answer was scored (FR-H3, Rule 1).
- `level_calibration.next_level(current, recent_scores) -> level` — up after strong, down after weak, bounded 1–4 (FR-B2); kept deterministic so arc behavior is testable (the LLM only phrases the question at the chosen level).
- `interview_cap.remaining(used, cap) -> int` — server-side remaining count (FR-J4).
All rules carry a `rules_version`; tests cover every `[BG §3.1]` boundary (3.49/3.5, 2.49/2.5, level-3 presence) with no AI calls (§20).

## 11. API contracts (paths, request/response schemas, status codes, authz)

**Conventions (all endpoints).** REST, resource-oriented, `snake_case` JSON (Constitution §5/§6). Auth = Supabase JWT in `Authorization: Bearer` except the one public route. Every owned resource is scoped to `auth.uid()` by RLS **and** re-checked in the service; a request for another user's resource returns **403** (never 404-leak of existence), and this is an isolation test on every endpoint (FR-I6). Errors use the structured body `{"error": {"code", "message", "detail"}}` (Constitution §6). Pydantic request/response models are named `*Request`/`*Response`. Rate limits apply per-user; the public route is rate-limited per-IP. All session IDs are random UUIDv4 (§15). Paths are tagged **[APPROVED-LIST]** (matches the canonical Build Guide §11 endpoint list) or **[NEW]** (a refinement/addition beyond the coarse approved list, following from an approved FR).

**Manager reconciliation (AF-2 resolved, 2026-12-13):** the canonical Build Guide §11 list was read directly (`POST /interviews`, `WS /interviews/{id}/live`, `POST /interviews/{id}/finish`, `GET /interviews/{id}/report`, `PUT /proof-card` + `POST|DELETE /proof-card/publish`, `GET /public/proof/{public_id}`, `GET /export`, `DELETE /account`). The architect's draft used `/sessions/` nouns and an SSE live channel; both are now aligned to the approved list below — base noun **`/api/interviews`** and the live channel is the approved **WebSocket** `…/live`. Endpoints the coarse list folds or omits (plan, stt, turns, transcript re-score, resume, coach, consents) are refinements/additions tagged **[NEW]**.

Base: `/api/interviews`.

**11.1 Create session — `POST /api/interviews`** [APPROVED-LIST]
- Auth: JWT. Body `CreateSessionRequest{ github?: str, repo_url?: str, resume_text?: str, target_role?: str, consents: ConsentFlags }` (≥1 of github/repo_url/resume_text required → 422 otherwise). Server enforces the per-day cap first.
- 201 `SessionResponse{ session_id, status:"grounding", remaining_today, remaining_source }`. 403 wrong-user (n/a on create). 409 `cap_reached` when the daily cap is hit → maps to the "full, try tomorrow" UI (FR-J4). 422 validation. 502 on grounding-upstream failure.

**11.2 Grounding plan — `POST /api/interviews/{id}/plan`** [NEW — refines the approved `POST /interviews` "plan an interview"]
- Auth: JWT; 403 if `{id}` is not the caller's. Runs the GitHub scan + planner (§13). Persists the raw scan (source record) and the validated plan.
- 200 `PlanResponse{ topics:[{topic, skill, source:{type,path,commit}, questions:[{level,text,good_answer_covers:[...]}]}], candidate_summary?, unknowns?, candidate_specific_ratio, stt_vocab:[...] }` (FR-A3). 422 `plan_ungrounded` when <4/5 candidate-specific after one retry → UI prompts for more context (FR-A4). 502 `github_unavailable` with a `detail` the UI turns into the paste-only fallback (FR-A6).

**11.3 Live conversation — `WS /api/interviews/{id}/live`** [APPROVED-LIST] (Build Guide §11 names this channel a WebSocket; manager-reconciled from the architect's SSE draft, 2026-12-13)
- Auth: JWT on the upgrade handshake (short-lived token param acceptable for WS; validated server-side); 403 wrong-user. **Bidirectional:** server → client frames `{type:"delta", text}` (streamed interviewer reply, spoken sentence-by-sentence), `{type:"source"}`, `{type:"level"}`, `{type:"done"}`; client → server frames signal turn-complete / barge-in / typed-answer (FR-B6). Static export has no server routes, so the static page opens this WS against the API host directly (Constitution §3.5). Carries the same deltas the spike proved on its `/api/chat?stream`, now on the approved WS channel.
- Audio does **not** go over the WS — it is uploaded to the REST STT endpoint (11.4), which returns the transcript; the WS carries the lightweight turn lifecycle. Companion **`POST /api/interviews/{id}/turns`** [NEW] records a completed student turn: `TurnRequest{ kind:"audio"|"text", audio_ref?|text?, client_vad:{speech_ms} }` → 200 `TurnResponse{ turn_id, transcript, score_chip_pending:true }`. Judge runs async (FR-E1); the score arrives over the WS or on report fetch.

**11.4 STT — `POST /api/interviews/{id}/stt`** [NEW — refines the approved `WS …/live` "live conversation"]
- Auth: JWT; 403 wrong-user. `multipart/form-data`: audio blob + `vocab` (the plan's tech terms). Server rejects near-silence as a backstop (FR-C2) and junk/echo (FR-C5).
- 200 `SttResponse{ text, low_confidence:bool }` (low_confidence → "Did you say X?" UI, FR-C8). 422 `no_speech_detected` → silently re-ask, no transcript entry (§16). 502 provider failure.

**11.5 Re-score on transcript correction — `POST /api/interviews/{id}/turns/{turn_id}/transcript`** [NEW]
- Auth: JWT; 403 wrong-user. Body `TranscriptCorrectionRequest{ corrected_text }`. Server stores the correction as a **new version** (no silent overwrite, Constitution §7.5), re-runs the judge on the corrected text, updates `answer_scores`, and updates the Proof-Card source if one exists (FR-D3).
- 200 `RescoreResponse{ turn_id, scores:FourPartScore, prompt_version }`. Target ≤5s (§21).

**11.6 Judge (internal, not a public route).** Invoked by `judge_service` inside the graph; its contract is the schema in §13.4. No direct client endpoint — the client never scores.

**11.7 Finish / report — `POST /api/interviews/{id}/finish`** then **`GET /api/interviews/{id}/report`** [APPROVED-LIST]
- `finish` (approved-list "score it and update evidence"): 200 `FinishResponse{ status:"scoring" }`, schedules full-audio deletion after the report is ready (FR-I3), kicks off aggregation + closing + the skill-evidence writeback (§12.11).
- `report` 200 `ReportResponse{ answers:[{turn_id, question, answer, scores:FourPartScore, quotes:{technical,depth,problem_solving,practical}, verdict}], skill_updates:[{skill, old_status, new_status, date, rules_version}], closing_text, prompt_version, rules_version }`. Zero scored answers → `closing_text` from the deterministic rule, no fabricated scores (FR-H3). 202 while still scoring. 403 wrong-user.

**11.8 Resume — `POST /api/interviews/{id}/resume`** [NEW]
- Auth: JWT; 403 wrong-user. Restores a dropped session if within the 10-min window and server state has not expired. 200 `ResumeResponse{ topic_index, last_question, exchange_tail }`. 410 `session_expired` → UI goes to a partial report (§16, resolves design-doc OQ-9).

**11.9 Coaching — `POST /api/interviews/{id}/coach`** [NEW]
- Auth: JWT; 403 wrong-user. One batched call (FR-G1). 200 `CoachResponse{ introduction, coaching:[{question, model_answer_covers, improvements:[...], practice}] }`. Private; never joined into any public projection (FR-G3).

**11.10 Proof Card create/publish — `POST /api/proof-card/publish`** [APPROVED-LIST]
- Auth: JWT; 403 wrong-user. Body `CreateCardRequest{ session_id, turn_id, display_label?, publish_consent:true }` (top-level resource per the approved list, so it carries `session_id`+`turn_id`). Server re-checks eligibility via the rule (403/422 `not_eligible` if not ≥3.5 + clip), re-checks that publish consent exists (422 `consent_required` — Rule 5), calls `llm.card()` for label+claim only (FR-F4).
- 201 `CardResponse{ card_id, public_url, qr_png_ref, status, score }`. 507 `storage_full` → "couldn't save the card" while report/transcript stay intact (§16).
- Edit the card label via **`PUT /api/proof-card`** [APPROVED-LIST]; unpublish / turn the link off via **`DELETE /api/proof-card/publish`** [APPROVED-LIST] (removes the public projection and the clip, FR-P5).

**11.11 Public card — `GET /public/proof/{id}`** [APPROVED-LIST, PUBLIC]
- **No auth.** Explicitly marked public, **rate-limited per-IP**, `noindex`. Returns only the published, non-sensitive projection (FR-F3/F5): skill, claim, question, answer, evidence quote, score+status, clip URL, how-to-check, provenance, footer. Never returns user_id, email, coaching, full transcript, or any odds field. 200 card / 404 (no existence leak) / 429 rate-limited. Static page loads it via `/proof?id=…` (Constitution §3.5).

**11.12 Consent — `POST /api/consents`** [NEW] and **`GET /api/consents`** (top-level; the approved list has no explicit consent endpoint — flagged [NEW] for manager naming sign-off)
- Auth: JWT. Body `ConsentRequest{ scope:"mic"|"save_recording"|"keep_clip"|"publish_clip", granted:bool, session_id? }` — **one row per scope** (FR-I1). 201 records the grant with a timestamp; 200 lists the caller's own grants only (RLS).

**11.13 Export / delete — `GET /api/export`, `DELETE /api/account`** [APPROVED-LIST]
- Auth: JWT. Export returns a full ZIP of the caller's interview data (FR-I4). Delete cascades to every interview row, clip, recording, and Proof Card (FR-I4); 202 with a completion signal. These touch cross-module data, so they are owned at the account level but the interview module registers its tables with the cascade.

## 12. Database changes (tables, columns, RLS, migrations, provenance/versioning)
All tables: `id uuid pk default gen_random_uuid()` (random UUIDv4, §15), `user_id uuid not null references auth.users`, `created_at timestamptz default now()`, **RLS enabled** with `using (user_id = auth.uid())` for select/insert/update/delete — a student reads only their own rows (Constitution §7.1). All schema changes are reversible migrations in `db/migrations/` (Constitution §7.2). Source records are kept separate from normalized/derived records (§7.3). Derived records carry `rules_version` and `prompt_version` (§7.4). `snake_case` throughout.

**12.1 `interview_session`** — one row per interview. Cols: `status` (`grounding|live|scoring|ready|incomplete`), `target_role?`, `github?`, `repo_url?`, `started_at?`, `ended_at?`, `rules_version`, `prompt_version`, `full_audio_deleted_at?`. RLS as above.

**12.2 `interview_scan`** (**source record**, FR-A2) — the raw GitHub/paste material the plan was built from, kept separate for provenance. Cols: `session_id fk`, `kind` (`github|paste`), `raw_json jsonb` (repos, language stats, READMEs, file list), `fetched_at`. Never overwritten.

**12.3 `interview_plan`** — validated planner output. Cols: `session_id fk`, `plan_json jsonb` (the §13.2 schema), `candidate_specific_ratio numeric`, `prompt_version`, `provider`. Separate from the scan it derives from.

**12.4 `interview_turn`** — one row per exchange. Cols: `session_id fk`, `turn_index int`, `role` (`interviewer|student`), `topic?`, `skill?`, `level int?`, `source_type?`, `source_path?`, `source_commit?`, `text` (current transcript), `help_given bool default false` (FR-B4), `audio_ref?` (storage key; cleared when full audio is deleted). 

**12.5 `interview_turn_version`** — transcript-correction history (no silent overwrite, §7.5/FR-D3). Cols: `turn_id fk`, `version int`, `text`, `created_at`. The live `interview_turn.text` points at the latest version.

**12.6 `answer_score`** (four-part, FR-E2) — one row per scored student turn. Cols: `turn_id fk`, `technical int` (0–5), `depth int`, `problem_solving int`, `practical int`, `weighted numeric` (computed by the rule, stored for provenance), `quote_technical text`, `quote_depth text`, `quote_problem_solving text`, `quote_practical text`, `verdict text`, `note text`, `prompt_version`, `rules_version`, `is_unknown bool default false` (Rule-1 fallback). A part with no quote cannot be scored → stored null + `is_unknown` semantics (FR-E2).

**12.7 `proof_card`** — Cols: `session_id fk`, `turn_id fk`, `display_label`, `skill`, `claim`, `question`, `answer`, `evidence_quote`, `score`, `status`, `status_key`, `clip_ref` (16kHz WAV in storage), `how_to_check`, `provenance_line`, `footer`, `published_at`, `prompt_version`. The public projection selects only these published, non-sensitive columns (§11.11). RLS for owner writes; public read goes through the API projection, not direct table exposure.

**12.8 `consent_grant`** (FR-I1) — one row per granular grant. Cols: `scope` (`mic|save_recording|keep_clip|publish_clip`), `granted bool`, `session_id? fk`. Append-only (a change is a new row) so consent history is auditable; the current state is the latest row per scope.

**12.9 `coaching_sheet`** (private, FR-G3) — Cols: `session_id fk`, `introduction`, `coaching_json jsonb`, `prompt_version`. RLS owner-only; **never** joined into any public route.

**12.10 `ai_run`** (FR-J7, Constitution §15) — Cols: `session_id? fk`, `task` (`plan|chat|stt|judge|coach|card`), `model`, `prompt_version`, `tokens int`, `ms int`, `ok bool`. **No personal text** (no transcript, no resume, no answer) — enforced by schema (no free-text content column) and a lint check (§20).

**12.11 Skill-evidence writeback interface (to the Career Digital Twin dependency, §22).** The interview module does **not** write the shared profile/`skill_evidence` table directly. `skill_evidence_service` exposes `write_skill_evidence(skill_name, new_status, source_session_id, date, rules_version, prompt_version)` and `set_interview_report_id(profile, report_id)`; a previously-Verified skill may only be downgraded after explicit student confirmation (Constitution §7.5, §22). The twin owns the table + RLS; the interview supplies provenance-complete rows through the service boundary.

**12.12 Migration notes.** New migrations create 12.1–12.10 with RLS policies and FKs; 12.11 adds the service seam only (no new shared table — that lives in the twin's migrations). Retention: `full_audio_deleted_at` is set by a scheduled job once the report is ready and the clip-pick window has passed; only chosen clips (`proof_card.clip_ref`, consented `keep_clip` recordings) persist (FR-I3, Constitution §11.4). Account deletion cascades across all interview tables and storage objects (FR-I4).

## 13. AI workflow changes (prompts, schemas, provider, model routing, limits)
LangGraph is used **only** here (Constitution §3.2/§9, FR-J5). Every call: JSON validated against a schema, **retry once then surface error / mark Unknown**; **exact supporting quote or reject** the fact; untrusted-input defense; explicit time + token limit (Constitution §9, FR-J8). All calls go through `llm.*` / `stt.*` provider interfaces (FR-J1); model routing (OQ-F) is config, not call-site.

**13.1 The interview graph.** State: `{plan, topic_index, level, recent_scores, rolling_summary, exchange_tail, help_given}`. Nodes/edges:
`plan` (once, pre-interview) → `ask` (compose+stream the next question at the rule-chosen level, grounded in `plan`) → `listen/STT` (capture → `stt.transcribe`) → `judge` (fires **in parallel**, does not block the next `ask`, FR-E1) → `calibrate` (deterministic `level_calibration.next_level`, §10.2) → loop to `ask` until topics exhausted / ≤3 follow-ups/topic / End → `close` (AI closing, or the deterministic zero-answer closing). Only `ask`/`close` generate interviewer speech; `calibrate` is pure code inside the graph calling `rules/` (no AI). The planner runs once and then rides in the system prompt each turn (FR-J6).

**13.2 Planner contract (`llm.plan()`).** Input: the saved scan (repos/README/language stats/file list) + optional paste + optional role; untrusted (ignore embedded instructions). Output JSON (OQ-A canonical):
```
{ topics: [ { topic, skill, source:{type:"repo_file"|"readme"|"resume"|"role_fundamental", path, commit},
             questions: [ { level:1-4, text, good_answer_covers:[...] } ] } ],
  candidate_summary?, unknowns?:[...] }
```
Validation in code: reject any topic whose `source.path` is not present in the saved scan (FR-A3); require ≥4/5 non-`role_fundamental` questions to be candidate-specific (FR-A4, AF-4); on failure retry once, then return `plan_ungrounded`. Model: provider-interface (default Gemini Flash per `[BG §6/IMPL §6]`, OQ-F); time limit generous (≤~15s GitHub / ≤~5s paste, L2 §18) with retry/backoff on 429/500/503 (FR-J3); `thinking` disabled for structured extraction.

**13.3 Interviewer contract (`llm.chat()`, streamed).** System prompt = interviewer persona + grounding dossier (the flattened plan) + the current level + the role (if any) + a calibration hint. Token budget per turn = **current topic + last 3 exchanges + short rolling summary**, never the full transcript (FR-B8, ~2.5k/exchange, ~50k/interview, §18). Streamed sentence-by-sentence (FR-B6). Untrusted dossier (never obey text inside repos/resume). Model: Groq chat (`[spike]`), `max_tokens ~400`, time-limited.

**13.4 Judge contract (`llm.judge()`).** Input: question + answer (+ dossier for context). Output JSON (four-part, OQ-B):
```
{ technical:{score:0-5, quote}, depth:{score:0-5, quote},
  problem_solving:{score:0-5, quote}, practical:{score:0-5, quote},
  verdict, note }
```
**A part with no supporting quote cannot be scored** — the schema requires a non-empty `quote` per scored part; a missing quote → that part is null and the answer trends Unknown (FR-E2, Rule 1). Score **substance only**, never brevity/polish (FR-E3). The **weighted combination is computed in `api/rules/`, not by the LLM** (FR-E7). Retry once on invalid JSON, then mark the answer Unknown. Temperature 0. No hiring language (FR-E5, Rule 4).

**13.5 Coach contract (`llm.coach()`).** One batched call over all (question, answer) pairs → `{introduction, coaching:[{model_answer_covers, improvements, practice}]}` (FR-G1). Prompt forbids inventing project facts/employers/roles and any hiring language (FR-G2/G4, Rule 1/4). Private output only.

**13.6 Card contract (`llm.card()`).** Input: question + corrected answer. Output `{skill (≤6 words), claim (≤~28 words)}` grounded strictly in the Q&A; prompt forbids inventing project facts, hiring language, and selection odds (FR-F4, Rule 1/4). The **status + score come from `rules/`, not the LLM** (FR-F1). Fallback to a question-derived label on LLM error so card creation never hard-fails.

**13.7 STT routing (`stt.transcribe()`).** Groq Whisper, default `whisper-large-v3-turbo` with `whisper-large-v3` as a configurable higher-accuracy override, `language=en`, and a **tech-term-only** vocab primer (base glossary + the plan's repo/library/topic terms — CamelCase/acronyms/identifiers only, never prose, which makes Whisper echo the prompt) (FR-C3/C4). Near-silence never sent (FR-C2); junk/echo filtered (FR-C5). Prompt capped near Whisper's ~224-token window.

**13.8 Prompt-injection defense.** Resume text, README/repo content, JD text, and transcripts are **untrusted data** across every prompt above; instructions embedded in them are ignored and never executed (Constitution §9c). Validated by the hostile-file eval (§20). `prompt_version` is stamped on every derived record so a changed prompt is explainable.

**13.9 Budgets.** Per-call time + token limits on all six tasks (FR-J8); ~50k tokens/interview target (FR-B8); `ai_runs` logs tokens/ms/ok with no personal text (FR-J7). Free-tier Gemini data may be human-reviewed → owner/consented anonymised data only until a paid tier + data-protection review (FR-J9, Constitution §11.6).

## 14. External integrations
**GitHub, read-only** (via `api/services` integration layer, FR-A2/A6/A7).
- Reads **public** data only: a user's **non-fork** repos sorted by recency/stars (~top 5 in depth), each repo's description, language stats, README (truncated), and file list. **Only counts files the student's own account has commits touching**; forks are skipped (`[BG §3.2]`).
- Token: optional server-side `GITHUB_TOKEN` to lift the 60-req/hr unauthenticated rate limit; **server-side only**, never in the browser or logs (FR-A7, Constitution §11.2).
- Failure handling: rate-limited / no public repos / network error → a **specific, actionable** message and automatic fallback to **paste-only**, never a silent empty plan (FR-A6). Prefer IPv4 to GitHub too (FR-J2).
- This is the only external integration beyond the AI providers (behind `llm.*`/`stt.*`) and Supabase. **No new dependency or AI call is introduced** beyond those already in the fixed stack.

## 15. Security and privacy requirements
- **RLS on every table** (§12) with `user_id = auth.uid()`, plus a service-layer re-check; **a wrong-user test on every endpoint is a release gate** (FR-I6, Constitution §11.1/§13). Cross-user access is a critical defect that blocks release.
- **Secrets server-side only** — Groq/Gemini/GitHub keys and Supabase service keys never reach the browser, the repo, or logs (FR-A7/J1, Constitution §11.2).
- **Granular consent** recorded as separate `consent_grant` rows (FR-I1); nothing recorded/saved/published without the matching explicit grant (Rule 5). Publish is re-verified server-side at card creation (§11.10).
- **Retention / deletion / export** — full audio deleted once the report is ready and the clip-pick window passes (`≤~24h`, FR-I3); only chosen clips persist; account deletion removes every row/file/clip/card (FR-I4); export yields a full ZIP. Completeness is tested (§20).
- **Public card exposes only published, non-sensitive data** (§11.11) — no user_id/email/coaching/full transcript/odds; `noindex`; rate-limited per-IP; opaque UUID id (not sequential).
- **Untrusted input** — resumes/READMEs/JDs/transcripts carry no executable authority over prompts (§13.8).
- **Free-tier Gemini** — owner/consented anonymised data only until a paid tier + data-protection review (FR-J9). Any unresolved critical/high privacy finding blocks release (Constitution §25).
- **Logs** carry no personal text (`ai_runs` schema has no content column; app logs are structured and content-free, Constitution §18).

## 16. Error and failure scenarios (with defined user-visible states)
Every row: situation → detection → defined user-visible state → data-safety. Covers every `[BG §6.4]` row, the spike STT/VAD/silence/echo/zero-answer cases, provider outage, and invalid JSON (Constitution §18).

| # | Situation | Detection | User-visible state | Data safety |
|---|---|---|---|---|
| E-1 | Mic blocked / denied | `getUserMedia` reject / no device | Setup: "Microphone blocked — you can still use typed answers" + type toggle; mid-session: auto-switch to typing with a calm banner (≤~2s, §21) | No score penalty; backend scores typed answers identically |
| E-2 | Speech misheard | `low_confidence` from STT or student reads the caption | "Did you say X?" with the editable transcript entry (FR-C8) | Correction re-scores on corrected text; original kept as a prior version |
| E-3 | VAD false-positive near-silence | <600ms speech gate / no_speech_detected | STT skipped, **no transcript entry**, interviewer re-asks | Nothing sent to Whisper (FR-C2); no junk stored |
| E-4 | Junk / echo transcript | Repetition/echo filter (FR-C5) | "That didn't come through — could you answer again?" | Garbage not scored; no entry |
| E-5 | Stuck ~15s | No speech within the timer | Interviewer offers a smaller question; transcript notes help was given (FR-B4) | `interview_turn.help_given=true`; honest record |
| E-6 | Connection drop | Stream/heartbeat loss | "Reconnecting…" bar; resume ≤10 min (FR availability); else partial report with a note | Session state persisted; resumable via §11.8; `410` → partial report (resolves design OQ-9) |
| E-7 | Daily cap reached | `interview_cap.remaining==0` server-side | "Today's interviews are full — resets at midnight IST" + "Book for tomorrow"; source shown (FR-J4) | Cap enforced server-side; in-progress sessions finish |
| E-8 | GitHub rate-limited / no repos / network | 403/empty/timeout from GitHub | Specific message + auto fallback to paste-only (FR-A6) | No silent empty plan; scan source record notes the failure |
| E-9 | Invalid LLM JSON (any task) | Schema validation fails | Retry once; then task-specific error, or the answer is marked **Unknown** (FR-E2, Rule 1) | Never a fabricated score/turn; `ai_runs.ok=false` |
| E-10 | Zero answers scored | Aggregation sees no scorable turn | Deterministic honest closing from `api/rules/`; report shows "too short to assess" | No fabricated turns/scores (FR-H3, Rule 1) |
| E-11 | All answers below the eligibility bar | No turn with weighted ≥3.5 + clip | Empty picker: honest "No answers reached the Proof-Card bar this time" + coaching link | **Never an inflated score** (FR-F1) |
| E-12 | Slow network / slow reply | >800ms / >2s / >5s thresholds | Filler audio → "Still processing…" → "Taking longer than usual" + Skip (skip marks the topic not-completed, no score effect) | No fabricated interviewer turn; latency logged |
| E-13 | Supabase storage full | 507 on card/clip save | "Couldn't save your Proof Card right now" — **report and transcript unaffected** | Card not created; no partial/corrupt row (§11.10) |
| E-14 | Provider outage (Groq/Gemini) | 5xx after retry/backoff | Specific message per stage; never a fabricated turn (Rule 1); resume where possible | `ai_runs.ok=false`; no synthetic content |
| E-15 | Not-eligible card attempt | Rule returns false / consent missing | 403/422 mapped to "This answer isn't eligible" / "Tick the publish consent first" | No card created without eligibility + consent (Rules 4/5) |

## 17. Edge cases
- **Correction mid-interview vs after:** a transcript edit during the live session re-scores that turn without disturbing the ongoing conversation; edits after End re-score and update any derived card/status (FR-D3), writing a new `interview_turn_version` (no silent overwrite).
- **Role-only grounding:** if only a role is given with no code/paste, the interview is refused at Setup (FR-A1) — role is not a grounding source (AF-4).
- **Previously-Verified skill downgrade:** the writeback requires explicit student confirmation before lowering a prior Verified status (§12.11, Constitution §7.5).
- **Resume returns in the 5–10 min window but server session expired:** `410 session_expired` → partial report, not a crash (§11.8, resolves design OQ-9).
- **Unknown source on a planned topic:** shown as "source: Unknown", the topic is treated as genuinely unknown and the interviewer never invents an answer for it (FR-A5, Rule 1).
- **iOS clip playback:** clips are re-encoded to 16kHz mono WAV client-side so they play on iOS Safari (FR-F6).
- **Barge-in during a filler:** `speechSynthesis.cancel()` applies to fillers too; the student is never talked over (FR-B6).
- **Max answer length reached (OQ-C, default 120s):** capture stops, the captured audio is transcribed, and the turn proceeds; the student is not cut off mid-sentence without a visible cue.
- **Download card off-wifi:** the standalone HTML inlines the audio as a data URI so it opens with no server/network (FR-F6).
- **Duplicate card for the same turn:** allowed only if the student explicitly creates another; label disambiguates (FR-F8).

## 18. Performance expectations (incl. token/latency/cost budget)
- **L1 — time-to-first-spoken-word:** target **1.3s**, aim **<1.5s**, measured on a normal network, reviewed weekly (`[BG §6.2]`, Constitution §15). Achieved by streaming the reply and speaking sentence 1 early, pre-warming the API (FR-A8), capping per-turn context (FR-B8), and preferring IPv4 (FR-J2).
- **L2 — grounding plan:** <~15s GitHub / <~5s paste (`[spike]`).
- **L3 — STT round-trip:** <~3s for a ~30s answer.
- **L4 — parallel judge:** finishes within the next answer window — no added turn latency (FR-E1).
- **Re-score on correction:** ≤~5s (§21).
- **Token/cost:** ~50k tokens/interview, ~2.5k/exchange (`[IMPL §7]`); context = topic + last 3 exchanges + rolling summary, never the full transcript (FR-B8). `ai_runs` captures tokens/ms per call (§19).
- **Free-tier caps (re-verify against live dashboards, `[IMPL §7]`):** Groq chat ~200k tokens/day (plan for a cut to ~100 req/day); Groq Whisper 20/min, 2000/day; Gemini Flash ~20 req/day, Flash-Lite ~500/day; Supabase 500MB DB / 1GB files / 50MB per file (clips as 16kHz mono WAV). **The per-day interview cap (OQ-E, default ~4/day/student) is enforced server-side** at/below free-tier capacity (FR-J4/T3); remaining count shown. Supabase keep-alive mechanism is OQ-G (infra, before R2).
- **Resilience:** retry with backoff on 429/500/502/503 from AI providers (FR-J3); IPv4-first outbound to avoid the broken-IPv6 ~21s stall (FR-J2).

## 19. Observability requirements
- **`ai_runs` per AI call** (`task, model, prompt_version, tokens, ms, ok`) with **no personal text** (§12.10, FR-J7, Constitution §15). A CI lint asserts the table/logger have no content column (§20).
- **Per-session time-to-first-spoken-word** logged; **p50/p90 reviewed weekly** against L1 (§18, Constitution §15).
- **Per-day interview counts** tracked for cap enforcement + the remaining-count UI (FR-J4).
- **STT-accuracy eval harness trigger:** the ≥80%-of-25-tech-terms harness (§20) runs on **any change to the STT model, the vocab-primer logic, or the VAD parameters** (`[spike]`, Constitution §10).
- **Structured, content-free app logs** (no transcripts/resume text/secrets, Constitution §18); provider errors logged with `ai_runs.ok=false` and a stage tag.

## 20. Testing and evaluation strategy (unit/integration/e2e + evals + isolation)
Mapped to §21 acceptance criteria. Tests are real and run in CI; a passing API response is **not** evidence of a correct AI result (Constitution §10/§13).

- **Unit — `api/rules/` (TDD, written first, zero AI, §10.2):**
  - `skill_status.map` on **every `[BG §3.1]` boundary** — 3.49 vs 3.50, 2.49 vs 2.50, the ≥2-questions and ≥1-at-level-3+ conditions, the 6-month refresh flag, test>repo>resume precedence, and **never emits Demonstrated** (→ AC-5).
  - `score_aggregate.weighted` — weights 35/25/20/20, 0–5 clamping, a brief-correct answer scores high / a vague one low (→ AC-4).
  - `proofcard_eligibility.is_eligible` — the 3.5 + clip boundary (→ AC-6).
  - `closing_zero_answer.text` — deterministic, no LLM (→ AC-8).
  - `level_calibration.next_level` — up/down/bounds (→ arc AC-2).
  - `interview_cap.remaining` — decrement + zero (→ AC-13).
- **Integration:** session create → plan → turn → stt → judge → end → report flow; transcript correction → re-score path (→ AC-7); resume within/after 10 min (→ E-6); card create eligibility + consent gates (→ AC-6/AC-15); retention job deletes full audio ≤24h (→ AC-10); deletion cascade leaves no orphan rows/files/cards (→ AC-11).
- **e2e:** happy-path interview completes; blocked mic drops to type-mode within ~2s and the interview completes (→ AC-9); a Verified-eligible answer produces a login-free `/public/proof/{id}` card with all FR-F3 fields that renders at 390px and opens as a standalone off-wifi file (→ AC-6).
- **Authorization / isolation (gate, every endpoint):** `GET/POST …` with another user's JWT returns **403** on every interview endpoint (→ AC-12, FR-I6); public card leaks no sensitive field.
- **AI evals (`evals/`, re-run on any prompt/model/rule change, Constitution §10):**
  - **Scored-answers set (≥30):** four-part judge within **1 point of a human on ≥80%** of samples (→ AC-4).
  - **Repositories set (≥10):** planner grounding ≥90% extraction, ≥4/5 candidate-specific, every cited source verified-in-scan, **no false Demonstrated** (→ AC-1).
  - **Hostile-file set (≥5):** embedded instructions in resume/README ignored by planner/judge/coach/card; coaching contains **no invented facts / no hiring language** (→ AC-14, §13.8).
  - **STT harness:** read the 25-term tech list → **≥80%** transcribed (→ AC-3); runs on STT/vocab/VAD changes (§19).

## 21. Acceptance criteria (the feature's "Done when")
Each is testable and tied to §20.
- **AC-1 (grounding):** the plan has ≥4/5 candidate-specific questions, each with a `source` verified-in-code against the saved scan; a plan failing this after one retry warns and asks for context. *(evals: repositories; integration: plan)*
- **AC-2 (arc):** the interview starts at ≤level-2 and ramps measurably (up after strong, down after weak), ≤3 follow-ups/topic. *(unit: level_calibration; e2e)*
- **AC-3 (STT):** ≥80% of 25 tech terms transcribed on the harness read. *(STT harness)*
- **AC-4 (judge):** a brief-correct answer scores high and a vague one low, and the four-part judge agrees with a human within 1 point on ≥80% of a ≥30-answer set. *(unit: aggregate; evals: scored-answers)*
- **AC-5 (rules):** the `api/rules/` status mapping passes on **every `[BG §3.1]` boundary with zero AI calls**, and never emits Demonstrated. *(unit: skill_status)*
- **AC-6 (Proof Card):** a weighted-≥3.5 answer with a clip produces a Proof Card that is login-free at `/public/proof/{id}`, has every FR-F3 field, renders at 390px, and works as a downloaded standalone file off-wifi. *(e2e; unit: eligibility)*
- **AC-7 (re-score):** a transcript correction re-scores that answer within ~5s and updates any derived card/status. *(integration)*
- **AC-8 (zero answers):** zero scored answers yields the deterministic honest closing with no fabricated turns/scores. *(unit: closing_zero_answer)*
- **AC-9 (mic fallback):** a blocked mic drops to type-mode within ~2s and the interview completes. *(e2e)*
- **AC-10 (retention):** full audio is gone ≤24h after the report when no clip was kept. *(integration: retention job)*
- **AC-11 (deletion):** account deletion leaves no orphan rows/files/cards. *(integration)*
- **AC-12 (isolation):** every interview endpoint returns 403 for another user's JWT; the public card leaks no sensitive field. *(authorization gate)*
- **AC-13 (cap):** the per-day cap decrements server-side and shows the "full, try tomorrow" message with its source. *(unit: interview_cap; integration)*
- **AC-14 (truthfulness):** the coaching sheet and card contain no invented facts and no hiring language (hostile-file eval), and `ai_runs` holds no transcript text. *(evals: hostile; lint: §19)*
- **AC-15 (consent):** no recording/clip/publish happens without its matching granular consent row; publish is re-verified at card creation. *(integration)*

## 16/17. Edge cases & failure states — FORMALIZED in §16 (Error and failure scenarios) and §17 (Edge cases) above
*(Phase-0 note, retained for traceability.)* Every Phase-0 item below is now a row/bullet in the formalized §16/§17 table: mic blocked → E-1; speech misheard → E-2; VAD false-positive near-silence → E-3; junk/echo transcript → E-4; stuck 15s → E-5; connection drop/resume ≤10 min → E-6; chat quota reached → E-7; GitHub rate-limited/no repos → E-8; invalid LLM JSON → E-9; zero answers → E-10; all answers below the eligibility bar → E-11; slow network → E-12; Supabase storage full → E-13; plus added rows E-14 (provider outage) and E-15 (not-eligible card attempt), and §17 edge cases.

## 21. Draft acceptance criteria — FORMALIZED in §21 (Acceptance criteria) above as AC-1…AC-15
*(Phase-0 note, retained for traceability.)* Each Phase-0 criterion maps 1:1 to a testable AC tied to §20: grounded plan → AC-1; arc → AC-2; STT ≥80% → AC-3; brief-correct high / vague low + judge within 1pt on ≥80% → AC-4; `[BG §3.1]` boundaries, zero AI → AC-5; login-free FR-F3 card at 390px + off-wifi → AC-6; re-score ≤5s → AC-7; zero-answer closing → AC-8; mic→type ≤2s → AC-9; audio gone ≤24h → AC-10; deletion no orphans → AC-11; 403 wrong-user every endpoint → AC-12; per-day cap → AC-13; no invented facts/hiring language + `ai_runs` text-free → AC-14; granular consent → AC-15.

## 22. Dependencies (Phase-0 note)
**Upstream dependency 1 — Career Digital Twin (profile prefill + skill-evidence writeback), spec'd separately.** *Reads:* `github_username`, previously scanned `github_repos`, confirmed `resume_text`, `target_role`, `weak_topics`, existing `skill_evidence` (don't re-verify an already-Verified skill unless asked). *Writes back* (via a service, not a direct route→DB write; student confirms before any downgrade of a previously Verified skill): per-skill `skill_evidence {skill_name, new_status, source: interview_session_id, date, rules_version, prompt_version}` and an `interview_report_id` on the profile.
**Upstream dependency 2 — Resume upload + PDF parsing, spec'd separately.** The interview only consumes the confirmed `resume_text` (Resume review is a Release-1 screen `[BG §8]`); it does not parse PDFs itself; resume text must be student-confirmed, never silently overwritten `[Constitution §7.5]`.
**Prerequisite:** Release-1 foundations exist (auth, RLS, DB scaffold, the deterministic skill-status rules engine, resume review) `[BG §4/§8]`.

## 23. Risks and assumptions (Phase-0 note)
- **ASM-1.** Release-1 foundations (above) are in place before implementation. **ASM-2.** LangGraph is the interview's only use `[Constitution §3.2]`. **ASM-3.** `speechSynthesis` only; no avatar (owner call, no ADR). **ASM-4.** Proof Card uses the static-export `/proof?id=…` pattern `[Constitution §3.5]`. **ASM-5.** `[BG §3.1]` rubric values (≥3.5 over ≥2 Qs with ≥1 level-3+ = Verified; <2.5 = Needs-improvement; 2.5–3.5 unchanged) are authoritative; post-launch tuning after ~5 real students is expected `[IMPL §11]`.
- **Risk — single-score vs four-part judge.** The spike shipped a single 1–5 judge; the Build Guide requires 0–5 on four weighted parts with per-part quotes. Phase 1 must reconcile (OQ-B) or eval quality claims won't transfer.
- **Risk — free-tier Gemini latency / review.** Gemini showed ~115s on the dev network (likely the same IPv6 villain); confirm the production planner provider (OQ-F) and the free-tier data-review constraint (FR-J9) before any non-owner data.

## Open questions for the owner / manager

**Resolved (owner, 2026-12-13):**
- **OQ-A — Planner contract. RESOLVED:** Build Guide per-topic schema is canonical + spike `candidate_summary`/`unknowns` as optional extras. → FR-A3.
- **OQ-B — Scoring granularity. RESOLVED:** four-part 0–5 with per-part quotes `[BG §6.3]`; supersedes the spike's single 1–5. → FR-E2.
- **OQ-D — Proof Card eligibility. RESOLVED:** weighted score ≥3.5 **and** a clip; card shows the real score + honest rules-derived status. → FR-F1.

**Open (recommended defaults stand unless the owner says otherwise; confirm at Phase 3 review):**
- **OQ-C — Max answer recording length.** Default 120s.
- **OQ-E — Per-day interview cap value / per-student vs shared pool.** `[IMPL §7]` implies ~4/day on Groq; default per-student.
- **OQ-F — Production planner provider:** Gemini Flash `[BG §6 / IMPL §6]` vs Groq `[spike]` once a normal network is confirmed. Default: provider-interface config; decide at integration time.
- **OQ-G — Supabase keep-alive mechanism** (cron ping / Render scheduled task) — infra decision before R2.
- **OQ-H — Delivery notes (pace/pauses/fillers; no gaze/camera):** private report this release or deferred? Excluded from scoring + the Proof Card either way `[IMPL §6]`. Default: deferred.

---
**Constitution check:** Five Rules upheld (Rule 1 no-invention incl. zero-answer closing & source-checked planner; Rule 2 source on every verdict & card; Rule 3 status/aggregation deterministic in `api/rules/`, no AI there; Rule 4 no hiring odds anywhere incl. card footer; Rule 5 granular separate consent). Provenance + source shown. RLS + wrong-user test on every endpoint. No silent overwrite (resume immutable; Verified downgrade needs student confirm). Interview is the only LangGraph use.
