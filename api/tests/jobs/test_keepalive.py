"""Unit tests for api/jobs/keepalive.py -- fully offline.

Patches ``service_session`` so no real DB connection is made. Verifies
(T-PRIV-3): ping_db runs SELECT 1, returns True on success, and returns False
(never raises) when the connection/query fails.
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch


class PingDb(unittest.TestCase):
    def test_returns_true_and_runs_select_1(self):
        cur = MagicMock()

        @contextmanager
        def _fake_session():
            yield cur

        with patch("api.jobs.keepalive.service_session", _fake_session):
            from api.jobs.keepalive import ping_db

            ok = ping_db()
        self.assertTrue(ok)
        sqls = [c.args[0] for c in cur.execute.call_args_list]
        self.assertTrue(any("SELECT 1" in s for s in sqls))

    def test_returns_false_on_failure_without_raising(self):
        @contextmanager
        def _boom_session():
            raise RuntimeError("db unreachable")
            yield  # pragma: no cover

        with patch("api.jobs.keepalive.service_session", _boom_session):
            from api.jobs.keepalive import ping_db

            ok = ping_db()  # must not raise
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
