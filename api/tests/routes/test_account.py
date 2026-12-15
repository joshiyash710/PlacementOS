"""Tests for account routes (T-API-15, T-API-16).

Coverage:
  - T-API-15 GET /api/export: 200 ZIP caller-scoped, no secrets in ZIP, 401 no-auth.
  - T-API-16 DELETE /api/account: 202 completion signal, deletion_service called
    with caller user_id only, 401 no-auth.

Strategy
--------
- FastAPI TestClient (stdlib-only, no pytest).
- export_service and deletion_service mocked at the route module boundary.
- get_current_user overridden via app.dependency_overrides.
- No real DB, network, or storage calls.
"""
from __future__ import annotations

import io
import unittest
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.deps import get_current_user
from api.main import create_app
from api.services.deletion_service import DeletionResult

USER_A = "user-a-uuid-0000-0000-000000000001"
USER_B = "user-b-uuid-0000-0000-000000000002"

_SECRETS = [
    "GROQ_API_KEY", "GEMINI_API_KEY", "GITHUB_TOKEN",
    "SUPABASE_SERVICE_KEY", "SUPABASE_JWT_SECRET", "DATABASE_URL",
]

def _make_client(user_id: str) -> TestClient:
    from api.routes.account import router as account_router
    app = create_app()
    app.include_router(account_router)
    app.dependency_overrides[get_current_user] = lambda: user_id
    return TestClient(app, raise_server_exceptions=False)


def _make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _ok_deletion_result(user_id: str) -> DeletionResult:
    result = DeletionResult(user_id=user_id)
    result.rows_deleted = {
        "interview_turn_version": 0, "answer_score": 2,
        "proof_card": 1, "interview_turn": 4, "coaching_sheet": 1,
        "ai_run": 3, "interview_plan": 1, "interview_scan": 1,
        "consent_grant": 2, "interview_session": 1,
    }
    result.storage_prefixes_cleared = [f"users/{user_id}"]
    result.storage_deletion_attempted = True
    return result

class TestExportRoute(unittest.TestCase):
    """T-API-15: GET /api/export."""

    @patch("api.routes.account.export_user_data")
    def test_200_returns_zip_for_caller(self, mock_export):
        """200 with application/zip content-type on happy path."""
        zip_bytes = _make_zip({"interview_session.jsonl": '{}'})
        mock_export.return_value = zip_bytes
        client = _make_client(USER_A)
        resp = client.get("/api/export")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("application/zip", resp.headers.get("content-type", ""))
        self.assertEqual(resp.content, zip_bytes)

    @patch("api.routes.account.export_user_data")
    def test_export_called_with_caller_user_id_only(self, mock_export):
        """export_user_data is called with ONLY the JWT-authenticated user_id."""
        mock_export.return_value = _make_zip({"README.txt": "export"})
        client = _make_client(USER_A)
        client.get("/api/export")
        mock_export.assert_called_once_with(USER_A)

    @patch("api.routes.account.export_user_data")
    def test_export_user_b_scoped_to_user_b(self, mock_export):
        """User B calling /api/export receives a ZIP scoped to User B only."""
        zip_b = _make_zip({"interview_session.jsonl": '{}'})
        mock_export.return_value = zip_b
        client_b = _make_client(USER_B)
        resp = client_b.get("/api/export")
        self.assertEqual(resp.status_code, 200)
        mock_export.assert_called_once_with(USER_B)

    @patch("api.routes.account.export_user_data")
    def test_no_secrets_in_zip_bytes(self, mock_export):
        """ZIP bytes must not contain any secret/key string pattern."""
        entries = {
            "interview_session.jsonl": '{}',
            "consent_grant.jsonl": '{}',
            "README.txt": "No API keys or secrets are included in this archive.",
        }
        zip_bytes = _make_zip(entries)
        mock_export.return_value = zip_bytes
        client = _make_client(USER_A)
        resp = client.get("/api/export")
        self.assertEqual(resp.status_code, 200)
        zip_text = resp.content.decode("latin-1")
        for secret_pattern in _SECRETS:
            self.assertNotIn(
                secret_pattern, zip_text,
                msg=f"Secret pattern {secret_pattern!r} found in export ZIP",
            )

    def test_401_no_auth_header(self):
        """401 when Authorization header is absent."""
        from api.routes.account import router as account_router
        app = create_app()
        app.include_router(account_router)
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/api/export")
        self.assertEqual(resp.status_code, 401)

    def test_401_bad_token(self):
        """401 when bearer token is invalid."""
        from api.routes.account import router as account_router
        app = create_app()
        app.include_router(account_router)
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/api/export", headers={"Authorization": "Bearer notavalidtoken"})
        self.assertEqual(resp.status_code, 401)

    @patch("api.routes.account.export_user_data")
    def test_content_disposition_header_present(self, mock_export):
        """Response includes Content-Disposition: attachment; filename=export.zip."""
        mock_export.return_value = _make_zip({"README.txt": "ok"})
        client = _make_client(USER_A)
        resp = client.get("/api/export")
        cd = resp.headers.get("content-disposition", "")
        self.assertIn("attachment", cd)
        self.assertIn("export.zip", cd)


