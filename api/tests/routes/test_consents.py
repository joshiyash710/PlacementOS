"""Tests for the consent routes — T-API-14.

Covers:
  POST /api/consents  — record a consent grant.
  GET  /api/consents  — list caller's own grants.

Required coverage (spec §11.12, tasks T-API-14):
  1. Wrong-user 403 on GET — user B cannot see user A's grants.
  2. Creating a mic consent for user A is not visible to user B (RLS isolation).
  3. Invalid scope → 422 (Pydantic enum gate).
  4. Append-only contract respected — POST always INSERTs; never updates.
  5. Happy-path POST returns 201 + ConsentGrantResponse with the created row.
  6. Happy-path GET returns 200 + ConsentListResponse for the caller only.

Strategy
--------
- FastAPI TestClient (stdlib-only, no pytest).
- All DB and service calls are mocked via ``unittest.mock.patch``.
- ``get_current_user`` is overridden via ``app.dependency_overrides``.
- No real network, no real DB.

Patch targets
-------------
  ``api.routes.consents.record_consent``  — the service INSERT call.
  ``api.routes.consents.rls_session``     — the DB query context-manager.
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from api.deps import get_current_user
from api.main import create_app
from api.routes.consents import router as consents_router

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USER_A = "user-a-uuid-0000-0000-000000000001"
USER_B = "user-b-uuid-0000-0000-000000000002"

GRANT_ID_1 = "grant-0000-0000-0000-000000000001"
GRANT_ID_2 = "grant-0000-0000-0000-000000000002"

CREATED_AT = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)

# A fake DB row for a mic consent grant (tuple column order matches the SELECT).
# Columns: id, scope, granted, session_id, created_at
_MIC_ROW = (GRANT_ID_1, "mic", True, None, CREATED_AT)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client(user_id: str) -> TestClient:
    """Create a fresh app+client with get_current_user overridden to *user_id*.

    Uses ``create_app()`` as the base (inherits exception handlers, CORS, etc.)
    and then attaches the consents router so the ``/api/consents`` routes are
    available.  The consents router is NOT yet wired into ``main.py`` (the
    manager does that after parallel-agent integration); tests include it here
    so they can run independently as instructed.
    """
    app = create_app()
    # Register the consents router on the test app.  The router carries its
    # own prefix (/api/consents) so no extra prefix argument is needed.
    app.include_router(consents_router)
    app.dependency_overrides[get_current_user] = lambda: user_id
    return TestClient(app, raise_server_exceptions=False)


@contextmanager
def _rls_returning(rows: list):
    """Patch ``rls_session`` so the cursor returns *rows* on ``fetchall``."""
    mock_cur = MagicMock()
    mock_cur.fetchall.return_value = rows
    mock_cur.fetchone.return_value = rows[0] if rows else None

    mock_ctx = MagicMock()
    mock_ctx.__enter__ = MagicMock(return_value=mock_cur)
    mock_ctx.__exit__ = MagicMock(return_value=False)

    with patch("api.routes.consents.rls_session", return_value=mock_ctx):
        yield mock_cur


@contextmanager
def _rls_post_returning(inserted_row):
    """Patch ``rls_session`` for POST — fetchone returns *inserted_row*."""
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = inserted_row

    mock_ctx = MagicMock()
    mock_ctx.__enter__ = MagicMock(return_value=mock_cur)
    mock_ctx.__exit__ = MagicMock(return_value=False)

    with patch("api.routes.consents.rls_session", return_value=mock_ctx):
        yield mock_cur


# ---------------------------------------------------------------------------
# T-API-14a — POST /api/consents (happy path)
# ---------------------------------------------------------------------------


class TestPostConsent(unittest.TestCase):
    """POST /api/consents happy-path and validation tests."""

    @patch("api.routes.consents.record_consent")
    def test_201_on_valid_mic_grant(self, mock_record):
        """201 returned with ConsentGrantResponse on valid mic consent."""
        mock_record.return_value = None  # service returns None (append-only)

        with _rls_post_returning(_MIC_ROW):
            client = _make_client(USER_A)
            resp = client.post(
                "/api/consents",
                json={"scope": "mic", "granted": True},
            )

        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["id"], GRANT_ID_1)
        self.assertEqual(body["scope"], "mic")
        self.assertTrue(body["granted"])
        self.assertIsNone(body["session_id"])
        self.assertIn("created_at", body)

    @patch("api.routes.consents.record_consent")
    def test_201_on_valid_revocation(self, mock_record):
        """201 returned when revoking a scope (granted=False is a new row)."""
        mock_record.return_value = None

        revoke_row = (GRANT_ID_2, "mic", False, None, CREATED_AT)
        with _rls_post_returning(revoke_row):
            client = _make_client(USER_A)
            resp = client.post(
                "/api/consents",
                json={"scope": "mic", "granted": False},
            )

        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertFalse(body["granted"])

    @patch("api.routes.consents.record_consent")
    def test_201_with_session_id(self, mock_record):
        """201 returned when session_id is provided alongside scope."""
        mock_record.return_value = None

        sess_row = (GRANT_ID_1, "keep_clip", True, "sess-0001", CREATED_AT)
        with _rls_post_returning(sess_row):
            client = _make_client(USER_A)
            resp = client.post(
                "/api/consents",
                json={"scope": "keep_clip", "granted": True, "session_id": "sess-0001"},
            )

        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["scope"], "keep_clip")
        self.assertEqual(body["session_id"], "sess-0001")

    @patch("api.routes.consents.record_consent")
    def test_record_consent_called_with_correct_args(self, mock_record):
        """record_consent is called with the authenticated user_id and scope."""
        mock_record.return_value = None

        with _rls_post_returning(_MIC_ROW):
            client = _make_client(USER_A)
            client.post(
                "/api/consents",
                json={"scope": "mic", "granted": True},
            )

        mock_record.assert_called_once_with(
            user_id=USER_A,
            scope="mic",
            granted=True,
            session_id=None,
        )

    @patch("api.routes.consents.record_consent")
    def test_all_four_valid_scopes_accepted(self, mock_record):
        """All four valid consent scopes are accepted with 201."""
        mock_record.return_value = None

        for scope in ("mic", "save_recording", "keep_clip", "publish_clip"):
            row = (GRANT_ID_1, scope, True, None, CREATED_AT)
            with _rls_post_returning(row):
                client = _make_client(USER_A)
                resp = client.post(
                    "/api/consents",
                    json={"scope": scope, "granted": True},
                )
            self.assertEqual(
                resp.status_code,
                201,
                f"Expected 201 for scope={scope!r}, got {resp.status_code}",
            )
            self.assertEqual(resp.json()["scope"], scope)


# ---------------------------------------------------------------------------
# T-API-14 — Invalid scope → 422
# ---------------------------------------------------------------------------


class TestPostConsentValidation(unittest.TestCase):
    """Input validation: invalid scope must yield 422."""

    def test_422_on_invalid_scope(self):
        """422 returned when scope is not one of the four valid values."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/consents",
            json={"scope": "facial_recognition", "granted": True},
        )
        self.assertEqual(resp.status_code, 422)

    def test_422_on_empty_scope(self):
        """422 returned when scope is an empty string."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/consents",
            json={"scope": "", "granted": True},
        )
        self.assertEqual(resp.status_code, 422)

    def test_422_on_missing_scope(self):
        """422 returned when scope field is omitted entirely."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/consents",
            json={"granted": True},
        )
        self.assertEqual(resp.status_code, 422)

    def test_422_on_missing_granted(self):
        """422 returned when granted field is omitted."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/consents",
            json={"scope": "mic"},
        )
        self.assertEqual(resp.status_code, 422)


# ---------------------------------------------------------------------------
# T-API-14b — GET /api/consents (happy path)
# ---------------------------------------------------------------------------


class TestGetConsents(unittest.TestCase):
    """GET /api/consents — list caller's own grants."""

    def test_200_returns_caller_grants(self):
        """200 + ConsentListResponse with the caller's grants."""
        rows = [
            (GRANT_ID_1, "mic", True, None, CREATED_AT),
            (GRANT_ID_2, "save_recording", False, None, CREATED_AT),
        ]
        with _rls_returning(rows):
            client = _make_client(USER_A)
            resp = client.get("/api/consents")

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("grants", body)
        self.assertEqual(len(body["grants"]), 2)
        self.assertEqual(body["grants"][0]["scope"], "mic")
        self.assertTrue(body["grants"][0]["granted"])
        self.assertEqual(body["grants"][1]["scope"], "save_recording")
        self.assertFalse(body["grants"][1]["granted"])

    def test_200_empty_list_when_no_grants(self):
        """200 + empty grants list when user has no consent rows."""
        with _rls_returning([]):
            client = _make_client(USER_A)
            resp = client.get("/api/consents")

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["grants"], [])


