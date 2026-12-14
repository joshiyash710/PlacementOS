"""Unit tests for api/services/skill_evidence_service.py — offline.

The skill_evidence_service is an intentional no-op stub (T-UPSTREAM-1) until
the Career Digital Twin ships.  These tests verify:

  1. Both public functions are callable with correct typed signatures.
  2. Both return None (no-op, no side effects).
  3. ``write_skill_evidence`` validates the new_status value and rejects
     invalid / prohibited values (most importantly "Demonstrated", which is a
     repository signal that must never be an interview outcome — spec §10.2 /
     FR-E4 / Rule 3).
  4. No DB connections, no network, no secrets.
  5. The module docstring states the pending-implementation intent.

No real DB connections are made.  Mirror of api/tests/ai/ conventions:
stdlib unittest, no pytest, no real I/O.
"""

from __future__ import annotations

import logging
import unittest

from api.services.skill_evidence_service import (
    set_interview_report_id,
    write_skill_evidence,
)


class WriteSkillEvidenceCallable(unittest.TestCase):
    """write_skill_evidence is callable with the spec §12.11 signature."""

    def test_returns_none_for_verified(self):
        result = write_skill_evidence(
            skill_name="Kubernetes",
            new_status="Verified",
            source_session_id="sess-aaa-111",
            date="2026-12-14",
            rules_version="rules-v1",
            prompt_version="judge-v1",
        )
        self.assertIsNone(result)

    def test_returns_none_for_needs_improvement(self):
        result = write_skill_evidence(
            skill_name="Python",
            new_status="Needs improvement",
            source_session_id="sess-bbb-222",
            date="2026-12-14",
            rules_version="rules-v1",
            prompt_version="judge-v1",
        )
        self.assertIsNone(result)

    def test_returns_none_for_unchanged(self):
        result = write_skill_evidence(
            skill_name="FastAPI",
            new_status="Unchanged",
            source_session_id="sess-ccc-333",
            date="2026-12-14",
            rules_version="rules-v1",
            prompt_version="judge-v1",
        )
        self.assertIsNone(result)

    def test_all_valid_statuses_accepted(self):
        """All three valid statuses return None without raising."""
        for status in ("Verified", "Needs improvement", "Unchanged"):
            with self.subTest(status=status):
                result = write_skill_evidence(
                    skill_name="Docker",
                    new_status=status,
                    source_session_id="sess-sub-" + status[:3],
                    date="2026-12-14",
                    rules_version="rules-v1",
                    prompt_version="judge-v2",
                )
                self.assertIsNone(result)


class WriteSkillEvidenceDemonstratedProhibited(unittest.TestCase):
    """'Demonstrated' must NEVER be an interview outcome (spec §10.2 / FR-E4).

    An interview can emit Verified, Needs improvement, or Unchanged.
    'Demonstrated' is a repository-only signal (the student's public commits
    show they know the tool but it has not been tested in an interview).
    Passing it here is a contract violation that must be caught early.
    """

    def test_demonstrated_raises_value_error(self):
        with self.assertRaises(ValueError) as ctx:
            write_skill_evidence(
                skill_name="Git",
                new_status="Demonstrated",
                source_session_id="sess-demo",
                date="2026-12-14",
                rules_version="rules-v1",
                prompt_version="judge-v1",
            )
        self.assertIn("Demonstrated", str(ctx.exception))

    def test_invalid_status_raises_value_error(self):
        with self.assertRaises(ValueError):
            write_skill_evidence(
                skill_name="Rust",
                new_status="Claimed",  # not a valid interview outcome
                source_session_id="sess-bad",
                date="2026-12-14",
                rules_version="rules-v1",
                prompt_version="judge-v1",
            )

    def test_empty_status_raises_value_error(self):
        with self.assertRaises(ValueError):
            write_skill_evidence(
                skill_name="Go",
                new_status="",
                source_session_id="sess-empty",
                date="2026-12-14",
                rules_version="rules-v1",
                prompt_version="judge-v1",
            )

    def test_error_message_names_demonstrated_as_prohibited(self):
        """The error should explain that Demonstrated is a repository signal."""
        try:
            write_skill_evidence(
                skill_name="TypeScript",
                new_status="Demonstrated",
                source_session_id="sess-ts",
                date="2026-12-14",
                rules_version="rules-v1",
                prompt_version="judge-v1",
            )
            self.fail("Expected ValueError")  # pragma: no cover
        except ValueError as exc:
            msg = str(exc)
            # The message must tell the caller WHY this is wrong.
            self.assertIn("repository", msg.lower(),
                "Error must explain that Demonstrated is a repository signal")


