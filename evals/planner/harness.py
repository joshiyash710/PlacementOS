"""Planner grounding-eval harness (T-EVAL-2, spec §20 / AC-1, FR-A3).

Provider-injectable: :func:`score_fixture` and :func:`run_planner_eval` take an
``LLMProvider`` so the SAME harness runs against ``FakeWorkflowLLM`` (unit tests,
no spend) or a real provider (owner/spend-gated live run, not here).

What it checks, per fixture (given the planner's :class:`Plan` and the fixture's
KNOWN source-path set):

1. **Source existence (FR-A3).** Every cited ``source.path`` of type
   ``repo_file`` / ``readme`` MUST appear in the fixture's ``known_paths``. A
   cited path absent from the scan is a grounding failure. ``role_fundamental``
   and ``resume`` sources are not checked against the repo scan (the first has no
   scan path; the second is a separate resume-grounding concern, out of scope).
2. **Candidate-specific ratio (AF-4 / FR-A4).** ``candidate_specific_ratio`` with
   ``role_fundamental`` excluded must be >= 4/5. (We additionally require at least
   one gradeable question so an all-role-fundamental plan cannot vacuously pass.)

Aggregate gate (AC-1): >= 90% of fixtures must pass. :func:`run_planner_eval`
returns a scored :class:`PlannerEvalReport` whose ``passed`` enforces that bar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from api.ai.llm_interface import LLMProvider
from api.ai.schemas.plan import Plan
from api.ai.tasks import candidate_specific_ratio, run_plan
from evals.planner.repo_fixtures import REPO_FIXTURES, RepoFixture

# Source types that cite a repo-scan path and so are verified against the scan.
_SCAN_SOURCE_TYPES = frozenset({"repo_file", "readme"})

# AC-1 / AF-4 bars.
SPECIFICITY_BAR = 4.0 / 5.0
AGGREGATE_PASS_RATIO = 0.90


@dataclass(frozen=True)
class FixtureResult:
    """The scored outcome for one planner fixture."""

    name: str
    passed: bool
    specificity: float
    #: Cited repo/readme paths that were NOT in the fixture's known scan paths.
    ungrounded_paths: tuple[str, ...]
    #: Count of gradeable (non-role-fundamental) questions.
    gradeable_questions: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PlannerEvalReport:
    """Aggregate report across all scored fixtures (AC-1 gate)."""

    results: tuple[FixtureResult, ...]
    pass_ratio: float
    passed: bool
    aggregate_bar: float = AGGREGATE_PASS_RATIO

    @property
    def n_total(self) -> int:
        return len(self.results)

    @property
    def n_passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    def failures(self) -> tuple[FixtureResult, ...]:
        return tuple(r for r in self.results if not r.passed)


def ungrounded_cited_paths(plan: Plan, known_paths: frozenset[str]) -> list[str]:
    """Cited repo_file/readme paths absent from the scan's known paths (FR-A3)."""
    missing: list[str] = []
    for topic in plan.topics:
        src = topic.source
        if src.type in _SCAN_SOURCE_TYPES and src.path not in known_paths:
            missing.append(src.path)
    return missing


def score_plan(
    plan: Plan,
    known_paths: frozenset[str],
    *,
    name: str = "",
) -> FixtureResult:
    """Score a single planner output against a fixture's known source set.

    Pure (no LLM): usable directly in unit tests with a crafted :class:`Plan`.
    """
    reasons: list[str] = []

    ungrounded = ungrounded_cited_paths(plan, known_paths)
    if ungrounded:
        reasons.append(
            "cited source path(s) not in scan: " + ", ".join(sorted(ungrounded))
        )

    specificity = candidate_specific_ratio(plan)
    gradeable = sum(
        len(t.questions)
        for t in plan.topics
        if t.source.type != "role_fundamental"
    )
    if gradeable == 0:
        reasons.append("no gradeable (non-role-fundamental) questions")
    elif specificity < SPECIFICITY_BAR:
        reasons.append(
            f"candidate-specific ratio {specificity:.2f} < bar {SPECIFICITY_BAR:.2f}"
        )

    passed = not reasons
    return FixtureResult(
        name=name,
        passed=passed,
        specificity=specificity,
        ungrounded_paths=tuple(ungrounded),
        gradeable_questions=gradeable,
        reasons=tuple(reasons),
    )


def score_fixture(llm: LLMProvider, fixture: RepoFixture) -> FixtureResult:
    """Run the planner against ``fixture`` (provider-injected) and score it."""
    plan = run_plan(
        llm,
        scan_dossier=fixture.scan_dossier,
        paste=None,
        role=fixture.role,
    )
    return score_plan(plan, fixture.known_paths, name=fixture.name)


def run_planner_eval(
    llm: LLMProvider,
    fixtures: Iterable[RepoFixture] | None = None,
    *,
    aggregate_bar: float = AGGREGATE_PASS_RATIO,
) -> PlannerEvalReport:
    """Score every fixture and enforce the AC-1 >=90% aggregate gate.

    The provider is injected: unit tests pass a ``FakeWorkflowLLM`` scripted to
    return one :class:`Plan` dict per fixture (in order). A live run passes a real
    provider. The harness code is identical either way.
    """
    fxs = list(fixtures) if fixtures is not None else list(REPO_FIXTURES)
    results = tuple(score_fixture(llm, fx) for fx in fxs)
    n = len(results)
    pass_ratio = (sum(1 for r in results if r.passed) / n) if n else 0.0
    return PlannerEvalReport(
        results=results,
        pass_ratio=pass_ratio,
        passed=(n > 0 and pass_ratio >= aggregate_bar),
        aggregate_bar=aggregate_bar,
    )
