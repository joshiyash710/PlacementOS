"""Tests for the coaching route — POST /api/interviews/{id}/coach (spec §11.9).

Covers:
  1. Happy path — generates + returns {introduction, coaching:[...]}.
  2. Idempotent — an existing sheet is returned WITHOUT a new LLM call (FR-G1,
     free-tier friendly).
  3. Wrong-user → 403.
  4. Private shape — response carries no odds/probability field (Rule 4, FR-G3).

Strategy (same as the other route tests): FastAPI TestClient, get_current_user
overridden, DB/service calls patched. No real network/DB.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.ai.schemas.coach import CoachItem, CoachingSheet
from api.deps import get_current_user
from api.main import create_app
from api.routes.interviews import _403

USER_A = "user-a-uuid-0000-0000-000000000001"

SHEET = CoachingSheet(
    introduction="I'm a final-year student who built a RAG service.",
    coaching=[
        CoachItem(
            question="How does retrieval work?",
            model_answer_covers=["chunking", "embeddings"],
            improvements=["name the vector store"],
            practice="Explain retrieval in 60 seconds.",
        )
    ],
)


def _client(user_id: str = USER_A) -> TestClient:
    # create_app() already includes the interviews router (and thus /coach).
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user_id
    return TestClient(app, raise_server_exceptions=False)


class TestCoachRoute(unittest.TestCase):
    @patch("api.routes.interviews._load_coach_dossier", return_value="dossier")
    @patch("api.routes.interviews._load_coach_qa_pairs", return_value=[("q", "a")])
    @patch("api.services.coach_service.generate_coaching", return_value=SHEET)
    @patch("api.services.coach_service.get_coaching_sheet", return_value=None)
    @patch("api.routes.interviews._get_session_row", return_value={"id": "s1"})
    def test_happy_path_generates_sheet(
        self, _row, _get, gen, _qa, _dossier
    ):
        resp = _client().post("/api/interviews/s1/coach")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["introduction"], SHEET.introduction)
        self.assertEqual(len(body["coaching"]), 1)
        self.assertEqual(body["coaching"][0]["question"], "How does retrieval work?")
        gen.assert_called_once()

    @patch("api.services.coach_service.generate_coaching")
    @patch("api.services.coach_service.get_coaching_sheet", return_value=SHEET)
    @patch("api.routes.interviews._get_session_row", return_value={"id": "s1"})
    def test_idempotent_returns_existing_without_llm(self, _row, _get, gen):
        resp = _client().post("/api/interviews/s1/coach")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["introduction"], SHEET.introduction)
        gen.assert_not_called()  # no new LLM call

    @patch("api.routes.interviews._get_session_row", side_effect=_403())
    def test_wrong_user_403(self, _row):
        resp = _client().post("/api/interviews/s1/coach")
        self.assertEqual(resp.status_code, 403)

    @patch("api.routes.interviews._load_coach_dossier", return_value="")
    @patch("api.routes.interviews._load_coach_qa_pairs", return_value=[("q", "a")])
    @patch("api.services.coach_service.generate_coaching", return_value=SHEET)
    @patch("api.services.coach_service.get_coaching_sheet", return_value=None)
    @patch("api.routes.interviews._get_session_row", return_value={"id": "s1"})
    def test_response_has_no_odds_field(self, _row, _get, _gen, _qa, _dossier):
        body = _client().post("/api/interviews/s1/coach").json()
        self.assertEqual(set(body.keys()), {"introduction", "coaching"})
        for item in body["coaching"]:
            self.assertNotIn("hiring_probability", item)
            self.assertNotIn("odds", item)


if __name__ == "__main__":
    unittest.main()
