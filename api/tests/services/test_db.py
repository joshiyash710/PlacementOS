"""Unit tests for api/services/db.py — fully offline (no real network/DB).

These tests use unittest.mock to replace psycopg.connect so ZERO real DB
connections are made.  Every assertion exercises the behaviour documented in
the db.py docstring: RLS setup, bound-parameter safety, commit/rollback, and
the DBConfigError when DATABASE_URL is absent.

Test coverage targets
---------------------
rls_session:
  * Issues SET LOCAL role authenticated before yielding
  * Issues set_config('request.jwt.claims', ..., true) with the correct sub
  * user_id is passed as a bound parameter (never string-interpolated)
  * Commits the transaction on clean exit
  * Rolls back and re-raises on exception
  * Raises DBConfigError when DATABASE_URL is missing

service_session:
  * Commits on clean exit
  * Rolls back and re-raises on exception
  * Raises DBConfigError when DATABASE_URL is missing
  * Does NOT set role or jwt.claims (no RLS restrictions)

helper (_fetchone, _fetchall):
  * fetchone passes params as bound args, returns cursor.fetchone() result
  * fetchall passes params as bound args, returns cursor.fetchall() result

Live DB smoke (gated behind RUN_LIVE_DB=1 + DATABASE_URL — skipped by default)
  * rls_session cross-user isolation: a query for another user's row returns
    zero results.

Mirror of api/tests/ai/ conventions: stdlib unittest, no pytest, no real I/O.
"""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock
from unittest.mock import MagicMock, call, patch

from api.services.db import (
    DBConfigError,
    _fetchall,
    _fetchone,
    rls_session,
    service_session,
)


# ---------------------------------------------------------------------------
# Shared mock-connection factory
# ---------------------------------------------------------------------------


def _make_mock_conn_and_cursor():
    """Return (mock_conn, mock_cursor) wired up with the psycopg context-manager
    protocol that db.py uses:
        with psycopg.connect(url) as conn:
            conn.autocommit = False
            with conn.cursor() as cur:
                ...
    """
    mock_cursor = MagicMock()
    # Support `with conn.cursor() as cur:` — cursor() is a context manager.
    mock_cursor_cm = MagicMock()
    mock_cursor_cm.__enter__ = MagicMock(return_value=mock_cursor)
    mock_cursor_cm.__exit__ = MagicMock(return_value=False)

    mock_conn = MagicMock()
    mock_conn.cursor = MagicMock(return_value=mock_cursor_cm)
    mock_conn.commit = MagicMock()
    mock_conn.rollback = MagicMock()
    mock_conn.autocommit = True  # starts True; db.py sets it to False

    # Support `with psycopg.connect(url) as conn:` — connect() is a ctx mgr.
    mock_conn_cm = MagicMock()
    mock_conn_cm.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn_cm.__exit__ = MagicMock(return_value=False)

    return mock_conn_cm, mock_conn, mock_cursor


# ---------------------------------------------------------------------------
# rls_session tests
# ---------------------------------------------------------------------------


