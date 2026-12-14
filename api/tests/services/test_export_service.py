"""Unit tests for api/services/export_service.py -- fully offline.

All tests use unittest.mock to replace service_session so ZERO real DB
connections are made. Tests verify:

  1. export_user_data returns a valid ZIP (bytes).
  2. The ZIP contains one JSONL entry per section-12 table + README.txt.
  3. User A's export contains only user A rows; no user B rows present.
  4. No secret/env/key material in the ZIP bytes.
  5. Every SQL query carries WHERE user_id = <bound param> (not interpolated).
  6. All 10 section-12 tables are queried.
  7. Empty tables produce valid (empty) JSONL files.
  8. ai_run rows (content-free) are included.

Mirror of api/tests/ai/ conventions: stdlib unittest, no pytest, no real I/O.
"""

from __future__ import annotations

import io
import json
import os
import unittest
import zipfile
from unittest.mock import MagicMock, patch, call


# ---------------------------------------------------------------------------
# Fake cursor factory
# ---------------------------------------------------------------------------

def _make_fake_cursor(user_id: str, rows_per_table: int = 1) -> MagicMock:
    """Return a mock cursor whose fetchall returns canned rows for user_id.

    The cursor records execute() calls so we can assert user_id scoping.
    When execute() is called, fetchall() returns a list of tuples matching
    the requested SELECT columns.
    """
    cur = MagicMock()
    cur.execute_calls: list[tuple] = []

    def _execute(sql, params=None):
        cur.execute_calls.append((sql, params))
        # Determine column count from the SELECT clause
        col_part = sql[len("SELECT "):sql.index(" FROM ")]
        cols = [c.strip() for c in col_part.split(",")]
        if rows_per_table == 0:
            cur.fetchall.return_value = []
        else:
            # Return one row: (user_id, user_id, ...) filling all columns
            row = tuple(user_id if i < 2 else f"val{i}" for i in range(len(cols)))
            cur.fetchall.return_value = [row] * rows_per_table

    cur.execute.side_effect = _execute
    return cur

# ---------------------------------------------------------------------------
# Context manager helper
# ---------------------------------------------------------------------------

def _patch_service_session(user_id: str, rows_per_table: int = 1):
    """Return a patch for service_session that yields a fake cursor."""
    from contextlib import contextmanager
    cur = _make_fake_cursor(user_id, rows_per_table)

    @contextmanager
    def _fake_session():
        yield cur

    return patch("api.services.export_service.service_session", _fake_session), cur


# ---------------------------------------------------------------------------
# Tests: basic ZIP structure
# ---------------------------------------------------------------------------


class ExportReturnsValidZip(unittest.TestCase):
    """export_user_data returns bytes that form a valid ZIP archive."""

    def test_returns_bytes(self):
        patch_ctx, _ = _patch_service_session("user-a")
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-a")
        self.assertIsInstance(result, bytes)

    def test_zip_is_valid(self):
        patch_ctx, _ = _patch_service_session("user-a")
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-a")
        buf = io.BytesIO(result)
        self.assertTrue(zipfile.is_zipfile(buf), "result must be a valid ZIP")

    def test_zip_contains_readme(self):
        patch_ctx, _ = _patch_service_session("user-a")
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-a")
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            self.assertIn("README.txt", zf.namelist())

    def test_zip_contains_all_10_tables(self):
        """ZIP must have one JSONL file for each of the 10 section-12 tables."""
        patch_ctx, _ = _patch_service_session("user-a")
        with patch_ctx:
            from api.services.export_service import export_user_data, _TABLES
            result = export_user_data("user-a")
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            names = zf.namelist()
        expected = {t + ".jsonl" for t, _ in _TABLES}
        self.assertTrue(expected.issubset(set(names)),
            f"Missing tables in ZIP: {expected - set(names)}")

    def test_non_empty_tables_produce_jsonl(self):
        """Each JSONL entry must be valid JSON when non-empty."""
        patch_ctx, _ = _patch_service_session("user-a", rows_per_table=2)
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-a")
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            for name in zf.namelist():
                if not name.endswith(".jsonl"):
                    continue
                content = zf.read(name).decode("utf-8")
                if not content.strip():
                    continue
                for line in content.splitlines():
                    obj = json.loads(line)
                    self.assertIsInstance(obj, dict, f"{name}: each line must be a JSON object")

    def test_empty_tables_produce_empty_jsonl(self):
        """An empty table must produce an empty (zero-byte) JSONL entry."""
        patch_ctx, _ = _patch_service_session("user-a", rows_per_table=0)
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-a")
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            for name in zf.namelist():
                if name.endswith(".jsonl"):
                    self.assertEqual(zf.read(name), b"",
                        f"{name} should be empty when table has no rows")

# ---------------------------------------------------------------------------
# Tests: user_id isolation
# ---------------------------------------------------------------------------


