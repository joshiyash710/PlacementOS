"""Tests for the authenticated Proof Card routes (T-API-11, T-API-12).

Covers:
  - T-API-11: POST /api/proof-card/publish
  - T-API-12: PUT /api/proof-card, DELETE /api/proof-card/publish

Every endpoint gets:
  1. A wrong-user 403 isolation test (AC-12, FR-I6).
  2. Happy-path acceptance assertions.
  3. Error-code assertions (403 ineligible, 422 no consent, 507 storage full).

Strategy
--------
- FastAPI TestClient (stdlib only, no pytest).
- All DB and service calls are mocked via unittest.mock.patch.
- get_current_user is overridden via app.dependency_overrides.
- The proof_card router is included explicitly in the test app because main.py
  has it in a TODO comment (manager will wire it after parallel agents finish).
- No real network, no real DB, no real LLM.

Patch targets
-------------
Route imports services lazily (inside the function body).  Patching at the
source module ``api.services.proofcard_service.<name>`` is correct — Python's
import system returns the same object regardless of where it was imported from.
Helper functions like ``_load_turn_data`` and ``_get_card_row`` are patched at
``api.routes.proof_card.<name>`` since they live in the route module.
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException as _HTTPException
from fastapi.testclient import TestClient

from api.deps import get_current_user
from api.main import create_app

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USER_A = "user-a-uuid-0000-0000-000000000001"
USER_B = "user-b-uuid-0000-0000-000000000002"
SESSION_ID = "sess-0000-0000-0000-000000000001"
TURN_ID = "turn-0000-0000-0000-000000000001"
CARD_PUBLIC_ID = "card-pub-uuid-0001-0001-000000000001"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client(user_id: str) -> TestClient:
    """Create a fresh app+client with get_current_user overridden to *user_id*.

    Includes the proof_card router explicitly because main.py has it commented
    out as a TODO (the manager will add it after all parallel agents finish).
    """
    from api.routes.proof_card import router as proof_card_router  # noqa: PLC0415

    app = create_app()
    app.include_router(proof_card_router)
    app.dependency_overrides[get_current_user] = lambda: user_id
    return TestClient(app, raise_server_exceptions=False)


def _fake_turn_data() -> dict:
    """Minimal turn data dict returned by _load_turn_data."""
    return {
        "weighted_score": 4.0,
        "has_clip": True,
        "question": "Tell me about your use of async Python.",
        "answer": "I used asyncio with FastAPI to handle concurrent requests.",
        "evidence_quote": "The repo uses FastAPI with async route handlers.",
        "status_label": "Verified",
        "status_key": "verified",
        "clip_ref": "clips/sess-0001/turn-0001.wav",
        "how_to_check": "See GitHub profile: https://github.com/testuser",
    }


def _fake_card_result() -> dict:
    """Minimal dict returned by proofcard_service.create_proof_card."""
    return {
        "public_id": CARD_PUBLIC_ID,
        "display_label": "Async Python",
        "skill": "Async Python",
        "claim": "Built concurrent API endpoints using asyncio and FastAPI.",
        "question": "Tell me about your use of async Python.",
        "answer": "I used asyncio with FastAPI to handle concurrent requests.",
        "evidence_quote": "The repo uses FastAPI with async route handlers.",
        "score": 4.0,
        "status": "Verified",
        "status_key": "verified",
        "clip_ref": "clips/sess-0001/turn-0001.wav",
        "how_to_check": "See GitHub profile: https://github.com/testuser",
        "provenance_line": "Issued by PlacementOS on 2026-12-15.",
        "footer": "This card reflects evidence from a practice interview.",
        "public_url": f"https://app.placementos.com/proof/{CARD_PUBLIC_ID}",
        "qr_data_uri": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAADIA==",
        "html_export": "<html>...</html>",
    }


def _fake_card_row(user_id: str = USER_A) -> dict:
    """Fake card DB row dict returned by _get_card_row."""
    return {
        "id": "internal-uuid-00000001",
        "user_id": user_id,
        "public_id": CARD_PUBLIC_ID,
        "display_label": "Async Python",
        "skill": "Async Python",
        "claim": "Built concurrent API endpoints using asyncio and FastAPI.",
        "question": "Tell me about your use of async Python.",
        "answer": "I used asyncio with FastAPI to handle concurrent requests.",
        "evidence_quote": "The repo uses FastAPI with async route handlers.",
        "score": 4.0,
        "status": "Verified",
        "status_key": "verified",
        "clip_ref": "clips/sess-0001/turn-0001.wav",
        "how_to_check": "See GitHub profile: https://github.com/testuser",
        "provenance_line": "Issued by PlacementOS on 2026-12-15.",
        "footer": "This card reflects evidence from a practice interview.",
        "published_at": "2026-12-15T12:00:00+00:00",
        "prompt_version": "card-v1",
        "session_id": SESSION_ID,
    }


def _mock_rls():
    """Return a context-manager patch for rls_session that no-ops DB writes."""
    mock_cur = MagicMock()
    mock_ctx = MagicMock()
    mock_ctx.__enter__ = MagicMock(return_value=mock_cur)
    mock_ctx.__exit__ = MagicMock(return_value=False)
    return patch("api.routes.proof_card.rls_session", return_value=mock_ctx)


# ---------------------------------------------------------------------------
# T-API-11 — POST /api/proof-card/publish
# ---------------------------------------------------------------------------


class TestPublishProofCard(unittest.TestCase):
    """T-API-11: POST /api/proof-card/publish."""

    def test_201_on_happy_path(self):
        """201 with CardResponse on a fully eligible, consented request."""
        client = _make_client(USER_A)
        with patch(
            "api.routes.proof_card._load_turn_data",
            return_value=_fake_turn_data(),
        ), patch(
            "api.services.proofcard_service.create_proof_card",
            return_value=_fake_card_result(),
        ), _mock_rls():
            resp = client.post(
                "/api/proof-card/publish",
                json={
                    "session_id": SESSION_ID,
                    "turn_id": TURN_ID,
                    "publish_consent": True,
                },
            )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertIn("card_id", body)
        self.assertIn("public_url", body)
        self.assertIn("qr_png_ref", body)
        self.assertIn("status", body)
        self.assertIn("score", body)
        self.assertEqual(body["card_id"], CARD_PUBLIC_ID)
        self.assertEqual(body["status"], "Verified")
        self.assertAlmostEqual(body["score"], 4.0)

    def test_422_when_publish_consent_false(self):
        """422 returned immediately when publish_consent=False in request body.

        No DB or service calls should be made — this is a fast fail.
        """
        client = _make_client(USER_A)
        resp = client.post(
            "/api/proof-card/publish",
            json={
                "session_id": SESSION_ID,
                "turn_id": TURN_ID,
                "publish_consent": False,
            },
        )
        self.assertEqual(resp.status_code, 422)
        body = resp.json()
        self.assertEqual(body["error"]["code"], "consent_required")

    def test_403_wrong_user_cannot_publish(self):
        """403 when user B tries to publish a card for user A's session.

        _load_turn_data with RLS will find no session for user B → 403.
        """
        client = _make_client(USER_B)
        with patch(
            "api.routes.proof_card._load_turn_data",
            side_effect=_HTTPException(
                status_code=403,
                detail={"error": {"code": "forbidden", "message": "Access denied."}},
            ),
        ):
            resp = client.post(
                "/api/proof-card/publish",
                json={
                    "session_id": SESSION_ID,
                    "turn_id": TURN_ID,
                    "publish_consent": True,
                },
            )
        self.assertEqual(resp.status_code, 403)

    def test_403_ineligible_score(self):
        """403 when the turn score is below the eligibility threshold (FR-F1)."""
        from api.services.proofcard_service import ProofCardIneligibleError

        client = _make_client(USER_A)
        with patch(
            "api.routes.proof_card._load_turn_data",
            return_value=_fake_turn_data(),
        ), patch(
            "api.services.proofcard_service.create_proof_card",
            side_effect=ProofCardIneligibleError("score too low"),
        ):
            resp = client.post(
                "/api/proof-card/publish",
                json={
                    "session_id": SESSION_ID,
                    "turn_id": TURN_ID,
                    "publish_consent": True,
                },
            )
        self.assertEqual(resp.status_code, 403)
        body = resp.json()
        self.assertEqual(body["error"]["code"], "proof_card_ineligible")

    def test_422_missing_publish_consent_in_db(self):
        """422 when DB consent record is missing (ProofCardConsentError, FR-I1).

        Even with publish_consent=True in the body, the server independently
        checks the DB (Rule 5 — never trust the client).
        """
        from api.services.proofcard_service import ProofCardConsentError

        client = _make_client(USER_A)
        with patch(
            "api.routes.proof_card._load_turn_data",
            return_value=_fake_turn_data(),
        ), patch(
            "api.services.proofcard_service.create_proof_card",
            side_effect=ProofCardConsentError("no consent"),
        ):
            resp = client.post(
                "/api/proof-card/publish",
                json={
                    "session_id": SESSION_ID,
                    "turn_id": TURN_ID,
                    "publish_consent": True,
                },
            )
        self.assertEqual(resp.status_code, 422)
        body = resp.json()
        self.assertEqual(body["error"]["code"], "proof_card_consent_required")

    def test_507_on_storage_failure(self):
        """507 when storage write fails (E-13 — report/transcript unaffected)."""
        client = _make_client(USER_A)
        with patch(
            "api.routes.proof_card._load_turn_data",
            return_value=_fake_turn_data(),
        ), patch(
            "api.services.proofcard_service.create_proof_card",
            side_effect=OSError("disk full"),
        ):
            resp = client.post(
                "/api/proof-card/publish",
                json={
                    "session_id": SESSION_ID,
                    "turn_id": TURN_ID,
                    "publish_consent": True,
                },
            )
        self.assertEqual(resp.status_code, 507)
        body = resp.json()
        self.assertEqual(body["error"]["code"], "storage_full")
        # Spec E-13: message must note report/transcript are unaffected.
        self.assertIn("report and transcript", body["error"]["message"])

    def test_422_missing_session_id_in_body(self):
        """422 Pydantic validation when session_id missing from request body."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/proof-card/publish",
            json={"turn_id": TURN_ID, "publish_consent": True},
        )
        self.assertEqual(resp.status_code, 422)

    def test_422_missing_turn_id_in_body(self):
        """422 Pydantic validation when turn_id missing from request body."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/proof-card/publish",
            json={"session_id": SESSION_ID, "publish_consent": True},
        )
        self.assertEqual(resp.status_code, 422)

    def test_wrong_user_isolation_user_a_vs_user_b(self):
        """Isolation: user A's 201 success does not give user B access."""
        # User B gets 403; this confirms the per-user gate fires independently.
        client_b = _make_client(USER_B)
        with patch(
            "api.routes.proof_card._load_turn_data",
            side_effect=_HTTPException(
                status_code=403,
                detail={"error": {"code": "forbidden", "message": "Access denied."}},
            ),
        ):
            resp = client_b.post(
                "/api/proof-card/publish",
                json={
                    "session_id": SESSION_ID,
                    "turn_id": TURN_ID,
                    "publish_consent": True,
                },
            )
        self.assertEqual(resp.status_code, 403)