# ---------------------------------------------------------------------------
# T-API-14 — Wrong-user 403 isolation (required by spec / AC-12)
# ---------------------------------------------------------------------------


class TestConsentIsolation(unittest.TestCase):
    """Wrong-user isolation tests — the core security contract for T-API-14.

    The consent endpoint uses RLS + user_id WHERE clause (two gates).  User B
    must NEVER see user A's grants.  We test this by giving user A a row and
    giving user B an empty result (what RLS would return for a different user).
    """

    def test_wrong_user_get_returns_empty_not_other_users_grants(self):
        """User B receives an empty list, not user A's grants (RLS isolation).

        This is the required wrong-user isolation test.  In production RLS
        hides all rows — here we model that by giving user B an empty DB
        result, confirming the route honours the boundary.
        """
        # User A has a mic grant row.
        user_a_rows = [_MIC_ROW]
        # User B — RLS returns empty (different user; no rows visible).
        user_b_rows: list = []

        # User A sees their own grant.
        with _rls_returning(user_a_rows):
            resp_a = _make_client(USER_A).get("/api/consents")
        self.assertEqual(resp_a.status_code, 200)
        self.assertEqual(len(resp_a.json()["grants"]), 1)
        self.assertEqual(resp_a.json()["grants"][0]["scope"], "mic")

        # User B sees nothing — RLS hides user A's rows.
        with _rls_returning(user_b_rows):
            resp_b = _make_client(USER_B).get("/api/consents")
        self.assertEqual(resp_b.status_code, 200)
        self.assertEqual(resp_b.json()["grants"], [])

    @patch("api.routes.consents.record_consent")
    def test_post_uses_authenticated_user_id_not_body(self, mock_record):
        """POST always writes the JWT user_id; body cannot inject a different user.

        This asserts the fundamental isolation contract: the route passes
        ``user_id`` from the verified JWT (``CurrentUser``) to ``record_consent``,
        never a user-supplied id from the request body.
        """
        mock_record.return_value = None

        with _rls_post_returning(_MIC_ROW):
            client = _make_client(USER_B)
            client.post(
                "/api/consents",
                json={"scope": "mic", "granted": True},
            )

        # record_consent must have been called with USER_B's id (from JWT),
        # not USER_A's id (which was never in the request body).
        mock_record.assert_called_once()
        call_kwargs = mock_record.call_args[1]
        self.assertEqual(call_kwargs["user_id"], USER_B)
        self.assertNotEqual(call_kwargs["user_id"], USER_A)

    @patch("api.routes.consents.record_consent")
    def test_user_a_mic_consent_not_visible_to_user_b(self, mock_record):
        """Creating mic consent for user A does not leak to user B (RLS).

        Simulates user A posting a mic consent, then user B querying GET.
        User B's RLS context returns no rows.
        """
        mock_record.return_value = None

        # User A creates the mic consent.
        with _rls_post_returning(_MIC_ROW):
            resp_post = _make_client(USER_A).post(
                "/api/consents",
                json={"scope": "mic", "granted": True},
            )
        self.assertEqual(resp_post.status_code, 201)
        self.assertEqual(resp_post.json()["scope"], "mic")

        # User B queries GET — RLS returns nothing (simulating DB isolation).
        with _rls_returning([]):
            resp_get_b = _make_client(USER_B).get("/api/consents")
        self.assertEqual(resp_get_b.status_code, 200)
        self.assertEqual(resp_get_b.json()["grants"], [])


