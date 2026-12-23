# Spec: Auth & App Shell (R1 foundation)

**Status:** APPROVED · **Tier:** full-lane (auth/data-isolation — no fast lane, Constitution §21) · **Author:** system-architect · **Date:** 2026-12-23
**Feeds core loop?** Yes — the enabling foundation. Every student-facing step of the loop needs a signed-in user for RLS `auth.uid()`. This is **ASM-1**, the gate the GitHub Check UI and every other R1 screen wait on (Build Guide feature 1: "project setup + auth + RLS").

> Grounding. The **backend auth is already built**: `api/deps.py get_current_user` verifies a Supabase JWT (local HS256 via `SUPABASE_JWT_SECRET`, else GoTrue `GET /auth/v1/user`) and returns the user's `sub` (UUID), which services pass to `rls_session(user_id)`. The DB is RLS-isolated and live (migrations 0001–0009). So **this slice is the frontend auth + app shell** that produces and carries that JWT — not any new backend verification. Owner decision (2026-12-23): sign-in method = **email + password** (Supabase built-in; recruiters stay login-free).

---

## 1. Feature overview
A student signs up / signs in with email + password. The browser Supabase client holds the session, and its access-token JWT is attached to every API call so the backend resolves `auth.uid()` and RLS scopes all data to that student. A minimal **app shell** (top nav + sign-out) frames the signed-in experience and a **route guard** sends unauthenticated visitors to `/login` for protected pages. The public Proof Card (`/proof`) and the home page stay **login-free**.

## 2. Problem statement
Everything built so far assumes an authenticated `user_id` (GitHub Check, the interview, consents, the Proof Card picker). The backend already enforces this; the frontend has no way to actually log a student in, hold the session, or attach the token — so none of the R1 screens can run end-to-end for a real user. This slice closes that gap once, for every screen. It is the single blocker named ASM-1 across the GitHub Check tasks.

## 3. Goals and non-goals
**Goals**
- G1. Students can **sign up, sign in, and sign out** with email + password (Supabase Auth).
- G2. The **session persists** across reloads and the access token refreshes automatically (supabase-js default).
- G3. The access-token JWT is **attached to every authenticated API call** (the existing lib `authToken` param), so RLS works for a real user.
- G4. A **route guard** redirects unauthenticated users away from protected pages to `/login`; **public routes stay login-free** (`/`, `/proof`).
- G5. A minimal **app shell**: brand, nav to the R1 screens that exist, and a sign-out control; signed-out state shows a sign-in entry.
- G6. **No secret ever ships to the client** beyond the Supabase **anon/publishable** key (safe by design; RLS protects data).

**Non-goals (this slice)**
- NG1. OAuth / magic-link / GitHub login (future; the deferred GitHub Check C-1 option (b) pairs with GitHub OAuth later — out of scope here).
- NG2. The Career Digital Twin profile page/model, resume upload, job scan, etc. (separate R1 slices). This slice only authenticates and frames them.
- NG3. Recruiter accounts — recruiters never log in (Proof Card is public, IMPL §2).
- NG4. Password-strength policy, account deletion/export UI (backend `DELETE /api/account` + export exist; their UI is a later slice), admin roles, org/team accounts.
- NG5. Any backend JWT-verification change — `api/deps.py` is done and must not be altered here.
- NG6. No AI anywhere.

## 4. User stories
- US1. As a new student, I create an account with my email + password so my data is mine.
- US2. As a returning student, I sign in and land in the app with my session remembered.
- US3. As a signed-in student, every screen loads *my* data only (RLS), and I can sign out.
- US4. As a signed-out visitor, opening a protected page sends me to sign in; opening a Proof Card link works with no login.
- US5. As a student who mistypes my password, I get a clear, non-leaky error ("Email or password is incorrect"), not a stack trace.

