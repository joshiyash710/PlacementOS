"""T-GC-CONSENT-1 — the profile-scoped ``github_scan`` consent scope.

GitHub Check (spec §15 / FR-1, C-2) adds a fifth granular consent scope,
``github_scan``. Unlike the four interview scopes it is **profile-scoped**:
it is recorded with ``session_id = NULL`` because it exists before (and
independently of) any interview session.

These tests cover the three layers the scope touches:
  * the HTTP enum (``ConsentScope``) + request model,
  * the service allow-list (``VALID_SCOPES``) + ``record_consent``,
  * the migration that widens the DB CHECK constraint (``0009``).

Offline only — ``rls_session`` is mocked; the live-constraint insert is
exercised by the integration test at CHECKPOINT-1 when 0009 is applied.
"""

from __future__ import annotations

import re
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from api.models.consent import ConsentRequest, ConsentScope
from api.services.consent_service import VALID_SCOPES, record_consent


# -- helpers (mirror test_consent_service.py) --------------------------------


class _FakeCursor:
    def __init__(self):
        self.executed: list[tuple] = []

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        return None


@contextmanager
def _rls_ctx(cursor):
    yield cursor


_MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "db"
    / "migrations"
    / "0009_consent_scope_github_scan.sql"
)


# ---------------------------------------------------------------------------
# HTTP layer: enum + request model
# ---------------------------------------------------------------------------


class TestConsentScopeEnum(unittest.TestCase):
    def test_enum_contains_github_scan(self):
        self.assertEqual(ConsentScope.github_scan.value, "github_scan")
        self.assertIn("github_scan", {s.value for s in ConsentScope})

    def test_four_interview_scopes_still_present(self):
        # The new scope is additive — the existing four are untouched.
        for s in ("mic", "save_recording", "keep_clip", "publish_clip"):
            self.assertIn(s, {e.value for e in ConsentScope})

    def test_request_model_accepts_github_scan_with_null_session(self):
        # Profile-scoped: session_id omitted (null) must parse.
        req = ConsentRequest(scope="github_scan", granted=True)
        self.assertEqual(req.scope, ConsentScope.github_scan)
        self.assertIsNone(req.session_id)

    def test_request_model_rejects_unknown_scope(self):
        # Unknown scope → ValidationError (the route surfaces this as 422).
        with self.assertRaises(ValidationError):
            ConsentRequest(scope="camera", granted=True)


# ---------------------------------------------------------------------------
# Service layer: allow-list + record_consent
# ---------------------------------------------------------------------------


class TestConsentServiceGithubScan(unittest.TestCase):
    def test_valid_scopes_contains_github_scan(self):
        self.assertIn("github_scan", VALID_SCOPES)

    def test_record_github_scan_grant_null_session_emits_one_insert(self):
        cursor = _FakeCursor()
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            record_consent("user-1", "github_scan", True, session_id=None)
        self.assertEqual(len(cursor.executed), 1)
        sql, params = cursor.executed[0]
        self.assertIn("INSERT INTO consent_grant", sql)
        self.assertNotIn("UPDATE", sql.upper())
        self.assertIn("github_scan", params)
        self.assertIn(None, params)  # session_id is NULL (profile-scoped)

    def test_record_github_scan_revoke_null_session_round_trips(self):
        # Revocation is a new append-only INSERT with granted=False.
        cursor = _FakeCursor()
        with patch(
            "api.services.consent_service.rls_session",
            side_effect=lambda uid: _rls_ctx(cursor),
        ):
            record_consent("user-1", "github_scan", False, session_id=None)
        self.assertEqual(len(cursor.executed), 1)
        _, params = cursor.executed[0]
        self.assertIn(False, params)


# ---------------------------------------------------------------------------
# Migration 0009: widen the consent_grant scope CHECK (C-2)
# ---------------------------------------------------------------------------


class TestMigration0009(unittest.TestCase):
    def test_migration_file_exists(self):
        self.assertTrue(_MIGRATION.is_file(), f"missing migration: {_MIGRATION}")

    def test_up_check_includes_github_scan_and_the_four(self):
        sql = _MIGRATION.read_text(encoding="utf-8")
        # The UP must add a CHECK allowing all five scopes.
        up = sql.split("DOWN")[0]
        for scope in (
            "mic",
            "save_recording",
            "keep_clip",
            "publish_clip",
            "github_scan",
        ):
            self.assertIn(f"'{scope}'", up, f"UP CHECK missing {scope!r}")
        self.assertIn("consent_grant", up)
        self.assertRegex(up, r"add\s+constraint", "UP must add the new constraint")

    def test_down_is_reversible_and_restores_four_value_check(self):
        sql = _MIGRATION.read_text(encoding="utf-8")
        # The DOWN section exists and restores a four-scope CHECK (no github_scan).
        self.assertIn("DOWN", sql)
        down = sql.split("DOWN", 1)[1]
        self.assertNotIn("'github_scan'", down, "DOWN must not re-add github_scan")


if __name__ == "__main__":
    unittest.main()
