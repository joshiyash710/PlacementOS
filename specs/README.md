# PlacementOS Spec-Driven Workflow

No full-lane implementation begins before its `spec.md` + `tasks.md` are manager-approved in `review.md`. Templates live in `specs/templates/`. Each feature gets a folder `specs/features/<feature-name>/`.

## When the full lane applies
See Constitution §21. Full lane = new feature, migration, AI workflow, auth/isolation, public endpoint, consent/money. Fast lane = copy/style, isolated bug fix + test, contract-neutral refactor, docs. **Security, data-isolation, AI-truthfulness, and irreversible-action gates have no fast lane.**

## Lifecycle & artifacts
| Phase | Owner | Artifact |
|---|---|---|
| 0 Intake | manager + product-analyst | requirements notes in `spec.md` §1–6 |
| 1 Specification | system-architect | `spec.md` |
| 2 Task breakdown | system-architect | `tasks.md` |
| 3 Manager review + constitutional audit | manager | `review.md` → APPROVED / REVISION_REQUIRED / REJECTED |
| 4 Implementation | engineers | code + updated task statuses |
| 5 Code review + integration | manager | notes in `review.md` |
| 6 Evaluation | qa-test-engineer | `evaluation-report.md` |
| 7 Security/red-team | security-redteam-engineer | findings in `tests/security/` + review trail |
| 8 Release review | devops-release-engineer + manager | release checklist; **owner approval to deploy** |

## Task status vocabulary
`NOT_STARTED` · `IN_PROGRESS` · `BLOCKED` · `IN_REVIEW` · `APPROVED` · `COMPLETED`

## Definition of Done (gates)
Specification · Implementation · Testing · AI-evaluation (if AI) · Security (if sensitive) · Release. A change failing a required gate returns to the owner of that gate. Full gate contents are in Constitution §23 and the master workflow.

## Manager review discipline
The manager must independently audit spec + tasks against the constitution, existing architecture, product requirements, module contracts, security/privacy, maintainability, scalability, testability, and cost. It explicitly challenges missing requirements, over-engineering, duplicate functionality, unclear ownership, contradictory contracts, weak failure handling, weak security, missing tests, and unnecessary AI/LLM calls. The manager does **not** approve its own unchecked spec — significant features get independent architect/security review.
