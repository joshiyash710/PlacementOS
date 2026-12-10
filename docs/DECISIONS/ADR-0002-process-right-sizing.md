# ADR-0002: Multi-agent engineering process — posture

**Status:** Accepted · **Date:** 2026-12-10 · **Owner decision:** "Go heavier" — full distinct-role roster

> **Owner decision (2026-12-10):** When presented with the right-sized 9-agent option vs. a heavier model, the owner chose **heavier** — the full distinct-role roster (18 specialists, see `.claude/agents/README.md`). The manager flagged the solo-build cost (Build Guide risk: "too much for one person"); the owner accepted it. The risk-tiered process (Constitution §21) and all non-negotiable gates are retained. The manager will still activate only the subset of agents each task needs, to control token/context cost (Constitution §9).

## Context
Two source documents are in tension:
- The **MASTER INSTRUCTION** specifies a ~25-role enterprise engineering organization with a full multi-phase lifecycle for "every meaningful feature."
- The **Build Guide v3** (confirmed product source of truth) describes a **part-time, largely solo, free-tier** build and lists **"too much for one person"** as a top risk, instructing: *"Keep the release order. Cut features, not tests."*

Applying the full enterprise ceremony literally to a solo build would consume the very capacity meant for building, and burn token budget on agent-to-agent overhead. Ignoring the discipline would risk the exact failures the master instruction guards against (security, data isolation, AI fabrication).

## Decision
Keep the **structure and gates** of the master instruction but **right-size** execution:
1. **9 bounded agents**, not 25 — every master-instruction responsibility is mapped to an owner (`.claude/agents/README.md`); none is unowned. Agents split out further only when real workload justifies it (recorded via ADR).
2. **Risk-tiered process** (Constitution §21): the full lifecycle applies to significant/sensitive changes; a fast lane covers small ones. **No fast lane** for security, data-isolation, AI-truthfulness, or irreversible-action gates.
3. **Agents are on-demand subagents** (Claude Code `.claude/agents/`), allocated per task/dependency/budget. No simulated always-on parallel team — that capability does not exist in the environment and will not be faked.
4. **Non-negotiables preserved regardless of tier:** the Five Rules, security/privacy-by-architecture, AI groundedness + evals, human approval for deploys/destructive ops/spend/real-student-data.

## Consequences
- Discipline where it protects users and the codebase; speed where ceremony would only slow a solo builder.
- The owner can dial the process up (toward the full 25-role model) if the team grows — this ADR is the amendment point.

## Open question for the owner
Confirm this right-sizing, or direct a heavier/lighter posture. This is the single most consequential foundation decision.
