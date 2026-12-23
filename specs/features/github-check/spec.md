# Spec: GitHub Check (repo-signal skill evidence)

**Status:** APPROVED (rev 2) · **Tier:** full-lane · **Author:** system-architect · **Date:** 2026-12-23
**Revision note (rev 2, 2026-12-23):** folds in the six manager-review changes (C-1..C-7). C-1 resolved by owner = **option (a)**: a GitHub account is a *self-asserted, unverified* source for R1; every github signal is labelled "unverified — Verify in an interview", and GitHub-OAuth login verification is deferred (NG2/ADR future work).
**Feeds core loop?** Yes — step 1 of the loop ("Profile → **prove skills are real**"). GitHub is the first objective (though for R1 *unverified-ownership*) evidence source: it turns a repo into a **Demonstrated** skill, the evidence the job scan, one-next-step, and interview all build on.

> Source-of-truth refs used throughout: **IMPL §3** (points table + the eight GitHub signals + `test > repo > resume` precedence), **Build Guide §3/§3.2** (GitHub signals, skip forks, own-committed), **Constitution** (Five Rules, §7 data integrity, §11 security/privacy, §21 lanes). The deterministic scoring already exists and is merged: `api/rules/github_signals.py` (PR #26). The read-only scanner already exists: `api/services/github_service.scan_github`.

---

## 1. Feature overview
A signed-in student enters their GitHub username or profile URL. With their explicit consent, PlacementOS performs a **read-only** scan of their public, non-fork repositories, runs the deterministic `github_signals` rule over the result, and records each detected signal as a **Demonstrated (0.8)** skill in their skill-evidence store — each with the source repo and what matched. The student sees which skills their code demonstrates and the exact evidence, and is told plainly that (a) the GitHub account is **taken on their word** (we do not yet prove they own it) and (b) explaining the work in an interview is what upgrades Demonstrated → Verified.

**Ownership is unverified in R1 (C-1, owner option (a)).** The student may enter any public account, and nothing here proves it is theirs. So a github signal is explicitly an **unverified, self-asserted** source: it is surfaced as a *weak, "prove it" prompt*, never as an established fact. `evidence_json` carries `verified: false`, the UI labels every signal "unverified — Verify by explaining it in an interview", and no downstream feature treats a github-only skill as proven (the interview is the Verify gate). Proving account ownership via GitHub OAuth is deferred (NG2, pairs with the auth slice + an ADR).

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
- G7. **Never overclaim an unverified source** (C-1): every github signal is labelled unverified/self-asserted and framed as a "prove it in an interview" prompt, so GitHub Check never asserts a skill is proven (Rule 1).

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
- **FR-5.** Each detected skill is written to `skill_evidence` as `status='Demonstrated'`, `points=0.8`, `source='github'`, with `evidence_json` (list of `{repo, detail}` **plus `verified: false`** per C-1), `scan_id`, `rules_version`, and `source_date`.
- **FR-6.** The raw scan is persisted to `github_scan` as an **immutable source record** (append-only; a re-scan inserts a new row, never overwrites — mirrors `interview_scan`).
- **FR-7.** **Precedence (IMPL §3):** the student's *effective* status per skill = the highest-precedence layer **present** (`interview/test` > `github/repo` > `resume/claim`) — precedence is by **source, not points**, so an interview result of any band (incl. `Needs improvement`) outranks a github `Demonstrated` for the same skill (C-7; deliberate — a tested outcome is stronger evidence than a repo signal). GitHub Check writes/updates only the `github` layer. It MUST NOT modify any non-github (higher-precedence) row and MUST NOT downgrade the effective status (Rule 1 / §7.5).
- **FR-8.** A re-scan performs **set-reconciliation within `source='github'`** (C-3), in one transaction: upsert each **detected** skill's github row with the new `scan_id`/`evidence_json`/`source_date` (upsert-latest, OQ-1), and **delete the github rows whose skill is absent from the new scan** so a signal from a since-deleted/private repo does not linger. Non-github rows (interview/resume) are never touched; the immutable *scan* history still grows in `github_scan` (one new row per scan).
- **FR-9.** On `GithubUnavailable`, the API returns the carried `actionable_message` and a stable `reason` code; **no `github_scan` or `skill_evidence` row is written** for a failed scan. (A rate-limit *attempt* row is still recorded — FR-12.)
- **FR-10.** The student can read their latest derived skills (`GET …/latest`), which reads the **persisted `skill_evidence` github layer** (the reconciled truth after FR-8), **not** a re-scoring of `github_scan.raw_json` (C-3). Response includes the most recent `github_scan` id/time for provenance.
- **FR-11.** Revoking `github_scan` consent (append-only revocation row) stops **future** scans (they require re-consent) and, by itself, does **not** delete already-derived data (C-6). Deletion is a **separate, explicit** action the UI surfaces at the revoke point: `DELETE /api/github-check` removes the user's `github_scan` rows + `source='github'` `skill_evidence` rows only (privacy control; interview/resume evidence untouched).
- **FR-12.** Per-user scan **rate limit** (5 scans/user/hour, §18) to protect the shared GitHub token budget and discourage abuse; exceeding it → `429 rate_limited_local` with a retry hint (distinct from GitHub's own limit). The limit counts **every attempt, including failed ones** (C-4) via an append-only `github_scan_attempt` table, so repeated `GithubUnavailable` retries cannot bypass it.

## 6. Non-functional requirements
- NFR-1. Zero AI/LLM calls, zero new external services beyond the existing GitHub REST client.
- NFR-2. Deterministic and reproducible: same scan input → same signals (`github_signals` is pure).
- NFR-3. RLS on every new table; a wrong-user access test is mandatory (Constitution §11.1).
- NFR-4. GitHub token never leaves the server, never logged, never stored on a row (reuse `github_service` guarantees).
- NFR-5. Maintainable: the service is thin orchestration; all scoring stays in `api/rules/`.

## 7. User journey
1. Student opens GitHub Check (from the profile/app shell — depends on auth slice, ASM-1).
2. Enters username/URL; sees the consent explanation ("read-only, public repos, forks skipped, we store what we read; we take the account on your word and don't yet verify you own it"); ticks consent.
3. Submits → loading state while the scan runs (bounded, §18).
4. Success → list of Demonstrated skills, each expandable to its source repos + matched detail, with the "explain it in an interview to Verify" note.
5. Failure → actionable message + retry; nothing saved.
6. Returning later → latest results shown; "Re-scan" available.

## 8. UI/UX behavior (incl. loading/empty/error, 390px, a11y)
- **Input state:** username field + consent toggle (reuses the `ConsentToggles` pattern/`role=switch`); Scan button disabled until consent is on and field non-empty.
- **Loading:** `Spinner` + "Reading your public repositories…"; the button is disabled; `aria-live=polite` status.
- **Empty (no signals):** honest `EmptyState` — "We scanned N repos and didn't find a clear signal yet. That's not a judgment — it just means nothing matched the eight checks. Explaining your work in an interview can still Verify a skill." (Rule 1 — never imply the student is unskilled.)
- **Success:** a list; each row = skill name + `Demonstrated` chip + an **"unverified — Verify in an interview"** sub-label (C-1) + "seen in `<repo>` (`<detail>`)". A one-time banner explains the account is self-asserted and the interview is how a skill gets Verified. No numeric comparison to anyone else (Rule 4).
- **Error:** `ErrorCard` with the `actionable_message` verbatim (e.g. rate-limit, user-not-found, no public repos) + Retry.
- **390px / a11y:** mobile-first, matches ratified tokens; chips and source details reachable by keyboard; status changes announced; axe-clean (consistent with CHECKPOINT-8 bar).

## 9. Frontend responsibilities
- Collect username + consent; call `POST /api/consents` (scope `github_scan`) **then** the scan endpoint (consent-before-action, mirrors the interview Begin flow).
- Render skills/evidence read-only from the API; never compute or re-interpret signals client-side (Rule 3).
- Surface the Demonstrated→Verified explanation and the source of each signal.
- `web/lib/githubCheck.ts`: typed `runScan()` / `fetchLatest()` + an `ApiError` carrying the backend `reason`/`actionable_message` (mirrors `web/lib/interview.ts`).

## 10. Backend responsibilities
- `api/services/github_check_service.py` (new): orchestrate consent-check → rate-limit-check (record a `github_scan_attempt`) → `scan_github` → adapt → `score_github_signals` → persist `github_scan` → **reconcile** `skill_evidence` github layer (upsert detected, delete absent, C-3) honouring the `skill_precedence` rule (never touch a non-github row, C-5/C-7) → return a view model with `verified:false` on each signal (C-1). Thin; **no scoring/precedence logic of its own** — it applies `github_signals` + `skill_precedence`.
- Wire the existing `skill_evidence_service` stub to the real `skill_evidence` table for the **github layer only** (the interview writeback stays a no-op stub until its own slice; C-5 coordination note in §22).
- Enforce the local per-user rate limit (counting attempts incl. failures) and the consent gate server-side.
- All DB access via the RLS data-access layer (`api/services/db.py`), `user_id`-scoped.

## 11. API contracts (paths, request/response schemas, status codes, authz)
All require a valid Supabase JWT (ASM-1); all rows are `auth.uid()`-scoped by RLS; every endpoint gets a wrong-user 403/empty test.

- **`POST /api/github-check/scan`**
  - Body: `{ "username_or_url": string }`
  - `200`: `{ "scan_id": uuid, "scanned_repo_count": int, "skills": [ { "skill": str, "status": "Demonstrated", "points": 0.8, "verified": false, "evidence": [ {"repo": str, "detail": str} ] } ], "rules_version": str, "scanned_at": iso }` (`verified:false` per C-1)
  - `409 consent_required` — no granted `github_scan` consent.
  - `422` — unparseable username (FastAPI/validation) or `GithubUnavailable(reason="unexpected_error")` on a bad URL.
  - `429 rate_limited_local` — local per-user scan cap hit (`{reason, retry_after_s}`).
  - `502/503` — `GithubUnavailable`: body `{ "reason": "rate_limited|no_public_repos|user_not_found|network_error|unexpected_error", "actionable_message": str }`. Nothing persisted.
- **`GET /api/github-check/latest`**
  - `200`: the current **persisted github layer** read from `skill_evidence` (the reconciled truth after FR-8), **not** a re-scoring of `raw_json` (C-3); same skill shape as the scan `200`, plus the most recent `github_scan` `scan_id`/`scanned_at` for provenance. `{ "scan_id": null, "skills": [] }` when the student has never scanned.
- **`DELETE /api/github-check`** (privacy control, FR-11)
  - `204`: deletes the user's `github_scan` rows and `source='github'` `skill_evidence` rows. Verified (interview) evidence is untouched.

## 12. Database changes (tables, columns, RLS, migrations, provenance/versioning)
Two new migrations (depend on 0001/0003; auth.users exists). Conventions copied from `interview_scan` (append-only source record) and the standard §7.1 columns.

**Migration `db/migrations/0008_skill_evidence_github_scan.sql`:**

- **`github_scan`** — source record, immutable (append-only), one row per scan:
  - `id uuid pk`, `user_id uuid not null → auth.users on delete cascade`, `created_at timestamptz`.
  - `github_username text not null`, `raw_json jsonb not null` (the `GithubScan` asdict), `scanned_repo_count int not null`, `fetched_at timestamptz not null default now()`.
  - RLS: SELECT/INSERT where `user_id = auth.uid()`; **no UPDATE** (immutable); DELETE allowed (privacy control FR-11) where `user_id = auth.uid()`.
- **`github_scan_attempt`** — append-only rate-limit ledger (C-4), one row per scan **attempt** incl. failures:
  - `id uuid pk`, `user_id uuid not null → auth.users on delete cascade`, `created_at timestamptz`.
  - `outcome text not null check (outcome in ('ok','github_unavailable','consent_required'))`. The limiter counts rows in the last hour (§18); because failures land here too, repeated `GithubUnavailable` retries cannot bypass the cap (resolves the FR-9 "failed persists nothing" contradiction — the *scan* persists nothing, the *attempt* is still counted).
  - RLS: SELECT/INSERT where `user_id = auth.uid()`; **no UPDATE** (append-only); DELETE only via the FR-11 privacy path / cascade.
- **`skill_evidence`** — the minimal real table this feature owns (later extended by the Career Digital Twin spec):
  - `id uuid pk`, `user_id uuid not null → auth.users on delete cascade`, `created_at timestamptz`.
  - `skill text not null`, `source text not null check (source in ('github','interview','resume'))`, `status text not null`, `points numeric not null`, `evidence_json jsonb` (github rows carry `verified:false` + the `{repo,detail}` list, C-1), `scan_id uuid references github_scan(id) on delete set null` (null for non-github sources), `rules_version text`, `prompt_version text`, `source_date date`.
  - **Uniqueness:** `UNIQUE(user_id, skill, source)` — **upsert-latest** (OQ-1): a re-scan updates the github-layer row (new `scan_id`/`evidence_json`/`source_date`) rather than piling duplicates; the immutable *scan* history lives in `github_scan`.
  - **Re-scan reconciliation (C-3/FR-8):** in one transaction the service upserts detected github skills **and deletes github rows whose skill is absent from the new scan**, so a stale Demonstrated (from a since-deleted repo) does not linger. Only `source='github'` rows are affected.
  - RLS: SELECT/INSERT/UPDATE/DELETE where `user_id = auth.uid()`.
  - **Precedence is computed at read time**, not stored: effective status per skill = the highest-precedence **present** layer, ordered by **source** `interview>github>resume` (NOT by points — C-7, so an interview `Needs improvement` outranks a github `Demonstrated`; deliberate per IMPL §3 "test > repo > resume"). The service never deletes/edits a non-github (higher-precedence) row when writing the github layer (FR-7).

**Migration `db/migrations/0009_consent_scope_github_scan.sql` (C-2):** alter the `consent_grant.scope` CHECK constraint (defined in 0003 as `check (scope in ('mic','save_recording','keep_clip','publish_clip'))`) to additionally allow `'github_scan'`; reversible down restores the four-value CHECK. Without this the Python-enum change alone fails the DB CHECK at insert time.

- RLS isolation self-test fixture appended (same shape as 0002): as user B, A's rows return 0 / writes rejected, on **all three** new tables.

## 13. AI workflow changes — **none**
No prompts, schemas, providers, or model routing. This feature is deterministic end-to-end (Rule 3). Explicitly called out so the manager audit confirms "no unnecessary AI/LLM calls."

## 14. External integrations
GitHub REST v3 (public), **only** via the existing `github_service.scan_github`. Optional server-side `GITHUB_TOKEN` lifts the rate limit (never client-exposed). No new integrations.

## 15. Security and privacy requirements
- Consent-gated (Rule 5): granular `github_scan` scope, append-only grant/revoke (reuse the `consent_grant` table + `ConsentScope`; add the `github_scan` value — profile-scoped, `session_id` null, which `ConsentRequest` already allows — **and** alter the DB CHECK, C-2/migration 0009).
- **Unverified ownership (C-1):** the GitHub account is self-asserted; the feature never claims to have verified the student owns it. Every signal is stored and shown as unverified (`verified:false`), and no downstream feature treats a github-only skill as proven. OAuth-based ownership proof is future work (NG2).
- RLS on all three new tables; mandatory wrong-user test (Constitution §11.1, FR-I6).
- Token: server-side only, never logged/stored/returned (inherited from `github_service`).
- Only **public** data is read; the feature requests no private scopes.
- Local rate limit counting **every attempt incl. failures** (C-4, `github_scan_attempt`) to prevent a student (or a stolen token) from hammering GitHub or running up cost/abuse — failed-scan retries cannot bypass it.
- **Revocation ≠ deletion (C-6):** revoking `github_scan` consent stops future scans but does not auto-delete already-derived data; the UI surfaces the explicit `DELETE /api/github-check` action at the revoke point so the student's choice is informed. Deletion is scoped to `source='github'` + the user's scan rows; interview-Verified evidence is separate and untouched.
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

Invariant: **a failed scan persists no scan/evidence** — but it **does** record a `github_scan_attempt` row so the rate limit counts it (C-4).

## 17. Edge cases
- Mixed case / trailing slash / `.git` URL → resolved by `scan_github`.
- Re-scan after deleting a repo: the dropped skill's github row is **removed** by reconciliation (C-3/FR-8); a previously Verified skill for the same skill stays Verified (FR-7).
- **Unverified ownership (C-1):** a student enters a famous/other account → signals are still recorded but as `verified:false` and framed "unverified — Verify in an interview"; no downstream feature treats them as proven.
- A skill Demonstrated by github and also Claimed on resume → effective = Demonstrated (github > resume). A skill with an interview `Needs improvement` and a github `Demonstrated` → effective = `Needs improvement` (interview > github by source, C-7).
- Same skill in several repos → one evidence row (github layer), multiple `{repo, detail}` items (dedup handled by the rule).
- Student with a token-less server at GitHub's 60/hr limit mid-scan → partial enrichment degrades gracefully inside `github_service`; if the repos call itself 403s, `GithubUnavailable` → nothing saved (but the attempt is counted).

## 18. Performance expectations (incl. token/latency/cost budget)
- No token/LLM cost (no AI).
- A scan is up to ~5 repos × a few REST calls each; each call has a 10s timeout in `github_service`. **Synchronous** request with an overall soft budget and a clear loading state for R1. Typical p50 a few seconds; worst case tens of seconds on a cold, token-less limit. **OQ-2:** if p95 proves too slow in practice, promote to a background job + poll (same 202→poll pattern as the interview report); recommend shipping synchronous first and measuring.
- Local rate limit: **5 scans/user/hour** (tunable named constant; protects the shared token), counted as rows in `github_scan_attempt` in the trailing hour — **attempts incl. failures** (C-4), so the ledger survives restarts/instances (DB-backed, not in-memory).

## 19. Observability requirements
- Structured logs (no token, no PII beyond the public username): scan requested/succeeded/failed with `reason`, repo count, duration, and `rules_version`. Count local-rate-limit rejections. One log line per scan outcome; errors carry the `reason` code for dashboarding.

## 20. Testing and evaluation strategy (unit/integration/e2e + isolation)
- **Unit:** `github_signals` already covered (32 tests). New: the service adapter (`GithubScan`→asdict→rule); `skill_precedence` (by-source order; **interview `Needs improvement` outranks github `Demonstrated`**, C-7; github never downgrades a non-github row, C-5); consent gate; rate limiter counting **attempts incl. failures** (C-4); "failed scan persists no scan/evidence but records an attempt"; github rows carry `verified:false` (C-1).
- **Integration (live-DB, mocked GitHub):** scan→persist→read-back `latest` (reads persisted layer, C-3); RLS **wrong-user** test on **all three** new tables (0 rows / rejected writes); **re-scan reconciliation** — a dropped skill's github row disappears while a **seeded interview/Verified row for the same skill survives** (C-3/C-5); delete path scoped to `source='github'` leaves interview evidence intact; each `GithubUnavailable` reason → no scan/evidence rows (attempt row present).
- **Contract:** every route has a wrong-user 403/empty test (Constitution §11.1). GitHub client is mocked (no network in CI).
- **No AI evals** (no AI). No new security-sensitive AI surface; Phase-7 red-team focuses on token-handling + RLS + consent + the deletion scope + the attempt-ledger bypass.

## 21. Acceptance criteria (the feature's "Done when")
- **AC-1.** A consented scan of a fixture profile yields exactly the signals `github_signals` detects, each with correct source evidence, persisted with provenance. *(integration)*
- **AC-2.** Demonstrated is the only status this feature ever writes; Verified is never produced. *(unit/integration)*
- **AC-3.** A pre-existing non-github (interview/Verified) skill row is unchanged and its effective status is not downgraded by a scan that detects the same skill as a repo signal. *(unit/integration — the §7.5 guard, C-5)*
- **AC-4.** No consent → `409`, no scan call, no scan/evidence persisted. *(integration)*
- **AC-5.** `GithubUnavailable` for each `reason` surfaces the actionable message and persists no scan/evidence (an attempt row is recorded). *(integration)*
- **AC-6.** Wrong-user cannot read/write any of the three new tables (RLS). *(integration — mandatory gate)*
- **AC-7.** Local rate limit returns `429 rate_limited_local` past the cap, counting **failed attempts too** (C-4). *(unit/integration)*
- **AC-8.** Delete path removes github-layer data only; interview evidence survives. *(integration)*
- **AC-9.** Zero AI/LLM calls and zero new external integrations introduced. *(code review / audit)*
- **AC-10.** A re-scan that no longer detects a skill **removes** that skill's github row (reconciliation), while an untouched skill's row is upserted with the new `scan_id`. *(integration — C-3)*
- **AC-11.** Every github signal is persisted and returned with `verified:false` and surfaced with the "unverified — Verify in an interview" label; no downstream field treats it as proven. *(unit/integration — C-1)*
- **AC-12.** Precedence is by source: an interview `Needs improvement` effective-outranks a github `Demonstrated` for the same skill. *(unit — C-7)*
- **AC-13.** Adding `github_scan` consent works against the live DB CHECK (migration 0009); a null-`session_id` grant persists and an unknown scope still 422s. *(integration — C-2)*

## 22. Dependencies
- **Merged / exists:** `api/rules/github_signals.py` (PR #26), `api/services/github_service.scan_github`, `api/services/db.py` RLS layer, `ConsentScope`/`consent_grant` consent machinery, UI primitives + tokens (CHECKPOINT-8).
- **Owner-gated (ASM):** **ASM-1** Supabase auth/JWT + app shell (the unbuilt auth slice) must land first — this feature needs an authenticated user and RLS `auth.uid()`. Until then the service/tests run against the existing JWT-verification path with test users; the UI integrates after the auth slice.
- **This spec owns:** migration 0008 (`skill_evidence`, `github_scan`, `github_scan_attempt`) + migration 0009 (consent scope CHECK, C-2), and wiring the `skill_evidence_service` stub to the real github-layer table.
- **Cross-lane coordination (C-5):** when the interview skill-status writeback is wired to the real table (a later slice, currently a no-op stub), it MUST use this same `skill_evidence` table + `UNIQUE(user_id,skill,source)` and honour the §7.5 confirm-before-downgrade rule for its own `source='interview'` rows. Recorded here so the two lanes converge rather than fork.
- **Downstream consumers:** job scan / job-verdict (reads effective skill points), one-next-step (reads points), interview grounding (already reads scans independently). The Career Digital Twin profile spec will extend `skill_evidence` (resume/test layers, profile UI).

## 23. Risks and assumptions
- **R1 (false Demonstrated):** mitigated by conservative detectors (Rule 1) + the "interview to Verify" framing; thresholds tunable post-launch (IMPL §11).
- **R2 (repo-level attribution overclaims ownership):** honored at repo level per `github_service`; UI says "seen in `<repo>`", not "you personally committed this." (NG1.)
- **R3 (slow synchronous scan):** OQ-2 background-job upgrade if p95 is poor.
- **R4 (owning `skill_evidence` before the Twin spec):** mitigated by keeping the table minimal and source-layered so the Twin spec extends, not rewrites, it. (Owner decision 2026-12-23.)
- **R5 (unverified GitHub ownership, C-1):** a student can enter an account they don't own and surface others' code as signals. Mitigated for R1 by (a) `verified:false` + explicit "unverified — Verify in an interview" framing everywhere, (b) no downstream feature treating github-only skills as proven, (c) the interview as the real Verify gate. Residual risk accepted for R1; GitHub-OAuth ownership proof is the planned mitigation (NG2, future ADR).
- **ASM:** auth slice first (ASM-1); `test>repo>resume` precedence (IMPL §3, by source not points) is authoritative; only public repos; post-launch threshold tuning expected.

### Open questions — RESOLVED (owner, 2026-12-23)
- **OQ-1 → upsert-latest.** `skill_evidence` github layer is `UNIQUE(user_id, skill, source)` and upserted per scan; immutable scan history lives in `github_scan`.
- **OQ-2 → synchronous.** `POST /scan` runs synchronously with a loading state for R1; a 202→poll background-job upgrade is a deferred follow-up only if p95 proves poor (R3/§18).
- **OQ-3 → 5 scans/user/hour** local cap (tunable named constant).

---
**Constitution check:** Five Rules upheld — Rule 1 (no invention: conservative signals, failed scan persists nothing, honest empty state, **and unverified github ownership is labelled `verified:false`, never claimed as proven — C-1**); Rule 2 (source: every signal carries repo + detail); Rule 3 (rules decide: all scoring in `github_signals` + `skill_precedence`, zero AI); Rule 4 (no hiring odds / no cross-student comparison); Rule 5 (granular `github_scan` consent, append-only; revocation≠deletion made explicit — C-6). Provenance stored (`rules_version`, `scan_id`, date). RLS + wrong-user test on **all three** new tables (mandatory gate). No silent overwrite: scans are immutable source records; re-scan reconciles only the github layer (C-3); a non-github/Verified row is never downgraded by a repo signal (§7.5, C-5). Precedence is by source, not points (C-7). Interview remains the only LangGraph/AI path — this feature adds none.