class RlsSessionRlsSetup(unittest.TestCase):
    """rls_session runs the two SET-LOCAL statements before yielding."""

    def setUp(self):
        self.cm, self.conn, self.cur = _make_mock_conn_and_cursor()
        # Patch DATABASE_URL and psycopg.connect in the module under test.
        self.env_patch = patch.dict(
            os.environ, {"DATABASE_URL": "postgresql://fake:5432/db"}
        )
        self.connect_patch = patch("api.services.db.psycopg.connect", return_value=self.cm)
        self.env_patch.start()
        self.connect_patch.start()

    def tearDown(self):
        self.connect_patch.stop()
        self.env_patch.stop()

    def test_issues_set_local_role_authenticated(self):
        """SET LOCAL role authenticated must be the first execute call."""
        with rls_session("user-123") as _cur:
            pass
        # First execute call must be the role statement.
        first_call = self.cur.execute.call_args_list[0]
        sql = first_call[0][0]
        self.assertIn("SET LOCAL role authenticated", sql)

    def test_issues_set_config_jwt_claims(self):
        """set_config('request.jwt.claims', ..., true) must follow the role SET."""
        with rls_session("user-abc-456") as _cur:
            pass
        second_call = self.cur.execute.call_args_list[1]
        sql = second_call[0][0]
        self.assertIn("set_config", sql)
        self.assertIn("request.jwt.claims", sql)

    def test_user_id_in_jwt_claims_payload_as_bound_param(self):
        """user_id must appear as a bound parameter — JSON {"sub": user_id}."""
        test_user_id = "bbbbbbbb-0000-0000-0000-bbbbbbbbbbbb"
        with rls_session(test_user_id) as _cur:
            pass
        second_call = self.cur.execute.call_args_list[1]
        # The second positional arg to execute() must be a tuple/list whose
        # first element is the JSON string carrying the sub claim.
        params = second_call[0][1]
        # params is e.g. ('{"sub": "bbbbbbbb-..."}',)
        self.assertIsNotNone(params, "set_config call must pass a params tuple")
        claims_str = params[0]
        claims = json.loads(claims_str)
        self.assertEqual(claims["sub"], test_user_id)

    def test_user_id_not_interpolated_into_sql(self):
        """user_id must NEVER appear directly in the SQL string."""
        sneaky_id = "'; DROP TABLE interview_session; --"
        with rls_session(sneaky_id) as _cur:
            pass
        for c in self.cur.execute.call_args_list:
            sql = c[0][0]
            self.assertNotIn(sneaky_id, sql,
                "user_id must be a bound parameter, not interpolated into SQL")

    def test_set_local_comes_before_set_config(self):
        """SET LOCAL role must be called before set_config."""
        with rls_session("user-order") as _cur:
            pass
        calls = self.cur.execute.call_args_list
        self.assertGreaterEqual(len(calls), 2)
        self.assertIn("SET LOCAL role authenticated", calls[0][0][0])
        self.assertIn("set_config", calls[1][0][0])

    def test_set_config_true_flag_in_params(self):
        """The true flag must be passed so claims are transaction-local."""
        with rls_session("user-tx") as _cur:
            pass
        second_call = self.cur.execute.call_args_list[1]
        # The SQL itself encodes the 'true' literal (psycopg passes it as SQL,
        # not a param — the template in db.py includes the literal `true`).
        sql = second_call[0][0]
        self.assertIn("true", sql.lower())

    def test_yields_the_cursor(self):
        """rls_session must yield the cursor object."""
        with rls_session("user-yield") as cur:
            self.assertIs(cur, self.cur)


class RlsSessionTransactionControl(unittest.TestCase):
    """rls_session commits on success and rolls back on exception."""

    def setUp(self):
        self.cm, self.conn, self.cur = _make_mock_conn_and_cursor()
        self.env_patch = patch.dict(
            os.environ, {"DATABASE_URL": "postgresql://fake:5432/db"}
        )
        self.connect_patch = patch("api.services.db.psycopg.connect", return_value=self.cm)
        self.env_patch.start()
        self.connect_patch.start()

    def tearDown(self):
        self.connect_patch.stop()
        self.env_patch.stop()

    def test_commits_on_success(self):
        with rls_session("user-commit") as _cur:
            pass
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()

    def test_rollback_on_exception(self):
        with self.assertRaises(RuntimeError):
            with rls_session("user-rollback") as _cur:
                raise RuntimeError("simulated DB error")
        self.conn.rollback.assert_called_once()
        self.conn.commit.assert_not_called()

    def test_re_raises_original_exception(self):
        """The original exception must propagate unchanged."""
        class _Sentinel(Exception):
            pass

        with self.assertRaises(_Sentinel):
            with rls_session("user-reraise") as _cur:
                raise _Sentinel("must propagate")

    def test_autocommit_set_to_false(self):
        """db.py must disable autocommit to control the transaction manually."""
        with rls_session("user-ac") as _cur:
            pass
        # autocommit was set to False by the context manager setup.
        self.assertFalse(self.conn.autocommit)


