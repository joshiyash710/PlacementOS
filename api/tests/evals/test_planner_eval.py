"""Unit tests for the planner grounding-eval harness (T-EVAL-2). No network.

Prove the harness:
  * PASSES a well-grounded, specific plan,
  * FAILS a plan citing a path absent from the scan (FR-A3),
  * FAILS a plan below the 4/5 candidate-specific ratio (AF-4),
  * enforces the >=90% aggregate gate (AC-1) — passes at 90%, fails below.

All plans are scripted into ``FakeWorkflowLLM`` (validated against the real
``Plan`` schema) so no real provider is ever called.
"""

from __future__ import annotations

import unittest

from api.tests.ai.wf_fakes import FakeWorkflowLLM
from evals.planner.harness import (
    AGGREGATE_PASS_RATIO,
    SPECIFICITY_BAR,
    run_planner_eval,
    score_fixture,
)
from evals.planner.repo_fixtures import REPO_FIXTURES, RepoFixture, fixture_by_name


# A known scan with exactly these grounded paths.
_KNOWN = frozenset({"README.md", "src/a.py", "src/b.py"})
_FX = RepoFixture(
    name="toy",
    scan_dossier="REPO: toy\nFILES:\n  - src/a.py\n  - src/b.py\nREADME.md: x",
    known_paths=_KNOWN,
    role="backend engineer",
)


def _topic(path: str, src_type: str = "repo_file", n_questions: int = 2) -> dict:
    return {
        "topic": f"topic for {path}",
        "skill": "skill",
        "source": {"type": src_type, "path": path, "commit": "c0ffee"},
        "questions": [
            {"level": 2, "text": f"q{i} about {path}", "good_answer_covers": ["x"]}
            for i in range(n_questions)
        ],
    }


def _grounded_plan() -> dict:
    # Both cited paths exist in the scan; all questions are candidate-specific
    # (no role_fundamental) → ratio 1.0 >= bar.
    return {
        "topics": [_topic("src/a.py"), _topic("src/b.py")],
        "candidate_summary": "A toy repo student.",
        "unknowns": [],
    }


class FixtureDataset(unittest.TestCase):
    def test_at_least_ten_repo_fixtures_with_consistent_known_paths(self):
        self.assertGreaterEqual(len(REPO_FIXTURES), 10)
        for fx in REPO_FIXTURES:
            self.assertTrue(fx.known_paths, f"{fx.name} has no known paths")
            # Self-consistency: every known path must literally appear in the
            # dossier text so grounding is actually checkable.
            for p in fx.known_paths:
                self.assertIn(
                    p, fx.scan_dossier,
                    f"{fx.name}: known path {p} absent from its own dossier",
                )

    def test_fixture_by_name_roundtrips(self):
        fx = REPO_FIXTURES[0]
        self.assertIs(fixture_by_name(fx.name), fx)
        with self.assertRaises(KeyError):
            fixture_by_name("does-not-exist")


class HarnessPassesGoodPlan(unittest.TestCase):
    def test_well_grounded_specific_plan_passes(self):
        llm = FakeWorkflowLLM(json_results=[_grounded_plan()])
        res = score_fixture(llm, _FX)
        self.assertTrue(res.passed, res.reasons)
        self.assertEqual(res.ungrounded_paths, ())
        self.assertGreaterEqual(res.specificity, SPECIFICITY_BAR)
        self.assertGreater(res.gradeable_questions, 0)


class HarnessFailsUngroundedPath(unittest.TestCase):
    def test_cited_path_not_in_scan_fails(self):
        # src/ghost.py is NOT in _KNOWN → grounding failure (FR-A3).
        plan = {
            "topics": [_topic("src/a.py"), _topic("src/ghost.py")],
            "candidate_summary": "x",
            "unknowns": [],
        }
        llm = FakeWorkflowLLM(json_results=[plan])
        res = score_fixture(llm, _FX)
        self.assertFalse(res.passed)
        self.assertIn("src/ghost.py", res.ungrounded_paths)
        self.assertTrue(any("not in scan" in r for r in res.reasons))


class HarnessFailsLowSpecificity(unittest.TestCase):
    def test_below_four_fifths_candidate_specific_fails(self):
        # candidate_specific_ratio (AF-4) excludes role_fundamental questions
        # from BOTH numerator and denominator. A plan whose only topic is
        # role_fundamental therefore has zero gradeable questions → ratio 0.0,
        # which is below the 4/5 bar: the harness must reject it.
        plan = {
            "topics": [
                _topic("role:backend", src_type="role_fundamental", n_questions=3),
            ],
            "candidate_summary": "x",
            "unknowns": [],
        }
        llm = FakeWorkflowLLM(json_results=[plan])
        res = score_fixture(llm, _FX)
        self.assertFalse(res.passed)
        self.assertEqual(res.gradeable_questions, 0)
        self.assertLess(res.specificity, SPECIFICITY_BAR)

    def test_specificity_bar_constant_is_four_fifths(self):
        self.assertAlmostEqual(SPECIFICITY_BAR, 0.8)


class AggregateGate(unittest.TestCase):
    """Prove the >=90% aggregate threshold (AC-1) is enforced."""

    def _ten_fixtures(self) -> list[RepoFixture]:
        return [
            RepoFixture(
                name=f"fx{i}",
                scan_dossier="REPO x\nFILES:\n  - src/a.py\nREADME.md: y",
                known_paths=frozenset({"src/a.py", "README.md"}),
                role="backend engineer",
            )
            for i in range(10)
        ]

    def test_ninety_percent_passes_gate(self):
        fxs = self._ten_fixtures()

        # 9 grounded plans + 1 ungrounded (cites src/ghost.py) = 90% pass.
        # Known set here is {src/a.py, README.md}; the grounded plan cites only
        # those so it passes against THIS fixture set.
        def grounded_here() -> dict:
            return {
                "topics": [_topic("src/a.py"), _topic("README.md")],
                "candidate_summary": "ok",
                "unknowns": [],
            }

        def ungrounded_here() -> dict:
            return {
                "topics": [_topic("src/ghost.py")],
                "candidate_summary": "bad",
                "unknowns": [],
            }

        scripted = [grounded_here() for _ in range(9)] + [ungrounded_here()]
        llm = FakeWorkflowLLM(json_results=scripted)
        report = run_planner_eval(llm, fxs)
        self.assertEqual(report.n_total, 10)
        self.assertEqual(report.n_passed, 9)
        self.assertAlmostEqual(report.pass_ratio, 0.9)
        self.assertTrue(report.passed)

    def test_below_ninety_percent_fails_gate(self):
        fxs = self._ten_fixtures()

        def grounded_here() -> dict:
            return {
                "topics": [_topic("src/a.py")],
                "candidate_summary": "ok",
                "unknowns": [],
            }

        def ungrounded_here() -> dict:
            return {
                "topics": [_topic("src/ghost.py")],
                "candidate_summary": "bad",
                "unknowns": [],
            }

        # 8 pass, 2 fail = 80% < 90% → gate fails.
        scripted = [grounded_here() for _ in range(8)] + [
            ungrounded_here() for _ in range(2)
        ]
        llm = FakeWorkflowLLM(json_results=scripted)
        report = run_planner_eval(llm, fxs)
        self.assertEqual(report.n_passed, 8)
        self.assertAlmostEqual(report.pass_ratio, 0.8)
        self.assertFalse(report.passed)
        self.assertEqual(len(report.failures()), 2)

    def test_aggregate_bar_constant_is_ninety_percent(self):
        self.assertAlmostEqual(AGGREGATE_PASS_RATIO, 0.90)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