class TestDeleteAccountRoute(unittest.TestCase):
    """T-API-16: DELETE /api/account."""

    @patch("api.routes.account.delete_account")
    def test_202_on_successful_deletion(self, mock_delete):
        """202 returned with DeletionResponse on happy path."""
        mock_delete.return_value = _ok_deletion_result(USER_A)
        client = _make_client(USER_A)
        resp = client.delete("/api/account")
        self.assertEqual(resp.status_code, 202)
        body = resp.json()
        self.assertEqual(body["status"], "deleted")
        self.assertIn("rows_deleted", body)
        self.assertIn("storage_attempted", body)
        self.assertIn("errors", body)
        self.assertEqual(body["errors"], [])
        self.assertTrue(body["storage_attempted"])

    @patch("api.routes.account.delete_account")
    def test_delete_called_with_caller_user_id_only(self, mock_delete):
        """delete_account is called with ONLY the JWT-authenticated user_id.

        Privacy critical: the route never accepts a user_id from the request
        body or URL.  A client cannot trigger deletion of another user account.
        """
        mock_delete.return_value = _ok_deletion_result(USER_A)
        client = _make_client(USER_A)
        client.delete("/api/account")
        mock_delete.assert_called_once_with(USER_A)

    @patch("api.routes.account.delete_account")
    def test_user_b_delete_scoped_to_user_b(self, mock_delete):
        """User B delete scoped to User B; USER_A not passed to service."""
        mock_delete.return_value = _ok_deletion_result(USER_B)
        client_b = _make_client(USER_B)
        client_b.delete("/api/account")
        mock_delete.assert_called_once_with(USER_B)

    @patch("api.routes.account.delete_account")
    def test_partial_status_when_errors(self, mock_delete):
        """status=partial when deletion_service records non-fatal errors."""
        result = _ok_deletion_result(USER_A)
        result.errors.append("storage deletion failed: timeout")
        mock_delete.return_value = result
        client = _make_client(USER_A)
        resp = client.delete("/api/account")
        self.assertEqual(resp.status_code, 202)
        body = resp.json()
        self.assertEqual(body["status"], "partial")
        self.assertEqual(len(body["errors"]), 1)

    @patch("api.routes.account.delete_account")
    def test_rows_deleted_map_in_response(self, mock_delete):
        """rows_deleted contains per-table counts."""
        mock_delete.return_value = _ok_deletion_result(USER_A)
        client = _make_client(USER_A)
        resp = client.delete("/api/account")
        body = resp.json()
        rows = body["rows_deleted"]
        self.assertIn("interview_session", rows)
        self.assertIn("proof_card", rows)
        self.assertIn("consent_grant", rows)

    def test_401_no_auth_header(self):
        """401 when Authorization header is absent."""
        from api.routes.account import router as account_router
        app = create_app()
        app.include_router(account_router)
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.delete("/api/account")
        self.assertEqual(resp.status_code, 401)

    def test_401_bad_token(self):
        """401 when bearer token is invalid."""
        from api.routes.account import router as account_router
        app = create_app()
        app.include_router(account_router)
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.delete("/api/account", headers={"Authorization": "Bearer bad"})
        self.assertEqual(resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
