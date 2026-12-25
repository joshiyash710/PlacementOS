# Tasks: Two-Factor Authentication (TOTP, optional opt-in)

Spec: `./spec.md` · Status vocab: NOT_STARTED · IN_PROGRESS · BLOCKED · IN_REVIEW · APPROVED · COMPLETED

TDD discipline: each implementation task is preceded by a failing-test task. **No AI** (Rule 3). **No required backend change** (`api/deps.py` untouched; optional AAL2 enforcement is a separate owner-gated follow-up). Everything builds + unit-tests against an **injectable fake Supabase client** that mocks `auth.mfa.*`; the live enrol/sign-in test is owner-gated (needs the real project + an authenticator app). Light design-system tokens.

**Owner decisions (2026-12-25):** TOTP authenticator app; optional opt-in.

## Dependency flow
```
[spec+tasks+review APPROVED]
   └─> T-2FA-TEST-1 ─> T-2FA-1  (web/lib/mfa.ts wrappers + non-leaky errors)
   └─> T-2FA-TEST-2 ─> T-2FA-2  (AuthProvider: aal/nextLevel + mfa helpers)
                          ├─> T-2FA-TEST-3 ─> T-2FA-3  (MfaChallenge + LoginForm step-up)
                          ├─> T-2FA-TEST-4 ─> T-2FA-4  (TwoFactorSettings + /account/security, guarded)
                          └─> T-2FA-TEST-5 ─> T-2FA-5  (RequireAuth: AAL1+factor = incomplete → challenge)
T-2FA-6 (shell/profile entry point link)              [after T-2FA-4]
         └──────────────> [CHECKPOINT-2FA] (manager + security; + owner-gated live enrol/sign-in)
```

## BLOCKED / prerequisite
| ID | Blocking reason | Required |
|----|-----------------|----------|
| **T-2FA-UP-1** | Live enrol/sign-in needs the real project + an authenticator app. | Supabase project (have it) with **MFA/TOTP enabled** (default on; verify in Authentication → MFA); an authenticator app (Google Authenticator/Authy). Until then all code is unit-green against the fake client. |
| **SEQ** | Clean integration with the themed auth UI + token verification. | Land after `design/system-alignment` + the ES256 fix (#42) merge. Spec/tasks/review may be authored + approved now; implementation starts once those are on `main`. |

## Task table
| ID | Description | Owner agent | Depends on | Files | Acceptance (spec) | Status |
|----|-------------|-------------|------------|-------|-------------------|--------|
| **T-2FA-TEST-1** | Failing tests: `mfa.ts` enroll/challenge/verify/listFactors/unenroll/getAAL wrap the injected client; wrong-code → non-leaky `AuthError`; secret/codes never returned in errors. | qa-test-engineer | — | `web/lib/__tests__/mfa.test.ts` | AC-1/5/8 | NOT_STARTED |
| **T-2FA-1** | `web/lib/mfa.ts` — typed wrappers over `supabase.auth.mfa.*` (injectable client default = singleton) + non-leaky error mapping. | frontend-engineer | T-2FA-TEST-1 | `web/lib/mfa.ts` | FR-1/2/3, §16 | NOT_STARTED |
| **T-2FA-TEST-2** | Failing tests: `AuthProvider` exposes `aal`/`nextLevel`, refreshes on auth change; `mfa` helpers call through the lazily-resolved client. | qa-test-engineer | T-2FA-1 | `web/context/__tests__/AuthProvider.test.tsx` | AC-6 | NOT_STARTED |
| **T-2FA-2** | Extend `AuthProvider` with `aal`, `nextLevel`, and thin `mfa` helpers (reuse `getClient()`); refresh AAL via `getAuthenticatorAssuranceLevel()` on mount + `onAuthStateChange`. | frontend-engineer | T-2FA-TEST-2 | `web/context/AuthProvider.tsx` | FR-4/AC-6 | NOT_STARTED |
| **T-2FA-TEST-3** | Failing tests: after sign-in, when `nextLevel==='aal2'` the form shows the code step (not `onSignedIn`); correct code → AAL2 → `onSignedIn`; wrong code → role=alert+focus; cancel signs out the half-session. | qa-test-engineer | T-2FA-2 | `web/components/auth/__tests__/MfaChallenge.test.tsx` | AC-2/5 | NOT_STARTED |
| **T-2FA-3** | `web/components/auth/MfaChallenge.tsx` (6-digit `one-time-code` input, verify, non-leaky errors) + wire into `LoginForm` step-up. | frontend-engineer + uiux-design-engineer | T-2FA-TEST-3 | `web/components/auth/MfaChallenge.tsx`, `web/components/auth/LoginForm.tsx` | FR-2/5, §8 | NOT_STARTED |
| **T-2FA-TEST-4** | Failing tests: Security screen — no-factor CTA; enrol shows QR + copyable secret + code field; verify → listed; Remove at AAL2 unenrolls; Remove at AAL1 prompts to verify; axe 390px. | qa-test-engineer / uiux-design-engineer | T-2FA-2 | `web/components/account/__tests__/TwoFactorSettings.test.tsx` | AC-1/3/7 | NOT_STARTED |
| **T-2FA-4** | `web/components/account/TwoFactorSettings.tsx` + `web/app/account/security/page.tsx` (guarded by `RequireAuth`), light theme. | frontend-engineer + uiux-design-engineer | T-2FA-TEST-4 | those files | FR-1/3/7 | NOT_STARTED |
| **T-2FA-TEST-5** | Failing tests: `RequireAuth` treats a signed-in AAL1 session with a verified factor as **incomplete** (routes to the challenge, no protected-content flash); AAL2 renders children; no-factor AAL1 renders children. | qa-test-engineer | T-2FA-2 | `web/components/auth/__tests__/RequireAuth.test.tsx` | AC-6 | NOT_STARTED |
| **T-2FA-5** | Update `RequireAuth` for the AAL1-with-factor incomplete case. | frontend-engineer | T-2FA-TEST-5 | `web/components/auth/RequireAuth.tsx` | FR-5 | NOT_STARTED |
| **T-2FA-6** | Add a Security entry point (link to `/account/security`) in the signed-in shell / profile area. | frontend-engineer | T-2FA-4 | `web/components/shell/AppShell.tsx` (+ profile) | FR-8 | NOT_STARTED |
| **[CHECKPOINT-2FA]** | manager + security review: non-leaky codes, secret shown once + never logged, AAL2 required to remove, opt-in only, no AI, a11y. **Owner-gated live:** real enrol (QR→code), sign-in step-up, remove; acknowledge the recovery/device-loss limitation (R1). | manager + security-redteam-engineer | T-2FA-1..6 | `review.md` | AC-1..AC-8 | NOT_STARTED |

## Notes
- **Reuse, don't duplicate:** `AuthProvider` client + lazy resolution, `LoginForm`, `RequireAuth`, `AuthError` shape, the UI primitives + light tokens, the service-role/AI guard (must stay green).
- **No new PlacementOS endpoint / migration** — Supabase GoTrue owns MFA state.
- **Recovery limitation (R1):** device loss without a trusted AAL2 session needs an admin unenroll (service-role) — document in the Security screen help text; backup codes are a deferred enhancement (NG-4).
