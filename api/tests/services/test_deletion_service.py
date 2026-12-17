"""Unit tests for api/services/deletion_service.py -- fully offline.

All tests use unittest.mock to replace service_session and
_delete_storage_objects so ZERO real DB connections or storage calls are made.

Tests verify:
  1. delete_account deletes rows from every section-12 table in order.
  2. Every DELETE carries WHERE user_id = %s (bound param -- never interpolated).
  3. User A deletion does not touch user B's rows (WHERE filter).
  4. _delete_storage_objects is called with the user's storage prefix.
  5. DeletionResult carries per-table row counts and storage prefix.
  6. delete_full_audio_objects nulls audio_ref and calls storage deletion.
  7. DeletionResult.success is True when no errors recorded.
  8. All 10 section-12 tables are in _DELETION_ORDER.

Mirror of api/tests/ai/ conventions: stdlib unittest, no pytest, no real I/O.
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, call, patch


# ---------------------------------------------------------------------------
# Fake cursor factory
# ---------------------------------------------------------------------------

def _make_delete_cursor(rowcount_per_table: int = 3) -> MagicMock:
    """Return a mock cursor that records execute() calls and returns rowcount.

    rowcount is set to rowcount_per_table after each execute() so the service
    can record how many rows were deleted per table.
    """
    cur = MagicMock()
    cur.execute_calls: list[tuple] = []
    cur.rowcount = rowcount_per_table

    def _execute(sql, params=None):
        cur.execute_calls.append((sql, params))
        cur.rowcount = rowcount_per_table

    cur.execute.side_effect = _execute
    return cur

def _patch_delete_session(rowcount: int = 3):
    """Return a patch for service_session that yields a fake delete cursor."""
    cur = _make_delete_cursor(rowcount)

    @contextmanager
    def _fake_session():
        yield cur

    return patch("api.services.deletion_service.service_session", _fake_session), cur


# ---------------------------------------------------------------------------
# Tests: delete_account cascade
# ---------------------------------------------------------------------------


class DeleteAccountTableCoverage(unittest.TestCase):
    """delete_account must issue a DELETE for every section-12 table."""

    USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"

    def _run_delete(self, uid: str = None, rowcount: int = 1):
        uid = uid or self.USER_A
        p_sess, cur = _patch_delete_session(rowcount)
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor as mock_stor:
            from api.services.deletion_service import delete_account, _DELETION_ORDER
            result = delete_account(uid)
        return result, cur, mock_stor

    def test_returns_deletion_result(self):
        from api.services.deletion_service import DeletionResult
        result, _, _ = self._run_delete()
        self.assertIsInstance(result, DeletionResult)

    def test_all_10_tables_deleted(self):
        result, _, _ = self._run_delete()
        from api.services.deletion_service import _DELETION_ORDER
        self.assertEqual(set(result.rows_deleted.keys()), set(_DELETION_ORDER),
            "delete_account must touch all section-12 tables")

    def test_deletion_order_contains_10_tables(self):
        from api.services.deletion_service import _DELETION_ORDER
        self.assertEqual(len(_DELETION_ORDER), 10,
            "_DELETION_ORDER must list all 10 section-12 tables")

    def test_rows_deleted_per_table_recorded(self):
        result, _, _ = self._run_delete(rowcount=5)
        for table, count in result.rows_deleted.items():
            self.assertEqual(count, 5, f"table {table!r} should show 5 rows deleted")

    def test_user_id_in_every_delete_param(self):
        """Every DELETE must pass user_id as a bound parameter."""
        result, cur, _ = self._run_delete(self.USER_A)
        self.assertGreater(len(cur.execute_calls), 0, "No DELETE queries issued")
        for sql, params in cur.execute_calls:
            self.assertIn("WHERE user_id = %s", sql,
                f"DELETE missing user_id WHERE clause: {sql}")
            self.assertIn(self.USER_A, params,
                f"user_id not in params for DELETE: {sql}")

    def test_user_id_not_interpolated_into_sql(self):
        """user_id must never appear directly in the SQL string."""
        sneaky = "'; DROP TABLE interview_session; --"
        p_sess, cur = _patch_delete_session()
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor:
            from api.services.deletion_service import delete_account
            delete_account(sneaky)
        for sql, params in cur.execute_calls:
            self.assertNotIn(sneaky, sql,
                "user_id must be a bound parameter, not interpolated into SQL")


class DeleteAccountStorageDeletion(unittest.TestCase):
    """delete_account must invoke storage deletion with the user's prefix."""

    USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"

    def test_storage_deletion_called(self):
        p_sess, _ = _patch_delete_session()
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor as mock_stor:
            from api.services.deletion_service import delete_account
            delete_account(self.USER_A)
        mock_stor.assert_called_once()

    def test_storage_prefix_contains_user_id(self):
        p_sess, _ = _patch_delete_session()
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor as mock_stor:
            from api.services.deletion_service import delete_account
            delete_account(self.USER_A)
        prefix_arg = mock_stor.call_args[0][0]
        self.assertIn(self.USER_A, prefix_arg,
            "Storage prefix must contain the user_id")

    def test_storage_prefix_recorded_in_result(self):
        p_sess, _ = _patch_delete_session()
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor:
            from api.services.deletion_service import delete_account
            result = delete_account(self.USER_A)
        self.assertTrue(len(result.storage_prefixes_cleared) > 0)
        self.assertIn(self.USER_A, result.storage_prefixes_cleared[0])

    def test_other_user_prefix_not_deleted(self):
        """Storage deletion must NOT be called with another user's prefix."""
        USER_B = "bbbbbbbb-0002-0002-0002-bbbbbbbbbbbb"
        p_sess, _ = _patch_delete_session()
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor as mock_stor:
            from api.services.deletion_service import delete_account
            delete_account(self.USER_A)
        all_calls = [str(c) for c in mock_stor.call_args_list]
        joined = " ".join(all_calls)
        self.assertNotIn(USER_B, joined,
            "User B's prefix must not be passed to storage deletion")


