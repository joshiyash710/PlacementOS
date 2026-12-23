"""T-GC-RULES-TEST-1 — tests for api.rules.skill_precedence (GitHub Check).

Precedence is by SOURCE — ``test > repo > resume`` i.e.
``interview > github > resume`` (IMPL §3) — NOT by points.  The decisive
case (C-7): an interview ``Needs improvement`` (0.4) effective-outranks a
github ``Demonstrated`` (0.8), because a tested outcome is stronger evidence
than a repo signal.  GitHub Check must therefore never let its github layer
raise OR lower the effective status away from a present interview layer
(C-5 / §7.5).

Pure deterministic rule — no AI, no network, no file/DB I/O.
"""

from __future__ import annotations

import unittest

from api.rules.skill_precedence import (
    RULES_VERSION,
    STATUS_POINTS,
    effective_status,
)


def _layer(source: str, status: str) -> dict:
    return {"source": source, "status": status}


class TestEmpty(unittest.TestCase):
    def test_no_layers_is_unknown(self):
        got = effective_status([])
        self.assertEqual(got["status"], "Unknown")
        self.assertEqual(got["points"], 0.0)
        self.assertIsNone(got["source"])
        self.assertEqual(got["rules_version"], RULES_VERSION)


class TestSingleLayer(unittest.TestCase):
    def test_github_demonstrated(self):
        got = effective_status([_layer("github", "Demonstrated")])
        self.assertEqual(got["status"], "Demonstrated")
        self.assertEqual(got["points"], 0.8)
        self.assertEqual(got["source"], "github")

    def test_resume_claimed(self):
        got = effective_status([_layer("resume", "Claimed")])
        self.assertEqual(got["status"], "Claimed")
        self.assertEqual(got["points"], 0.3)
        self.assertEqual(got["source"], "resume")

    def test_interview_verified(self):
        got = effective_status([_layer("interview", "Verified")])
        self.assertEqual(got["status"], "Verified")
        self.assertEqual(got["points"], 1.0)
        self.assertEqual(got["source"], "interview")


class TestPrecedenceBySource(unittest.TestCase):
    def test_interview_beats_github(self):
        got = effective_status(
            [_layer("github", "Demonstrated"), _layer("interview", "Verified")]
        )
        self.assertEqual(got["source"], "interview")
        self.assertEqual(got["status"], "Verified")

    def test_github_beats_resume(self):
        got = effective_status(
            [_layer("resume", "Claimed"), _layer("github", "Demonstrated")]
        )
        self.assertEqual(got["source"], "github")
        self.assertEqual(got["status"], "Demonstrated")

    def test_all_three_interview_wins(self):
        got = effective_status(
            [
                _layer("resume", "Claimed"),
                _layer("github", "Demonstrated"),
                _layer("interview", "Verified"),
            ]
        )
        self.assertEqual(got["source"], "interview")

    def test_c7_needs_improvement_outranks_demonstrated(self):
        # THE decisive case: a weaker-sounding interview result still wins over a
        # higher-points github signal, because precedence is by source not points.
        got = effective_status(
            [_layer("github", "Demonstrated"), _layer("interview", "Needs improvement")]
        )
        self.assertEqual(got["source"], "interview")
        self.assertEqual(got["status"], "Needs improvement")
        self.assertEqual(got["points"], 0.4)
        # ... and the github signal's 0.8 did NOT win.
        self.assertLess(got["points"], STATUS_POINTS["Demonstrated"])

    def test_order_independent(self):
        a = effective_status(
            [_layer("interview", "Verified"), _layer("github", "Demonstrated")]
        )
        b = effective_status(
            [_layer("github", "Demonstrated"), _layer("interview", "Verified")]
        )
        self.assertEqual(a, b)


class TestPointsMap(unittest.TestCase):
    def test_impl_section_3_points(self):
        self.assertEqual(STATUS_POINTS["Verified"], 1.0)
        self.assertEqual(STATUS_POINTS["Demonstrated"], 0.8)
        self.assertEqual(STATUS_POINTS["Needs improvement"], 0.4)
        self.assertEqual(STATUS_POINTS["Claimed"], 0.3)
        self.assertEqual(STATUS_POINTS["Unknown"], 0.0)

    def test_points_derived_from_status(self):
        for status, pts in STATUS_POINTS.items():
            if status == "Unknown":
                continue
            got = effective_status([_layer("github", status)])
            self.assertEqual(got["points"], pts)


class TestValidation(unittest.TestCase):
    def test_unknown_source_raises(self):
        with self.assertRaises(ValueError):
            effective_status([_layer("linkedin", "Demonstrated")])

    def test_unknown_status_raises(self):
        with self.assertRaises(ValueError):
            effective_status([_layer("github", "Amazing")])


if __name__ == "__main__":
    unittest.main()
