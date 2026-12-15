"""Tests for the R0 foundation: exception handlers, CORS, and auth dependency.

Coverage
--------
Exception handlers (one per registered handler):
  - DBConfigError          → 503, code "db_unavailable"
  - GithubUnavailable      → 502, code "github_unavailable"; uses actionable_message
  - CapReached             → 409, code "cap_reached"
  - SessionExpired         → 410, code "session_expired"
  - SessionNotFound        → 404, code "session_not_found"
  - ProofCardIneligibleError → 403, code "proof_card_ineligible"
  - ProofCardConsentError  → 422, code "proof_card_consent_required"
  - NoSpeechError          → 422, code "no_speech_detected"
  - Unhandled Exception    → 500, code "internal_error"

Error envelope shape:  {"error": {"code": str, "message": str}}

CORS:
  - Preflight OPTIONS request returns CORS headers when origin matches WEB_ORIGIN.
  - Simple GET from allowed origin carries the CORS header.

Auth dependency:
  - Overriding via dependency_overrides injects the user id correctly.
  - No Authorization header → 401 from the protected test route.

Strategy: each exception handler test registers a throwaway route on a fresh
``create_app()`` instance so production code has no test routes.  The
throwaway route is added BEFORE ``TestClient`` is constructed.
"""

from __future__ import annotations

import os
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.deps import get_current_user
from api.main import create_app

# ---------------------------------------------------------------------------
# Helper: build a fresh app + add one throwaway route that raises exc_class
# ---------------------------------------------------------------------------


def _app_raising(exc_instance: Exception) -> FastAPI:
    """Return a fresh ``create_app()`` instance with one test-only route that
    unconditionally raises *exc_instance* when called.

    This keeps test routes entirely out of production code.
    """
    app = create_app()

    @app.get("/_test/raise")
    def _raise() -> None:
        raise exc_instance

    return app


# ---------------------------------------------------------------------------
# A protected route for auth dependency tests
# ---------------------------------------------------------------------------


def _app_with_protected_route() -> FastAPI:
    """Return an app with a route that requires ``get_current_user``."""
    app = create_app()

    @app.get("/_test/me")
    def _me(user_id: str = __import__("fastapi").Depends(get_current_user)) -> dict:
        return {"user_id": user_id}

    return app


# ===========================================================================
# Exception handler tests
# ===========================================================================


