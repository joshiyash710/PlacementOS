"""
T-RULES-TEST-2 — TDD (red phase)
Tests for api.rules.score_aggregate.weighted
Weights: Technical 35% / Depth 25% / Problem-solving 20% / Practical 20%
No AI import, no network, no file/DB I/O.
"""
import unittest

from api.rules.score_aggregate import weighted


class TestWeightBehavior(unittest.TestCase):
    """Core weight arithmetic: 0.35t + 0.25d + 0.20p + 0.20pr."""

    def test_all_5_gives_5_0(self):
        self.assertAlmostEqual(weighted(5, 5, 5, 5), 5.0)

    def test_all_0_gives_0_0(self):
        self.assertAlmostEqual(weighted(0, 0, 0, 0), 0.0)

    def test_weights_sum_to_1_verified_via_all_1s(self):
        # 0.35*1 + 0.25*1 + 0.20*1 + 0.20*1 = 1.00
        self.assertAlmostEqual(weighted(1, 1, 1, 1), 1.0)

    def test_technical_weight_dominates_at_35_percent(self):
        # Only technical=5, rest 0: result should be 0.35*5=1.75
        self.assertAlmostEqual(weighted(5, 0, 0, 0), 1.75)

    def test_depth_weight_at_25_percent(self):
        # Only depth=5, rest 0: 0.25*5=1.25
        self.assertAlmostEqual(weighted(0, 5, 0, 0), 1.25)

    def test_problem_solving_weight_at_20_percent(self):
        # Only problem_solving=5, rest 0: 0.20*5=1.00
        self.assertAlmostEqual(weighted(0, 0, 5, 0), 1.00)

    def test_practical_weight_at_20_percent(self):
        # Only practical=5, rest 0: 0.20*5=1.00
        self.assertAlmostEqual(weighted(0, 0, 0, 5), 1.00)

    def test_known_mixed_calculation(self):
        # technical=4, depth=3, problem_solving=4, practical=4
        # 0.35*4 + 0.25*3 + 0.20*4 + 0.20*4 = 1.40+0.75+0.80+0.80 = 3.75
        self.assertAlmostEqual(weighted(4, 3, 4, 4), 3.75)


class TestBriefCorrectAnswer(unittest.TestCase):
    """FR-E3: a brief but correct answer (high technical+practical, modest depth)
    scores reasonably high — above 3.0.
    """

    def test_brief_correct_answer_scores_above_3(self):
        # High technical (5), high practical (5), modest depth (3), modest problem_solving (3)
        # 0.35*5 + 0.25*3 + 0.20*3 + 0.20*5 = 1.75+0.75+0.60+1.00 = 4.10
        score = weighted(technical=5, depth=3, problem_solving=3, practical=5)
        self.assertGreater(score, 3.0)

    def test_brief_correct_answer_above_3_5_threshold(self):
        # technical=5, depth=2, problem_solving=4, practical=4
        # 0.35*5 + 0.25*2 + 0.20*4 + 0.20*4 = 1.75+0.50+0.80+0.80 = 3.85
        score = weighted(technical=5, depth=2, problem_solving=4, practical=4)
        self.assertGreater(score, 3.5)


class TestVagueAnswer(unittest.TestCase):
    """A vague answer (low across the board) scores low — below 2.5."""

    def test_vague_answer_scores_below_2_5(self):
        # technical=1, depth=1, problem_solving=2, practical=1
        # 0.35*1 + 0.25*1 + 0.20*2 + 0.20*1 = 0.35+0.25+0.40+0.20 = 1.20
        score = weighted(technical=1, depth=1, problem_solving=2, practical=1)
        self.assertLess(score, 2.5)

    def test_all_1s_score_is_low(self):
        score = weighted(1, 1, 1, 1)
        self.assertLess(score, 2.5)


class TestOutOfRangeRaisesValueError(unittest.TestCase):
    """Inputs outside [0, 5] must raise ValueError."""

    def test_negative_technical_raises(self):
        with self.assertRaises(ValueError):
            weighted(-1, 3, 3, 3)

    def test_negative_depth_raises(self):
        with self.assertRaises(ValueError):
            weighted(3, -1, 3, 3)

    def test_negative_problem_solving_raises(self):
        with self.assertRaises(ValueError):
            weighted(3, 3, -1, 3)

    def test_negative_practical_raises(self):
        with self.assertRaises(ValueError):
            weighted(3, 3, 3, -1)

    def test_above_5_technical_raises(self):
        with self.assertRaises(ValueError):
            weighted(6, 3, 3, 3)

    def test_above_5_depth_raises(self):
        with self.assertRaises(ValueError):
            weighted(3, 6, 3, 3)

    def test_above_5_problem_solving_raises(self):
        with self.assertRaises(ValueError):
            weighted(3, 3, 6, 3)

    def test_above_5_practical_raises(self):
        with self.assertRaises(ValueError):
            weighted(3, 3, 3, 6)

    def test_all_6_raises(self):
        with self.assertRaises(ValueError):
            weighted(6, 6, 6, 6)

    def test_boundary_0_does_not_raise(self):
        # 0 is a valid boundary — should not raise
        try:
            weighted(0, 0, 0, 0)
        except ValueError:
            self.fail("weighted(0,0,0,0) raised ValueError unexpectedly")

    def test_boundary_5_does_not_raise(self):
        # 5 is a valid boundary — should not raise
        try:
            weighted(5, 5, 5, 5)
        except ValueError:
            self.fail("weighted(5,5,5,5) raised ValueError unexpectedly")


class TestReturnType(unittest.TestCase):
    """weighted() must return a float."""

    def test_returns_float(self):
        result = weighted(3, 3, 3, 3)
        self.assertIsInstance(result, float)


if __name__ == "__main__":
    unittest.main()
