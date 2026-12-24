# Manager Review: Auth & App Shell (R1 foundation)

**Reviewer:** Engineering Manager (Opus 4.8) · **Date:** 2026-12-23 · **Independent review by:** same model authored `spec.md`/`tasks.md` in the system-architect role; this audit is deliberately adversarial, and the security items (C-3 service-key guard, the live RLS smoke) are flagged for the Phase-7 security-redteam-engineer + owner, not self-cleared.

**Artifacts reviewed:** `spec.md` (§1–23, DRAFT) and `tasks.md` (12 tasks + 1 checkpoint). Owner decision on file: sign-in = **email + password** (2026-12-23).

## Decision
**`APPROVED` — Specification gate PASS.** The slice is correctly scoped (frontend auth + app shell only; backend `api/deps.py` + RLS already done and explicitly untouched), stack-faithful (Supabase, no ADR), and constitutionally clean (no AI, anon-key-only, non-leaky errors, public Proof Card preserved). Two design-correctness issues the audit raised (C-1 non-React token source, C-2 central token/401 wrapper) were **folded into the spec/tasks during authoring** rather than deferred — recorded below for traceability. Phase-4 may begin at `T-AUTH-DEP-1`, with the live sign-in + RLS isolation smoke owner-gated (§25) at CHECKPOINT-AUTH.

## Constitutional audit
- **Five Rules:** Rule 1 — honest non-leaky errors, loud config failure, no fabricated session. ✓ Rule 2 — n/a (no verdicts; provenance is the backend's). ✓ Rule 3 — **no AI**; deterministic client auth; a guard test asserts no AI import in `web/` auth files. ✓ Rule 4 — no hiring odds anywhere. ✓ Rule 5 — consent unaffected; auth is precisely what makes per-student consent + RLS meaningful. ✓
- **Data isolation:** `api/deps.py` (JWT verify) + RLS are authoritative and **unchanged** (NG5); the slice only produces/carries the JWT. Only the **anon/publishable** key ships client-side; the **service-role key is guarded out of `web/`** (T-AUTH-GUARD-1 / AC-6). ✓
- **No silent overwrite:** n/a (no persisted app data written here). Public Proof Card (`/proof`) stays login-free (FR-7/AC-9). ✓
- **Fixed stack / ADR:** Supabase Auth via `@supabase/supabase-js` is within the fixed stack — no ADR. ✓

## Challenges raised (independent audit)
- **C-1 — a non-React fetch wrapper can't use hooks (design correctness). [folded]** `authedFetch` lives in `web/lib/apiClient.ts` as a plain function, so it cannot read the token via `useAuth()` nor redirect via `useRouter()`. Left as first drafted ("AuthProvider exposes authedFetch via a hook") it would not actually work for the non-component call path. **Folded:** a module-level zustand `web/stores/authStore.ts` (matching the repo's `sessionStore` precedent) holds the token + `signOut`; the AuthProvider syncs it; `authedFetch` reads `getState()` and, on 401, calls store `signOut` + `window.location.assign('/login')` — both non-hook-safe (FR-4/5/10, T-AUTH-2).
- **C-2 — token threading was fragile (DRY/robustness). [folded]** The first cut passed `accessToken` as `authToken` per call site — easy to forget, and 401 handling would scatter. **Folded:** a single `authedFetch` supplied via the libs' existing `fetchImpl` param centralises token attachment and 401 handling in one tested place; no lib code changes (they already accept `fetchImpl`).
- **C-3 — service-role key leakage (security, flagged for Phase 7).** The one catastrophic failure mode here is a service-role key reaching the client bundle. Mitigated by `.env.example` documenting only `NEXT_PUBLIC_*` (T-AUTH-DEP-1) and a **guard test** that fails if a service-role key string or an AI import appears in `web/` (T-AUTH-GUARD-1). The security-redteam-engineer must confirm the guard actually catches a planted key at CHECKPOINT-AUTH. Not a blocker; a required verification.
- **C-4 — account enumeration / leaky sign-up (privacy).** Supabase's default messages can reveal whether an email is registered. §15/§16/§17 specify single non-leaky copy for sign-in; sign-up enumeration is acknowledged as a residual R1 risk (§17). Acceptable for R1; revisit if a stricter posture is wanted. Recorded.
- **C-5 — token-in-localStorage / XSS (risk, accepted).** supabase-js default. Mitigated by a clean no-`dangerouslySetInnerHTML` posture (none introduced) and lean deps. Accepted for R1 (§23 R1); a stricter storage is future hardening.
- **C-6 — email confirmation needs email delivery (owner/devops).** If confirmation is on but delivery isn't configured, sign-up strands the user. The UI handles both confirmation-on/off states (FR-2/§16), and delivery config is called out as owner-gated (T-AUTH-UP-1 / §14). Clear; no change.
- **Over-engineering check:** appropriately minimal (12 tasks) — login, provider, guard, shell, wrapper, one guard test. The zustand store is the smallest thing that makes the non-React wrapper correct (C-1), not gold-plating. ✓
- **Duplicate functionality:** none — reuses `api/deps.py`, the libs' `fetchImpl`, UI primitives, and the zustand precedent. ✓
- **Unnecessary AI/LLM calls:** none; explicitly guarded (AC-6). ✓

