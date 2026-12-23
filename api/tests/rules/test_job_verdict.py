"""
R1 rules — tests for api.rules.job_verdict.job_verdict (BG §3 boundaries).
No AI import, no network, no file/DB I/O.
"""

import unittest

from api.rules.job_verdict import job_verdict


class TestEligibilityGate(unittest.TestCase):
    def test_failed_rule_forces_skip_and_names_it(self):
        r = job_verdict([0.9, 0.9], failed_rules=["CGPA >= 7.0"])
        self.assertEqual(r["verdict"], "Skip")
        self.assertIn("CGPA >= 7.0", r["reason"])

    def test_failed_rule_overrides_a_strong_match(self):
        r = job_verdict([1.0, 1.0, 1.0], failed_rules=["2026 batch only"])
        self.assertEqual(r["verdict"], "Skip")


class TestVerdictBands(unittest.TestCase):
    def test_avg_060_zero_gaps_is_apply_now(self):
        r = job_verdict([0.6, 0.6])
        self.assertEqual(r["verdict"], "Apply now")

    def test_avg_just_below_060_is_prepare_first(self):
        r = job_verdict([0.59, 0.59])
        self.assertEqual(r["verdict"], "Prepare first")

    def test_high_avg_but_two_gaps_is_not_apply_now(self):
        # avg = (1 + 1 + 0.4 + 0.4)/4 = 0.70 >= 0.60, but 2 gaps (< 0.5) → Prepare first.
        r = job_verdict([1.0, 1.0, 0.4, 0.4])
        self.assertEqual(r["gaps"], 2)
        self.assertEqual(r["verdict"], "Prepare first")

    def test_high_avg_with_one_gap_is_apply_now(self):
        # avg = (1 + 1 + 1 + 0.4)/4 = 0.85, exactly 1 gap → still Apply now.
        r = job_verdict([1.0, 1.0, 1.0, 0.4])
        self.assertEqual(r["gaps"], 1)
        self.assertEqual(r["verdict"], "Apply now")

    def test_avg_035_is_prepare_first(self):
        r = job_verdict([0.35, 0.35])
        self.assertEqual(r["verdict"], "Prepare first")

    def test_avg_just_below_035_is_stretch(self):
        r = job_verdict([0.34, 0.34])
        self.assertEqual(r["verdict"], "Stretch")

    def test_no_must_haves_is_apply_now(self):
        r = job_verdict([])
        self.assertEqual(r["verdict"], "Apply now")
        self.assertEqual(r["gaps"], 0)


class TestUncertainFlag(unittest.TestCase):
    def test_unclear_rule_keeps_verdict_but_flags_uncertain(self):
        r = job_verdict([0.9, 0.9], unclear_rules=["backlog policy unclear"])
        self.assertEqual(r["verdict"], "Apply now")  # verdict kept
        self.assertTrue(r["uncertain"])
        self.assertIn("backlog policy unclear", r["confirm_rules"])

    def test_no_unclear_rules_is_not_uncertain(self):
        r = job_verdict([0.9, 0.9])
        self.assertFalse(r["uncertain"])


class TestNoHiringOdds(unittest.TestCase):
    def test_result_has_no_probability_or_odds_field(self):
        r = job_verdict([0.7, 0.7])
        for forbidden in ("probability", "odds", "chance", "hiring_probability"):
            self.assertNotIn(forbidden, r)


if __name__ == "__main__":
    unittest.main()