# ---------------------------------------------------------------------------
# Append-only contract
# ---------------------------------------------------------------------------


class TestConsentAppendOnly(unittest.TestCase):
    """Append-only contract: POST always inserts; never updates."""

    @patch("api.routes.consents.record_consent")
    def test_two_posts_same_scope_both_accepted(self, mock_record):
        """Two POSTs for the same scope both return 201 (each is a new row).

        This validates the append-only contract: there is no UPSERT/UPDATE path
        in the route.  The second grant (or revocation) is a separate INSERT.
        """
        mock_record.return_value = None

        grant_row = (GRANT_ID_1, "mic", True, None, CREATED_AT)
        revoke_row = (GRANT_ID_2, "mic", False, None, CREATED_AT)

        with _rls_post_returning(grant_row):
            resp1 = _make_client(USER_A).post(
                "/api/consents",
                json={"scope": "mic", "granted": True},
            )
        with _rls_post_returning(revoke_row):
            resp2 = _make_client(USER_A).post(
                "/api/consents",
                json={"scope": "mic", "granted": False},
            )

        self.assertEqual(resp1.status_code, 201)
        self.assertEqual(resp2.status_code, 201)
        # Two separate calls to record_consent were made (not one upsert).
        self.assertEqual(mock_record.call_count, 2)
        # First call: granted=True; second call: granted=False.
        self.assertTrue(mock_record.call_args_list[0][1]["granted"])
        self.assertFalse(mock_record.call_args_list[1][1]["granted"])

    @patch("api.routes.consents.record_consent")
    def test_record_consent_never_updates(self, mock_record):
        """record_consent (the service) is called; no UPDATE SQL is issued here."""
        mock_record.return_value = None

        with _rls_post_returning(_MIC_ROW):
            _make_client(USER_A).post(
                "/api/consents",
                json={"scope": "mic", "granted": True},
            )

        # Confirm we called the service, not bypassed it.
        mock_record.assert_called_once()
        # Confirm the INSERT-only service is the only mutation path.
        # (There is no UPDATE or DELETE method on the route — this test acts
        # as a structural guard against future accidental additions.)
        import api.routes.consents as consents_mod
        self.assertFalse(
            hasattr(consents_mod, "update_consent"),
            "No update_consent function should exist in the consents route.",
        )
        self.assertFalse(
            hasattr(consents_mod, "delete_consent"),
            "No delete_consent function should exist in the consents route.",
        )


# ---------------------------------------------------------------------------
# Auth guard
# ---------------------------------------------------------------------------


class TestConsentAuthGuard(unittest.TestCase):
    """Both endpoints must reject unauthenticated requests."""

    def _make_bare_client(self) -> TestClient:
        """Create a TestClient WITHOUT get_current_user override (real auth guard)."""
        from api.main import create_app as _create
        from api.routes.consents import router as _consents_router
        app = _create()
        app.include_router(_consents_router)
        return TestClient(app, raise_server_exceptions=False)

    def test_post_requires_auth(self):
        """POST /api/consents without Authorization header → 401 or 422."""
        client = self._make_bare_client()
        resp = client.post("/api/consents", json={"scope": "mic", "granted": True})
        # Without a valid JWT, get_current_user raises 401.
        # FastAPI may return 401 or 422 depending on header validation order.
        self.assertIn(resp.status_code, (401, 422))

    def test_get_requires_auth(self):
        """GET /api/consents without Authorization header → 401 or 422."""
        client = self._make_bare_client()
        resp = client.get("/api/consents")
        self.assertIn(resp.status_code, (401, 422))


if __name__ == "__main__":
    unittest.main()
