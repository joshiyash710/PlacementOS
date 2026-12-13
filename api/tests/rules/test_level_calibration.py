"""
T-RULES-TEST-5 — TDD (red phase)
Tests for api.rules.level_calibration.next_level
Rules:
  - mean of last up-to-4 scores >= 4 → +1 (strong window)
  - mean of last up-to-4 scores <= 2 → -1 (weak window)
  - otherwise → unchanged
  - bounded to [1, 4] (clamped, never 0 or 5)
  - empty recent_scores → unchanged
No AI import, no network, no file/DB I/O.
"""
import unittest

from api.rules.level_calibration import next_level


class TestStrongWindowGoesUp(unittest.TestCase):
    """Mean of last up-to-4 scores >= 4 → level increments by 1."""

    def test_all_5s_window_increments_level(self):
        self.assertEqual(next_level(current_level=2, recent_scores=[5.0, 5.0, 5.0, 5.0]), 3)

    def test_mean_exactly_4_increments_level(self):
        # [4.0, 4.0, 4.0, 4.0] → mean=4.0 → strong
        self.assertEqual(next_level(current_level=2, recent_scores=[4.0, 4.0, 4.0, 4.0]), 3)

    def test_strong_window_from_level_1(self):
        self.assertEqual(next_level(current_level=1, recent_scores=[4.5, 4.5, 4.5, 4.5]), 2)

    def test_strong_window_from_level_3(self):
        self.assertEqual(next_level(current_level=3, recent_scores=[5.0, 4.0, 5.0, 4.0]), 4)

    def test_only_last_4_used_when_more_provided(self):
        # First score is 0.0 but last 4 are strong → should go up
        self.assertEqual(
            next_level(current_level=2, recent_scores=[0.0, 0.0, 5.0, 5.0, 5.0, 5.0]),
            3
        )


class TestWeakWindowGoesDown(unittest.TestCase):
    """Mean of last up-to-4 scores <= 2 → level decrements by 1."""

    def test_all_0s_window_decrements_level(self):
        self.assertEqual(next_level(current_level=3, recent_scores=[0.0, 0.0, 0.0, 0.0]), 2)

    def test_mean_exactly_2_decrements_level(self):
        # [2.0, 2.0, 2.0, 2.0] → mean=2.0 → weak
        self.assertEqual(next_level(current_level=3, recent_scores=[2.0, 2.0, 2.0, 2.0]), 2)

    def test_weak_window_from_level_4(self):
        self.assertEqual(next_level(current_level=4, recent_scores=[1.0, 2.0, 1.0, 2.0]), 3)

    def test_weak_window_from_level_2(self):
        self.assertEqual(next_level(current_level=2, recent_scores=[1.0, 1.0, 1.5, 2.0]), 1)

    def test_only_last_4_used_weak(self):
        # First scores are 5.0 but last 4 are weak → should go down
        self.assertEqual(
            next_level(current_level=3, recent_scores=[5.0, 5.0, 1.0, 1.0, 1.0, 1.0]),
            2
        )


class TestMidRangeUnchanged(unittest.TestCase):
    """Mean in (2, 4) → level stays the same."""

    def test_mean_3_is_unchanged(self):
        self.assertEqual(next_level(current_level=2, recent_scores=[3.0, 3.0, 3.0, 3.0]), 2)

    def test_mean_201_is_unchanged(self):
        # Just above the weak threshold
        self.assertEqual(next_level(current_level=2, recent_scores=[2.1, 2.1, 2.1, 2.1]), 2)

    def test_mean_399_is_unchanged(self):
        # Just below the strong threshold
        self.assertEqual(next_level(current_level=2, recent_scores=[3.99, 3.99, 3.99, 3.99]), 2)

    def test_mixed_scores_averaging_mid(self):
        # [1.0, 5.0] → mean=3.0 → unchanged
        self.assertEqual(next_level(current_level=3, recent_scores=[1.0, 5.0]), 3)


class TestEmptyScoresUnchanged(unittest.TestCase):
    """Empty recent_scores list → unchanged (no data to decide)."""

    def test_empty_list_returns_current_level(self):
        self.assertEqual(next_level(current_level=2, recent_scores=[]), 2)

    def test_empty_list_level_1_stays_1(self):
        self.assertEqual(next_level(current_level=1, recent_scores=[]), 1)

    def test_empty_list_level_4_stays_4(self):
        self.assertEqual(next_level(current_level=4, recent_scores=[]), 4)


class TestBoundaryClamping(unittest.TestCase):
    """Level is clamped to [1, 4] — never goes below 1 or above 4."""

    def test_level_4_strong_clamped_to_4(self):
        # Level 4 + strong window → would be 5, but clamped to 4
        self.assertEqual(next_level(current_level=4, recent_scores=[5.0, 5.0, 5.0, 5.0]), 4)

    def test_level_1_weak_clamped_to_1(self):
        # Level 1 + weak window → would be 0, but clamped to 1
        self.assertEqual(next_level(current_level=1, recent_scores=[0.0, 0.0, 0.0, 0.0]), 1)

    def test_level_4_strong_does_not_return_5(self):
        result = next_level(current_level=4, recent_scores=[5.0, 5.0, 5.0, 5.0])
        self.assertLessEqual(result, 4)

    def test_level_1_weak_does_not_return_0(self):
        result = next_level(current_level=1, recent_scores=[0.0, 0.0, 0.0, 0.0])
        self.assertGreaterEqual(result, 1)

    def test_result_always_between_1_and_4_inclusive(self):
        for level in [1, 2, 3, 4]:
            for scores in [[0.0], [2.5], [5.0], []]:
                result = next_level(current_level=level, recent_scores=scores)
                self.assertGreaterEqual(result, 1, msg=f"level={level}, scores={scores}")
                self.assertLessEqual(result, 4, msg=f"level={level}, scores={scores}")


class TestReturnType(unittest.TestCase):
    """next_level must return an int."""

    def test_returns_int(self):
        result = next_level(current_level=2, recent_scores=[3.0, 3.0])
        self.assertIsInstance(result, int)


if __name__ == "__main__":
    unittest.main()