class DeleteAccountResult(unittest.TestCase):
    """DeletionResult fields are populated correctly."""

    USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"

    def _run(self):
        p_sess, _ = _patch_delete_session()
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor:
            from api.services.deletion_service import delete_account
            return delete_account(self.USER_A)

    def test_success_true_when_no_errors(self):
        result = self._run()
        self.assertTrue(result.success)

    def test_errors_empty_when_no_errors(self):
        result = self._run()
        self.assertEqual(result.errors, [])

    def test_user_id_in_result(self):
        result = self._run()
        self.assertEqual(result.user_id, self.USER_A)

    def test_storage_deletion_attempted_true(self):
        result = self._run()
        self.assertTrue(result.storage_deletion_attempted)

    def test_storage_deletion_attempted_false_when_unwired(self):
        """SEC4-L2: storage_deletion_attempted is False when _delete_storage_objects returns False.

        The seam returns False when storage is not wired. The service must NOT
        set storage_deletion_attempted=True in that case — it must honour the
        return value (Constitution §11.4 / T-PRIV-1).
        """
        p_sess, _ = _patch_delete_session()
        p_stor = patch(
            "api.services.deletion_service._delete_storage_objects",
            return_value=False,
        )
        with p_sess, p_stor:
            from api.services.deletion_service import delete_account
            result = delete_account(self.USER_A)
        self.assertFalse(
            result.storage_deletion_attempted,
            "storage_deletion_attempted must be False when _delete_storage_objects returns False",
        )

    def test_storage_error_recorded_in_errors(self):
        """If storage deletion raises, error must be in result.errors."""
        p_sess, _ = _patch_delete_session()
        p_stor = patch(
            "api.services.deletion_service._delete_storage_objects",
            side_effect=RuntimeError("storage unavailable"),
        )
        with p_sess, p_stor:
            from api.services.deletion_service import delete_account
            result = delete_account(self.USER_A)
        self.assertFalse(result.success)
        self.assertTrue(len(result.errors) > 0)
        self.assertIn("storage", result.errors[0].lower())

# ---------------------------------------------------------------------------
# Tests: delete_full_audio_objects (retention seam)
# ---------------------------------------------------------------------------


