"""
T-RULES-TEST-1 — TDD (red phase)
Tests for api.rules.skill_status.map_interview_status
Covers every [BG §3.1] boundary value.
No AI import, no network, no file/DB I/O.
"""
import unittest

from api.rules.skill_status import map_interview_status


class TestVerifiedBoundary(unittest.TestCase):
    """Average boundary: 3.49 vs 3.50 with qualifying inputs."""

    def test_avg_exactly_350_two_questions_max_level_3_gives_verified(self):
        result = map_interview_status(avg=3.50, num_questions=2, max_level=3)
        self.assertEqual(result["status"], "Verified")

    def test_avg_349_two_questions_max_level_3_does_not_give_verified(self):
        result = map_interview_status(avg=3.49, num_questions=2, max_level=3)
        self.assertNotEqual(result["status"], "Verified")

    def test_avg_500_two_questions_max_level_3_gives_verified(self):
        result = map_interview_status(avg=5.00, num_questions=2, max_level=3)
        self.assertEqual(result["status"], "Verified")

    def test_avg_350_one_question_max_level_3_does_not_give_verified(self):
        """num_questions=1 is never enough for Verified regardless of avg."""
        result = map_interview_status(avg=3.50, num_questions=1, max_level=3)
        self.assertNotEqual(result["status"], "Verified")

    def test_avg_500_one_question_max_level_3_does_not_give_verified(self):
        result = map_interview_status(avg=5.00, num_questions=1, max_level=3)
        self.assertNotEqual(result["status"], "Verified")

    def test_avg_350_two_questions_max_level_2_does_not_give_verified(self):
        """max_level=2 (no question at level 3+) is never enough for Verified."""
        result = map_interview_status(avg=3.50, num_questions=2, max_level=2)
        self.assertNotEqual(result["status"], "Verified")

    def test_avg_500_two_questions_max_level_2_does_not_give_verified(self):
        result = map_interview_status(avg=5.00, num_questions=2, max_level=2)
        self.assertNotEqual(result["status"], "Verified")

    def test_avg_350_three_questions_max_level_3_gives_verified(self):
        result = map_interview_status(avg=3.50, num_questions=3, max_level=3)
        self.assertEqual(result["status"], "Verified")

    def test_avg_350_two_questions_max_level_4_gives_verified(self):
        result = map_interview_status(avg=3.50, num_questions=2, max_level=4)
        self.assertEqual(result["status"], "Verified")


class TestVerifiedMetadata(unittest.TestCase):
    """Verified must carry shows_date=True and refresh_after_days=180."""

    def test_verified_shows_date_is_true(self):
        result = map_interview_status(avg=3.50, num_questions=2, max_level=3)
        self.assertTrue(result["shows_date"])

    def test_verified_refresh_after_days_is_180(self):
        result = map_interview_status(avg=3.50, num_questions=2, max_level=3)
        self.assertEqual(result["refresh_after_days"], 180)

    def test_verified_tested_not_verified_is_false(self):
        result = map_interview_status(avg=3.50, num_questions=2, max_level=3)
        self.assertFalse(result["tested_not_verified"])

    def test_verified_points_is_1_0(self):
        result = map_interview_status(avg=3.50, num_questions=2, max_level=3)
        self.assertAlmostEqual(result["points"], 1.0)


class TestNeedsImprovementBoundary(unittest.TestCase):
    """Average boundary: 2.49 → Needs improvement; 2.50 → unchanged/tested_not_verified."""

    def test_avg_249_gives_needs_improvement(self):
        result = map_interview_status(avg=2.49, num_questions=2, max_level=3)
        self.assertEqual(result["status"], "Needs improvement")

    def test_avg_000_gives_needs_improvement(self):
        result = map_interview_status(avg=0.0, num_questions=2, max_level=3)
        self.assertEqual(result["status"], "Needs improvement")

    def test_avg_249_points_is_04(self):
        result = map_interview_status(avg=2.49, num_questions=2, max_level=3)
        self.assertAlmostEqual(result["points"], 0.4)

    def test_avg_249_tested_not_verified_is_false(self):
        result = map_interview_status(avg=2.49, num_questions=2, max_level=3)
        self.assertFalse(result["tested_not_verified"])

    def test_avg_250_does_not_give_needs_improvement(self):
        result = map_interview_status(avg=2.50, num_questions=2, max_level=3)
        self.assertNotEqual(result["status"], "Needs improvement")

    def test_avg_349_does_not_give_needs_improvement(self):
        result = map_interview_status(avg=3.49, num_questions=2, max_level=3)
        self.assertNotEqual(result["status"], "Needs improvement")