class TestDBConfigErrorHandler(unittest.TestCase):
    def test_maps_to_503(self) -> None:
        from api.services.db import DBConfigError

        client = TestClient(_app_raising(DBConfigError("url missing")), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 503)

    def test_error_envelope_shape(self) -> None:
        from api.services.db import DBConfigError

        client = TestClient(_app_raising(DBConfigError("url missing")), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], "db_unavailable")
        self.assertIsInstance(body["error"]["message"], str)

    def test_does_not_echo_db_url(self) -> None:
        """The URL must never appear in the response body."""
        from api.services.db import DBConfigError

        url = "postgresql://secret:pw@host/db"
        client = TestClient(_app_raising(DBConfigError(url)), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertNotIn(url, str(body))


class TestGithubUnavailableHandler(unittest.TestCase):
    def test_maps_to_502(self) -> None:
        from api.services.github_service import GithubUnavailable

        exc = GithubUnavailable("GitHub rate limit reached.", reason="rate_limited")
        client = TestClient(_app_raising(exc), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 502)

    def test_error_code(self) -> None:
        from api.services.github_service import GithubUnavailable

        exc = GithubUnavailable("Add a token to lift the limit.", reason="rate_limited")
        client = TestClient(_app_raising(exc), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "github_unavailable")

    def test_uses_actionable_message(self) -> None:
        """The actionable_message from the exception must appear in the response."""
        from api.services.github_service import GithubUnavailable

        msg = "Check your connection, or paste your project notes instead."
        exc = GithubUnavailable(msg, reason="network_error")
        client = TestClient(_app_raising(exc), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["message"], msg)


class TestCapReachedHandler(unittest.TestCase):
    def test_maps_to_409(self) -> None:
        from api.services.interview_service import CapReached

        client = TestClient(_app_raising(CapReached()), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 409)

    def test_error_code(self) -> None:
        from api.services.interview_service import CapReached

        client = TestClient(_app_raising(CapReached()), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "cap_reached")


class TestSessionExpiredHandler(unittest.TestCase):
    def test_maps_to_410(self) -> None:
        from api.services.interview_service import SessionExpired

        client = TestClient(_app_raising(SessionExpired()), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 410)

    def test_error_code(self) -> None:
        from api.services.interview_service import SessionExpired

        client = TestClient(_app_raising(SessionExpired()), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "session_expired")


class TestSessionNotFoundHandler(unittest.TestCase):
    def test_maps_to_404(self) -> None:
        from api.services.interview_service import SessionNotFound

        client = TestClient(_app_raising(SessionNotFound()), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 404)

    def test_error_code(self) -> None:
        from api.services.interview_service import SessionNotFound

        client = TestClient(_app_raising(SessionNotFound()), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "session_not_found")


class TestProofCardIneligibleHandler(unittest.TestCase):
    def test_maps_to_403(self) -> None:
        from api.services.proofcard_service import ProofCardIneligibleError

        client = TestClient(_app_raising(ProofCardIneligibleError()), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 403)

    def test_error_code(self) -> None:
        from api.services.proofcard_service import ProofCardIneligibleError

        client = TestClient(_app_raising(ProofCardIneligibleError()), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "proof_card_ineligible")


class TestProofCardConsentHandler(unittest.TestCase):
    def test_maps_to_422(self) -> None:
        from api.services.proofcard_service import ProofCardConsentError

        client = TestClient(_app_raising(ProofCardConsentError()), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 422)

    def test_error_code(self) -> None:
        from api.services.proofcard_service import ProofCardConsentError

        client = TestClient(_app_raising(ProofCardConsentError()), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "proof_card_consent_required")


class TestNoSpeechHandler(unittest.TestCase):
    def test_maps_to_422(self) -> None:
        from api.ai.errors import NoSpeechError

        client = TestClient(_app_raising(NoSpeechError()), raise_server_exceptions=False)
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 422)

    def test_error_code(self) -> None:
        from api.ai.errors import NoSpeechError

        client = TestClient(_app_raising(NoSpeechError()), raise_server_exceptions=False)
        body = client.get("/_test/raise").json()
        self.assertEqual(body["error"]["code"], "no_speech_detected")


class TestGenericExceptionHandler(unittest.TestCase):
    def test_unhandled_exception_maps_to_500(self) -> None:
        client = TestClient(
            _app_raising(RuntimeError("boom")), raise_server_exceptions=False
        )
        resp = client.get("/_test/raise")
        self.assertEqual(resp.status_code, 500)

    def test_does_not_leak_internals(self) -> None:
        client = TestClient(
            _app_raising(RuntimeError("secret_stack_trace")), raise_server_exceptions=False
        )
        body = client.get("/_test/raise").json()
        self.assertNotIn("secret_stack_trace", str(body))
        self.assertEqual(body["error"]["code"], "internal_error")

    def test_error_envelope_shape(self) -> None:
        client = TestClient(
            _app_raising(ValueError("oops")), raise_server_exceptions=False
        )
        body = client.get("/_test/raise").json()
        self.assertIn("error", body)
        self.assertIn("code", body["error"])
        self.assertIn("message", body["error"])


# ===========================================================================
# CORS tests
# ===========================================================================


