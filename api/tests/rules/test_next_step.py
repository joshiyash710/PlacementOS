"""
R1 rules — tests for api.rules.next_step (BG §3 priority formula).
No AI import, no network, no file/DB I/O.
"""

import math
import unittest

from api.rules.next_step import (
    WEIGHT_MUST_HAVE,
    WEIGHT_NICE_TO_HAVE,
    rank_steps,
    step_priority,
    urgency,
)


class TestUrgency(unittest.TestCase):
    def test_far_deadline_floors_at_one(self):
        self.assertEqual(urgency(14), 1.0)
        self.assertEqual(urgency(30), 1.0)  # floored, never below 1

    def test_closer_deadline_increases_urgency(self):
        self.assertGreater(urgency(7), urgency(14))
        self.assertAlmostEqual(urgency(0), 1 + 14 / 14)  # 2.0 at the deadline


class TestStepPriority(unittest.TestCase):
    def test_matches_the_formula(self):
        got = step_priority(points=0.2, job_share=0.5, weight=1.0, days_left=14, hours=4)
        expected = (1 - 0.2) * 0.5 * 1.0 * 1.0 / math.sqrt(4)
        self.assertAlmostEqual(got, expected)

    def test_less_proven_skill_scores_higher(self):
        low = step_priority(points=0.2, job_share=0.5, weight=1.0, days_left=14, hours=4)
        high = step_priority(points=0.8, job_share=0.5, weight=1.0, days_left=14, hours=4)
        self.assertGreater(low, high)

    def test_must_have_outranks_nice_to_have_all_else_equal(self):
        must = step_priority(points=0.3, job_share=0.5, weight=WEIGHT_MUST_HAVE, days_left=14, hours=4)
        nice = step_priority(points=0.3, job_share=0.5, weight=WEIGHT_NICE_TO_HAVE, days_left=14, hours=4)
        self.assertGreater(must, nice)

    def test_more_hours_dampens_priority(self):
        quick = step_priority(points=0.3, job_share=0.5, weight=1.0, days_left=14, hours=1)
        slow = step_priority(points=0.3, job_share=0.5, weight=1.0, days_left=14, hours=16)
        self.assertGreater(quick, slow)

    def test_zero_hours_raises(self):
        with self.assertRaises(ValueError):
            step_priority(points=0.3, job_share=0.5, weight=1.0, days_left=14, hours=0)


class TestRankSteps(unittest.TestCase):
    def test_orders_by_priority_desc(self):
        ranked = rank_steps(
            [
                {"label": "A", "points": 0.9, "job_share": 0.2, "weight": 0.5, "days_left": 14, "hours": 9},
                {"label": "B", "points": 0.1, "job_share": 0.9, "weight": 1.0, "days_left": 2, "hours": 4},
            ]
        )
        self.assertEqual(ranked[0]["label"], "B")
        self.assertGreater(ranked[0]["priority"], ranked[1]["priority"])


if __name__ == "__main__":
    unittest.main()