class TestUnchangedTestedNotVerified(unittest.TestCase):
    """Average in [2.5, 3.5) leaves prior_status unchanged with tested_not_verified=True."""

    def test_avg_250_returns_prior_status_unchanged(self):
        result = map_interview_status(
            avg=2.50, num_questions=2, max_level=3, prior_status="Demonstrated"
        )
        self.assertEqual(result["status"], "Demonstrated")

    def test_avg_349_returns_prior_status_unchanged(self):
        result = map_interview_status(
            avg=3.49, num_questions=2, max_level=3, prior_status="Claimed"
        )
        self.assertEqual(result["status"], "Claimed")

    def test_avg_30_returns_prior_status_unchanged(self):
        result = map_interview_status(
            avg=3.0, num_questions=2, max_level=3, prior_status="Claimed"
        )
        self.assertEqual(result["status"], "Claimed")

    def test_avg_250_tested_not_verified_is_true(self):
        result = map_interview_status(avg=2.50, num_questions=2, max_level=3)
        self.assertTrue(result["tested_not_verified"])

    def test_avg_349_tested_not_verified_is_true(self):
        result = map_interview_status(avg=3.49, num_questions=2, max_level=3)
        self.assertTrue(result["tested_not_verified"])

    def test_avg_250_prior_none_tested_not_verified_true(self):
        result = map_interview_status(avg=2.50, num_questions=2, max_level=3, prior_status=None)
        self.assertTrue(result["tested_not_verified"])

    def test_avg_30_shows_date_is_false(self):
        result = map_interview_status(avg=3.0, num_questions=2, max_level=3)
        self.assertFalse(result["shows_date"])

    def test_avg_30_refresh_after_days_is_none(self):
        result = map_interview_status(avg=3.0, num_questions=2, max_level=3)
        self.assertIsNone(result["refresh_after_days"])


class TestNeverDemonstrated(unittest.TestCase):
    """An interview result MUST NEVER return 'Demonstrated' as a computed status.
    Demonstrated is a repository signal (BG §3.1/§3.2), not an interview outcome.
    """

    def test_all_5s_does_not_produce_demonstrated(self):
        result = map_interview_status(avg=5.0, num_questions=10, max_level=4)
        self.assertNotEqual(result["status"], "Demonstrated")

    def test_all_0s_does_not_produce_demonstrated(self):
        result = map_interview_status(avg=0.0, num_questions=0, max_level=1)
        self.assertNotEqual(result["status"], "Demonstrated")

    def test_mid_range_does_not_produce_demonstrated(self):
        result = map_interview_status(avg=2.75, num_questions=2, max_level=2)
        self.assertNotEqual(result["status"], "Demonstrated")

    def test_prior_demonstrated_in_band_keeps_it_as_prior_not_new_demonstrated(self):
        # In [2.5,3.5) the prior comes through unchanged — but this is because
        # the INTERVIEW doesn't produce a new status, not because Demonstrated
        # is ever set by this function from scratch.
        result = map_interview_status(
            avg=3.0, num_questions=2, max_level=3, prior_status="Demonstrated"
        )
        # This is the prior passing through, which is acceptable (BG §3.1 precedence).
        # The critical invariant: map_interview_status must never EMIT "Demonstrated"
        # for avg outside the band that just passes through the prior.
        # For a Verified avg (3.5+), Demonstrated must NOT appear.
        result_verified_path = map_interview_status(
            avg=4.0, num_questions=2, max_level=3, prior_status="Demonstrated"
        )
        self.assertNotEqual(result_verified_path["status"], "Demonstrated")

    def test_needs_improvement_path_does_not_produce_demonstrated(self):
        result = map_interview_status(
            avg=1.0, num_questions=2, max_level=3, prior_status="Demonstrated"
        )
        self.assertNotEqual(result["status"], "Demonstrated")


class TestReturnShape(unittest.TestCase):
    """Every call returns a dict with the five required keys."""

    REQUIRED_KEYS = {"status", "points", "shows_date", "refresh_after_days", "tested_not_verified"}

    def _assert_shape(self, result):
        self.assertIsInstance(result, dict)
        for key in self.REQUIRED_KEYS:
            self.assertIn(key, result, msg=f"Missing key: {key}")

    def test_verified_path_has_all_keys(self):
        self._assert_shape(map_interview_status(avg=3.5, num_questions=2, max_level=3))

    def test_needs_improvement_path_has_all_keys(self):
        self._assert_shape(map_interview_status(avg=2.0, num_questions=2, max_level=3))

    def test_unchanged_path_has_all_keys(self):
        self._assert_shape(map_interview_status(avg=3.0, num_questions=2, max_level=3))


if __name__ == "__main__":
    unittest.main()