class ExportUserIsolation(unittest.TestCase):
    """User A export contains only user A rows; no user B contamination."""

    USER_A = "aaaaaaaa-0001-0001-0001-aaaaaaaaaaaa"
    USER_B = "bbbbbbbb-0002-0002-0002-bbbbbbbbbbbb"

    def _export_for(self, uid: str):
        patch_ctx, _ = _patch_service_session(uid)
        with patch_ctx:
            from api.services.export_service import export_user_data
            return export_user_data(uid)

    def test_user_a_zip_contains_user_a_id(self):
        """User A's ZIP rows must reference user A's user_id."""
        result = self._export_for(self.USER_A)
        zip_text = ""
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            for name in zf.namelist():
                if name.endswith(".jsonl"):
                    zip_text += zf.read(name).decode("utf-8")
        self.assertIn(self.USER_A, zip_text)

    def test_user_b_id_not_in_user_a_export(self):
        """User B's ID must not appear anywhere in user A's export."""
        result = self._export_for(self.USER_A)
        zip_bytes = b""
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            for name in zf.namelist():
                zip_bytes += zf.read(name)
        self.assertNotIn(
            self.USER_B.encode("utf-8"), zip_bytes,
            "User B's ID must not appear in user A's export",
        )

    def test_every_query_scoped_to_user_a(self):
        """Every SQL query must include user_id as a bound parameter."""
        patch_ctx, cur = _patch_service_session(self.USER_A)
        with patch_ctx:
            from api.services.export_service import export_user_data
            export_user_data(self.USER_A)
        for sql, params in cur.execute_calls:
            self.assertIn("WHERE user_id = %s", sql,
                f"Query missing user_id WHERE clause: {sql}")
            self.assertIn(self.USER_A, params,
                f"user_id not in params for query: {sql}")

# ---------------------------------------------------------------------------
# Tests: no secret/key material in ZIP
# ---------------------------------------------------------------------------


class ExportNoSecretMaterial(unittest.TestCase):
    """ZIP must not contain API keys, DB credentials, or env-var values."""

    _SECRET_PATTERNS = [
        "DATABASE_URL",
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "SUPABASE_SERVICE_KEY",
        "sb_secret",
        "sb_publishable",
        "password",
        "Authorization",
    ]

    def _get_zip_plaintext(self) -> str:
        """Export and extract all ZIP content as a single string."""
        patch_ctx, _ = _patch_service_session("user-secret-test")
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-secret-test")
        parts = []
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            for name in zf.namelist():
                parts.append(zf.read(name).decode("utf-8", errors="replace"))
        return "\n".join(parts)

    def test_no_secret_patterns_in_zip(self):
        """Known secret patterns must not appear anywhere in the ZIP."""
        # We also inject a fake env var to verify it is not leaked.
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://admin:s3cr3t@host/db",
                                      "GROQ_API_KEY": "gsk_FAKEFAKEFAKE"}):
            plaintext = self._get_zip_plaintext()
        for pattern in self._SECRET_PATTERNS:
            self.assertNotIn(pattern.lower(), plaintext.lower(),
                f"Secret pattern {pattern!r} found in ZIP content")

    def test_fake_groq_key_not_in_zip(self):
        """A fake API key set in env must not appear in the ZIP."""
        fake_key = "gsk_FAKEKEYFAKEKEYFAKEKEY"
        with patch.dict(os.environ, {"GROQ_API_KEY": fake_key}):
            patch_ctx, _ = _patch_service_session("user-key-test")
            with patch_ctx:
                from api.services.export_service import export_user_data
                result = export_user_data("user-key-test")
        self.assertNotIn(fake_key.encode("utf-8"), result,
            "Fake API key must not appear in ZIP bytes")

# ---------------------------------------------------------------------------
# Tests: SQL safety (no interpolation)
# ---------------------------------------------------------------------------


class ExportSqlSafety(unittest.TestCase):
    """user_id must never be interpolated into SQL strings."""

    def test_user_id_not_interpolated_into_sql(self):
        """SQL strings must not contain user_id directly."""
        sneaky_id = "'; DROP TABLE interview_session; --"
        patch_ctx, cur = _patch_service_session(sneaky_id)
        with patch_ctx:
            from api.services.export_service import export_user_data
            export_user_data(sneaky_id)
        for sql, params in cur.execute_calls:
            self.assertNotIn(sneaky_id, sql,
                "user_id must be a bound parameter, not interpolated into SQL")

    def test_all_queries_use_bound_params(self):
        """Every execute call must pass user_id as a bound parameter."""
        uid = "cccccccc-0003-0003-0003-cccccccccccc"
        patch_ctx, cur = _patch_service_session(uid)
        with patch_ctx:
            from api.services.export_service import export_user_data
            export_user_data(uid)
        self.assertGreater(len(cur.execute_calls), 0, "No queries were executed")
        for sql, params in cur.execute_calls:
            self.assertIsNotNone(params,
                f"Query has no params (no WHERE clause?): {sql}")


# ---------------------------------------------------------------------------
# Tests: ai_run rows included (content-free table must still export)
# ---------------------------------------------------------------------------


class ExportAiRunIncluded(unittest.TestCase):
    """ai_run table must be included in the export even though it has no personal text."""

    def test_ai_run_jsonl_present(self):
        patch_ctx, _ = _patch_service_session("user-airun")
        with patch_ctx:
            from api.services.export_service import export_user_data
            result = export_user_data("user-airun")
        with zipfile.ZipFile(io.BytesIO(result)) as zf:
            self.assertIn("ai_run.jsonl", zf.namelist())

    def test_ai_run_jsonl_no_content_columns(self):
        """ai_run rows must not contain free-text content columns (FR-J7)."""
        patch_ctx, _ = _patch_service_session("user-airun-content", rows_per_table=1)
        with patch_ctx:
            from api.services.export_service import export_user_data, _TABLES
            result = export_user_data("user-airun-content")
        ai_run_cols = next(cols for t, cols in _TABLES if t == "ai_run")
        prohibited = {"transcript", "answer", "text", "prompt", "response", "content"}
        for col in ai_run_cols:
            self.assertNotIn(col.lower(), prohibited,
                f"ai_run column {col!r} looks like a content column (FR-J7)")


if __name__ == "__main__":
    unittest.main()
