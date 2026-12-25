# Spec: Two-Factor Authentication (TOTP, optional opt-in)

**Status:** DRAFT · **Tier:** full-lane (auth/security — Constitution §21) · **Author:** system-architect · **Date:** 2026-12-25
**Owner decisions (2026-12-25):** second factor = **authenticator app (TOTP)**; rollout = **optional, user opt-in**.
**Feeds core loop?** Indirectly — it hardens the account that owns all of a student's evidence + consent. Builds on the Auth & App-Shell slice.

## 1. Summary
Let a signed-in student **optionally** add a TOTP authenticator app as a second factor. Once enrolled, their sign-in requires a 6-digit code (step-up from AAL1→AAL2). Uses **Supabase Auth MFA** (`auth.mfa.*`) — within the fixed stack, no new provider, no ADR. Frontend-mostly; the backend already verifies the Supabase JWT (which carries the `aal` claim).

## 2. Goals
- **G-1.** A signed-in user can enrol a TOTP factor from a Security screen: scan a QR (or copy the secret), verify one code, factor active.
- **G-2.** A user with a verified factor must pass a TOTP challenge at sign-in before reaching a usable (AAL2) session.
- **G-3.** A user can view their factor(s) and **remove** one (requires an AAL2 session).
- **G-4.** Honest, non-leaky errors; full a11y; light design-system styling. No AI (Rule 3).

## 3. Non-goals
- **NG-1.** SMS/phone factors (owner chose TOTP; would need a paid provider).
- **NG-2.** Mandatory/forced 2FA for all users (owner chose optional; can revisit).
- **NG-3.** Backend route-level AAL2 **enforcement** in `api/deps.py` — designed for, but gated as an explicit owner decision (§10); default R1 does not reject AAL1 tokens at the API.
- **NG-4.** Backup/recovery codes — Supabase TOTP has no built-in backup codes in the JS SDK; recovery is addressed by policy (§16/§23), a dedicated codes feature is deferred.
- **NG-5.** WebAuthn/passkeys.

## 4. User stories
- **US-1.** As a student, from Security settings I can turn on an authenticator app and scan a QR to protect my account.
- **US-2.** As a student with 2FA on, after my password I'm asked for a 6-digit code before I'm let in.
- **US-3.** As a student, I can remove my authenticator (e.g. new phone) from a trusted, already-verified session.
- **US-4.** As a student without 2FA, nothing changes — sign-in is unaffected.

## 5. Functional requirements
- **FR-1.** **Enrolment.** A Security screen (`/account/security`, guarded) calls `supabase.auth.mfa.enroll({ factorType: 'totp' })`, renders the returned **QR (`totp.qr_code` SVG) + manual secret (`totp.secret`)**, takes a 6-digit code, then `challenge({ factorId })` → `verify({ factorId, challengeId, code })`. On success the factor is `verified`; show a success state. A pending/unverified factor from an abandoned attempt is cleaned up (unenroll) before a new enrol.
- **FR-2.** **Sign-in step-up.** After `signInWithPassword`, check `mfa.getAuthenticatorAssuranceLevel()`. If `nextLevel === 'aal2'` and `currentLevel !== nextLevel`, the user has a verified factor → render a **code-entry step** (not `onSignedIn` yet): `listFactors()` → the verified TOTP factor → `challenge` → `verify(code)`. Only on AAL2 does the sign-in complete (`onSignedIn`).
- **FR-3.** **Management.** The Security screen lists verified factors (friendly name + added date) and offers **Remove** (`mfa.unenroll({ factorId })`). Removal requires the current session to be AAL2; if not, prompt the user to re-verify first.
- **FR-4.** **AAL in context.** `AuthProvider` exposes the current **assurance level** (`aal: 'aal1' | 'aal2' | null`) and `nextLevel`, plus thin `mfa` helpers (enroll/challenge/verify/listFactors/unenroll) that reuse its lazily-resolved client. It refreshes AAL on auth-state changes.
- **FR-5.** **Guarding.** `RequireAuth` continues to gate on "is there a session". A signed-in session that is **AAL1 but has a verified factor** (`nextLevel==='aal2'`) is incomplete → `RequireAuth` (or the login flow) routes the user to finish the TOTP challenge rather than showing protected content.
- **FR-6.** **Non-leaky errors (§15/§16).** Wrong/expired code → "That code didn't work — check your authenticator and try again." Never reveal whether a factor/email exists beyond what the user is acting on.
- **FR-7.** **Opt-in only.** Users with no factor see an "Add two-factor authentication" call-to-action on Security; sign-in is unchanged for them.
- **FR-8.** **Entry points.** A link to `/account/security` from the app shell (signed-in) / a Profile area.

## 6. Non-functional requirements
- A11y: labelled inputs, `role=alert` errors with focus move, the QR has a text alternative + copyable secret, axe-clean at 390px.
- Light design-system tokens only (matches the retheme). TOTP code input: 6 digits, `inputMode="numeric"`, `autocomplete="one-time-code"`.
- Static export compatible (all client-side; client resolved lazily/injectably, as in AuthProvider).

## 7. UX / states
- **Security screen:** no-factor (CTA) · enrolling (QR + secret + code field) · verifying (spinner) · enrolled (list + Remove) · error (role=alert).
- **Sign-in:** password step → (if step-up needed) code step ("Enter the 6-digit code from your authenticator app") → done. A "Back" affordance returns to the password step / cancels (signs out the half-session).
- **Remove:** confirm; if session is AAL1, prompt to verify first.

