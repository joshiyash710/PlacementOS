"""Tests for the public Proof Card route (T-API-13).

GET /public/proof/{public_id}

Required test coverage (per task brief):
  - Response schema NEVER includes user_id/email/coaching/transcript/odds
    (asserted on the actual serialised body).
  - Unpublished/missing public_id → 404.
  - X-Robots-Tag: noindex header present on 200 and 404.
  - Rate-limit → 429 with X-RateLimit-Limit and Retry-After headers.

Strategy
--------
- FastAPI TestClient (stdlib only, no pytest).
- DB calls mocked via unittest.mock.patch.
- No auth dependency to override (this is a public endpoint).
- Rate-limiter state is reset between tests by clearing the module-level
  _rate_buckets dict.
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from api.main import create_app

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CARD_PUBLIC_ID = "card-pub-uuid-0001-0001-000000000001"

# Columns returned by the DB query in the exact SELECT order.
_PUBLISHED_ROW = (
    CARD_PUBLIC_ID,                                       # public_id
    "Async Python",                                       # display_label
    "Built concurrent API endpoints using asyncio.",      # claim
    "Tell me about your use of async Python.",            # question
    "I used asyncio with FastAPI.",                       # answer
    "The repo uses FastAPI with async route handlers.",   # evidence_quote
    4.0,                                                  # score
    "Verified",                                           # status
    "clips/sess-0001/turn-0001.wav",                      # clip_ref
    "See GitHub: https://github.com/testuser",            # how_to_check
    "Issued by PlacementOS on 2026-12-15.",               # provenance_line
    "This card is not a hiring decision.",                # footer
)

# Fields that must NEVER appear in the public response (spec §11.11, Rule 4).
_FORBIDDEN_FIELDS = {
    "user_id",
    "email",
    "session_id",
    "turn_id",
    "coaching",
    "coaching_json",
    "transcript",
    "hiring_probability",
    "selection_probability",
    "hiring_odds",
    "prompt_version",
    "status_key",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client() -> TestClient:
    """Create a fresh TestClient (no auth override — public route).

    Includes the public_proof router explicitly because main.py has it
    commented out as a TODO (the manager will add it after all parallel
    agents finish).
    """
    from api.routes.public_proof import router as public_proof_router  # noqa: PLC0415

    app = create_app()
    app.include_router(public_proof_router)
    return TestClient(app, raise_server_exceptions=False)


def _reset_rate_limiter() -> None:
    """Clear the in-process rate-limiter state between tests."""
    import api.routes.public_proof as _mod
    _mod._rate_buckets.clear()


def _mock_service_session(row):
    """Context manager that patches service_session to return *row*.

    Patches at ``api.routes.public_proof.service_session`` — this is the
    module-level import in the route file, which is the correct patch target
    when the route accesses ``service_session`` as a bare name.
    """
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = row
    mock_ctx = MagicMock()
    mock_ctx.__enter__ = MagicMock(return_value=mock_cur)
    mock_ctx.__exit__ = MagicMock(return_value=False)
    return patch("api.routes.public_proof.service_session", return_value=mock_ctx)


# ---------------------------------------------------------------------------
# T-API-13 — Happy path (200)
# ---------------------------------------------------------------------------


class TestGetPublicProof(unittest.TestCase):
    """T-API-13: GET /public/proof/{public_id} — 200 happy path."""

    def setUp(self):
        _reset_rate_limiter()

    def _get_public_proof(self, public_id: str = CARD_PUBLIC_ID, row=_PUBLISHED_ROW):
        """Helper: mock service_session and GET the route."""
        from api.services.db import service_session  # noqa: F401 — confirm importable

        client = _make_client()
        with _mock_service_session(row):
            resp = client.get(f"/public/proof/{public_id}")
        return resp

    def test_200_on_published_card(self):
        """200 returned with PublicCardResponse for a published card."""
        resp = self._get_public_proof()
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["public_id"], CARD_PUBLIC_ID)
        self.assertEqual(body["display_label"], "Async Python")
        self.assertEqual(body["status"], "Verified")

    def test_response_contains_all_fr_f3_fields(self):
        """All FR-F3 allowlist fields are present in the response."""
        resp = self._get_public_proof()
        body = resp.json()
        required_fields = {
            "public_id",
            "display_label",
            "claim",
            "question",
            "answer",
            "evidence_quote",
            "score",
            "status",
            "how_to_check",
            "provenance_line",
            "footer",
        }
        for field in required_fields:
            self.assertIn(field, body, f"Missing required field: {field}")

    # -----------------------------------------------------------------
    # SECURITY-CRITICAL: forbidden field exclusion
    # -----------------------------------------------------------------

    def test_response_never_contains_user_id(self):
        """user_id must not appear in the serialised public response body."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("user_id", body)

    def test_response_never_contains_email(self):
        """email must not appear in the serialised public response body."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("email", body)

    def test_response_never_contains_session_id(self):
        """session_id must not appear in the serialised public response body."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("session_id", body)

    def test_response_never_contains_turn_id(self):
        """turn_id must not appear in the serialised public response body."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("turn_id", body)

    def test_response_never_contains_coaching(self):
        """coaching / coaching_json must not appear in the response."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("coaching", body)
        self.assertNotIn("coaching_json", body)

    def test_response_never_contains_full_transcript(self):
        """transcript field must not appear in the response."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("transcript", body)

    def test_response_never_contains_odds_fields(self):
        """No hiring_probability / selection_probability / hiring_odds (Rule 4)."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("hiring_probability", body)
        self.assertNotIn("selection_probability", body)
        self.assertNotIn("hiring_odds", body)

    def test_response_never_contains_prompt_version(self):
        """prompt_version is an internal field and must not appear publicly."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("prompt_version", body)

    def test_response_never_contains_status_key(self):
        """status_key (machine key) must not appear in the public response."""
        resp = self._get_public_proof()
        body = resp.json()
        self.assertNotIn("status_key", body)

    def test_all_forbidden_fields_absent_in_one_sweep(self):
        """Sweep: assert EVERY forbidden field is absent from the response body.

        This is the canonical Rule-4 / spec §11.11 test.  It asserts on the
        actual serialised JSON dict, not on the model definition.
        """
        resp = self._get_public_proof()
        body = resp.json()
        leaked = _FORBIDDEN_FIELDS & set(body.keys())
        self.assertEqual(
            leaked,
            set(),
            f"FORBIDDEN FIELDS in public response: {leaked}",
        )

    # -----------------------------------------------------------------
    # noindex header
    # -----------------------------------------------------------------

    def test_noindex_header_on_200(self):
        """X-Robots-Tag: noindex header must be present on a 200 response."""
        resp = self._get_public_proof()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("X-Robots-Tag"), "noindex")


# ---------------------------------------------------------------------------
# T-API-13 — Not found / unpublished → 404
# ---------------------------------------------------------------------------


class TestGetPublicProofNotFound(unittest.TestCase):
    """T-API-13: 404 for missing or unpublished cards."""

    def setUp(self):
        _reset_rate_limiter()

    def test_404_on_missing_card(self):
        """404 returned when the public_id does not exist."""
        client = _make_client()
        with _mock_service_session(None):  # row=None → not found
            resp = client.get("/public/proof/nonexistent-id-00000001")
        self.assertEqual(resp.status_code, 404)
        body = resp.json()
        self.assertEqual(body["error"]["code"], "not_found")

    def test_404_on_unpublished_card(self):
        """404 returned when the card exists but is not published.

        The DB query filters published_at IS NOT NULL, so an unpublished card
        returns no row → 404.  This prevents existence leaks (spec §15).
        """
        client = _make_client()
        # Simulate the DB returning None (card exists but published_at = NULL).
        with _mock_service_session(None):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")
        self.assertEqual(resp.status_code, 404)

    def test_404_never_403_on_missing(self):
        """404, never 403, on missing card to avoid existence leak (spec §15)."""
        client = _make_client()
        with _mock_service_session(None):
            resp = client.get("/public/proof/completely-unknown-id-9999")
        self.assertNotEqual(resp.status_code, 403)
        self.assertEqual(resp.status_code, 404)

    def test_noindex_header_on_404(self):
        """X-Robots-Tag: noindex header must be present on a 404 response too."""
        client = _make_client()
        with _mock_service_session(None):
            resp = client.get("/public/proof/nonexistent-id-00000002")
        self.assertEqual(resp.headers.get("X-Robots-Tag"), "noindex")


# ---------------------------------------------------------------------------
# T-API-13 — Rate limiting → 429
# ---------------------------------------------------------------------------


class TestPublicProofRateLimit(unittest.TestCase):
    """T-API-13: Per-IP rate limit enforced; 429 with headers when exceeded."""

    def setUp(self):
        _reset_rate_limiter()

    def test_429_after_rate_limit_exceeded(self):
        """429 returned after the per-IP limit is exceeded."""
        import api.routes.public_proof as _mod

        client = _make_client()

        # Fill the bucket up to the limit.
        import time
        now = time.monotonic()
        ip = "testclient"
        # Pre-fill the bucket so the next request is over the limit.
        for _ in range(_mod._RATE_LIMIT_MAX):
            _mod._rate_buckets[ip].append(now)

        with _mock_service_session(_PUBLISHED_ROW):
            # The request comes in from 127.0.0.1 (TestClient default).
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")

        self.assertEqual(resp.status_code, 429)

    def test_429_response_has_rate_limit_header(self):
        """429 response includes X-RateLimit-Limit header."""
        import api.routes.public_proof as _mod

        client = _make_client()
        import time
        now = time.monotonic()
        ip = "testclient"
        for _ in range(_mod._RATE_LIMIT_MAX):
            _mod._rate_buckets[ip].append(now)

        with _mock_service_session(_PUBLISHED_ROW):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")

        self.assertEqual(resp.status_code, 429)
        self.assertIn("X-RateLimit-Limit", resp.headers)
        self.assertEqual(resp.headers["X-RateLimit-Limit"], str(_mod._RATE_LIMIT_MAX))

    def test_429_response_has_retry_after_header(self):
        """429 response includes Retry-After header."""
        import api.routes.public_proof as _mod

        client = _make_client()
        import time
        now = time.monotonic()
        ip = "testclient"
        for _ in range(_mod._RATE_LIMIT_MAX):
            _mod._rate_buckets[ip].append(now)

        with _mock_service_session(_PUBLISHED_ROW):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")

        self.assertEqual(resp.status_code, 429)
        self.assertIn("Retry-After", resp.headers)
        retry_after = int(resp.headers["Retry-After"])
        self.assertGreater(retry_after, 0)

    def test_429_has_noindex_header(self):
        """429 response also carries X-Robots-Tag: noindex."""
        import api.routes.public_proof as _mod

        client = _make_client()
        import time
        now = time.monotonic()
        ip = "testclient"
        for _ in range(_mod._RATE_LIMIT_MAX):
            _mod._rate_buckets[ip].append(now)

        with _mock_service_session(_PUBLISHED_ROW):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")

        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.headers.get("X-Robots-Tag"), "noindex")

    def test_requests_within_limit_succeed(self):
        """Requests within the per-IP limit are not rate-limited."""
        _reset_rate_limiter()
        client = _make_client()

        with _mock_service_session(_PUBLISHED_ROW):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")
        # First request must NOT be rate-limited.
        self.assertNotEqual(resp.status_code, 429)

    def test_different_ips_have_independent_buckets(self):
        """Rate limit is per-IP; exhausting one IP does not affect another.

        Since TestClient always sends from 127.0.0.1 we test the limiter
        internals directly.
        """
        import api.routes.public_proof as _mod
        import time

        now = time.monotonic()
        ip_a = "10.0.0.1"
        ip_b = "10.0.0.2"

        # Fill ip_a's bucket to the limit.
        for _ in range(_mod._RATE_LIMIT_MAX):
            _mod._rate_buckets[ip_a].append(now)

        # ip_a should be blocked.
        allowed_a, _ = _mod._check_rate_limit(ip_a)
        self.assertFalse(allowed_a)

        # ip_b is unaffected.
        allowed_b, _ = _mod._check_rate_limit(ip_b)
        self.assertTrue(allowed_b)

    def test_stale_timestamps_are_pruned(self):
        """Timestamps older than the window are pruned; bucket resets correctly."""
        import api.routes.public_proof as _mod
        import time

        ip = "192.168.1.100"
        old_time = time.monotonic() - _mod._RATE_WINDOW_SECS - 10

        # Fill with old timestamps.
        for _ in range(_mod._RATE_LIMIT_MAX):
            _mod._rate_buckets[ip].append(old_time)

        # The next call should prune them and succeed.
        allowed, _ = _mod._check_rate_limit(ip)
        self.assertTrue(allowed)


# ---------------------------------------------------------------------------
# T-API-13 — DB error path → 404 (no existence leak)
# ---------------------------------------------------------------------------


class TestGetPublicProofDbError(unittest.TestCase):
    """DB errors must surface as 404, never 500 that leaks existence."""

    def setUp(self):
        _reset_rate_limiter()

    def test_404_on_db_exception(self):
        """404 returned when the DB raises an unexpected exception."""
        client = _make_client()
        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(side_effect=RuntimeError("db gone"))
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("api.routes.public_proof.service_session", return_value=mock_ctx):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")

        # Must be 404, not 500 — no existence leak.
        self.assertEqual(resp.status_code, 404)

    def test_noindex_on_db_error(self):
        """X-Robots-Tag: noindex header present even on DB error path."""
        client = _make_client()
        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(side_effect=RuntimeError("db gone"))
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("api.routes.public_proof.service_session", return_value=mock_ctx):
            resp = client.get(f"/public/proof/{CARD_PUBLIC_ID}")

        self.assertEqual(resp.headers.get("X-Robots-Tag"), "noindex")


if __name__ == "__main__":
    unittest.main()
