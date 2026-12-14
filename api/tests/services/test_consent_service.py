"""Unit tests for api/services/consent_service.py — offline.

All tests mock ``rls_session`` to yield a fake cursor so no real DB
connection is opened.  Test conventions mirror ``api/tests/ai/wf_fakes.py``:
stdlib ``unittest`` only, no pytest, no real I/O.

Coverage
--------
* ``record_consent``  — INSERT-only (never UPDATE); happy path; scope
  validation; session_id nullable.
* ``has_consent``     — returns latest row's ``granted`` flag; grant → revoke
  → has_consent reflects latest; no row → False; wrong scope → ValueError.
* Isolation contract  — a wrong-user cursor sees zero rows (mocked), so
  ``has_consent`` returns False.
* Append-only invariant — no UPDATE or DELETE SQL is emitted by this service.
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, call, patch

# -- helpers -----------------------------------------------------------------


class _FakeCursor:
    """Minimal fake psycopg cursor for consent service tests."""

    def __init__(self, fetchone_return=None):
        self.fetchone_return = fetchone_return
        self.executed: list[tuple] = []  # (sql, params) pairs

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        return self.fetchone_return


@contextmanager
def _rls_ctx(cursor):
    """Context manager that yields the given cursor (simulates rls_session)."""
    yield cursor


# ---------------------------------------------------------------------------
# Tests for record_consent
# ---------------------------------------------------------------------------


class TestRecordConsentInsertOnly(unittest.TestCase):
    """record_consent must emit exactly one INSERT and zero UPDATEs/DELETEs."""

    def setUp(self):
        self.cursor = _FakeCursor()
        self._patch = patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(self.cursor),
        )
        self._patch.start()

    def tearDown(self):
        self._patch.stop()

    def test_insert_emitted_for_grant(self):
        from api.services.consent_service import record_consent
        record_consent("user-1", "mic", True)
        self.assertEqual(len(self.cursor.executed), 1)
        sql, params = self.cursor.executed[0]
        self.assertIn("INSERT INTO consent_grant", sql)
        self.assertNotIn("UPDATE", sql.upper())
        self.assertNotIn("DELETE", sql.upper())

    def test_insert_emitted_for_revoke(self):
        from api.services.consent_service import record_consent
        record_consent("user-1", "mic", False)
        self.assertEqual(len(self.cursor.executed), 1)
        sql, params = self.cursor.executed[0]
        self.assertIn("INSERT INTO consent_grant", sql)

    def test_params_include_user_id_scope_granted(self):
        from api.services.consent_service import record_consent
        record_consent("user-abc", "save_recording", True, session_id=None)
        _, params = self.cursor.executed[0]
        self.assertIn("user-abc", params)
        self.assertIn("save_recording", params)
        self.assertIn(True, params)

    def test_session_id_included_in_params_when_given(self):
        from api.services.consent_service import record_consent
        record_consent("user-1", "keep_clip", True, session_id="sess-999")
        _, params = self.cursor.executed[0]
        self.assertIn("sess-999", params)

    def test_session_id_none_when_not_given(self):
        from api.services.consent_service import record_consent
        record_consent("user-1", "publish_clip", True)
        _, params = self.cursor.executed[0]
        # None should appear for the session_id position
        self.assertIn(None, params)

    def test_no_update_statement_emitted_ever(self):
        """record_consent must NEVER emit an UPDATE statement."""
        from api.services.consent_service import record_consent
        # Call twice — still no UPDATE
        record_consent("u1", "mic", True)
        record_consent("u1", "mic", False)  # revocation is a new INSERT
        for sql, _ in self.cursor.executed:
            self.assertNotIn("UPDATE", sql.upper(),
                "record_consent must never emit an UPDATE")

    def test_all_valid_scopes_accepted(self):
        from api.services.consent_service import record_consent
        for scope in ("mic", "save_recording", "keep_clip", "publish_clip"):
            with self.subTest(scope=scope):
                c = _FakeCursor()
                with patch(
                    "api.services.consent_service.rls_session",
                    side_effect=lambda uid: _rls_ctx(c),
                ):
                    record_consent("u", scope, True)
                self.assertEqual(len(c.executed), 1)

    def test_invalid_scope_raises_before_db(self):
        from api.services.consent_service import record_consent
        with self.assertRaises(ValueError):
            record_consent("u", "camera", True)
        # cursor must NOT have been used
        self.assertEqual(len(self.cursor.executed), 0)


# ---------------------------------------------------------------------------
# Tests for has_consent
# ---------------------------------------------------------------------------


class TestHasConsentLatestRowWins(unittest.TestCase):
    """has_consent returns the latest granted flag; no row → False."""

    def _run_has_consent(self, fetchone_return, scope="mic", session_id=None):
        cursor = _FakeCursor(fetchone_return=fetchone_return)
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            from api.services.consent_service import has_consent
            return has_consent("user-1", scope, session_id=session_id)

    def test_returns_true_when_latest_row_granted(self):
        result = self._run_has_consent(fetchone_return=(True,))
        self.assertTrue(result)

    def test_returns_false_when_latest_row_revoked(self):
        result = self._run_has_consent(fetchone_return=(False,))
        self.assertFalse(result)

    def test_returns_false_when_no_row_exists(self):
        result = self._run_has_consent(fetchone_return=None)
        self.assertFalse(result)

    def test_grant_then_revoke_reflects_latest(self):
        """Simulate: first call returns granted=True, second call returns False."""
        from api.services.consent_service import has_consent

        call_count = [0]

        @contextmanager
        def _alternating_rls(uid):
            cursor = _FakeCursor()
            call_count[0] += 1
            if call_count[0] == 1:
                cursor.fetchone_return = (True,)
            else:
                cursor.fetchone_return = (False,)
            yield cursor

        with patch(
            "api.services.consent_service.rls_session",
            side_effect=_alternating_rls,
        ):
            first = has_consent("u", "mic")
            second = has_consent("u", "mic")

        self.assertTrue(first, "First call: grant row → True")
        self.assertFalse(second, "Second call: revoke row → False")

    def test_publish_without_prior_row_returns_false(self):
        result = self._run_has_consent(fetchone_return=None, scope="publish_clip")
        self.assertFalse(result)

    def test_session_id_param_passed_through(self):
        """When session_id given, the query uses session-scoped variant."""
        cursor = _FakeCursor(fetchone_return=(True,))
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            from api.services.consent_service import has_consent
            has_consent("u", "publish_clip", session_id="sess-abc")
        # The session-scoped query should include session_id in params
        self.assertEqual(len(cursor.executed), 1)
        _, params = cursor.executed[0]
        self.assertIn("sess-abc", params)

    def test_no_session_query_when_session_id_none(self):
        """When session_id=None, the simpler query (no session filter) is used."""
        cursor = _FakeCursor(fetchone_return=(False,))
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            from api.services.consent_service import has_consent
            has_consent("u", "mic")
        _, params = cursor.executed[0]
        # The 2-param query (user_id, scope) should NOT include a session UUID
        # Params should only be (user_id, scope) — length 2
        self.assertEqual(len(params), 2)

    def test_invalid_scope_raises_value_error(self):
        from api.services.consent_service import has_consent
        cursor = _FakeCursor()
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            with self.assertRaises(ValueError):
                has_consent("u", "unknown_scope")
        # DB must NOT have been touched
        self.assertEqual(len(cursor.executed), 0)


# ---------------------------------------------------------------------------
# Isolation contract — wrong user sees zero rows → has_consent returns False
# ---------------------------------------------------------------------------


class TestHasConsentIsolation(unittest.TestCase):
    """Wrong user's cursor returns no rows → has_consent returns False."""

    def test_wrong_user_zero_rows_returns_false(self):
        """Simulates RLS: wrong user gets no rows → result is False."""
        # Even if user-B asks about user-A's consent, the RLS cursor for user-B
        # returns None (no rows visible).  has_consent must return False.
        cursor = _FakeCursor(fetchone_return=None)  # zero rows = wrong user
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            from api.services.consent_service import has_consent
            result = has_consent("user-B", "publish_clip")
        self.assertFalse(result)


# ---------------------------------------------------------------------------
# Scope validation
# ---------------------------------------------------------------------------


class TestScopeValidation(unittest.TestCase):
    """Both record_consent and has_consent reject unknown scopes early."""

    def test_record_consent_rejects_empty_scope(self):
        from api.services.consent_service import record_consent
        cursor = _FakeCursor()
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            with self.assertRaises(ValueError):
                record_consent("u", "", True)
        self.assertEqual(len(cursor.executed), 0)

    def test_record_consent_rejects_camera_scope(self):
        from api.services.consent_service import record_consent
        cursor = _FakeCursor()
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            with self.assertRaises(ValueError):
                record_consent("u", "camera", True)

    def test_has_consent_rejects_bad_scope(self):
        from api.services.consent_service import has_consent
        cursor = _FakeCursor()
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            with self.assertRaises(ValueError):
                has_consent("u", "data_collection")


if __name__ == "__main__":
    unittest.main()
