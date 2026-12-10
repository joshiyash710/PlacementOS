# ADR-0001: Technology stack

**Status:** Accepted (owner-approved 2026-12-10) · **Date:** 2026-12-10

## Context
PlacementOS is a greenfield, part-time, free-tier build. The Build Guide v3 prescribes a specific stack chosen for free hosting, browser-side AI (to stay free at scale), and proximity to the owner's existing React/LangChain knowledge.

## Decision
Adopt, as the fixed stack (changes require a new ADR + owner approval):
- **Web:** Next.js + TypeScript + Tailwind, **static export**; hosted on Cloudflare Pages.
- **API:** Python + FastAPI, single modular-monolith project; hosted on Render (free tier sleeps after 15 min idle).
- **Data/Auth/Files:** Supabase (Postgres + RLS + storage).
- **AI workflows:** LangChain 1.2.4; LangGraph **only** for the interview.
- **Interview runtime (browser):** TalkingHead + HeadTTS + MediaPipe (no per-use fee).
- **AI providers:** Gemini Flash / Flash-Lite (read/plan/score), Groq (live conversation + Whisper STT), each behind one internal interface.

## Consequences
- Free at small scale; move to paid tiers only when students are turned away (Build Guide §14).
- Static export ⇒ no dynamic server routes; dynamic data via API + query params.
- Vendor lock-in avoided via the single-interface rule.
- OneDrive-synced working directory is an operational caveat (see ADR-0003).
