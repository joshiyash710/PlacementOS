"""
T-RULES-TEST-3 — TDD (red phase)
Tests for api.rules.proofcard_eligibility.is_eligible
Rule: weighted_score >= 3.5 AND has_clip (FR-F1, BG §3.1 OQ-D)
No AI import, no network, no file/DB I/O.
"""
import unittest

from api.rules.proofcard_eligibility import is_eligible


class TestExactBoundary(unittest.TestCase):
    """Boundary at exactly 3.5."""

    def test_exactly_350_with_clip_is_eligible(self):
        self.assertTrue(is_eligible(weighted_score=3.5, has_clip=True))

    def test_exactly_349_with_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=3.49, has_clip=True))

    def test_above_350_with_clip_is_eligible(self):
        self.assertTrue(is_eligible(weighted_score=4.0, has_clip=True))

    def test_exactly_350_with_clip_is_exactly_at_threshold(self):
        # Confirm the boundary is inclusive (>=3.5, not >3.5)
        self.assertTrue(is_eligible(weighted_score=3.5, has_clip=True))
        self.assertFalse(is_eligible(weighted_score=3.4999, has_clip=True))


class TestClipRequirement(unittest.TestCase):
    """has_clip=False must always fail, regardless of score."""

    def test_350_without_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=3.5, has_clip=False))

    def test_400_without_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=4.0, has_clip=False))

    def test_500_without_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=5.0, has_clip=False))

    def test_000_without_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=0.0, has_clip=False))


class TestBelowThresholdWithClip(unittest.TestCase):
    """Score below 3.5 is never eligible, even with a clip."""

    def test_000_with_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=0.0, has_clip=True))

    def test_250_with_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=2.5, has_clip=True))

    def test_349_with_clip_is_not_eligible(self):
        self.assertFalse(is_eligible(weighted_score=3.49, has_clip=True))


class TestReturnType(unittest.TestCase):
    """is_eligible must return a bool."""

    def test_returns_bool_true(self):
        result = is_eligible(weighted_score=3.5, has_clip=True)
        self.assertIsInstance(result, bool)

    def test_returns_bool_false(self):
        result = is_eligible(weighted_score=3.0, has_clip=True)
        self.assertIsInstance(result, bool)


if __name__ == "__main__":
    unittest.main()
