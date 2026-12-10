# Architecture Assessment

**Date:** 2026-12-10 · **By:** Engineering Manager / Chief Architect

## Current architecture
None implemented (greenfield). The authoritative target architecture is defined in the Build Guide v3, `docs/IMPLEMENTATION_STRATEGY.md`, and ADR-0001.

## Target architecture (summary)
Browser-heavy, free-tier modular monolith:
- **Browser:** Next.js static app + the entire interview runtime (TalkingHead avatar, HeadTTS voice, MediaPipe gaze, speech detection, clip recorder). Keeping AI-adjacent compute in the browser is the key cost strategy — it stays free as usage grows.
- **API:** one FastAPI project — `routes/` (thin) → `services/` → `rules/` (pure, deterministic, AI-free) + `ai/` (LLM workflows) → Supabase.
- **Data:** Supabase Postgres with RLS on every table; source records kept separate from normalized/derived records; provenance + `rules_version`/`prompt_version` retained.
- **External:** GitHub (read-only), Groq (STT + live chat), Gemini (read/plan/score) — each behind one internal interface.

## Strengths of the chosen approach
- Cost-defensible (browser compute + free tiers), vendor-swappable, small-team-maintainable.
- Deterministic core (`rules/`) makes the product's key verdicts testable and explainable — directly serves the Five Rules.

## Architectural gaps / risks to close early
1. **No dedicated repo / CI / observability yet** — foundational; address in the setup slice (ADR-0003) and first DevOps tasks.
2. **Free-tier ceilings** (Groq ~100–200k tokens/day, Gemini Flash ~20 req/day, Render sleeps, Supabase pauses) — mitigate with provider abstraction, per-day interview caps, and quota surfacing. Re-verify limits before depending on them.
3. **Interview latency** (< 1.5s first token) is the hardest non-functional target — validate in the week-one spike before committing architecture.
4. **AI groundedness & prompt-injection** — resumes/JDs/READMEs are untrusted input; enforce quote-backed extraction + injection tests from the first AI feature.
5. **Cross-user data isolation** — the top security risk for a multi-tenant career platform; RLS + wrong-user tests are mandatory on every endpoint.
6. **3D avatar licensing** — TalkingHead's example avatar is non-commercial; a commercially licensed avatar must be chosen before launch (owner decision).
7. **OneDrive + git** interaction — minor operational caveat.

## Technology decisions requiring owner approval
- Ratify the fixed stack (ADR-0001).
- Ratify process right-sizing (ADR-0002).
- Approve dedicated-repo initialization + first push (ADR-0003).
- Later: production avatar choice; move to paid tiers; onboarding real student data.

## Recommended first vertical slice
Per Build Guide §16 and the strategy doc: the **week-one AI-interview spike** in `spike/` (no DB, no login) — it validates the single riskiest assumption (does a free AI interview feel real enough to build around?) before any scaffolding. If it fails, the architecture pivots cheaply (still-image + voice, or partner interviews first). Treat the spike as a fast-lane experiment; the first **full-lane** feature is then project setup + auth + RLS (Build Guide feature 1).