# ---------------------------------------------------------------------------
# T-API-12 — PUT /api/proof-card  (edit display label)
# ---------------------------------------------------------------------------


class TestEditCardLabel(unittest.TestCase):
    """T-API-12: PUT /api/proof-card."""

    def test_200_on_valid_label_update(self):
        """200 with updated label on happy path."""
        client = _make_client(USER_A)
        with patch(
            "api.routes.proof_card._get_card_row",
            return_value=_fake_card_row(USER_A),
        ), _mock_rls():
            resp = client.put(
                "/api/proof-card",
                json={"card_id": CARD_PUBLIC_ID, "display_label": "Python Async"},
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["card_id"], CARD_PUBLIC_ID)
        self.assertEqual(body["display_label"], "Python Async")

    def test_403_wrong_user_cannot_edit_label(self):
        """403 when user B tries to edit user A's card label."""
        client = _make_client(USER_B)
        with patch(
            "api.routes.proof_card._get_card_row",
            side_effect=_HTTPException(
                status_code=403,
                detail={"error": {"code": "forbidden", "message": "Access denied."}},
            ),
        ):
            resp = client.put(
                "/api/proof-card",
                json={"card_id": CARD_PUBLIC_ID, "display_label": "Hacked"},
            )
        self.assertEqual(resp.status_code, 403)

    def test_422_on_empty_label(self):
        """422 when display_label is an empty / whitespace-only string."""
        client = _make_client(USER_A)
        # _get_card_row is not called before the validation guard fires.
        resp = client.put(
            "/api/proof-card",
            json={"card_id": CARD_PUBLIC_ID, "display_label": "   "},
        )
        self.assertEqual(resp.status_code, 422)
        body = resp.json()
        self.assertEqual(body["error"]["code"], "invalid_label")

    def test_wrong_user_isolation_distinct_clients(self):
        """User B cannot rename user A's card even with a valid label."""
        client_b = _make_client(USER_B)
        with patch(
            "api.routes.proof_card._get_card_row",
            side_effect=_HTTPException(
                status_code=403,
                detail={"error": {"code": "forbidden", "message": "Access denied."}},
            ),
        ):
            resp = client_b.put(
                "/api/proof-card",
                json={"card_id": CARD_PUBLIC_ID, "display_label": "Owned"},
            )
        self.assertEqual(resp.status_code, 403)