## Required changes (verification, not redesign)
1. **C-3:** at CHECKPOINT-AUTH the security-redteam-engineer confirms the guard test red-flags a planted service-role key (not just passes on a clean tree).
2. **Owner-gated (T-AUTH-UP-1 / §25):** provide the Supabase project (anon URL+key), enable email auth, configure email delivery if confirmation is on; then run the live sign-in happy path + the **two-user RLS isolation smoke**. These are the only steps that can't complete offline.

No spec re-authoring required (C-1/C-2 already folded). The plan may proceed to Phase 4.

## Gate record
- **Specification gate: PASS (2026-12-23)** — `APPROVED`. C-1/C-2 folded during authoring; C-3 is a CHECKPOINT verification; the live sign-in + RLS smoke are owner-gated (§25). Phase 4 begins at `T-AUTH-DEP-1`.
- **Implementation / Testing / Security gate: CONDITIONAL PASS (2026-12-24)** — see CHECKPOINT-AUTH below. All offline criteria PASS; formal `APPROVED` awaits the owner-gated live runs.
- Release gate: not entered.

---

# CHECKPOINT-AUTH — Implementation / Testing / Security review

**Reviewers:** Engineering Manager + security-redteam-engineer (Opus 4.8) · **Date:** 2026-12-24 · **Scope:** the implemented Auth & App-Shell slice as merged to `main`.

**Artifacts reviewed:** merged PRs **#33** (T-AUTH-DEP-1 + T-AUTH-1: `@supabase/supabase-js`, `.env.example`, `supabaseClient.ts`, `auth.ts`), **#34** (T-AUTH-2: `AuthProvider`, `authStore`, `apiClient`/`authedFetch`), **#35** (T-AUTH-3: `RequireAuth`), **#37** (T-AUTH-4: `LoginForm` + `/login`), **#38** (T-AUTH-5: `AppShell` + `layout.tsx` wiring + the lazy-client build-safety fix), **#39** (T-AUTH-6: page wiring to `authedFetch`/context token + `RequireAuth` guards), **#40** (T-AUTH-GUARD-1: the service-role/AI import guard). Supporting: **#36** restored the GitHub Check FE (dropped in the earlier #31 merge) so T-AUTH-6 could wire it.

## Decision
**`CONDITIONAL PASS`.** Every offline acceptance criterion is met and verified by executed tests; the slice is constitutionally clean (no AI, anon-key-only, non-leaky errors, Proof Card still public) and introduced **no backend change**. The **only** outstanding items are the owner-gated live runs (AC-1/AC-2 live, the real-user half of AC-3, and the two-user RLS isolation smoke), which need a provisioned Supabase project (T-AUTH-UP-1 / §25). Formal `APPROVED` is withheld until those run green once creds exist.