class TestCORS(unittest.TestCase):
    """CORS middleware delivers the correct headers for the configured origin."""

    def setUp(self) -> None:
        # Isolate env so WEB_ORIGIN is known for the test.
        self._orig_env = os.environ.copy()
        os.environ["WEB_ORIGIN"] = "http://localhost:3000"
        self.client = TestClient(create_app())

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._orig_env)

    def test_preflight_returns_cors_header(self) -> None:
        resp = self.client.options(
            "/api/health",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        # Either 200 or 204 is correct for a preflight.
        self.assertIn(resp.status_code, (200, 204))
        self.assertIn(
            "access-control-allow-origin",
            {k.lower() for k in resp.headers},
        )

    def test_simple_get_carries_cors_header(self) -> None:
        resp = self.client.get(
            "/api/health",
            headers={"Origin": "http://localhost:3000"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(
            "access-control-allow-origin",
            {k.lower() for k in resp.headers},
        )


# ===========================================================================
# Auth dependency tests
# ===========================================================================


class TestGetCurrentUserDependency(unittest.TestCase):
    """get_current_user is overridable and returns 401 when no token is given."""

    def _app_with_protected(self) -> FastAPI:
        return _app_with_protected_route()

    def test_dependency_override_injects_user_id(self) -> None:
        """When dependency_overrides injects a user id, the route sees it."""
        fake_user = "user-uuid-1234"
        app = self._app_with_protected()
        app.dependency_overrides[get_current_user] = lambda: fake_user
        client = TestClient(app)
        resp = client.get("/_test/me")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"user_id": fake_user})

    def test_no_token_returns_401(self) -> None:
        """A request without an Authorization header must yield 401."""
        app = self._app_with_protected()
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/_test/me")
        self.assertEqual(resp.status_code, 401)

    def test_malformed_header_returns_401(self) -> None:
        """A non-Bearer token prefix yields 401."""
        app = self._app_with_protected()
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/_test/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
        self.assertEqual(resp.status_code, 401)

    def test_bearer_prefix_case_insensitive(self) -> None:
        """'bearer ' (lowercase) is accepted as a valid prefix before the token."""
        # We inject an HS256 secret and a valid JWT so the full path runs.
        import jwt as _jwt

        secret = "test-secret"
        token = _jwt.encode({"sub": "user-abc", "aud": "authenticated"}, secret, algorithm="HS256")

        orig = os.environ.copy()
        os.environ["SUPABASE_JWT_SECRET"] = secret
        try:
            app = self._app_with_protected()
            client = TestClient(app, raise_server_exceptions=False)
            resp = client.get("/_test/me", headers={"Authorization": f"bearer {token}"})
            # Should succeed with the injected sub.
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["user_id"], "user-abc")
        finally:
            os.environ.clear()
            os.environ.update(orig)

    def test_valid_hs256_token_resolves_sub(self) -> None:
        """A valid HS256 token with SUPABASE_JWT_SECRET set returns the sub."""
        import jwt as _jwt

        secret = "supersecret"
        sub = "uuid-of-user"
        token = _jwt.encode({"sub": sub, "aud": "authenticated"}, secret, algorithm="HS256")

        orig = os.environ.copy()
        os.environ["SUPABASE_JWT_SECRET"] = secret
        try:
            app = self._app_with_protected()
            client = TestClient(app)
            resp = client.get("/_test/me", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["user_id"], sub)
        finally:
            os.environ.clear()
            os.environ.update(orig)

    def test_invalid_hs256_token_returns_401(self) -> None:
        """A tampered token fails local HS256 verification → 401."""
        orig = os.environ.copy()
        os.environ["SUPABASE_JWT_SECRET"] = "supersecret"
        try:
            app = self._app_with_protected()
            client = TestClient(app, raise_server_exceptions=False)
            resp = client.get(
                "/_test/me",
                headers={"Authorization": "Bearer notavalidjwt"},
            )
            self.assertEqual(resp.status_code, 401)
        finally:
            os.environ.clear()
            os.environ.update(orig)


if __name__ == "__main__":
    unittest.main()
