# PlacementOS Agent Organization

**Orchestrator:** the Engineering Manager (the main Claude Code thread, Opus 4.8) — not a subagent. It does intake, assigns risk tiers (Constitution §21), reviews specs, runs the gates, resolves conflicts, and is the only party that reports to the owner.

**Posture (owner decision, ADR-0002):** the owner chose the **heavier** organization — the full distinct-role roster rather than the consolidated 9. Below are **18 bounded specialists** mapping 1:1 to the master-instruction roles. Agents are **on-demand subagents** (Claude Code `.claude/agents/`), spawned via the Agent/Task tool and allocated per task, dependency, and token budget. There is no always-on parallel daemon — the manager activates the subset a task needs (Constitution §9 cost management still applies: don't spawn agents for trivial work, don't double-implement).

## Roster
### Management & specification
| Agent | Model | Owns |
|---|---|---|
| (manager — main thread) | opus | Orchestration, tiering, review, gates, owner reporting |
| `product-analyst` | sonnet | Requirements, user stories, acceptance criteria, edge cases |
| `system-architect` | opus | Architecture, `spec.md`, ADR proposals |
| `task-planner` | sonnet | `tasks.md`, dependency-aware breakdown |

### Implementation
| Agent | Model | Owns |
|---|---|---|
| `frontend-engineer` | sonnet | Next.js UI implementation |
| `uiux-design-engineer` | sonnet | Journeys, IA, design-system fidelity (design, not code) |
| `backend-engineer` | sonnet | FastAPI routes/services + deterministic `api/rules/` |
| `ai-engineer` | opus | LLM workflows, interview, provider abstraction, prompt safety |
| `database-engineer` | sonnet | Supabase schema, migrations, RLS, provenance |
| `integration-engineer` | sonnet | GitHub, job sources, auth providers, calendar/notifications |

### Evaluation & quality
| Agent | Model | Owns |
|---|---|---|
| `qa-test-engineer` | sonnet | Unit/integration/e2e/regression/functional testing |
| `ai-evaluation-engineer` | opus | Eval datasets, groundedness, hallucination, score agreement, latency/cost |
| `product-quality-reviewer` | sonnet | Real-journey validation, acceptance criteria, broken-flow detection |

### Security, privacy, red-team
| Agent | Model | Owns |
|---|---|---|
| `security-engineer` | opus | AuthN/Z, isolation, injection, secrets, deps, DB access |
| `privacy-engineer` | sonnet | Consent, retention, deletion/export, sensitive-doc protection |
| `ai-redteam-engineer` | opus | Prompt injection, malicious uploads, data leakage, RAG poisoning |

### DevOps & release
| Agent | Model | Owns |
|---|---|---|
| `devops-engineer` | sonnet | CI/CD, environments, deploy config, rollback |
| `sre-observability-engineer` | sonnet | Logs, metrics, tracing, health, latency/cost monitoring, alerting |
| `release-engineer` | sonnet | Release readiness, versioning, migration coord, smoke tests, notes |

### Created on demand only (avoid redundancy)
Documentation, Accessibility, Performance, Search/Retrieval, and Data-Pipeline specialists are spun up **only** when a feature genuinely needs one, recorded via ADR. Until then their duties are hats worn by the nearest owner (a11y → uiux/frontend; perf → sre; docs → the implementing agent).

## Communication contract (every agent, every task)
Report: what was assigned → what was inspected → what was produced → files modified → tests run + **results** → assumptions → blockers → architectural concerns → what needs review. No vague "done". No conflicting edits to shared files without manager-coordinated ownership.
