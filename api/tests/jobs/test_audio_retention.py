"""Unit tests for api/jobs/audio_retention.py -- fully offline.

All tests patch ``service_session`` and ``delete_full_audio_objects`` so ZERO
real DB or storage calls are made. Mirrors api/tests/services conventions:
stdlib unittest, no pytest, no real I/O.

Verifies (T-PRIV-1, FR-I3, spec §12.12):
  1. The expired-session query filters on status='ready', full_audio_deleted_at
     IS NULL, and ended_at older than the window (bound param).
  2. For an expired session with NO keep-recording consent: audio is deleted via
     delete_full_audio_objects(session_id, user_id) and full_audio_deleted_at is
     stamped.
  3. For a session WITH active save_recording consent: audio is KEPT (no delete,
     no mark) and recorded in sessions_kept_consent.
  4. The mark-deleted UPDATE is scoped by both id and user_id (bound params).
  5. ids/user_ids are never interpolated into SQL.
  6. A failure on one session is recorded in errors and does not abort the run.
  7. No expired sessions → clean empty result.
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"
USER_B = "bbbbbbbb-0002-0002-0002-bbbbbbbbbbbb"
SESS_1 = "11111111-1111-1111-1111-111111111111"
SESS_2 = "22222222-2222-2222-2222-222222222222"


def _make_cursor(candidates, consent_rows):
    """Build a mock cursor.

    candidates: list of (session_id, user_id) returned by the first fetchall().
    consent_rows: list consumed by fetchone() in order, one per candidate
                  (e.g. (True,) = keep, (False,) = delete-ok, None = no row).
    """
    cur = MagicMock()
    cur.execute_calls = []

    def _execute(sql, params=None):
        cur.execute_calls.append((sql, params))

    cur.execute.side_effect = _execute
    cur.fetchall.return_value = list(candidates)
    cur.fetchone.side_effect = list(consent_rows)
    return cur


def _patch(cur):
    @contextmanager
    def _fake_session():
        yield cur

    return patch("api.jobs.audio_retention.service_session", _fake_session)


class FindExpiredQuery(unittest.TestCase):
    def test_query_filters_and_binds_window(self):
        cur = _make_cursor([], [])
        with _patch(cur):
            from api.jobs.audio_retention import run_audio_retention

            run_audio_retention(window_hours=24)
        select_sql, params = cur.execute_calls[0]
        self.assertIn("status = 'ready'", select_sql)
        self.assertIn("full_audio_deleted_at IS NULL", select_sql)
        self.assertIn("ended_at <", select_sql)
        self.assertEqual(params, (24,))

    def test_no_expired_sessions_is_clean(self):
        cur = _make_cursor([], [])
        with _patch(cur):
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()
        self.assertEqual(result.sessions_scanned, 0)
        self.assertEqual(result.sessions_deleted, [])
        self.assertTrue(result.success)


class DeletesWhenNoKeepConsent(unittest.TestCase):
    def test_deletes_and_marks(self):
        cur = _make_cursor([(SESS_1, USER_A)], [(False,)])
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects", return_value=True
        ) as mock_del:
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()

        mock_del.assert_called_once_with(SESS_1, USER_A)
        self.assertEqual(result.sessions_deleted, [SESS_1])
        self.assertEqual(result.sessions_kept_consent, [])
        self.assertEqual(result.sessions_storage_unwired, [])
        self.assertTrue(result.success)

    def test_mark_update_scoped_by_id_and_user(self):
        cur = _make_cursor([(SESS_1, USER_A)], [(False,)])
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects", return_value=True
        ):
            from api.jobs.audio_retention import run_audio_retention

            run_audio_retention()
        update_calls = [
            (sql, params)
            for sql, params in cur.execute_calls
            if "UPDATE interview_session" in sql
        ]
        self.assertEqual(len(update_calls), 1)
        sql, params = update_calls[0]
        self.assertIn("full_audio_deleted_at = now()", sql)
        self.assertIn("WHERE id = %s AND user_id = %s", sql)
        self.assertEqual(params, (SESS_1, USER_A))

    def test_no_consent_row_treated_as_no_consent(self):
        cur = _make_cursor([(SESS_1, USER_A)], [None])
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects", return_value=True
        ) as mock_del:
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()
        mock_del.assert_called_once()
        self.assertEqual(result.sessions_deleted, [SESS_1])


class StorageUnwiredNotMarked(unittest.TestCase):
    """F-1: a no-op (unwired) storage delete must NOT stamp full_audio_deleted_at.

    The session must stay re-eligible (recorded in sessions_storage_unwired, no
    UPDATE issued) so a later run revisits it once storage is wired — otherwise
    audio is falsely recorded as deleted (FR-I3 / Constitution §11.4).
    """

    def test_unwired_delete_leaves_session_unmarked(self):
        cur = _make_cursor([(SESS_1, USER_A)], [(False,)])
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects", return_value=False
        ) as mock_del:
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()
        mock_del.assert_called_once_with(SESS_1, USER_A)
        self.assertEqual(result.sessions_deleted, [])
        self.assertEqual(result.sessions_storage_unwired, [SESS_1])
        # No UPDATE may be issued for an unwired session (stays re-eligible).
        self.assertFalse(
            any("UPDATE interview_session" in sql for sql, _ in cur.execute_calls)
        )
        self.assertTrue(result.success)  # unwired is not an error


class KeepsWhenConsentActive(unittest.TestCase):
    def test_keep_recording_consent_skips_delete(self):
        cur = _make_cursor([(SESS_1, USER_A)], [(True,)])
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects"
        ) as mock_del:
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()
        mock_del.assert_not_called()
        self.assertEqual(result.sessions_kept_consent, [SESS_1])
        self.assertEqual(result.sessions_deleted, [])
        # No UPDATE should be issued for a kept session.
        self.assertFalse(
            any("UPDATE interview_session" in sql for sql, _ in cur.execute_calls)
        )

    def test_consent_query_scopes_save_recording_scope(self):
        cur = _make_cursor([(SESS_1, USER_A)], [(True,)])
        with _patch(cur), patch("api.jobs.audio_retention.delete_full_audio_objects"):
            from api.jobs.audio_retention import run_audio_retention

            run_audio_retention()
        consent_calls = [
            (sql, params)
            for sql, params in cur.execute_calls
            if "consent_grant" in sql
        ]
        self.assertEqual(len(consent_calls), 1)
        sql, params = consent_calls[0]
        self.assertIn(USER_A, params)
        self.assertIn("save_recording", params)
        self.assertIn(SESS_1, params)


class MixedBatchAndErrors(unittest.TestCase):
    def test_mixed_delete_and_keep(self):
        cur = _make_cursor(
            [(SESS_1, USER_A), (SESS_2, USER_B)],
            [(False,), (True,)],  # SESS_1 delete, SESS_2 keep
        )
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects", return_value=True
        ) as mock_del:
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()
        self.assertEqual(result.sessions_scanned, 2)
        self.assertEqual(result.sessions_deleted, [SESS_1])
        self.assertEqual(result.sessions_kept_consent, [SESS_2])
        mock_del.assert_called_once_with(SESS_1, USER_A)

    def test_one_failure_recorded_and_run_continues(self):
        cur = _make_cursor(
            [(SESS_1, USER_A), (SESS_2, USER_B)],
            [(False,), (False,)],
        )
        with _patch(cur), patch(
            "api.jobs.audio_retention.delete_full_audio_objects",
            side_effect=[RuntimeError("storage down"), True],
        ) as mock_del:
            from api.jobs.audio_retention import run_audio_retention

            result = run_audio_retention()
        self.assertFalse(result.success)
        self.assertEqual(len(result.errors), 1)
        self.assertIn(SESS_1, result.errors[0])
        # second session still processed
        self.assertEqual(result.sessions_deleted, [SESS_2])
        self.assertEqual(mock_del.call_count, 2)

    def test_ids_never_interpolated_into_sql(self):
        sneaky = "'; DROP TABLE interview_session; --"
        cur = _make_cursor([(sneaky, sneaky)], [(False,)])
        with _patch(cur), patch("api.jobs.audio_retention.delete_full_audio_objects"):
            from api.jobs.audio_retention import run_audio_retention

            run_audio_retention()
        for sql, _ in cur.execute_calls:
            self.assertNotIn(sneaky, sql)


if __name__ == "__main__":
    unittest.main()