class WriteSkillEvidenceIsNoOp(unittest.TestCase):
    """write_skill_evidence must have NO side effects (no DB, no network)."""

    def test_does_not_raise_on_repeated_calls(self):
        """No state accumulates between calls."""
        for i in range(5):
            result = write_skill_evidence(
                skill_name=f"skill-{i}",
                new_status="Verified",
                source_session_id=f"sess-{i}",
                date="2026-12-14",
                rules_version="rules-v1",
                prompt_version="judge-v1",
            )
            self.assertIsNone(result)

    def test_logs_structured_message(self):
        """A no-op stub should still log so callers know it ran."""
        with self.assertLogs("api.services.skill_evidence_service", level="INFO") as cm:
            write_skill_evidence(
                skill_name="Kubernetes",
                new_status="Verified",
                source_session_id="sess-log-test",
                date="2026-12-14",
                rules_version="rules-v1",
                prompt_version="judge-v1",
            )
        # At least one log line should mention this is a stub / no-op.
        joined = " ".join(cm.output)
        self.assertTrue(
            "stub" in joined.lower() or "no-op" in joined.lower() or "pending" in joined.lower(),
            f"Expected stub/no-op/pending in log output but got: {cm.output}",
        )


class SetInterviewReportIdCallable(unittest.TestCase):
    """set_interview_report_id is callable with the spec §12.11 signature."""

    def test_returns_none(self):
        result = set_interview_report_id(
            profile_id="profile-aaa-111",
            report_id="report-bbb-222",
        )
        self.assertIsNone(result)

    def test_idempotent(self):
        """Calling twice with same args returns None both times (no state)."""
        for _ in range(2):
            result = set_interview_report_id(
                profile_id="profile-idem",
                report_id="report-idem",
            )
            self.assertIsNone(result)

    def test_logs_structured_message(self):
        """The stub should log so callers know it ran."""
        with self.assertLogs("api.services.skill_evidence_service", level="INFO") as cm:
            set_interview_report_id(
                profile_id="profile-log",
                report_id="report-log",
            )
        joined = " ".join(cm.output)
        self.assertTrue(
            "stub" in joined.lower() or "no-op" in joined.lower() or "pending" in joined.lower(),
            f"Expected stub/no-op/pending in log output but got: {cm.output}",
        )

    def test_does_not_raise_on_uuid_like_values(self):
        result = set_interview_report_id(
            profile_id="aaaaaaaa-0000-0000-0000-aaaaaaaaaaaa",
            report_id="bbbbbbbb-0000-0000-0000-bbbbbbbbbbbb",
        )
        self.assertIsNone(result)


class ModuleDocumentsPendingStatus(unittest.TestCase):
    """The module must document that it is a pending stub (spec §12.11)."""

    def test_module_docstring_mentions_pending(self):
        import api.services.skill_evidence_service as svc

        docstring = (svc.__doc__ or "").lower()
        self.assertIn("pending", docstring,
            "Module docstring must state that this is pending real implementation")

    def test_module_docstring_mentions_career_digital_twin(self):
        import api.services.skill_evidence_service as svc

        docstring = (svc.__doc__ or "").lower()
        self.assertIn("career digital twin", docstring,
            "Module docstring must name the upstream dependency")

    def test_write_skill_evidence_docstring_mentions_pending(self):
        docstring = (write_skill_evidence.__doc__ or "").lower()
        self.assertIn("pending", docstring)

    def test_set_interview_report_id_docstring_mentions_pending(self):
        docstring = (set_interview_report_id.__doc__ or "").lower()
        self.assertIn("pending", docstring)


if __name__ == "__main__":
    unittest.main()
