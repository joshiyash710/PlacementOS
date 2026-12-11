# Agent Orchestration Visuals (mandatory convention)

**Owner request (2026-12-10):** every session, for every task, must show a **visual representation of the agents working** — who is active, when agents switch, and how they coordinate. This file defines the standard. The Engineering Manager (main thread) renders these cards; they are text/ASCII so they work in any terminal.

## When to render
1. **Dispatch card** — whenever the manager activates or switches to an agent.
2. **Handoff flow** — whenever one agent's output feeds another.
3. **Return card** — whenever an agent reports back.
4. **Session board** — once at the start of a task and after each phase change, showing the whole roster's state.

## 1. Dispatch card
```
┌─ 🧭 ORCHESTRATION · <feature> · Phase <N>:<name> · tier:<full|fast> ─┐
│ MANAGER(Opus 4.8) ──assign──▶ ⚙ <agent-name> (<model>)              │
│ task   : <one line>                                                  │
│ reads  : <docs/sections>                                             │
│ output : <artifact/files>                                            │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. Handoff flow (coordination)
```
⚙ product-analyst ──requirements──▶ ⚙ system-architect ──spec──▶ ⚙ task-planner ──tasks──▶ 🧭 MANAGER REVIEW
```
Use `──label──▶` for a pass-forward, `◀──▶` for a two-way collaboration, `⛔` for a blocked edge.

## 3. Return card
```
✅ <agent> → returned: <deliverable>
   files: <n or list>   tests: <pass/fail/none>   assumptions: <n>   blockers: <n>
   → control back to 🧭 MANAGER
```
Use `⚠️` instead of `✅` when it returns with blockers or a failed gate.

## 4. Session board (roster state)
```
╔══ AGENT BOARD · <feature> · Phase <N> ═══════════════════════════════╗
║ 🧭 MANAGER            orchestrating                                   ║
║ ─ active ───────────────────────────────────────────────────────────║
║ ▶ <agent>             <what it's doing now>                           ║
║ ─ queued ───────────────────────────────────────────────────────────║
║ • <agent>             (waiting on <dep>)                              ║
║ ─ done this task ────────────────────────────────────────────────────║
║ ✓ <agent>             <deliverable>                                   ║
║ ─ idle ──────────────────────────────────────────────────────────────║
║ ◦ <n> other specialists                                              ║
╚══════════════════════════════════════════════════════════════════════╝
```

## Status glyphs
`🧭` manager · `▶`/`⚙` active · `•` queued · `✓`/`✅` done · `◦` idle · `⚠️` blocked/attention · `⛔` hard block · `🔒` needs owner approval

## Phase legend (Constitution §23)
`0 Intake · 1 Spec · 2 Tasks · 3 Review · 4 Implement · 5 Code-review · 6 Eval · 7 Security/Red-team · 8 Release`

## Rules
- The board reflects **reality**: only show an agent as "active" when it is actually dispatched via the Agent/Task tool. Never depict work that did not happen (Constitution Rule 1 — never invent).
- Keep cards compact; one card per real transition, not decoration.
- Fast-lane tasks still get at least a Dispatch + Return card so coordination stays visible.
