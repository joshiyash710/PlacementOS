# Spec: GitHub Check (repo-signal skill evidence)

**Status:** DRAFT · **Tier:** full-lane · **Author:** system-architect · **Date:** 2026-12-23
**Feeds core loop?** Yes — step 1 of the loop ("Profile → **prove skills are real**"). GitHub is the first objective, student-owned evidence source: it turns a repo into a **Demonstrated** skill, the evidence the job scan, one-next-step, and interview all build on.

> Source-of-truth refs used throughout: **IMPL §3** (points table + the eight GitHub signals + `test > repo > resume` precedence), **Build Guide §3/§3.2** (GitHub signals, skip forks, own-committed), **Constitution** (Five Rules, §7 data integrity, §11 security/privacy, §21 lanes). The deterministic scoring already exists and is merged: `api/rules/github_signals.py` (PR #26). The read-only scanner already exists: `api/services/github_service.scan_github`.

---

## 1. Feature overview
A signed-in student enters their GitHub username or profile URL. With their explicit consent, PlacementOS performs a **read-only** scan of their public, non-fork repositories, runs the deterministic `github_signals` rule over the result, and records each detected signal as a **Demonstrated (0.8)** skill in their skill-evidence store — each with the source repo and what matched. The student sees which skills their code demonstrates and the exact evidence, and is told plainly that explaining the work in an interview is what upgrades Demonstrated → Verified.

## 2. Problem statement
Release 1's promise is "know where you stand" with evidence, not claims. A resume is a claim (`Claimed`, 0.3). The student's own public code is the first piece of **objective** evidence we can read without a human in the loop. Nothing downstream (job verdict, one-next-step, interview grounding) is trustworthy until skills carry a provenance stronger than "they typed it." GitHub Check produces that first layer. It is also the first R1 feature that must **persist** skill evidence, so it owns the minimal real `skill_evidence` table (owner decision, 2026-12-23) that later career-profile work will extend.

## 3. Goals and non-goals
**Goals**
- G1. Let a student scan their public GitHub and get Demonstrated skills derived **only** by the deterministic rule (Rule 3: rules decide, AI explains — no LLM anywhere in this feature).
- G2. Show the **source** of every signal (repo + matched detail) (Rule 2).
- G3. Persist scans as immutable **source records** and skill evidence with full provenance (`rules_version`, scan id, date) (Constitution §7.3/§7.4).
- G4. Respect `test > repo > resume` precedence so GitHub Check never silently downgrades a higher (Verified) status (Constitution §7.5, Rule 1).
- G5. Gate the scan behind **explicit, granular consent** (Rule 5) and keep the GitHub token server-side only.
- G6. Degrade honestly when GitHub is unavailable (actionable message, nothing fabricated) (Rule 1).

**Non-goals (this slice)**
- NG1. Per-file commit attribution — the scan is repo-level contributor-attributed (documented limitation of `github_service`); not re-verified here.
- NG2. Private repositories or GitHub App auth (ADR-0003 future work).
- NG3. The full Career Digital Twin profile page/model, resume-claim ingestion, and job scan — separate R1 slices. This feature owns the `skill_evidence` table but not the broader profile.
- NG4. Verified status — interview-only; never produced here.
- NG5. Any hiring probability or ranking of the student against others (Rule 4).
- NG6. Re-scoring/re-interpreting signals with AI; no new prompts, schemas, or model calls.

## 4. User stories
- US1. As a student, I enter my GitHub username and consent to a read-only scan, so my code becomes evidence.
- US2. As a student, I see each Demonstrated skill with the repo and the thing that proved it, so I trust and can dispute it.
- US3. As a student who already Verified a skill in an interview, a later GitHub scan does **not** quietly knock it down to Demonstrated.
- US4. As a student whose GitHub can't be reached (rate limit, typo, no public repos), I get a clear, actionable message and can retry — nothing is saved from a failed scan.
- US5. As a student, I can revoke GitHub-scan consent and have the scan source record deleted (privacy control).

## 5. Functional requirements
- **FR-1.** A scan runs only for the authenticated user and only after a **granted** `github_scan` consent row exists; absent consent → `409 consent_required` (no scan call made).
- **FR-2.** Input accepts a bare username, `github.com/<user>`, or a full profile/repo URL — parsing reuses `github_service._resolve_username` semantics (via `scan_github`).
- **FR-3.** The scan is **read-only** and uses only `github_service.scan_github` (public REST, forks skipped, repo-level contributor check). No new GitHub calls are added.
- **FR-4.** Signals are derived **only** by `github_signals.score_github_signals(repos)` — the service adapts `GithubScan` → `dataclasses.asdict` list and calls the rule. The service adds no scoring logic of its own.
- **FR-5.** Each detected skill is written to `skill_evidence` as `status='Demonstrated'`, `points=0.8`, `source='github'`, with `evidence_json` (list of `{repo, detail}`), `scan_id`, `rules_version`, and `created_at` date.
- **FR-6.** The raw scan is persisted to `github_scan` as an **immutable source record** (append-only; a re-scan inserts a new row, never overwrites — mirrors `interview_scan`).
- **FR-7.** **Precedence (IMPL §3):** the student's *effective* status per skill = the highest-precedence layer present (`interview/test` > `github/repo` > `resume/claim`). GitHub Check writes/updates only the `github` layer. It MUST NOT modify a `Verified` (interview) row and MUST NOT downgrade the effective status (Rule 1 / §7.5).
- **FR-8.** A re-scan **refreshes the github layer**: skills no longer detected have their `github` evidence superseded by the new scan's set, but this only affects the `github` layer — a Verified status is untouched, and the change is additive (a new scan row + new/updated evidence rows carrying the new `scan_id`), never a destructive overwrite of history.
- **FR-9.** On `GithubUnavailable`, the API returns the carried `actionable_message` and a stable `reason` code; **no `github_scan` or `skill_evidence` row is written** for a failed scan.
- **FR-10.** The student can read their latest scan and derived skills (`GET …/latest`).
- **FR-11.** Revoking `github_scan` consent (append-only revocation row) makes future scans require re-consent; the student may also delete their scan source records + github-layer evidence (privacy control, FR-5-style deletion scoped to `source='github'`).
- **FR-12.** Per-user scan **rate limit** (default: a small N per hour, see §18) to protect the shared GitHub token budget and discourage abuse; exceeding it → `429 rate_limited_local` with a retry hint (distinct from GitHub's own rate limit).

## 6. Non-functional requirements
- NFR-1. Zero AI/LLM calls, zero new external services beyond the existing GitHub REST client.
- NFR-2. Deterministic and reproducible: same scan input → same signals (`github_signals` is pure).
- NFR-3. RLS on every new table; a wrong-user access test is mandatory (Constitution §11.1).
- NFR-4. GitHub token never leaves the server, never logged, never stored on a row (reuse `github_service` guarantees).
- NFR-5. Maintainable: the service is thin orchestration; all scoring stays in `api/rules/`.

## 7. User journey
1. Student opens GitHub Check (from the profile/app shell — depends on auth slice, ASM-1).
2. Enters username/URL; sees the consent explanation ("read-only, public repos, forks skipped, we store what we read"); ticks consent.
3. Submits → loading state while the scan runs (bounded, §18).
4. Success → list of Demonstrated skills, each expandable to its source repos + matched detail, with the "explain it in an interview to Verify" note.
5. Failure → actionable message + retry; nothing saved.
6. Returning later → latest results shown; "Re-scan" available.

## 8. UI/UX behavior (incl. loading/empty/error, 390px, a11y)
- **Input state:** username field + consent toggle (reuses the `ConsentToggles` pattern/`role=switch`); Scan button disabled until consent is on and field non-empty.
- **Loading:** `Spinner` + "Reading your public repositories…"; the button is disabled; `aria-live=polite` status.
- **Empty (no signals):** honest `EmptyState` — "We scanned N repos and didn't find a clear signal yet. That's not a judgment — it just means nothing matched the eight checks. Explaining your work in an interview can still Verify a skill." (Rule 1 — never imply the student is unskilled.)
- **Success:** a list; each row = skill name + `Demonstrated` chip + "seen in `<repo>` (`<detail>`)". No numeric comparison to anyone else (Rule 4).
- **Error:** `ErrorCard` with the `actionable_message` verbatim (e.g. rate-limit, user-not-found, no public repos) + Retry.
- **390px / a11y:** mobile-first, matches ratified tokens; chips and source details reachable by keyboard; status changes announced; axe-clean (consistent with CHECKPOINT-8 bar).

## 9. Frontend responsibilities
- Collect username + consent; call `POST /api/consents` (scope `github_scan`) **then** the scan endpoint (consent-before-action, mirrors the interview Begin flow).
- Render skills/evidence read-only from the API; never compute or re-interpret signals client-side (Rule 3).
- Surface the Demonstrated→Verified explanation and the source of each signal.
- `web/lib/githubCheck.ts`: typed `runScan()` / `fetchLatest()` + an `ApiError` carrying the backend `reason`/`actionable_message` (mirrors `web/lib/interview.ts`).

## 10. Backend responsibilities
- `api/services/github_check_service.py` (new): orchestrate consent-check → `scan_github` → adapt → `score_github_signals` → persist `github_scan` + upsert `skill_evidence` github-layer under precedence rules → return a view model. Thin; no scoring.
- Wire the existing `skill_evidence_service` stub to the real `skill_evidence` table for the github layer (the interview's Verified writeback path stays as-is but now also lands in a real table).
- Enforce the local per-user rate limit and the consent gate server-side.
- All DB access via the RLS data-access layer (`api/services/db.py`), `user_id`-scoped.

## 11. API contracts (paths, request/response schemas, status codes, authz)
All require a valid Supabase JWT (ASM-1); all rows are `auth.uid()`-scoped by RLS; every endpoint gets a wrong-user 403/empty test.

- **`POST /api/github-check/scan`**
  - Body: `{ "username_or_url": string }`
  - `200`: `{ "scan_id": uuid, "scanned_repo_count": int, "skills": [ { "skill": str, "status": "Demonstrated", "points": 0.8, "evidence": [ {"repo": str, "detail": str} ] } ], "rules_version": str, "scanned_at": iso }`
  - `409 consent_required` — no granted `github_scan` consent.
  - `422` — unparseable username (FastAPI/validation) or `GithubUnavailable(reason="unexpected_error")` on a bad URL.
  - `429 rate_limited_local` — local per-user scan cap hit (`{reason, retry_after_s}`).
  - `502/503` — `GithubUnavailable`: body `{ "reason": "rate_limited|no_public_repos|user_not_found|network_error|unexpected_error", "actionable_message": str }`. Nothing persisted.
- **`GET /api/github-check/latest`**
  - `200`: latest scan's view model (same shape as the scan `200`) or `{ "scan_id": null, "skills": [] }` when the student has never scanned.
- **`DELETE /api/github-check`** (privacy control, FR-11)
  - `204`: deletes the user's `github_scan` rows and `source='github'` `skill_evidence` rows. Verified (interview) evidence is untouched.

## 12. Database changes (tables, columns, RLS, migrations, provenance/versioning)
New migration **`db/migrations/0008_skill_evidence_github_scan.sql`** (depends on 0001; auth.users exists). Conventions copied from `interview_scan` (append-only source record) and the standard §7.1 columns.

- **`github_scan`** — source record, immutable (append-only), one row per scan:
  - `id uuid pk`, `user_id uuid not null → auth.users on delete cascade`, `created_at timestamptz`.
  - `github_username text not null`, `raw_json jsonb not null` (the `GithubScan` asdict), `scanned_repo_count int not null`, `fetched_at timestamptz not null default now()`.
  - RLS: SELECT/INSERT where `user_id = auth.uid()`; **no UPDATE** (immutable); DELETE allowed (privacy control FR-11) where `user_id = auth.uid()`.
- **`skill_evidence`** — the minimal real table this feature owns (later extended by the Career Digital Twin spec):
  - `id uuid pk`, `user_id uuid not null → auth.users on delete cascade`, `created_at timestamptz`.
  - `skill text not null`, `source text not null check (source in ('github','interview','resume'))`, `status text not null`, `points numeric not null`, `evidence_json jsonb`, `scan_id uuid references github_scan(id) on delete set null` (null for non-github sources), `rules_version text`, `prompt_version text`, `source_date date`.
  - **Uniqueness:** one row per `(user_id, skill, source)` — a re-scan **updates** the github-layer row (new `scan_id`/`evidence_json`/date) rather than piling duplicates; the immutable *scan* history lives in `github_scan`. (OQ-1: confirm upsert-latest vs append-per-scan for the evidence layer — recommend upsert-latest + history in `github_scan`.)
  - RLS: SELECT/INSERT/UPDATE/DELETE where `user_id = auth.uid()`.
  - **Precedence is computed at read time**, not stored: effective status per skill = highest of present layers (`interview>github>resume`). The service never deletes/edits a higher-precedence row when writing the github layer (FR-7).
- RLS isolation self-test fixture appended (same shape as 0002): as user B, A's rows return 0 / writes rejected.

## 13. AI workflow changes — **none**
No prompts, schemas, providers, or model routing. This feature is deterministic end-to-end (Rule 3). Explicitly called out so the manager audit confirms "no unnecessary AI/LLM calls."

## 14. External integrations
GitHub REST v3 (public), **only** via the existing `github_service.scan_github`. Optional server-side `GITHUB_TOKEN` lifts the rate limit (never client-exposed). No new integrations.

## 15. Security and privacy requirements
- Consent-gated (Rule 5): granular `github_scan` scope, append-only grant/revoke (reuse the `grants` table + `ConsentScope`; add the `github_scan` value — profile-scoped, `session_id` null, which `ConsentRequest` already allows).
- RLS on both tables; mandatory wrong-user test (Constitution §11.1, FR-I6).
- Token: server-side only, never logged/stored/returned (inherited from `github_service`).
- Only **public** data is read; the feature requests no private scopes.
- Local rate limit to prevent a student (or a stolen token) from hammering GitHub or running up cost/abuse.
- Deletion path (FR-11) lets the student remove scan data (privacy control); interview-Verified evidence is separate and untouched.
- No hiring odds, no cross-student comparison (Rule 4).

## 16. Error and failure scenarios (with defined user-visible states)
| Scenario | Backend | User sees |
|---|---|---|
| No consent | `409 consent_required` | Consent prompt, no scan run |
| Bad username/URL | `422` | "Enter a username or GitHub URL" |
| GitHub rate limit | `503 reason=rate_limited` | the service's actionable message (add a token / try later) |
| No public non-fork repos | `502 reason=no_public_repos` | honest message; offer retry / different username |
| User not found | `502 reason=user_not_found` | "Check the username" |
| Network/timeout | `503 reason=network_error` | "Couldn't reach GitHub; try again" |
| Local cap hit | `429 rate_limited_local` | "You've scanned a few times recently; try again in N min" |
| Scan OK, zero signals | `200` empty skills | honest EmptyState (§8) — not a judgment |

Invariant: **a failed scan persists nothing.**

## 17. Edge cases
- Mixed case / trailing slash / `.git` URL → resolved by `scan_github`.
- Re-scan after deleting repos: github layer refreshes; a previously Verified skill stays Verified (FR-7/8).
- A skill Demonstrated by github and also Claimed on resume → effective = Demonstrated (github > resume).
- Same skill in several repos → one evidence row (github layer), multiple `{repo, detail}` items (dedup handled by the rule).
- Student with a token-less server at GitHub's 60/hr limit mid-scan → partial enrichment degrades gracefully inside `github_service`; if the repos call itself 403s, `GithubUnavailable` → nothing saved.

## 18. Performance expectations (incl. token/latency/cost budget)
- No token/LLM cost (no AI).
- A scan is up to ~5 repos × a few REST calls each; each call has a 10s timeout in `github_service`. **Synchronous** request with an overall soft budget and a clear loading state for R1. Typical p50 a few seconds; worst case tens of seconds on a cold, token-less limit. **OQ-2:** if p95 proves too slow in practice, promote to a background job + poll (same 202→poll pattern as the interview report); recommend shipping synchronous first and measuring.
- Local rate limit default: **5 scans/user/hour** (tunable; protects the shared token). Confirm value in review.

## 19. Observability requirements
- Structured logs (no token, no PII beyond the public username): scan requested/succeeded/failed with `reason`, repo count, duration, and `rules_version`. Count local-rate-limit rejections. One log line per scan outcome; errors carry the `reason` code for dashboarding.

## 20. Testing and evaluation strategy (unit/integration/e2e + isolation)
- **Unit:** `github_signals` already covered (32 tests). New: the service adapter (`GithubScan`→asdict→rule), precedence logic (github never downgrades Verified; effective-status computation), consent gate, local rate limiter, "failed scan persists nothing."
- **Integration (live-DB, mocked GitHub):** scan→persist→read-back; RLS **wrong-user** test on both tables (0 rows / rejected writes); re-scan refresh; delete path scoped to `source='github'` leaves interview evidence intact; `GithubUnavailable` → no rows.
- **Contract:** every route has a wrong-user 403/empty test (Constitution §11.1). GitHub client is mocked (no network in CI).
- **No AI evals** (no AI). No new security-sensitive AI surface; §7 (red-team) focuses on the token-handling + RLS + consent paths.

## 21. Acceptance criteria (the feature's "Done when")
- **AC-1.** A consented scan of a fixture profile yields exactly the signals `github_signals` detects, each with correct source evidence, persisted with provenance. *(integration)*
- **AC-2.** Demonstrated is the only status this feature ever writes; Verified is never produced. *(unit/integration)*
- **AC-3.** A pre-existing Verified skill is unchanged and its effective status is not downgraded by a scan that detects the same skill only as a repo signal. *(unit/integration — the §7.5 guard)*
- **AC-4.** No consent → `409`, no scan call, nothing persisted. *(integration)*
- **AC-5.** `GithubUnavailable` for each `reason` surfaces the actionable message and persists nothing. *(integration)*
- **AC-6.** Wrong-user cannot read/write either table (RLS). *(integration — mandatory gate)*
- **AC-7.** Local rate limit returns `429 rate_limited_local` past the cap. *(unit/integration)*
- **AC-8.** Delete path removes github-layer data only; interview evidence survives. *(integration)*
- **AC-9.** Zero AI/LLM calls and zero new external integrations introduced. *(code review / audit)*

## 22. Dependencies
- **Merged / exists:** `api/rules/github_signals.py` (PR #26), `api/services/github_service.scan_github`, `api/services/db.py` RLS layer, `ConsentScope`/`grants` consent machinery, UI primitives + tokens (CHECKPOINT-8).
- **Owner-gated (ASM):** **ASM-1** Supabase auth/JWT + app shell (the unbuilt auth slice) must land first — this feature needs an authenticated user and RLS `auth.uid()`. Until then the service/tests run against the existing JWT-verification path with test users; the UI integrates after the auth slice.
- **This spec owns:** migration 0008 (`skill_evidence`, `github_scan`) and wiring the `skill_evidence_service` stub to the real github-layer table.
- **Downstream consumers:** job scan / job-verdict (reads effective skill points), one-next-step (reads points), interview grounding (already reads scans independently). The Career Digital Twin profile spec will extend `skill_evidence` (resume/test layers, profile UI).

## 23. Risks and assumptions
- **R1 (false Demonstrated):** mitigated by conservative detectors (Rule 1) + the "interview to Verify" framing; thresholds tunable post-launch (IMPL §11).
- **R2 (repo-level attribution overclaims ownership):** honored at repo level per `github_service`; UI says "seen in `<repo>`", not "you personally committed this." (NG1.)
- **R3 (slow synchronous scan):** OQ-2 background-job upgrade if p95 is poor.
- **R4 (owning `skill_evidence` before the Twin spec):** mitigated by keeping the table minimal and source-layered so the Twin spec extends, not rewrites, it. (Owner decision 2026-12-23.)
- **ASM:** auth slice first (ASM-1); `test>repo>resume` precedence (IMPL §3) is authoritative; only public repos; post-launch threshold tuning expected.

### Open questions — RESOLVED (owner, 2026-12-23)
- **OQ-1 → upsert-latest.** `skill_evidence` github layer is `UNIQUE(user_id, skill, source)` and upserted per scan; immutable scan history lives in `github_scan`.
- **OQ-2 → synchronous.** `POST /scan` runs synchronously with a loading state for R1; a 202→poll background-job upgrade is a deferred follow-up only if p95 proves poor (R3/§18).
- **OQ-3 → 5 scans/user/hour** local cap (tunable named constant).

---
**Constitution check:** Five Rules upheld — Rule 1 (no invention: conservative signals, failed scan persists nothing, honest empty state); Rule 2 (source: every signal carries repo + detail); Rule 3 (rules decide: all scoring in `github_signals`, zero AI); Rule 4 (no hiring odds / no cross-student comparison); Rule 5 (granular `github_scan` consent, append-only). Provenance stored (`rules_version`, `scan_id`, date). RLS + wrong-user test on both new tables (mandatory gate). No silent overwrite: scans are immutable source records; Verified is never downgraded by a repo signal (§7.5). Interview remains the only LangGraph/AI path — this feature adds none.