## Evidence (executed)
- **Full web suite: 190 pass / 37 suites** on `main` (2026-12-24); `tsc` clean; `next lint` clean; `next build` prerenders all 10 routes.
- No backend change: `api/deps.py` + RLS untouched (NG5).

## Acceptance-criteria audit
| AC | Status | Evidence |
|----|--------|----------|
| **AC-1** sign up / in / out (email+password) | **PASS (unit) · live PENDING** | `auth.ts` signIn/signUp/signOut + non-leaky mapping tested with a fake client (#33); `LoginForm` drives all paths (#37). Live happy-path owner-gated. |
| **AC-2** session persists on reload + auto-refresh | **PARTIAL (live PENDING)** | `AuthProvider` restores via `getSession()` + tracks `onAuthStateChange` (#34, 6 tests); supabase-js owns refresh. Reload-persistence is a live check. |
| **AC-3** every authed call carries the JWT via one `authedFetch`; GitHub Check works signed-in | **PASS (offline) · real-user live PENDING** | `authedFetch` attaches Bearer + central 401 (#34); `GitHubCheck` routes all lib calls through `fetchImpl=authedFetch` with a forwarding test (#39); interview/report carry the context token (WS needs the string). |
| **AC-4** `RequireAuth` redirect + spinner, no flash; `/` `/proof` unguarded | **PASS** | RequireAuth 4 tests incl. no-flash (#35); github-check page-guard test (#39); build shows `/proof` lean/unguarded (90.6 kB, no auth import). |
| **AC-5** non-leaky errors; config-missing fails loudly | **PASS** | §16 error map tested (#33); `supabaseClient` throws a clear error when env is missing (#33). |
| **AC-6** anon key only; no service-role key / no AI import in `web/` | **PASS** | T-AUTH-GUARD-1 scanners + CI test (#40); **security-redteam verified red-when-planted end-to-end** (planted `SUPABASE_SERVICE_ROLE_KEY` in `apiClient.ts` → tree scan failed → reverted). Closes **C-3**. |
| **AC-7** 401 clears session + routes once, no retry | **PASS** | `authedFetch` 401 test: `onUnauthorized` called once, no retry (#34). |
| **AC-8** app shell both states, axe-clean 390px | **PASS** | AppShell 5 tests incl. axe both states (#38). |
| **AC-9** Proof Card path public, no regression | **PASS** | `/proof` never wrapped; bundle unchanged (#38/#39 builds). |

## Security sign-off (redteam)
- **C-3 (service-role key leakage) — CLEARED.** The guard forbids the dangerous key forms (env var, `service_role` claim, camelCase) while allowing the intentional hyphenated safety comment and provider prose; verified it goes red on a planted key, not merely green on a clean tree.
- **No AI import** in `web/` auth files — asserted by the same guard (Rule 3). ✓
- **Anon-key-only bundle** — `.env.example` documents only `NEXT_PUBLIC_*`; no service-role reference ships. ✓
- **Build-safety note (new, benign):** T-AUTH-5 made `AuthProvider` resolve the Supabase client lazily (browser-only) so the static export prerenders without env — reviewed, correct, no security impact (tests still inject a client).
- Residual risks unchanged and accepted for R1: **C-4** sign-up enumeration (§17), **C-5** token-in-localStorage/XSS (clean no-`dangerouslySetInnerHTML` posture) — no new exposure introduced.

## Remaining to reach formal APPROVED (owner-gated — T-AUTH-UP-1 / §25)
1. Provision a Supabase project: `NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY`, **enable email auth**, configure email delivery if confirmation is on; backend `SUPABASE_JWT_SECRET`/`SUPABASE_URL` set.
2. Live happy path: sign-up → confirm → sign-in → reload-persists → sign-out (AC-1/AC-2).
3. **Two-user RLS isolation smoke:** two real users each see only their own data (the data-isolation guarantee this slice carries the JWT for).

On those three passing, CHECKPOINT-AUTH flips to `APPROVED` and **ASM-1 closes** — unblocking GitHub Check `CHECKPOINT-1` (apply migrations 0008/0009 + service/routes) and every remaining R1 student screen.
