"""Unit tests for api/services/judge_service.py — offline.

Mocks: ``rls_session`` (fake cursor), LLM (FakeWorkflowLLM from wf_fakes).
No real DB, no real network.

Coverage
--------
* Valid four-part JSON → scores stored; composite = weighted(tech, depth, ps, prac)
* All-none parts (no quotes) → composite uses 0s for each None-scored part
* LLMOutputError → is_unknown=True; all scores None; composite None
* No-quote part → score coerced to None by schema; stored as None
* Composite is computed by the weighted() rule (not by the LLM)
* Returned dict contains all answer_score column keys
* Isolation: insert uses the passed user_id
* DB INSERT is emitted exactly once per call
* is_unknown persisted in params correctly
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import patch

from api.ai.errors import LLMOutputError
from api.tests.ai.wf_fakes import FakeWorkflowLLM


class _FakeCursor:
    def __init__(self):
        self.executed: list[tuple] = []

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        return None


@contextmanager
def _rls_ctx(cursor):
    yield cursor


def _make_valid_result(tech=4, depth=3, ps=4, prac=3):
    return {
        "technical": {"score": tech, "quote": "The GIL prevents true multi-threading"},
        "depth": {"score": depth, "quote": "Demonstrated CPython internals understanding"},
        "problem_solving": {"score": ps, "quote": "Correctly identified the trade-off"},
        "practical": {"score": prac, "quote": "Gave a real asyncio example"},
        "verdict": "Strong answer",
        "note": "Well grounded in the actual Python spec",
    }


def _run(llm, cursor, **overrides):
    from api.services.judge_service import score_turn
    kwargs = {
        "llm": llm,
        "user_id": "user-aaa",
        "turn_id": "turn-111",
        "question": "Explain Python's GIL.",
        "answer": "The GIL prevents true multi-threading in CPython.",
        "dossier": None,
    }
    kwargs.update(overrides)
    with patch(
        "api.services.judge_service.rls_session",
        side_effect=lambda uid: _rls_ctx(cursor),
    ):
        return score_turn(**kwargs)


class TestScoreTurnValidResult(unittest.TestCase):
    def setUp(self):
        self.cursor = _FakeCursor()
        self.llm = FakeWorkflowLLM(json_results=[_make_valid_result()])
        self.result = _run(self.llm, self.cursor)

    def test_one_insert_emitted(self):
        self.assertEqual(len(self.cursor.executed), 1)
        sql, _ = self.cursor.executed[0]
        self.assertIn("INSERT INTO answer_score", sql)

    def test_is_unknown_false(self):
        self.assertFalse(self.result["is_unknown"])

    def test_tech_score_stored(self):
        self.assertEqual(self.result["technical"], 4)

    def test_depth_score_stored(self):
        self.assertEqual(self.result["depth"], 3)

    def test_ps_score_stored(self):
        self.assertEqual(self.result["problem_solving"], 4)

    def test_prac_score_stored(self):
        self.assertEqual(self.result["practical"], 3)

    def test_composite_equals_weighted_rule(self):
        from api.rules.score_aggregate import weighted
        expected = weighted(technical=4, depth=3, problem_solving=4, practical=3)
        self.assertAlmostEqual(self.result["composite"], expected)

    def test_composite_value_is_correct(self):
        # 0.35*4 + 0.25*3 + 0.20*4 + 0.20*3 = 1.40 + 0.75 + 0.80 + 0.60 = 3.55
        self.assertAlmostEqual(self.result["composite"], 3.55)

    def test_quotes_stored(self):
        for key in ("quote_technical", "quote_depth",
                    "quote_problem_solving", "quote_practical"):
            with self.subTest(key=key):
                self.assertIsNotNone(self.result[key])

    def test_verdict_stored(self):
        self.assertEqual(self.result["verdict"], "Strong answer")

    def test_note_stored(self):
        self.assertIsNotNone(self.result["note"])

    def test_all_expected_keys_present(self):
        required = {
            "user_id", "turn_id",
            "technical", "depth", "problem_solving", "practical",
            "weighted", "composite",
            "quote_technical", "quote_depth",
            "quote_problem_solving", "quote_practical",
            "verdict", "note",
            "prompt_version", "rules_version", "is_unknown",
        }
        for key in required:
            with self.subTest(key=key):
                self.assertIn(key, self.result)

    def test_params_include_user_id(self):
        _, params = self.cursor.executed[0]
        self.assertIn("user-aaa", params)

    def test_params_include_is_unknown_false(self):
        _, params = self.cursor.executed[0]
        self.assertIn(False, params)


class TestScoreTurnLLMOutputError(unittest.TestCase):
    def setUp(self):
        self.cursor = _FakeCursor()
        self.llm = FakeWorkflowLLM(
            json_results=[LLMOutputError("invalid JSON after retry")]
        )
        self.result = _run(self.llm, self.cursor)

    def test_is_unknown_true(self):
        self.assertTrue(self.result["is_unknown"])

    def test_composite_none(self):
        self.assertIsNone(self.result["composite"])

    def test_all_scores_none(self):
        for key in ("technical", "depth", "problem_solving", "practical"):
            with self.subTest(key=key):
                self.assertIsNone(self.result[key])

    def test_db_insert_still_emitted(self):
        self.assertEqual(len(self.cursor.executed), 1)
        sql, _ = self.cursor.executed[0]
        self.assertIn("INSERT INTO answer_score", sql)

    def test_params_include_is_unknown_true(self):
        _, params = self.cursor.executed[0]
        self.assertIn(True, params)


class TestScoreTurnNoQuotePart(unittest.TestCase):
    """Part with no supporting quote → score coerced to None (Rule 1)."""

    def setUp(self):
        self.cursor = _FakeCursor()
        # technical has no quote → JudgeResult schema coerces score to None
        self.llm = FakeWorkflowLLM(json_results=[{
            "technical": {"score": 4, "quote": None},
            "depth": {"score": 3, "quote": "Showed good depth"},
            "problem_solving": {"score": 2, "quote": "Identified the issue"},
            "practical": {"score": 4, "quote": "Gave a real example"},
            "verdict": "Mostly good",
            "note": "Technical part lacked a supporting quote",
        }])
        self.result = _run(self.llm, self.cursor)

    def test_null_tech_score_stored(self):
        self.assertIsNone(self.result["technical"])

    def test_null_tech_quote_stored(self):
        self.assertIsNone(self.result["quote_technical"])

    def test_other_scores_stored(self):
        self.assertEqual(self.result["depth"], 3)
        self.assertEqual(self.result["problem_solving"], 2)
        self.assertEqual(self.result["practical"], 4)

    def test_composite_uses_zero_for_null_part(self):
        from api.rules.score_aggregate import weighted
        expected = weighted(technical=0, depth=3, problem_solving=2, practical=4)
        self.assertAlmostEqual(self.result["composite"], expected)

    def test_is_unknown_false(self):
        self.assertFalse(self.result["is_unknown"])


class TestJudgeServiceIsolation(unittest.TestCase):
    def test_insert_uses_passed_user_id(self):
        cursor = _FakeCursor()
        llm = FakeWorkflowLLM(json_results=[_make_valid_result()])
        result = _run(llm, cursor, user_id="user-correct")
        _, params = cursor.executed[0]
        self.assertIn("user-correct", params)
        self.assertNotIn("user-wrong", params)


class TestCompositeFromRules(unittest.TestCase):
    def _run_scores(self, tech, depth, ps, prac):
        cursor = _FakeCursor()
        llm = FakeWorkflowLLM(json_results=[_make_valid_result(
            tech=tech, depth=depth, ps=ps, prac=prac,
        )])
        return _run(llm, cursor)

    def test_all_zero(self):
        from api.rules.score_aggregate import weighted
        r = self._run_scores(0, 0, 0, 0)
        self.assertAlmostEqual(r["composite"], weighted(0, 0, 0, 0))

    def test_all_five(self):
        from api.rules.score_aggregate import weighted
        r = self._run_scores(5, 5, 5, 5)
        self.assertAlmostEqual(r["composite"], weighted(5, 5, 5, 5))

    def test_mixed(self):
        from api.rules.score_aggregate import weighted
        r = self._run_scores(5, 2, 3, 4)
        self.assertAlmostEqual(r["composite"],
                               weighted(technical=5, depth=2, problem_solving=3, practical=4))


if __name__ == "__main__":
    unittest.main()