## 5. Functional requirements
- **FR-1.** `web/lib/supabaseClient.ts` creates a **singleton browser Supabase client** from `NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY`; injectable for tests. Missing env → a clear dev-time error, never a silent broken client.
- **FR-2.** `signUp(email, password)` creates an account. If the project requires email confirmation, the UI shows a "check your email to confirm" state and does **not** assume an active session.
- **FR-3.** `signIn(email, password)` starts a session; `signOut()` clears it. All three surface typed, non-leaky errors.
- **FR-4.** An **AuthProvider** (React context) exposes `{ session, user, accessToken, status, signIn, signUp, signOut }`, subscribes to `onAuthStateChange`, and restores the persisted session on load. `status` ∈ `loading | signed_in | signed_out`. It also **mirrors the current access token + a `signOut` callback into a module-level `web/stores/authStore.ts`** (zustand, matching the repo's `sessionStore` precedent) so non-React code can read them.
- **FR-5.** A single **auth-aware fetch wrapper** `web/lib/apiClient.ts` (`authedFetch`) attaches `Authorization: Bearer <accessToken>` to each request and is the **one** place the token is applied. It is supplied to the existing libs via their already-present `fetchImpl` parameter (so no per-call `authToken` threading, and no call site can forget it). Because `authedFetch` is a plain function (not a React component/hook), it reads the token from the **`authStore`** (`getState()`), not from a hook; a `useAuthedFetch()` hook is offered for components as a convenience returning the same wrapper. Rationale: the libs were built with injectable `fetchImpl`; reusing it centralises token attachment (FR-5) and 401 handling (FR-10) in one tested wrapper, and the store gives the non-React wrapper a token source.
- **FR-6.** A **RequireAuth** guard wraps protected pages: while `loading` it renders a spinner; when `signed_out` it redirects to `/login` (preserving the intended path via a `redirect` query param where feasible); when `signed_in` it renders children.
- **FR-7.** Public routes — `/` and `/proof` — are **never** guarded (Proof Card login-free, interview spec §11/FR-F5).
- **FR-8.** The **app shell** renders a top nav: brand/home; when signed in, links to the live R1 screens (`/github-check`, `/interview`) + a **Sign out** button showing the signed-in email; when signed out, a **Sign in** link. 390px-safe.
- **FR-9.** The GitHub Check page (and other signed-in pages) use `authedFetch` from context — closing the T-GC-FE-2 "UI integration gated on auth slice" note.
- **FR-10.** `authedFetch` handles a `401` **centrally**: it calls the `authStore` `signOut` and redirects to `/login` once via `window.location.assign` (non-hook-safe, since the wrapper is not a component) — no infinite retry, no data leak. Because every authenticated call goes through the one wrapper, this is implemented and tested in a single place.

## 6. Non-functional requirements
- NFR-1. Static-export compatible — all auth is client-side; no server-only APIs, no middleware that static export can't emit.
- NFR-2. No secret beyond the anon key client-side; the service-role key is never imported into `web/`.
- NFR-3. Accessible (labels, focus, announced errors) and 390px-first, matching ratified tokens (CHECKPOINT-8 bar).
- NFR-4. Testable without a live project — the Supabase client is injectable; unit tests use a fake.
- NFR-5. No AI/LLM anywhere.

## 7. User journey
1. Signed-out visitor opens a protected page → guard redirects to `/login`.
2. `/login`: enter email + password → **Sign in**, or switch to **Sign up**.
3. Sign up (if confirmation required) → "check your email"; after confirming, sign in.
4. Signed in → app shell appears; nav to GitHub Check / interview; data is theirs (RLS).
5. Reload → session restored, still signed in.
6. **Sign out** → session cleared → back to `/login` / home.
7. Opening a Proof Card link → renders with no login, always.

## 8. UI/UX behavior (incl. loading/empty/error, 390px, a11y)
- **/login:** email + password fields (labelled, `type=email`/`type=password`, `autocomplete`), a primary **Sign in** (Cobalt) and a **Sign up** toggle. Submit disabled until both non-empty + not submitting. Loading = `Spinner`; the primary action is the only prominent one (Gold reserved per Constitution §8).
- **Errors (non-leaky):** invalid credentials → "Email or password is incorrect."; unconfirmed email → "Confirm your email first — check your inbox."; network → "Couldn't reach the server; try again." via `ErrorCard`/`Banner`, `role=alert`.
- **Sign-up confirmation state:** a `Banner` "We've sent a confirmation link to <email>."
- **App shell:** compact top bar; on mobile the nav collapses but stays keyboard-reachable; the signed-in email is shown with the sign-out button.
- **Guard loading:** centered `Spinner` (never a flash of protected content before the redirect).
- **a11y:** form labels + `aria-describedby` errors; focus moves to the error on failure; axe-clean at 390px.

## 9. Frontend responsibilities
- `web/lib/supabaseClient.ts` (singleton + injectable), `web/lib/auth.ts` (typed `signIn`/`signUp`/`signOut` + error mapping), `web/stores/authStore.ts` (zustand — current token + `signOut`, synced by the provider, read by non-React code), `web/lib/apiClient.ts` (`authedFetch` wrapper — token attach from the store + central 401, FR-5/FR-10), `web/context/AuthProvider.tsx` (context + `onAuthStateChange`, owns token, syncs the store), `web/components/auth/{LoginForm,RequireAuth}.tsx`, `web/components/shell/AppShell.tsx`, `web/app/login/page.tsx`.
- Wrap the app in `layout.tsx` with `AuthProvider` + `AppShell`.
- Pass `authedFetch` as `fetchImpl` into existing lib calls; wire the GitHub Check page (FR-9).
- Never compute authorization client-side beyond "is there a session" — the backend + RLS are authoritative.

## 10. Backend responsibilities
- **None new.** `api/deps.py get_current_user` + RLS already enforce everything. This slice must not modify backend verification. (Config only: the deployment sets `SUPABASE_JWT_SECRET` or `SUPABASE_URL` — already documented in `api/deps.py`.)

## 11. API contracts (paths, request/response schemas, status codes, authz)
No new PlacementOS endpoints. The frontend talks to **Supabase Auth (GoTrue)** directly via `@supabase/supabase-js`:
- `supabase.auth.signUp({ email, password })`, `signInWithPassword({ email, password })`, `signOut()`, `getSession()`, `onAuthStateChange(...)`.
- Existing PlacementOS API calls gain an `Authorization: Bearer <access_token>` header (via the `authedFetch` wrapper passed as `fetchImpl`), already verified by `get_current_user`. A `401` triggers FR-10 (clear session → `/login`) centrally in the wrapper.

## 12. Database changes
**None.** Supabase manages `auth.users`; all app tables already FK to `auth.users(id)` with RLS (migrations 0001–0009). No new migration.

## 13. AI workflow changes — **none**
No prompts/schemas/providers. Deterministic client auth only (no AI anywhere).

## 14. External integrations
**Supabase Auth (GoTrue)** via `@supabase/supabase-js` (new web dependency — within the fixed stack, Supabase; no ADR needed). Email delivery (confirmation) is a Supabase project setting (owner/devops). No other integration.

## 15. Security and privacy requirements
- Only the **anon/publishable** key ships to the client (`NEXT_PUBLIC_*`); it is safe to expose (RLS is the protection). The **service-role key is never imported into `web/`** — a build/lint guard asserts this.
- Session storage uses supabase-js defaults (localStorage + auto-refresh); documented XSS consideration — the app must keep a clean CSP posture and never `dangerouslySetInnerHTML` untrusted content (none introduced here).
- Errors are **non-leaky** (no "user not found" vs "wrong password" distinction — a single "Email or password is incorrect").
- Tokens are never logged. RLS + the existing wrong-user tests remain the data-isolation guarantee; this slice adds no endpoint to test for isolation, but an **e2e isolation smoke** (two real users see only their own data) is listed for CHECKPOINT (owner-gated live).
- Recruiter/Proof-Card path stays public and unauthenticated (no regression).

## 16. Error and failure scenarios (with defined user-visible states)
| Scenario | Handling | User sees |
|---|---|---|
| Wrong email/password | GoTrue 400 | "Email or password is incorrect." |
| Unconfirmed email | GoTrue error | "Confirm your email first — check your inbox." |
| Sign-up, confirmation required | no session yet | "We've sent a confirmation link to <email>." |
| Network / Supabase down | fetch error | "Couldn't reach the server; try again." + retry |
| Missing NEXT_PUBLIC env | dev error at client init | clear console error + a config `ErrorCard` (never a silent broken client) |
| Expired/invalid token on an API call (401) | clear session | redirect to `/login` (FR-10), no retry loop |
| Signed-out hitting a protected route | guard | redirect to `/login` |

## 17. Edge cases
- Reload mid-session → session restored before protected content renders (no flash).
- Two tabs → `onAuthStateChange` keeps them in sync (sign-out in one signs out the other).
- Proof Card opened by a signed-in student → still public, no guard.
- Clock skew / near-expiry token → supabase-js auto-refresh; a hard 401 still falls back to FR-10.
- Sign up with an already-registered email → non-leaky "If that email is new, we've sent a link" (avoid account enumeration) or Supabase's default message, whichever is less leaky.

## 18. Performance expectations
- No AI/token cost. Auth calls are small GoTrue requests. Session restore is local (no network on the happy reload path beyond a background refresh). App-shell render is trivial. No budget concern.

## 19. Observability requirements
- Client logs auth state transitions (signed_in/signed_out) **without** tokens or email bodies; errors logged with a stable reason, never credentials. (Client-side console + whatever the app's logging shim is; no PII.)

## 20. Testing and evaluation strategy (unit/integration/e2e + isolation)
- **Unit (no live project — injectable fake client):** `auth.ts` error mapping (wrong password / unconfirmed / network → the right user message); `AuthProvider` state machine (loading→signed_in on session, →signed_out on sign-out, token exposed); `RequireAuth` (spinner while loading, redirect when signed_out, children when signed_in); `LoginForm` (disabled-until-valid, sign-in vs sign-up toggle, error display, axe at 390px); `supabaseClient` throws a clear error when env is missing; the service-role-key guard.
- **Integration (web):** a protected page wrapped in `RequireAuth` redirects when signed out and renders when a fake session is present; the GitHub Check page receives the token (FR-9).
- **e2e / live (owner-gated, needs the Supabase project):** real sign-up→confirm→sign-in→reload-persists→sign-out; two real users each see only their own data (RLS isolation smoke); a 401 clears the session.
- **No AI evals.** A CI/lint assertion: no service-role key and no AI import in `web/` auth files.

## 21. Acceptance criteria (the feature's "Done when")
- **AC-1.** A student can sign up, sign in, and sign out with email + password (live, owner-gated); unit tests cover each path with a fake client.
- **AC-2.** The session persists across reload and the token auto-refreshes (supabase-js), verified live.
- **AC-3.** Every authenticated API call carries the access-token JWT via the single `authedFetch` wrapper (passed as `fetchImpl`); the GitHub Check page works for a real signed-in user (FR-9).
- **AC-4.** `RequireAuth` redirects signed-out users to `/login` and renders a spinner (never a flash of protected content); `/` and `/proof` are never guarded.
- **AC-5.** Auth errors are non-leaky and match §16; a config-missing client fails loudly, not silently.
- **AC-6.** Only the anon key is in the client bundle; **no service-role key and no AI import** in `web/` (guard test).
- **AC-7.** A `401` from an API call clears the session and routes to `/login` with no retry loop — handled once in `authedFetch` (unit-tested with a fake 401 response).
- **AC-8.** The app shell renders signed-in (email + nav + sign out) and signed-out (sign in) states; axe-clean at 390px.
- **AC-9.** Recruiter Proof Card path remains public and unaffected (no regression).

## 22. Dependencies
- **Exists / reuse:** `api/deps.py` (backend JWT verify — DONE), RLS DB (migrations 0001–0009, live), the API client libs that already accept `authToken`, UI primitives + ratified tokens (CHECKPOINT-8).
- **New:** `@supabase/supabase-js` (web dependency; within the fixed stack).
- **Owner-gated (ASM / §25):** a real Supabase project's `NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY`, **email auth enabled**, and (if confirmation on) email delivery configured. Backend already needs `SUPABASE_JWT_SECRET`/`SUPABASE_URL`. Live sign-in + the RLS isolation smoke run at the slice's checkpoint once these are provided. All non-live work builds + unit-tests against the injectable fake client.
- **Unblocks:** GitHub Check UI integration (FR-9) and every future R1 student screen.

## 23. Risks and assumptions
- **R1 (token in localStorage / XSS):** supabase-js default; mitigated by a clean no-`dangerouslySetInnerHTML` posture and keeping dependencies lean; a stricter storage option is a future hardening if needed. Accepted for R1.
- **R2 (static export + client auth):** no SSR session; the guard runs client-side, so there can be a brief loading state before redirect — handled by the `loading` spinner (no protected content flash).
- **R3 (owner-gated live creds):** all code + unit/integration tests are built against a fake client so the slice is fully reviewable before the project is wired; only live sign-in + the isolation smoke wait on §25.
- **R4 (account enumeration / leaky errors):** mitigated by single non-leaky error copy (§15/§16).
- **ASM:** email+password (owner 2026-12-23); recruiters never log in; backend verification unchanged; the anon key is safe to expose.

---
**Constitution check:** Five Rules upheld — Rule 1 (no invention: non-leaky honest errors, loud config failure, no fabricated session); Rule 2 (n/a — no verdicts; provenance is the backend's); Rule 3 (no AI — deterministic client auth); Rule 4 (no hiring odds anywhere); Rule 5 (consent unaffected; auth is the gate that makes per-student consent meaningful). Data isolation: RLS + `api/deps.py` are authoritative and unchanged; only the anon key ships client-side; service-role key guarded out of `web/`. No silent overwrite. Public Proof Card stays login-free. Within the fixed stack (Supabase) — no ADR required.
