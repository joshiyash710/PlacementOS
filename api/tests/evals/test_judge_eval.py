"""Unit tests for the judge agreement-eval harness (T-EVAL-3, spec §20 / AC-4).

No network: all judge calls go through ``FakeWorkflowLLM`` (scripted judge dicts
validated against the real ``JudgeResult`` schema). The REAL judge LLM run is a
later gated live step and is NOT exercised here.

These tests validate the SCORING LOGIC independently of the (incomplete) real
gold set:
  * the weighted composite is computed from the four parts via the rules layer;
  * within-1-point agreement is counted correctly;
  * a null/unscoreable part counts as 0 (review.md P3) without crashing;
  * the >=80% gate is enforced (passes at the bar, fails below);
  * the insufficient-gold-data guard fires on a too-small / placeholder-only set
    and forces a non-pass (never fabricates a pass).

The real on-disk gold set is ALSO sanity-checked: the one real pair is present
with a null human_score, template rows are ignored, and no human scores were
invented.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from api.tests.ai.wf_fakes import FakeWorkflowLLM
from evals.judge.harness import (
    MIN_GOLD_ROWS,
    PASS_RATIO,
    WITHIN,
    GoldRow,
    JudgeEvalReport,
    judge_composite,
    load_gold_rows,
    run_judge_eval,
)
from api.ai.schemas.judge import JudgeResult

_GOLD_FILE = Path(__file__).resolve().parents[3] / "evals" / "judge" / "scored_answers.jsonl"


def _judge_dict(t: int, d: int, p: int, pr: int, *, quote: str = "I used it") -> dict:
    """A judge output where every part is scored (so None-coercion does not fire)."""
    return {
        "technical": {"score": t, "quote": quote},
        "depth": {"score": d, "quote": quote},
        "problem_solving": {"score": p, "quote": quote},
        "practical": {"score": pr, "quote": quote},
        "verdict": "ok",
        "note": "factual note",
    }


def _write_gold(rows: list[dict]) -> Path:
    """Write a temp JSONL gold file (one object per line) and return its path."""
    tmp = Path(tempfile.mkdtemp()) / "gold.jsonl"
    tmp.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return tmp


# ---------------------------------------------------------------------------
# Composite helper + null-part handling (review.md P3)
# ---------------------------------------------------------------------------

class Composite(unittest.TestCase):
    def test_all_fives_is_five(self):
        res = JudgeResult.model_validate(_judge_dict(5, 5, 5, 5))
        self.assertAlmostEqual(judge_composite(res), 5.0)

    def test_weighting_matches_rules(self):
        # 0.35*4 + 0.25*3 + 0.20*2 + 0.20*5 = 1.4 + 0.75 + 0.4 + 1.0 = 3.55
        res = JudgeResult.model_validate(_judge_dict(4, 3, 2, 5))
        self.assertAlmostEqual(judge_composite(res), 3.55)

    def test_null_part_counts_as_zero(self):
        # A part with a score but NO quote is coerced to score=None by the
        # schema (Rule 1); the harness must treat it as 0, not crash.
        d = _judge_dict(4, 4, 4, 4)
        d["practical"] = {"score": 5, "quote": ""}  # blank quote → None
        res = JudgeResult.model_validate(d)
        self.assertIsNone(res.practical.score)
        # 0.35*4 + 0.25*4 + 0.20*4 + 0.20*0 = 1.4 + 1.0 + 0.8 + 0 = 3.2
        self.assertAlmostEqual(judge_composite(res), 3.2)


# ---------------------------------------------------------------------------
# Within-1-point agreement + the >=80% gate
# ---------------------------------------------------------------------------

class Agreement(unittest.TestCase):
    def _run(self, judge_dicts: list[dict], human_scores: list[float]) -> JudgeEvalReport:
        rows = [
            {"question": f"q{i}", "answer": f"a{i}", "human_score": h}
            for i, h in enumerate(human_scores)
        ]
        gold = _write_gold(rows)
        llm = FakeWorkflowLLM(json_results=list(judge_dicts))
        return run_judge_eval(llm, gold_file=gold, min_gold_rows=len(rows))

    def test_within_one_point_counted(self):
        # Judge composite 5.0 vs human 4.1 → delta 0.9 <= 1 → within.
        report = self._run([_judge_dict(5, 5, 5, 5)], [4.1])
        self.assertEqual(report.n_within, 1)
        self.assertAlmostEqual(report.results[0].delta, 0.9)
        self.assertTrue(report.results[0].within)

    def test_more_than_one_point_not_counted(self):
        # Composite 5.0 vs human 3.5 → delta 1.5 > 1 → not within.
        report = self._run([_judge_dict(5, 5, 5, 5)], [3.5])
        self.assertEqual(report.n_within, 0)
        self.assertFalse(report.results[0].within)

    def test_exactly_one_point_counts_as_within(self):
        # Composite 5.0 vs human 4.0 → delta exactly 1.0 → within (<=).
        report = self._run([_judge_dict(5, 5, 5, 5)], [4.0])
        self.assertTrue(report.results[0].within)

    def test_eighty_percent_passes_gate(self):
        # 30 rows, min_gold_rows=30: 24 within (composite 5 vs human 4.5),
        # 6 off (composite 5 vs human 2.0) → 24/30 = 0.80 == bar → pass.
        judge_dicts = [_judge_dict(5, 5, 5, 5) for _ in range(30)]
        humans = [4.5] * 24 + [2.0] * 6
        report = self._run(judge_dicts, humans)
        self.assertEqual(report.n_scored, 30)
        self.assertEqual(report.n_within, 24)
        self.assertAlmostEqual(report.ratio, 0.80)
        self.assertTrue(report.passed)

    def test_below_eighty_percent_fails_gate(self):
        # 23/30 = 0.766... < 0.80 → fail.
        judge_dicts = [_judge_dict(5, 5, 5, 5) for _ in range(30)]
        humans = [4.5] * 23 + [2.0] * 7
        report = self._run(judge_dicts, humans)
        self.assertEqual(report.n_within, 23)
        self.assertLess(report.ratio, PASS_RATIO)
        self.assertFalse(report.passed)

    def test_gate_constants(self):
        self.assertAlmostEqual(PASS_RATIO, 0.80)
        self.assertAlmostEqual(WITHIN, 1.0)
        self.assertEqual(MIN_GOLD_ROWS, 30)


# ---------------------------------------------------------------------------
# Insufficient-gold-data guard
# ---------------------------------------------------------------------------

class InsufficientData(unittest.TestCase):
    def test_too_few_scored_rows_flags_insufficient(self):
        rows = [{"question": "q", "answer": "a", "human_score": 3.0}]
        gold = _write_gold(rows)
        llm = FakeWorkflowLLM(json_results=[_judge_dict(3, 3, 3, 3)])
        report = run_judge_eval(llm, gold_file=gold)  # default min=30
        self.assertTrue(report.insufficient_gold_data)
        self.assertFalse(report.passed)  # must NOT fake-pass

    def test_placeholder_only_set_is_insufficient_and_not_passing(self):
        # Even if every scored row agrees perfectly, too few rows cannot pass.
        rows = [
            {"question": f"q{i}", "answer": f"a{i}", "human_score": 5.0}
            for i in range(3)
        ]
        gold = _write_gold(rows)
        llm = FakeWorkflowLLM(json_results=[_judge_dict(5, 5, 5, 5) for _ in range(3)])
        report = run_judge_eval(llm, gold_file=gold)
        self.assertEqual(report.n_scored, 3)
        self.assertEqual(report.n_within, 3)
        self.assertTrue(report.insufficient_gold_data)
        self.assertFalse(report.passed)

    def test_template_rows_and_null_scores_excluded(self):
        rows = [
            {"question": "real", "answer": "a", "human_score": 4.0},
            {"_template": True, "question": "t", "answer": "t", "human_score": 3.0},
            {"question": "unscored", "answer": "a", "human_score": None},
        ]
        gold = _write_gold(rows)
        loaded = load_gold_rows(gold)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].question, "real")


# ---------------------------------------------------------------------------
# Real on-disk gold set: integrity (no fabricated human scores)
# ---------------------------------------------------------------------------

class RealGoldSet(unittest.TestCase):
    def test_file_exists(self):
        self.assertTrue(_GOLD_FILE.exists())

    def test_real_pair_present_with_null_human_score(self):
        # The one real spike pair is present but NOT yet human-scored.
        found_real = False
        for raw in _GOLD_FILE.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("//"):
                continue
            obj = json.loads(line)
            if obj.get("_template"):
                continue
            # The one non-template row is the real spike pair.
            self.assertIsNone(
                obj.get("human_score"),
                "real pair must carry a null human_score (AI score is not a human ref)",
            )
            self.assertIn("acadza-report-fix", obj["question"])
            found_real = True
        self.assertTrue(found_real, "expected the real spike pair in the gold set")

    def test_no_scored_rows_yet_so_harness_reports_insufficient(self):
        # Until the owner adds real human scores, the real gold set has 0 scored
        # rows → load returns empty and the harness flags insufficient data.
        self.assertEqual(load_gold_rows(_GOLD_FILE), [])
        # No judge calls happen (no scored rows), so an empty fake is fine.
        report = run_judge_eval(FakeWorkflowLLM(json_results=[]), gold_file=_GOLD_FILE)
        self.assertEqual(report.n_scored, 0)
        self.assertTrue(report.insufficient_gold_data)
        self.assertFalse(report.passed)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
