# CLAUDE.md — PlacementOS entry point

Concise orientation for Claude Code and all agents. **Read this first, then load only what your task needs.** Do not load every doc into context.

## What this is
PlacementOS — an AI Career Intelligence & Placement OS whose one job is to help a student **prove what they can really do**. Core loop: Profile → Job scan → One next step → Student works → AI interview → Verified skill → **Proof Card** → verdict improves. The Proof Card (evidence a recruiter can independently check) is the differentiator and is never cut.

## Sources of truth (precedence order)
1. **`docs/CONSTITUTION.md`** — highest engineering authority. Obey it.
2. **`PlacementOS Build Guide v3.pdf`** — product scope, rules, release order, data model, endpoints, free-tier limits. The authoritative product plan.
3. **`docs/IMPLEMENTATION_STRATEGY.md`** — the synthesized build strategy (interim architecture reference).
4. `PlacementOS_Complete_Project_Description_v2.pdf` — long-term vision only (v3 supersedes its feature scope).
5. `docs/DECISIONS/ADR-*.md` — ratified technical decisions.

## The Five Rules (never violate)
1. Never invent → say "Unknown". 2. Always show the source. 3. Rules decide, AI explains (no AI in `api/rules/`). 4. No hiring odds. 5. The student controls all sharing/recording (granular consent).

## Fixed stack
Next.js + TS + Tailwind (static export) · FastAPI (one project) · Supabase (Postgres + RLS + storage) · LangChain 1.2.4 (LangGraph only for the interview) · browser TalkingHead/HeadTTS/MediaPipe · Gemini Flash/Flash-Lite + Groq. Changing any of this needs an ADR + owner approval.

## How we work
- **Spec-driven.** Significant changes follow the full lifecycle in `specs/README.md`; small changes use the fast lane (Constitution §21). No full-lane implementation starts before its `spec.md` + `tasks.md` are manager-approved in `review.md`.
- **Agents** are defined in `.claude/agents/` (18 specialists). Each has a bounded scope; respect ownership and don't edit outside your lane.
- **Orchestration visuals are mandatory** (owner request). Every session, for every task, render the agent cards defined in `docs/AGENT_ORCHESTRATION.md` — a Dispatch card on each agent activation/switch, a Handoff flow when one agent feeds another, a Return card when it reports back, and a Session board at task start / phase change. Cards must reflect real dispatches only (never depict work that didn't happen).
- **Evidence over claims.** Run the tests; never report "it works" without executed test output.
- **Human approval** required for deploys, destructive ops, stack changes, spend, real student data, and any unresolved critical/high security finding (Constitution §25).

## Repo map (target)
`web/` Next.js · `api/{routes,rules,ai,services,tests}` · `db/migrations/` · `evals/` · `specs/` · `docs/` · `.claude/agents/`.

## Current state (Dec 2026)
AI-interview **backend complete through Phase 7**; frontend not started. See `specs/features/ai-interview/review.md` for the full gate history.
- **`api/`** — FastAPI app: routes, services, models, jobs, the deterministic rules engine, and the AI layer (interview LangGraph, Gemini/Groq/Whisper providers, prompts, schemas). Full suite ≈865 tests green (860 pass + 5 skip, verified 2026-12-20).
- **Gates passed:** CHECKPOINT-1..9 and CHECKPOINT-11 (security/privacy, 0 Critical/High/Medium). CHECKPOINT-7 follow-ups closed (run_interview removed; WS wrong-user 1008 non-leak ratified "no change" by T-SEC-1 — do not change without owner approval).
- **CHECKPOINT-10 (AI-eval): PARTIAL** — harnesses built and enforcing; threshold *results* pending owner-gated live runs (Groq free tier, §25) + a ~30-answer human judge gold set (audit item C-4).
- **`db/migrations/`** — 7 migrations (0001–0007), applied live to Supabase.
- **`evals/`** — judge / planner / hostile / STT harnesses + fixtures.
- **`web/`** — not started (frontend still greenfield).
- **Launch-blockers (owner/devops):** wire Supabase storage in `deletion_service._delete_storage_objects` (FR-I3); the §25 live-model AI-injection run; devops CI wiring (T-EVAL-5 / T-PRIV-2/3).
- **Git** — dedicated repo initialized at the project root with a first commit (fulfills ADR-0003).

Next build step: the `web/` Next.js frontend (T-FE-1..12 → CHECKPOINT-8), plus the owner-gated eval live runs to close CHECKPOINT-10.
