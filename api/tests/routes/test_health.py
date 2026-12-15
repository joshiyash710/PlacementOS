"""Tests for GET /api/health (T-INT-2).

Asserts the endpoint is reachable without auth, returns 200, and body is
exactly ``{"status": "ok"}``.
"""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from api.main import create_app


class TestHealthEndpoint(unittest.TestCase):
    """GET /api/health contract tests."""

    def setUp(self) -> None:
        self.client = TestClient(create_app())

    def test_returns_200(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)

    def test_body_is_status_ok(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.json(), {"status": "ok"})

    def test_no_auth_header_required(self) -> None:
        """Health must respond without an Authorization header."""
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)

    def test_content_type_is_json(self) -> None:
        response = self.client.get("/api/health")
        self.assertIn("application/json", response.headers.get("content-type", ""))


if __name__ == "__main__":
    unittest.main()