## 8. Frontend responsibilities
- `web/lib/mfa.ts` — typed wrappers over `supabase.auth.mfa.*` (injectable client), non-leaky error mapping (reuse `AuthError` shape).
- `web/context/AuthProvider.tsx` — expose `aal`, `nextLevel`, and `mfa` helpers; refresh AAL on mount + auth changes.
- `web/components/auth/MfaChallenge.tsx` — the sign-in code-entry step; wired into `LoginForm` (step-up).
- `web/components/account/TwoFactorSettings.tsx` + `web/app/account/security/page.tsx` — enrol/list/remove (guarded by `RequireAuth`).
- `RequireAuth` — treat AAL1-with-verified-factor as incomplete (route to challenge).
- Everything unit-tested against an **injectable fake Supabase client** (mock `auth.mfa.*`), mirroring the auth slice.

## 9. Backend responsibilities
- **None required.** Supabase GoTrue manages factors/challenges; the JWT already carries `aal` and `amr`. `api/deps.py` verifies the JWT (ES256/HS256) unchanged.
- **Optional (NG-3, owner-gated):** a follow-up could require `aal === 'aal2'` for protected routes by reading the claim in `deps.py`. Out of scope for this slice unless the owner opts in.

## 10. API contracts
No new PlacementOS endpoints. The frontend calls **Supabase Auth MFA** directly: `auth.mfa.enroll`, `challenge`, `verify`, `listFactors`, `unenroll`, `getAuthenticatorAssuranceLevel`. Existing authed API calls keep carrying the (now possibly AAL2) JWT via `authedFetch`.

## 11. Database changes
None in PlacementOS migrations. Supabase manages `auth.mfa_factors` / `auth.mfa_challenges` internally.

## 12. Config / external
- Supabase **MFA (TOTP) is enabled by default** — verify in the project (Authentication → Multi-Factor). No SMS provider. `@supabase/supabase-js` (installed) exposes `auth.mfa`.

## 13. AI workflow changes — none (Rule 3).

## 14. Security & privacy
- The TOTP secret is shown **once** during enrolment and never logged. Codes are never logged.
- Removal/step-down requires AAL2 (can't drop 2FA from a half-authenticated session).
- Non-leaky messages (§6/FR-6). RLS/data-isolation unchanged.
- Residual: localStorage session (supabase-js default, accepted R1 as in auth slice).

## 15. Error / failure scenarios
| Case | Handling |
|------|----------|
| Wrong/expired code | role=alert, non-leaky retry; no lockout invented |
| Enrol abandoned (unverified factor lingers) | clean up (unenroll pending) before re-enrol |
| Lost device, no trusted session | **cannot self-recover in R1** — needs an admin unenroll (service-role) / support; documented (§23) |
| AAL1 session hits a protected route | routed to the TOTP challenge (FR-5) |
| MFA not enabled on the project | enrol surfaces a clear config error (loud, not silent) |

## 16. Acceptance criteria
- **AC-1.** A signed-in user can enrol a TOTP factor (QR + secret shown, one code verifies) and see it listed. *(live: owner-gated, needs an authenticator app)*
- **AC-2.** After enrolment, a fresh sign-in requires the 6-digit code; only an AAL2 session reaches protected content. *(live owner-gated; unit-tested with a fake client)*
- **AC-3.** A user can remove their factor from an AAL2 session; an AAL1 session is asked to verify first.
- **AC-4.** Users without a factor have an unchanged sign-in; a visible opt-in CTA exists.
- **AC-5.** Wrong code → non-leaky role=alert error with focus; codes/secret never logged.
- **AC-6.** `AuthProvider` exposes `aal`/`nextLevel`; `RequireAuth` treats AAL1-with-factor as incomplete.
- **AC-7.** Security screen + challenge are axe-clean at 390px, light-theme, no AI import (guard still green).
- **AC-8.** All built/unit-tested against an injectable fake Supabase client; `tsc`/`jest`/`lint`/`build` green.

## 17. Dependencies
- **Builds on:** Auth & App-Shell slice (`AuthProvider`, `LoginForm`, `RequireAuth`, `supabaseClient`, `authStore`) — on `main`; and the professional-auth + design-system retheme (currently on `design/system-alignment`). The 2FA UI uses the **new light tokens**.
- **Sequencing:** land after the design branch + the ES256 fix (#42) merge, so the UI theme + backend token verification are settled. Spec/tasks can be authored now.
- **Owner-gated (live):** the real Supabase project (have it) with MFA enabled, plus an authenticator app for the live enrol/sign-in test.

## 18. Risks & assumptions
- **R1 (recovery/device loss):** no backup codes in R1 → a lost device + no trusted session needs admin reset. Mitigation: document; consider recovery codes or a second factor later (NG-4). **Owner should acknowledge.**
- **R2 (AAL enforcement depth):** frontend routes AAL1-with-factor to the challenge; without backend AAL2 enforcement (NG-3) a crafted client could call the API at AAL1. Acceptable for optional R1 2FA; backend enforcement is the hardening follow-up.
- **ASM:** Supabase TOTP enabled by default; `aal` claim present in the JWT; static-export client-only is sufficient.
