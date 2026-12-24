# Tasks: Auth & App Shell (R1 foundation)

Spec: `./spec.md` · Status vocab: NOT_STARTED · IN_PROGRESS · BLOCKED · IN_REVIEW · APPROVED · COMPLETED

TDD discipline: each implementation task is preceded by a failing-test task; implementation starts only once tests are red. **No AI anywhere** (Rule 3). **No backend change** — `api/deps.py` is done and must not be touched. Everything builds + unit-tests against an **injectable fake Supabase client**; live sign-in + the RLS isolation smoke are owner-gated (§25, real project creds).

**Owner decision (2026-12-23):** sign-in method = **email + password**. Recruiters stay login-free.

**Design note:** the token + 401 handling live in ONE auth-aware fetch wrapper (`web/lib/apiClient.ts` `authedFetch`), supplied to the existing libs via their built-in `fetchImpl` param — no per-call `authToken` threading (FR-5/FR-10). Because the wrapper is a plain function (not a component), it reads the token from a module-level zustand `web/stores/authStore.ts` (repo precedent: `sessionStore`) that the AuthProvider keeps in sync, and redirects on 401 via `window.location` — both non-hook-safe.

## Dependency flow
```
T-AUTH-DEP-1 (add @supabase/supabase-js + .env.example) ─┐
                                                          ├─> T-AUTH-TEST-1 ─> T-AUTH-1 (supabaseClient + auth.ts)
                                                          ├─> T-AUTH-TEST-2 ─> T-AUTH-2 (AuthProvider + authedFetch)
                                                          ├─> T-AUTH-TEST-3 ─> T-AUTH-3 (RequireAuth guard)
                                                          └─> T-AUTH-TEST-4 ─> T-AUTH-4 (LoginForm + /login)
T-AUTH-2 ─> T-AUTH-5 (AppShell + layout wiring) ─> T-AUTH-6 (wire GitHub Check page via authedFetch)
T-AUTH-GUARD-1 (CI guard: no service-role key / no AI import in web auth)  [parallel]
          └─────────────────────────────> [CHECKPOINT-AUTH] (manager + security; + owner-gated live sign-in & RLS smoke)
```

## BLOCKED / prerequisite (owner-gated — §25)

| ID | Blocking reason | Required |
|----|-----------------|----------|
| **T-AUTH-UP-1** | Live sign-in needs a real Supabase project. | Owner provides `NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY`, **enables email auth**, and (if confirmation on) configures email delivery; backend env `SUPABASE_JWT_SECRET`/`SUPABASE_URL` set. Until then: all code + unit/integration tests run against the **injectable fake client**; only the live sign-in + RLS isolation smoke at CHECKPOINT-AUTH wait on this. |

## Task table

