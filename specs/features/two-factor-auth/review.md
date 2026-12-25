# Manager Review: Two-Factor Authentication (TOTP, optional opt-in)

**Reviewer:** Engineering Manager + security-redteam-engineer (Opus 4.8) · **Date:** 2026-12-25 · Adversarial self-review (same model authored the spec in the architect role). Owner decisions on file: **TOTP**, **optional opt-in** (2026-12-25).

**Artifacts reviewed:** `spec.md` (§1–18) + `tasks.md` (11 tasks + 1 checkpoint).

## Decision
**`APPROVED` — Specification gate PASS.** The slice is correctly scoped (optional TOTP via Supabase MFA — within the fixed stack, no ADR, no new endpoint/migration), constitutionally clean (no AI, non-leaky, data-isolation untouched), and minimal (reuses `AuthProvider`/`LoginForm`/`RequireAuth`). Implementation begins at `T-2FA-TEST-1` **after** the design branch + ES256 (#42) land on `main`.

**Owner sign-off (2026-12-26):** C-1 **acknowledged** — ship optional 2FA now; the Security screen documents the device-loss limitation; **recovery/backup codes deferred** (NG-4). Sequencing **confirmed: after the design-system retheme** (and #42). Both review conditions are therefore met — this is now an unconditional spec APPROVED.

## Constitutional audit
- **Five Rules:** Rule 1 — non-leaky, honest errors; secret shown once, never invented. ✓ Rule 2 — n/a. Rule 3 — **no AI**; the `web/` AI-import guard must stay green over the new files. ✓ Rule 4 — n/a. Rule 5 — strengthens the account that owns consent/evidence. ✓
- **Fixed stack / ADR:** Supabase Auth MFA via `@supabase/supabase-js` — within stack, **no ADR**. ✓
- **Data isolation:** unchanged; `api/deps.py` + RLS authoritative and untouched (optional AAL2 enforcement is explicitly out of scope / separate owner decision). ✓

## Challenges raised (adversarial)
- **C-1 — recovery / device loss (HEADLINE, owner must acknowledge).** Supabase TOTP has **no built-in backup codes** in the JS SDK. A user who loses their authenticator **and** has no live AAL2 session cannot self-recover; it needs an admin `unenroll` via the service role (server-side) or support. R1 **documents** this on the Security screen; **recovery codes / a second factor are deferred (NG-4)**. This is an acceptable R1 posture for *optional* 2FA **only if the owner accepts it** — flagged for sign-off, not self-cleared.
- **C-2 — enforcement depth (AAL at the backend). [scoped]** The frontend routes an AAL1-with-factor session to the challenge (FR-5), but without `aal==='aal2'` enforcement in `api/deps.py` (NG-3) a crafted client could still call the API at AAL1. For *optional* R1 2FA this is acceptable; the backend AAL2 check is the named hardening follow-up (own owner decision, small `deps.py` change behind the ES256 routing).
- **C-3 — non-leaky errors + no lockout invention.** Wrong code → single generic retry message (FR-6); do **not** invent a lockout/attempt counter (that's GoTrue's concern). Confirmed in §15/§16.
- **C-4 — secret/QR handling.** The TOTP secret + QR are rendered once at enrol and must never be logged or persisted by the app; the AI/secret guard + a "no console.log of secret/code" check in review. Confirmed FR-1/§14.
- **C-5 — half-authenticated session hygiene.** If the user cancels at the code step, the app must **sign out** the AAL1 half-session rather than leave a dangling partial login (FR-2 cancel path, tasks T-2FA-3). Confirmed.
- **C-6 — remove-factor requires AAL2.** Unenroll from an AAL1 session must be refused/redirected to verify first (FR-3/AC-3) so 2FA can't be stripped from a half-session. Confirmed.
- **Over-engineering check:** minimal — a lib wrapper, provider AAL, a challenge step, a settings screen, a guard tweak, one link. No SMS, no mandatory flow, no backend change. ✓
- **Duplicate functionality:** none — reuses the auth slice primitives + `AuthError` + light tokens. ✓

## Required for formal CHECKPOINT-2FA approval
1. **Owner acknowledges C-1** (recovery/device-loss limitation for R1) — or re-scopes to add recovery codes now.
2. **Sequencing:** implementation lands after the design retheme + #42 are on `main`.
3. **Owner-gated live:** verify Supabase MFA/TOTP enabled; live enrol (QR→code), sign-in step-up, and remove-factor pass; plus the security checklist (secret-once, non-leaky, AAL2-to-remove, opt-in only, no AI, axe 390px).

## Gate record
- **Specification gate: PASS (2026-12-25, owner sign-off 2026-12-26)** — `APPROVED` (unconditional; C-1 acknowledged, sequencing = after the retheme). Implementation prepared at `T-2FA-TEST-1` once the design branch + #42 are on `main`.
- Implementation / Testing / Security / Release gates: not entered.