class DeleteFullAudioObjects(unittest.TestCase):
    """delete_full_audio_objects nulls audio_ref and calls storage deletion."""

    SESSION_ID = "sess-1111-1111-1111-111111111111"
    USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"

    def _run(self):
        cur = _make_delete_cursor(rowcount_per_table=4)
        @contextmanager
        def _fake_session():
            yield cur
        p_sess = patch("api.services.deletion_service.service_session", _fake_session)
        p_stor = patch("api.services.deletion_service._delete_storage_objects")
        with p_sess, p_stor as mock_stor:
            from api.services.deletion_service import delete_full_audio_objects
            delete_full_audio_objects(self.SESSION_ID, self.USER_A)
        return cur, mock_stor

    def test_nulls_audio_ref_via_update(self):
        cur, _ = self._run()
        sqls = [sql for sql, _ in cur.execute_calls]
        self.assertTrue(any("audio_ref" in s and "NULL" in s for s in sqls),
            "Must UPDATE audio_ref to NULL")

    def test_update_scoped_to_session_and_user(self):
        cur, _ = self._run()
        for sql, params in cur.execute_calls:
            if "audio_ref" in sql:
                self.assertIn(self.SESSION_ID, params)
                self.assertIn(self.USER_A, params)

    def test_storage_called_with_session_prefix(self):
        _, mock_stor = self._run()
        mock_stor.assert_called_once()
        prefix = mock_stor.call_args[0][0]
        self.assertIn(self.SESSION_ID, prefix)

    def test_storage_prefix_scoped_to_user(self):
        _, mock_stor = self._run()
        prefix = mock_stor.call_args[0][0]
        self.assertIn(self.USER_A, prefix)

    def test_returns_true_and_nulls_audio_ref_when_storage_deleted(self):
        """Storage actually removed → returns True and drops the DB pointer."""
        cur = _make_delete_cursor(rowcount_per_table=2)

        @contextmanager
        def _fake_session():
            yield cur

        p_sess = patch("api.services.deletion_service.service_session", _fake_session)
        p_stor = patch(
            "api.services.deletion_service._delete_storage_objects",
            return_value=True,
        )
        with p_sess, p_stor:
            from api.services.deletion_service import delete_full_audio_objects

            ok = delete_full_audio_objects(self.SESSION_ID, self.USER_A)
        self.assertTrue(ok)
        self.assertTrue(
            any("audio_ref" in sql and "NULL" in sql for sql, _ in cur.execute_calls)
        )

    def test_returns_false_and_keeps_audio_ref_when_storage_unwired(self):
        """Unwired storage (no-op) → returns False and does NOT null audio_ref.

        Keeping the pointer prevents orphaning the still-present object and lets
        the retention job revisit the session (F-1 / FR-I3 / §11.4).
        """
        cur = _make_delete_cursor(rowcount_per_table=2)

        @contextmanager
        def _fake_session():
            yield cur

        p_sess = patch("api.services.deletion_service.service_session", _fake_session)
        p_stor = patch(
            "api.services.deletion_service._delete_storage_objects",
            return_value=False,
        )
        with p_sess, p_stor:
            from api.services.deletion_service import delete_full_audio_objects

            ok = delete_full_audio_objects(self.SESSION_ID, self.USER_A)
        self.assertFalse(ok)
        self.assertFalse(
            any("audio_ref" in sql for sql, _ in cur.execute_calls),
            "audio_ref must NOT be nulled when storage was not actually deleted",
        )


# ---------------------------------------------------------------------------
# Tests: _delete_storage_objects seam
# ---------------------------------------------------------------------------


class StorageSeam(unittest.TestCase):
    """_delete_storage_objects is a seam -- it must log a warning, not raise."""

    def test_seam_does_not_raise(self):
        from api.services.deletion_service import _delete_storage_objects
        # Must not raise; storage is not wired yet
        try:
            _delete_storage_objects("users/fake-user/sessions/fake-sess")
        except Exception as e:
            self.fail(f"_delete_storage_objects raised unexpectedly: {e}")

    def test_seam_logs_warning(self):
        import logging
        from api.services.deletion_service import _delete_storage_objects
        with self.assertLogs("api.services.deletion_service", level="WARNING"):
            _delete_storage_objects("users/fake-user/sessions/fake-sess")


if __name__ == "__main__":
    unittest.main()
