# Test Plan: <feature-name>

Spec: `./spec.md`

## Automated tests
| Type | What it covers | Location | Pass bar |
|---|---|---|---|
| Unit | rules / services | `api/tests/` | all pass |
| Integration | endpoint + db + authz | `tests/integration/` | all pass |
| E2E | user journey | `tests/e2e/` | journey completes |
| Isolation | wrong-user denial on each endpoint | `tests/security/` | all denied |

## AI evaluation (if applicable)
| Eval set | Size | Metric | Bar |
|---|---|---|---|
| <resumes/jobs/notices/repos/scored-answers/hostile> |  | correctness/groundedness/agreement/latency/cost |  |

## Acceptance criteria → test mapping
- <criterion> → <test>

## Regression baseline
- <what we compare against>
