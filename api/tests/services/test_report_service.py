"""Unit tests for api/services/report_service.py — offline.

All tests use mocked DB (rls_session patched) and mock the skill_evidence stub.
No real network, no real DB.

Coverage targets
----------------
T-SVC-5 acceptance criteria:
- Zero scored turns → deterministic closing text from zero_answer_closing(),
  no score rows written (AC-8, Rule 1).
- With scored turns → status computed by map_interview_status (the rule),
  not AI.
- rules_version written to interview_session (FR-I5).
- prompt_version written to interview_session (§7.4).
- write_skill_evidence called (FR-I5).
- "Demonstrated" never passed to write_skill_evidence (spec §10.2 / FR-E4).
- Isolation: rls_session always called with the correct user_id.
- Closing text is the EXACT string from zero_answer_closing() (deterministic).
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, call, patch

from api.rules.closing_zero_answer import zero_answer_closing
from api.rules.skill_status import RULES_VERSION
from api.services.report_service import ReportResult, finalize_report


# ---------------------------------------------------------------------------
# Helpers — mock rls_session
# ---------------------------------------------------------------------------

def _make_mock_cursor(rows: list[tuple] | None = None):
    cur = MagicMock()
    cur.fetchall.return_value = rows or []
    cur.fetchone.return_value = None
    return cur


def _make_rls_ctx(cursor):
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=cursor)
    ctx.__exit__ = MagicMock(return_value=False)
    return ctx


# ---------------------------------------------------------------------------
# Test: zero scored turns
# ---------------------------------------------------------------------------

class TestZeroScoredTurns(unittest.TestCase):
    """When no answer_score rows exist, return deterministic closing text."""

    def test_closing_text_matches_zero_answer_rule(self):
        """Closing text must be EXACTLY the string from zero_answer_closing()."""
        cur = _make_mock_cursor(rows=[])  # no scored rows
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence") as mock_wse:
            result = finalize_report(
                "sess-z-001", "user-z-001",
                skill_name="Python",
                prior_status=None,
                prompt_version="judge-v1",
            )

        self.assertEqual(result.closing_text, zero_answer_closing())
        # write_skill_evidence must NOT be called for zero-answer sessions.
        mock_wse.assert_not_called()

    def test_scored_turns_is_zero(self):
        cur = _make_mock_cursor(rows=[])
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            result = finalize_report(
                "sess-z-002", "user-z-002",
                skill_name="Python",
                prior_status=None,
                prompt_version="judge-v1",
            )

        self.assertEqual(result.scored_turns, 0)

    def test_zero_turns_status_decision_has_no_fabricated_score(self):
        """Status decision on the zero path must have no invented score (Rule 1)."""
        cur = _make_mock_cursor(rows=[])
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            result = finalize_report(
                "sess-z-003", "user-z-003",
                skill_name="Kubernetes",
                prior_status=None,
                prompt_version="judge-v1",
            )

        # points must be None — no fabricated score.
        self.assertIsNone(result.status_decision["points"])
        # status must be None — no fabricated outcome.
        self.assertIsNone(result.status_decision["status"])

    def test_zero_turns_closing_text_in_status_decision(self):
        """The status_decision dict includes closing_text on the zero path."""
        cur = _make_mock_cursor(rows=[])
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            result = finalize_report(
                "sess-z-004", "user-z-004",
                skill_name="FastAPI",
                prior_status=None,
                prompt_version="judge-v1",
            )

        self.assertIn("closing_text", result.status_decision)
        self.assertEqual(result.status_decision["closing_text"], zero_answer_closing())

    def test_rules_version_written_on_zero_path(self):
        """rules_version is written to the session even when zero turns scored."""
        executed_sqls = []

        def mock_execute(sql, params=None):
            executed_sqls.append((sql, params))

        cur = MagicMock()
        cur.fetchall.return_value = []
        cur.fetchone.return_value = None
        cur.execute.side_effect = mock_execute
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            finalize_report(
                "sess-z-005", "user-z-005",
                skill_name="Python",
                prior_status=None,
                prompt_version="judge-v1",
            )

        # Find the UPDATE interview_session call.
        updates = [s for s in executed_sqls if "UPDATE interview_session" in s[0]]
        self.assertTrue(len(updates) >= 1, "Expected UPDATE interview_session for versions")
        # Check RULES_VERSION is in the params.
        all_params = str([s[1] for s in updates])
        self.assertIn(RULES_VERSION, all_params)


# ---------------------------------------------------------------------------
# Test: with scored turns — status from rules, not AI
# ---------------------------------------------------------------------------

class TestWithScoredTurns(unittest.TestCase):

    def _run_with_rows(self, rows: list[tuple], *, skill="Python", prior=None):
        cur = _make_mock_cursor(rows=rows)
        ctx = _make_rls_ctx(cur)
        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            return finalize_report(
                "sess-s-001", "user-s-001",
                skill_name=skill,
                prior_status=prior,
                prompt_version="judge-v1",
            )

    def test_verified_when_avg_high_enough(self):
        """avg >= 3.5, num_questions >= 2, max_level >= 3 → Verified."""
        # (weighted, level) rows
        rows = [(4.0, 3), (4.2, 3), (3.8, 3)]
        result = self._run_with_rows(rows)
        self.assertEqual(result.status_decision["status"], "Verified")
        self.assertIsNone(result.closing_text)

    def test_needs_improvement_when_avg_low(self):
        """avg < 2.5 → Needs improvement."""
        rows = [(1.5, 2), (2.0, 2)]
        result = self._run_with_rows(rows)
        self.assertEqual(result.status_decision["status"], "Needs improvement")

    def test_indeterminate_band_returns_prior_status(self):
        """2.5 <= avg < 3.5 → prior_status passed through."""
        rows = [(3.0, 3), (3.0, 3)]
        result = self._run_with_rows(rows, prior="Demonstrated")
        self.assertEqual(result.status_decision["status"], "Demonstrated")
        self.assertTrue(result.status_decision["tested_not_verified"])

    def test_scored_turns_count_correct(self):
        rows = [(4.0, 3), (4.0, 3), (4.0, 3)]
        result = self._run_with_rows(rows)
        self.assertEqual(result.scored_turns, 3)

    def test_no_closing_text_when_turns_exist(self):
        """closing_text is None when there are real scored turns."""
        rows = [(4.0, 3), (4.0, 3)]
        result = self._run_with_rows(rows)
        self.assertIsNone(result.closing_text)

    def test_status_not_from_ai(self):
        """Status must come from map_interview_status, not from any AI call.

        We verify this by confirming the status matches the deterministic rule
        output for the given inputs.
        """
        from api.rules.skill_status import map_interview_status
        rows = [(3.6, 3), (3.7, 3)]
        result = self._run_with_rows(rows)
        expected = map_interview_status(
            avg=(3.6 + 3.7) / 2,
            num_questions=2,
            max_level=3,
        )
        self.assertEqual(result.status_decision["status"], expected["status"])


# ---------------------------------------------------------------------------
# Test: rules_version written
# ---------------------------------------------------------------------------

class TestRulesVersionWritten(unittest.TestCase):

    def test_rules_version_in_result(self):
        cur = _make_mock_cursor(rows=[(4.0, 3), (4.0, 3)])
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            result = finalize_report(
                "sess-rv-001", "user-rv-001",
                skill_name="Kubernetes",
                prior_status=None,
                prompt_version="judge-v1",
            )

        self.assertEqual(result.rules_version, RULES_VERSION)

    def test_prompt_version_in_result(self):
        cur = _make_mock_cursor(rows=[(4.0, 3), (4.0, 3)])
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            result = finalize_report(
                "sess-rv-002", "user-rv-002",
                skill_name="Kubernetes",
                prior_status=None,
                prompt_version="judge-v2",
            )

        self.assertEqual(result.prompt_version, "judge-v2")

    def test_rules_version_sent_to_db(self):
        """rules_version must be passed to the interview_session UPDATE."""
        executed_sqls = []

        def mock_execute(sql, params=None):
            executed_sqls.append((sql, params))

        cur = MagicMock()
        cur.fetchall.return_value = [(4.0, 3), (4.0, 3)]
        cur.fetchone.return_value = None
        cur.execute.side_effect = mock_execute
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence"):
            finalize_report(
                "sess-rv-003", "user-rv-003",
                skill_name="Python",
                prior_status=None,
                prompt_version="judge-v1",
            )

        updates = [s for s in executed_sqls if "UPDATE interview_session" in s[0]]
        self.assertTrue(len(updates) >= 1)
        all_params = str([s[1] for s in updates])
        self.assertIn(RULES_VERSION, all_params)


# ---------------------------------------------------------------------------
# Test: skill evidence seam
# ---------------------------------------------------------------------------

class TestSkillEvidenceSeam(unittest.TestCase):

    def test_write_skill_evidence_called_for_verified(self):
        """write_skill_evidence must be called when status=Verified."""
        cur = _make_mock_cursor(rows=[(4.0, 3), (4.0, 3)])
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence") as mock_wse:
            finalize_report(
                "sess-se-001", "user-se-001",
                skill_name="Kubernetes",
                prior_status=None,
                prompt_version="judge-v1",
            )

        mock_wse.assert_called_once()
        call_kwargs = mock_wse.call_args[1]
        self.assertEqual(call_kwargs["skill_name"], "Kubernetes")
        self.assertEqual(call_kwargs["new_status"], "Verified")

    def test_demonstrated_never_passed_to_write_skill_evidence(self):
        """'Demonstrated' is a repository signal, never an interview outcome (FR-E4).

        The service must never pass status='Demonstrated' to write_skill_evidence.
        """
        cur = _make_mock_cursor(rows=[(3.0, 2), (3.0, 2)])  # indeterminate → prior passed through
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence") as mock_wse:
            finalize_report(
                "sess-se-002", "user-se-002",
                skill_name="Git",
                prior_status="Demonstrated",  # prior is Demonstrated (from repo scan)
                prompt_version="judge-v1",
            )

        # write_skill_evidence must NOT be called with "Demonstrated".
        for c in mock_wse.call_args_list:
            new_status = (c[1] or {}).get("new_status") or (c[0][1] if c[0] else None)
            self.assertNotEqual(new_status, "Demonstrated",
                "write_skill_evidence must never be called with new_status='Demonstrated'")

    def test_write_skill_evidence_not_called_for_indeterminate(self):
        """When status falls in the indeterminate band, write_skill_evidence is not called."""
        cur = _make_mock_cursor(rows=[(3.0, 2)])  # avg=3.0, n=1 → indeterminate
        ctx = _make_rls_ctx(cur)

        with patch("api.services.report_service.rls_session", return_value=ctx), \
             patch("api.services.report_service.write_skill_evidence") as mock_wse:
            finalize_report(
                "sess-se-003", "user-se-003",
                skill_name="Python",
                prior_status=None,
                prompt_version="judge-v1",
            )

        # indeterminate → status is None (prior_status=None) → no writeback.
        mock_wse.assert_not_called()


# ---------------------------------------------------------------------------
# Test: isolation — rls_session called with correct user_id
# ---------------------------------------------------------------------------

class TestReportIsolation(unittest.TestCase):

    def test_rls_session_called_with_correct_user_id(self):
        """Every rls_session call must use the exact user_id passed to finalize_report."""
        observed = []

        cur = MagicMock()
        cur.fetchall.return_value = []
        cur.fetchone.return_value = None
        ctx = _make_rls_ctx(cur)

        def capturing_rls(uid):
            observed.append(uid)
            return ctx

        with patch("api.services.report_service.rls_session", side_effect=capturing_rls), \
             patch("api.services.report_service.write_skill_evidence"):
            finalize_report(
                "sess-iso-001", "user-correct-77",
                skill_name="Python",
                prior_status=None,
                prompt_version="judge-v1",
            )

        self.assertTrue(len(observed) >= 1, "rls_session must be called at least once")
        for uid in observed:
            self.assertEqual(uid, "user-correct-77",
                f"rls_session called with wrong user_id: {uid!r}")


# ---------------------------------------------------------------------------
# Test: full-audio deletion SEAM documented (not executed)
# ---------------------------------------------------------------------------

class TestFullAudioDeletionSeam(unittest.TestCase):

    def test_module_documents_seam_todo(self):
        """The module source must document T-PRIV-1 as the responsible party."""
        import inspect
        import api.services.report_service as svc
        source = inspect.getsource(svc)
        # Must mention T-PRIV-1 (the TODO for the retention job).
        self.assertIn("T-PRIV-1", source, "Module must document the T-PRIV-1 retention seam")
        # Must NOT delete storage objects itself.
        self.assertNotIn("delete_storage", source.lower())
        self.assertNotIn("storage.delete", source.lower())

    def test_no_deletion_service_import(self):
        """report_service must NOT import deletion_service (privacy-engineer owns that)."""
        import inspect
        import api.services.report_service as svc
        source = inspect.getsource(svc)
        # The module may mention "deletion_service" in comments/docstrings as a
        # negative example ("do NOT create deletion_service.py").  What matters
        # is that there is no live import statement for it.
        self.assertNotIn(
            "from api.services.deletion_service",
            source,
            "report_service must not import deletion_service",
        )
        self.assertNotIn(
            "import deletion_service\n",
            source,
            "report_service must not import deletion_service",
        )


if __name__ == "__main__":
    unittest.main()