| ID | Description | Owner agent | Depends on | Files / modules | Expected output | Acceptance (spec ref) | Required tests | Status |
|----|-------------|-------------|------------|-----------------|-----------------|-----------------------|----------------|--------|
| **T-AUTH-DEP-1** | Add `@supabase/supabase-js` to `web/package.json`; add `web/.env.example` documenting `NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY` (anon key only — never the service-role key). | frontend-engineer | — | `web/package.json`, `web/.env.example` | Dependency + documented env | Dep installs; `.env.example` lists only public vars; no service-role key referenced (FR-1/§15) | `npm ci` resolves; lint/build still green | COMPLETED |
| **T-AUTH-TEST-1** | Failing tests: `supabaseClient` throws a clear error when env is missing and returns a singleton when present (injectable); `auth.ts` maps GoTrue outcomes → non-leaky user messages (wrong creds → "Email or password is incorrect."; unconfirmed; network) and returns a typed result. Fake client only. | qa-test-engineer | T-AUTH-DEP-1 | `web/lib/__tests__/auth.test.ts` | Red test file (AC-1/AC-5) | Covers env-missing loud failure + the §16 error map; no live calls | Tests defined and failing | COMPLETED |
| **T-AUTH-1** | Implement `web/lib/supabaseClient.ts` (singleton from `NEXT_PUBLIC_*`, injectable; loud error if missing) + `web/lib/auth.ts` (`signIn`/`signUp`/`signOut` + non-leaky error mapping). | frontend-engineer | T-AUTH-TEST-1 | `web/lib/supabaseClient.ts`, `web/lib/auth.ts` | Passing auth lib | T-AUTH-TEST-1 green; only anon key used; tokens never logged (FR-1/2/3) | T-AUTH-TEST-1 green; `tsc` clean | COMPLETED |
| **T-AUTH-TEST-2** | Failing tests: `AuthProvider` state machine (loading → signed_in when a session resolves, → signed_out after signOut, reacts to `onAuthStateChange`), exposes `accessToken`, and `authedFetch` attaches `Authorization: Bearer <token>` + on a fake 401 clears session and routes to `/login` once (no retry). Fake client + fake fetch + mocked router. | qa-test-engineer | T-AUTH-DEP-1 | `web/context/__tests__/AuthProvider.test.tsx`, `web/lib/__tests__/apiClient.test.ts` | Red tests (AC-2/AC-3/AC-7) | Covers state transitions, token attach, central 401 → signOut+redirect once | Tests defined and failing | COMPLETED |
| **T-AUTH-2** | Implement `web/stores/authStore.ts` (zustand: `token` + `signOut`, synced by the provider) + `web/context/AuthProvider.tsx` (context `{session,user,accessToken,status,signIn,signUp,signOut}`, subscribes to `onAuthStateChange`, restores persisted session, mirrors token+signOut into the store) + `web/lib/apiClient.ts` (`authedFetch`: reads token from `authStore.getState()`, attaches Bearer, central 401 → store signOut + `window.location.assign('/login')` once; `useAuthedFetch()` hook). | frontend-engineer | T-AUTH-TEST-2, T-AUTH-1 | `web/stores/authStore.ts`, `web/context/AuthProvider.tsx`, `web/lib/apiClient.ts` | Passing store + provider + wrapper | T-AUTH-TEST-2 green; token is the single source (store); 401 handled once via non-hook path (FR-4/5/10) | T-AUTH-TEST-2 green; `tsc` clean | COMPLETED |
| **T-AUTH-TEST-3** | Failing tests: `RequireAuth` renders a spinner while `loading`, redirects to `/login` when `signed_out` (mocked router, asserts no protected child rendered — no flash), renders children when `signed_in`; a `redirect` query param preserves the intended path. | qa-test-engineer | T-AUTH-DEP-1 | `web/components/auth/__tests__/RequireAuth.test.tsx` | Red tests (AC-4) | Spinner/redirect/children branches + no-flash assertion | Tests defined and failing | COMPLETED |
| **T-AUTH-3** | Implement `web/components/auth/RequireAuth.tsx` using the AuthProvider; public routes `/` and `/proof` never wrap it. | frontend-engineer | T-AUTH-TEST-3, T-AUTH-2 | `web/components/auth/RequireAuth.tsx` | Passing guard | T-AUTH-TEST-3 green; no protected-content flash; `/` `/proof` unguarded (FR-6/7) | T-AUTH-TEST-3 green | COMPLETED |
| **T-AUTH-TEST-4** | Failing tests: `LoginForm` disables submit until email+password non-empty; toggles sign-in/sign-up; calls the injected auth fn; shows the §16 error (role=alert, focus moves to it); shows the sign-up "check your email" banner; axe-clean at 390px. | qa-test-engineer / uiux-design-engineer | T-AUTH-DEP-1 | `web/components/auth/__tests__/LoginForm.test.tsx` | Red tests (AC-1/AC-5/AC-8) | All states + a11y at 390px; injected auth fn (no live) | Tests defined and failing | COMPLETED |
| **T-AUTH-4** | Implement `web/components/auth/LoginForm.tsx` + route `web/app/login/page.tsx` (email+password, sign-in/sign-up toggle, confirmation state, non-leaky errors, ratified tokens, 390px). | frontend-engineer + uiux-design-engineer | T-AUTH-TEST-4, T-AUTH-1 | `web/components/auth/LoginForm.tsx`, `web/app/login/page.tsx` | Passing login screen | T-AUTH-TEST-4 green; `tsc`+lint+build clean; axe 390px (FR-2/3, §8) | T-AUTH-TEST-4 green | COMPLETED |
| **T-AUTH-5** | Implement `web/components/shell/AppShell.tsx` (brand; signed-in: email + nav to `/github-check` `/interview` + Sign out; signed-out: Sign in; 390px) and wrap the app in `web/app/layout.tsx` with `AuthProvider` + `AppShell`. Keep `/` and `/proof` renderable signed-out. | frontend-engineer + uiux-design-engineer | T-AUTH-2 | `web/components/shell/AppShell.tsx`, `web/app/layout.tsx` | Passing shell + wired layout | Shell renders both states; axe 390px; public routes still render signed-out (FR-8/AC-8/AC-9) | Component test: signed-in vs signed-out nav; axe 390px | COMPLETED |
| **T-AUTH-6** | Wire the GitHub Check page (and the interview pages where they call the libs) to use `authedFetch`/the auth token from context (FR-9); wrap protected pages in `RequireAuth`. | frontend-engineer | T-AUTH-2, T-AUTH-3 | `web/app/github-check/page.tsx` (+ interview pages) | Signed-in pages use the token | GitHub Check page passes `authedFetch` as `fetchImpl`; page is guarded (AC-3) | Component/integration: page uses the injected authed fetch; guard redirects when signed out | COMPLETED |
| **T-AUTH-GUARD-1** | Add a CI/lint assertion that `web/` contains **no service-role key reference** and **no AI/LLM import** in the auth files (defense-in-depth, §15/AC-6). | security-redteam-engineer | T-AUTH-DEP-1 | `web/` test or lint script | Guard test | Fails if a service-role key string or an AI import appears in `web/` auth code (AC-6) | Guard test green on clean tree; red when a service key is planted | COMPLETED |
| **[CHECKPOINT-AUTH]** | APPROVED — manager + security-redteam review: only the anon key client-side, non-leaky errors, central 401, public routes unguarded, no backend change, no AI. **Owner-gated live steps:** real sign-up→confirm→sign-in→reload-persist→sign-out, and a two-user **RLS isolation smoke** (each sees only their own data). | manager + security-redteam-engineer | T-AUTH-1..6, T-AUTH-GUARD-1 | — | APPROVED in `review.md` | AC-1..AC-9 met; anon-key-only bundle; live sign-in + isolation smoke pass once creds provided | — | CONDITIONAL PASS (offline AC-1..AC-9 met + C-3 guard verified red-when-planted, 190 web tests green; live sign-in + 2-user RLS smoke owner-gated → formal APPROVED pending Supabase creds) |

## Integration checkpoints
- **CHECKPOINT-AUTH** is the slice gate; its **live** portion (real sign-in + RLS isolation smoke) is owner-gated on the Supabase project (T-AUTH-UP-1 / §25). All non-live tasks are fully reviewable + unit-green before then.

## Notes
- **Shared-file ownership:** `web/app/layout.tsx` (T-AUTH-5) and the GitHub Check page `web/app/github-check/page.tsx` (T-AUTH-6) are touched here — coordinate with any other FE change in flight. The existing API libs are **not** modified (they already accept `fetchImpl`); only call sites pass `authedFetch`.
- **No backend change:** `api/deps.py` + RLS are authoritative and untouched. This slice produces/carries the JWT, nothing more.
- **Reuse, don't duplicate:** UI primitives (`Spinner`/`Banner`/`ErrorCard`) + ratified tokens; the libs' `fetchImpl` injection; `api/deps.py` verification.
- **Unblocks:** closes the ASM-1 gate for GitHub Check UI integration and every future R1 student screen.