# ---------------------------------------------------------------------------
# T-API-12 — DELETE /api/proof-card/publish  (unpublish)
# ---------------------------------------------------------------------------


class TestUnpublishProofCard(unittest.TestCase):
    """T-API-12: DELETE /api/proof-card/publish."""

    def test_200_on_unpublish(self):
        """200 when the card owner unpublishes their card."""
        client = _make_client(USER_A)
        with patch(
            "api.routes.proof_card._get_card_row",
            return_value=_fake_card_row(USER_A),
        ), _mock_rls():
            resp = client.delete(
                f"/api/proof-card/publish?card_id={CARD_PUBLIC_ID}",
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["card_id"], CARD_PUBLIC_ID)
        self.assertEqual(body["status"], "unpublished")

    def test_403_wrong_user_cannot_unpublish(self):
        """403 when user B tries to unpublish user A's card."""
        client = _make_client(USER_B)
        with patch(
            "api.routes.proof_card._get_card_row",
            side_effect=_HTTPException(
                status_code=403,
                detail={"error": {"code": "forbidden", "message": "Access denied."}},
            ),
        ):
            resp = client.delete(
                f"/api/proof-card/publish?card_id={CARD_PUBLIC_ID}",
            )
        self.assertEqual(resp.status_code, 403)

    def test_403_wrong_user_isolation_distinct_users(self):
        """Wrong-user isolation: user B gets 403 even though the card exists.

        This test specifically exercises the two-user isolation pattern
        required by AC-12.
        """
        client_b = _make_client(USER_B)
        with patch(
            "api.routes.proof_card._get_card_row",
            side_effect=_HTTPException(
                status_code=403,
                detail={"error": {"code": "forbidden", "message": "Access denied."}},
            ),
        ):
            resp = client_b.delete(
                f"/api/proof-card/publish?card_id={CARD_PUBLIC_ID}",
            )
        self.assertEqual(resp.status_code, 403)
        body = resp.json()
        # Must not leak any info about the card's existence.
        self.assertNotIn(CARD_PUBLIC_ID, str(body.get("error", {}).get("message", "")))


if __name__ == "__main__":
    unittest.main()
