"""
T-RULES-TEST-6 — TDD (red phase)
Tests for api.rules.interview_cap
  - INTERVIEW_DAILY_CAP constant equals 4
  - remaining(used_today, cap) -> int, never negative
  - is_capped(used_today, cap) -> bool
No AI import, no network, no file/DB I/O.
"""
import unittest

import api.rules.interview_cap as cap_module
from api.rules.interview_cap import INTERVIEW_DAILY_CAP, is_capped, remaining


class TestConstant(unittest.TestCase):
    """INTERVIEW_DAILY_CAP must equal exactly 4 (BG §6.4 / AC-13)."""

    def test_daily_cap_constant_is_4(self):
        self.assertEqual(INTERVIEW_DAILY_CAP, 4)

    def test_constant_is_int(self):
        self.assertIsInstance(INTERVIEW_DAILY_CAP, int)

    def test_constant_accessible_on_module(self):
        self.assertEqual(cap_module.INTERVIEW_DAILY_CAP, 4)


class TestRemaining(unittest.TestCase):
    """remaining(used_today) returns cap - used_today, clamped to >= 0."""

    def test_used_0_remaining_is_4(self):
        self.assertEqual(remaining(used_today=0), 4)

    def test_used_1_remaining_is_3(self):
        self.assertEqual(remaining(used_today=1), 3)

    def test_used_2_remaining_is_2(self):
        self.assertEqual(remaining(used_today=2), 2)

    def test_used_3_remaining_is_1(self):
        self.assertEqual(remaining(used_today=3), 1)

    def test_used_4_remaining_is_0(self):
        self.assertEqual(remaining(used_today=4), 0)

    def test_used_5_remaining_is_0_clamped(self):
        # Over-cap (e.g. race condition / data anomaly) → clamped to 0, never negative
        self.assertEqual(remaining(used_today=5), 0)

    def test_used_100_remaining_is_0_clamped(self):
        self.assertEqual(remaining(used_today=100), 0)

    def test_remaining_never_negative(self):
        for used in range(0, 10):
            result = remaining(used_today=used)
            self.assertGreaterEqual(result, 0, msg=f"remaining negative at used={used}")

    def test_remaining_returns_int(self):
        self.assertIsInstance(remaining(used_today=0), int)

    def test_custom_cap_respected(self):
        # Callers may pass a custom cap override
        self.assertEqual(remaining(used_today=2, cap=10), 8)
        self.assertEqual(remaining(used_today=10, cap=10), 0)
        self.assertEqual(remaining(used_today=11, cap=10), 0)


class TestIsCapped(unittest.TestCase):
    """is_capped returns True when used_today >= cap."""

    def test_used_0_not_capped(self):
        self.assertFalse(is_capped(used_today=0))

    def test_used_1_not_capped(self):
        self.assertFalse(is_capped(used_today=1))

    def test_used_3_not_capped(self):
        self.assertFalse(is_capped(used_today=3))

    def test_used_4_is_capped(self):
        self.assertTrue(is_capped(used_today=4))

    def test_used_5_is_capped(self):
        # Over-cap is still capped
        self.assertTrue(is_capped(used_today=5))

    def test_used_100_is_capped(self):
        self.assertTrue(is_capped(used_today=100))

    def test_is_capped_returns_bool(self):
        self.assertIsInstance(is_capped(used_today=0), bool)
        self.assertIsInstance(is_capped(used_today=4), bool)

    def test_custom_cap_respected_not_capped(self):
        self.assertFalse(is_capped(used_today=5, cap=10))

    def test_custom_cap_respected_capped(self):
        self.assertTrue(is_capped(used_today=10, cap=10))


class TestRemainingIsCappedConsistency(unittest.TestCase):
    """remaining()==0 iff is_capped()==True for the same inputs."""

    def test_consistency_across_range(self):
        for used in range(0, 8):
            rem = remaining(used_today=used)
            capped = is_capped(used_today=used)
            if rem == 0:
                self.assertTrue(
                    capped,
                    msg=f"remaining==0 but is_capped==False at used={used}"
                )
            if not capped:
                self.assertGreater(
                    rem,
                    0,
                    msg=f"is_capped==False but remaining==0 at used={used}"
                )


if __name__ == "__main__":
    unittest.main()
