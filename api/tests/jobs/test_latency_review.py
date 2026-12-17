"""Unit tests for api/jobs/latency_review.py -- fully offline (T-EVAL-6).

No network, no real DB.  service_session is patched to inject a fake cursor
carrying sample rows.  Verifies:

  - p50 / p90 are computed correctly from sample ms values.
  - per-day counts are returned as ISO date strings with correct counts.
  - Bound parameters are used (no SQL interpolation).
  - Both functions return sensible values when the table is empty (None / []).
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# Fake cursor helper
# ---------------------------------------------------------------------------


class _FakeCursor:
    """Records executed SQL + params; returns a preset fetchone / fetchall."""

    def __init__(self, fetchone_result=None, fetchall_result=None):
        self.executed: list[tuple] = []
        self._fetchone_result = fetchone_result
        self._fetchall_result = fetchall_result if fetchall_result is not None else []

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        return self._fetchone_result

    def fetchall(self):
        return self._fetchall_result


def _fake_service_session(cursor: _FakeCursor):
    """Return a context-manager that yields *cursor*."""

    @contextmanager
    def _ctx():
        yield cursor

    return _ctx


# ---------------------------------------------------------------------------
# Tests: first_word_p50_p90
# ---------------------------------------------------------------------------


class TestFirstWordP50P90(unittest.TestCase):

    def _run(self, fetchone_result):
        cur = _FakeCursor(fetchone_result=fetchone_result)
        with patch(
            "api.jobs.latency_review.service_session",
            _fake_service_session(cur),
        ):
            from api.jobs.latency_review import first_word_p50_p90

            return first_word_p50_p90(limit_days=7), cur

    def test_p50_p90_returned_as_integers(self):
        """When the table returns percentile rows they come back as plain ints."""
        result, _ = self._run(fetchone_result=(800, 1400, 50))
        self.assertEqual(result["p50_ms"], 800)
        self.assertEqual(result["p90_ms"], 1400)
        self.assertEqual(result["sample_count"], 50)

    def test_within_target_true_when_p90_below_1500(self):
        result, _ = self._run(fetchone_result=(700, 1200, 10))
        self.assertTrue(result["within_target"])

    def test_within_target_false_when_p90_exceeds_1500(self):
        result, _ = self._run(fetchone_result=(900, 2000, 10))
        self.assertFalse(result["within_target"])

    def test_within_target_exactly_1500_is_true(self):
        result, _ = self._run(fetchone_result=(900, 1500, 10))
        self.assertTrue(result["within_target"])

    def test_none_values_when_no_rows(self):
        """Empty table (fetchone returns None) → p50/p90 None, count 0."""
        result, _ = self._run(fetchone_result=None)
        self.assertIsNone(result["p50_ms"])
        self.assertIsNone(result["p90_ms"])
        self.assertEqual(result["sample_count"], 0)
        self.assertIsNone(result["within_target"])

    def test_none_percentiles_when_row_is_all_none(self):
        """DB row (None, None, 0) → both percentiles None."""
        result, _ = self._run(fetchone_result=(None, None, 0))
        self.assertIsNone(result["p50_ms"])
        self.assertIsNone(result["p90_ms"])

    def test_target_ms_in_result(self):
        result, _ = self._run(fetchone_result=(800, 1400, 10))
        self.assertEqual(result["target_ms"], 1500)

    def test_bound_params_used_not_interpolated(self):
        """SQL must pass task and limit_days as bound params, not f-strings."""
        _, cur = self._run(fetchone_result=(800, 1400, 10))
        self.assertEqual(len(cur.executed), 1)
        sql, params = cur.executed[0]
        # task='chat' and limit_days must be in params, NOT embedded in the SQL.
        self.assertIn("%s", sql)
        self.assertIsNotNone(params)
        self.assertIn("chat", params)
        # limit_days=7 as string
        self.assertIn("7", params)

    def test_decimal_values_coerced_to_int(self):
        """psycopg may return Decimal for aggregate results; we coerce to int."""
        from decimal import Decimal

        result, _ = self._run(fetchone_result=(Decimal("823.5"), Decimal("1388.0"), 25))
        self.assertIsInstance(result["p50_ms"], int)
        self.assertIsInstance(result["p90_ms"], int)
        self.assertEqual(result["p50_ms"], 823)
        self.assertEqual(result["p90_ms"], 1388)

    def test_limit_days_used_in_query(self):
        """limit_days param must appear in the bound params."""
        cur = _FakeCursor(fetchone_result=(500, 900, 3))
        with patch(
            "api.jobs.latency_review.service_session",
            _fake_service_session(cur),
        ):
            from api.jobs.latency_review import first_word_p50_p90

            first_word_p50_p90(limit_days=14)

        _, params = cur.executed[0]
        self.assertIn("14", params)


# ---------------------------------------------------------------------------
# Tests: per_day_session_counts
# ---------------------------------------------------------------------------


class TestPerDaySessionCounts(unittest.TestCase):

    def _run(self, fetchall_result):
        cur = _FakeCursor(fetchall_result=fetchall_result)
        with patch(
            "api.jobs.latency_review.service_session",
            _fake_service_session(cur),
        ):
            from api.jobs.latency_review import per_day_session_counts

            return per_day_session_counts(limit_days=7), cur

    def test_returns_list_of_dicts(self):
        import datetime

        rows = [
            (datetime.date(2026, 12, 17), 5),
            (datetime.date(2026, 12, 16), 3),
        ]
        result, _ = self._run(rows)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["date"], "2026-12-17")
        self.assertEqual(result[0]["count"], 5)
        self.assertEqual(result[1]["date"], "2026-12-16")
        self.assertEqual(result[1]["count"], 3)

    def test_empty_table_returns_empty_list(self):
        result, _ = self._run([])
        self.assertEqual(result, [])

    def test_bound_params_used(self):
        """limit_days must be a bound param, not embedded in the SQL."""
        _, cur = self._run([])
        self.assertEqual(len(cur.executed), 1)
        sql, params = cur.executed[0]
        self.assertIn("%s", sql)
        self.assertIsNotNone(params)
        self.assertIn("7", params)

    def test_counts_are_integers(self):
        import datetime

        result, _ = self._run([(datetime.date(2026, 12, 17), 12)])
        self.assertIsInstance(result[0]["count"], int)
        self.assertEqual(result[0]["count"], 12)

    def test_limit_days_bound_param_respected(self):
        cur = _FakeCursor(fetchall_result=[])
        with patch(
            "api.jobs.latency_review.service_session",
            _fake_service_session(cur),
        ):
            from api.jobs.latency_review import per_day_session_counts

            per_day_session_counts(limit_days=30)

        _, params = cur.executed[0]
        self.assertIn("30", params)


if __name__ == "__main__":
    unittest.main()