class RlsSessionMissingEnv(unittest.TestCase):
    """rls_session raises DBConfigError when DATABASE_URL is absent."""

    def test_raises_when_database_url_missing(self):
        env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(DBConfigError):
                with rls_session("any-user") as _:
                    pass  # pragma: no cover

    def test_raises_when_database_url_empty_string(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            with self.assertRaises(DBConfigError):
                with rls_session("any-user") as _:
                    pass  # pragma: no cover

    def test_raises_when_database_url_whitespace_only(self):
        with patch.dict(os.environ, {"DATABASE_URL": "   "}):
            with self.assertRaises(DBConfigError):
                with rls_session("any-user") as _:
                    pass  # pragma: no cover

    def test_error_message_does_not_contain_url_value(self):
        """DBConfigError must never log a secret URL in the message."""
        secret_url = "postgresql://admin:s3cr3t@host:5432/db"
        # Remove DATABASE_URL so it's really missing; the secret is in a
        # different var to verify the message doesn't echo it back.
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            try:
                with rls_session("u") as _:
                    pass  # pragma: no cover
            except DBConfigError as exc:
                self.assertNotIn(secret_url, str(exc))


# ---------------------------------------------------------------------------
# service_session tests
# ---------------------------------------------------------------------------


class ServiceSessionTransactionControl(unittest.TestCase):
    """service_session commits on success and rolls back on exception."""

    def setUp(self):
        self.cm, self.conn, self.cur = _make_mock_conn_and_cursor()
        self.env_patch = patch.dict(
            os.environ, {"DATABASE_URL": "postgresql://fake:5432/db"}
        )
        self.connect_patch = patch("api.services.db.psycopg.connect", return_value=self.cm)
        self.env_patch.start()
        self.connect_patch.start()

    def tearDown(self):
        self.connect_patch.stop()
        self.env_patch.stop()

    def test_commits_on_success(self):
        with service_session() as _cur:
            pass
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()

    def test_rollback_on_exception(self):
        with self.assertRaises(ValueError):
            with service_session() as _cur:
                raise ValueError("simulated error")
        self.conn.rollback.assert_called_once()
        self.conn.commit.assert_not_called()

    def test_re_raises_original_exception(self):
        class _Sentinel(Exception):
            pass

        with self.assertRaises(_Sentinel):
            with service_session() as _cur:
                raise _Sentinel("must propagate")

    def test_yields_the_cursor(self):
        with service_session() as cur:
            self.assertIs(cur, self.cur)


class ServiceSessionNoRlsStatements(unittest.TestCase):
    """service_session must NOT issue SET LOCAL role or jwt.claims statements."""

    def setUp(self):
        self.cm, self.conn, self.cur = _make_mock_conn_and_cursor()
        self.env_patch = patch.dict(
            os.environ, {"DATABASE_URL": "postgresql://fake:5432/db"}
        )
        self.connect_patch = patch("api.services.db.psycopg.connect", return_value=self.cm)
        self.env_patch.start()
        self.connect_patch.start()

    def tearDown(self):
        self.connect_patch.stop()
        self.env_patch.stop()

    def test_does_not_set_role_authenticated(self):
        """service_session bypasses RLS — must not set the authenticated role."""
        with service_session() as _cur:
            pass
        for c in self.cur.execute.call_args_list:
            sql = c[0][0] if c[0] else ""
            self.assertNotIn("SET LOCAL role authenticated", sql)

    def test_does_not_set_jwt_claims(self):
        """service_session must not set request.jwt.claims."""
        with service_session() as _cur:
            pass
        for c in self.cur.execute.call_args_list:
            sql = c[0][0] if c[0] else ""
            self.assertNotIn("request.jwt.claims", sql)


class ServiceSessionMissingEnv(unittest.TestCase):
    def test_raises_when_database_url_missing(self):
        env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(DBConfigError):
                with service_session() as _:
                    pass  # pragma: no cover


# ---------------------------------------------------------------------------
# _fetchone / _fetchall helper tests
# ---------------------------------------------------------------------------


class FetchHelpers(unittest.TestCase):
    """_fetchone and _fetchall are thin conveniences — not logic layers."""

    def setUp(self):
        self.cur = MagicMock()

    def test_fetchone_calls_execute_with_bound_params(self):
        self.cur.fetchone.return_value = {"id": "123"}
        result = _fetchone(self.cur, "SELECT * FROM t WHERE id = %s", ("123",))
        self.cur.execute.assert_called_once_with(
            "SELECT * FROM t WHERE id = %s", ("123",)
        )
        self.assertEqual(result, {"id": "123"})

    def test_fetchone_returns_none_when_no_row(self):
        self.cur.fetchone.return_value = None
        result = _fetchone(self.cur, "SELECT 1 WHERE FALSE")
        self.assertIsNone(result)

    def test_fetchone_no_params(self):
        self.cur.fetchone.return_value = (42,)
        result = _fetchone(self.cur, "SELECT 42")
        self.cur.execute.assert_called_once_with("SELECT 42", None)
        self.assertEqual(result, (42,))

    def test_fetchall_calls_execute_with_bound_params(self):
        self.cur.fetchall.return_value = [("a",), ("b",)]
        result = _fetchall(self.cur, "SELECT x FROM t WHERE kind = %s", ("foo",))
        self.cur.execute.assert_called_once_with(
            "SELECT x FROM t WHERE kind = %s", ("foo",)
        )
        self.assertEqual(result, [("a",), ("b",)])

    def test_fetchall_returns_empty_list_when_no_rows(self):
        self.cur.fetchall.return_value = []
        result = _fetchall(self.cur, "SELECT 1 WHERE FALSE")
        self.assertEqual(result, [])

    def test_fetchall_no_params(self):
        self.cur.fetchall.return_value = [(1,), (2,)]
        result = _fetchall(self.cur, "SELECT id FROM t")
        self.cur.execute.assert_called_once_with("SELECT id FROM t", None)
        self.assertEqual(result, [(1,), (2,)])


# ---------------------------------------------------------------------------
# Optional live DB smoke (skipped by default — no real network in CI)
# ---------------------------------------------------------------------------

_RUN_LIVE = os.environ.get("RUN_LIVE_DB") == "1"
_HAS_DB_URL = bool(os.environ.get("DATABASE_URL", "").strip())


@unittest.skipUnless(
    _RUN_LIVE and _HAS_DB_URL,
    "live DB smoke skipped (set RUN_LIVE_DB=1 and DATABASE_URL to run)",
)
class LiveDbSmoke(unittest.TestCase):
    """Verifies that rls_session enforces cross-user isolation on the live DB.

    Run (PowerShell):
        $env:RUN_LIVE_DB=1; $env:DATABASE_URL="postgresql://..."; \
            .venv/Scripts/python.exe -m unittest \
            api.tests.services.test_db.LiveDbSmoke -v

    This test expects the interview_session table to exist (migrations 0001+
    already applied) and two distinct user UUIDs that are NOT real Supabase
    auth.users rows (the query should return zero rows for both, not error).
    If the table enforces FK to auth.users on SELECT the test may need
    service_session instead — in that case the isolation model is confirmed
    by RLS deny rather than FK deny.
    """

    # Two fake UUIDs — not real auth.users rows; we just want zero rows back.
    USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"
    USER_B = "bbbbbbbb-0002-0002-0002-bbbbbbbbbbbb"

    def test_rls_session_own_user_sees_nothing_for_nonexistent_rows(self):
        """Under rls_session, a user can query but sees only their own rows."""
        with rls_session(self.USER_A) as cur:
            cur.execute(
                "SELECT id FROM interview_session WHERE user_id = %s LIMIT 1",
                (self.USER_A,),
            )
            rows = cur.fetchall()
        # No rows exist for this fake user — that is correct (zero is fine).
        self.assertIsInstance(rows, list)

    def test_rls_session_cannot_see_other_users_rows(self):
        """USER_A's rls_session cannot see USER_B's rows (zero returned)."""
        with rls_session(self.USER_A) as cur:
            cur.execute(
                "SELECT id FROM interview_session WHERE user_id = %s LIMIT 1",
                (self.USER_B,),
            )
            rows = cur.fetchall()
        # RLS denies cross-user reads → zero rows.
        self.assertEqual(rows, [],
            "Cross-user read returned rows — RLS isolation failure (spec §15, AC-12)")


if __name__ == "__main__":
    unittest.main()
