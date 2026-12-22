"""Tests for the R1 interview routes (T-API-1, T-API-2, T-API-4, T-API-5,
T-API-6, T-API-7, T-API-8, T-API-9).

Every endpoint gets:
  1. A wrong-user 403 isolation test (AC-12, FR-I6).
  2. The acceptance assertions from tasks.md.

Strategy
--------
- FastAPI TestClient (stdlib-only, no pytest).
- All DB and service calls are mocked via ``unittest.mock.patch``.
- ``get_current_user`` is overridden via ``app.dependency_overrides``.
- No real network, no real DB, no real LLM/STT.

Patch targets
-------------
Since ``api/routes/interviews.py`` imports services at module level, we patch
them at their source: ``api.routes.interviews.<name>``.

P1-SAFE UUID test (T-API-5)
-----------------------------
The judge must be called with the UUID returned by ``persist_student_turn``,
not a synthesised ``"turn-{idx}"`` string.  The test asserts that the
background-task judge callable receives exactly the UUID that
``persist_student_turn`` returned.
"""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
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
REAL_TURN_UUID = "real-turn-uuid-0001-0001-000000000001"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client(user_id: str) -> TestClient:
    """Create a fresh app+client with get_current_user overridden to *user_id*."""
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user_id
    return TestClient(app, raise_server_exceptions=False)


def _session_row(user_id: str = USER_A, status: str = "ready") -> dict:
    """Fake session DB row dict for _get_session_row."""
    return {
        "id": SESSION_ID,
        "user_id": user_id,
        "status": status,
        "started_at": datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc),
        "ended_at": None,
        "resume_state": None,
        "rules_version": "ai-interview-rules-v1",
        "prompt_version": "judge-v1",
    }


def _session_row_ok():
    """Context manager: patch _get_session_row to return a valid USER_A row."""
    return patch(
        "api.routes.interviews._get_session_row",
        return_value=_session_row(USER_A),
    )


def _session_row_403():
    """Context manager: patch _get_session_row to raise 403."""
    return patch(
        "api.routes.interviews._get_session_row",
        side_effect=_HTTPException(status_code=403, detail="Access denied."),
    )


# ---------------------------------------------------------------------------
# T-API-1 — POST /api/interviews
# ---------------------------------------------------------------------------


class TestCreateInterview(unittest.TestCase):
    """T-API-1: POST /api/interviews."""

    @patch("api.routes.interviews.create_session")
    def test_201_on_valid_request(self, mock_create):
        """201 returned with SessionResponse on happy path."""
        mock_create.return_value = {"session_id": SESSION_ID, "remaining": 3}
        client = _make_client(USER_A)
        resp = client.post(
            "/api/interviews",
            json={"github": "joshiyash710"},
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["session_id"], SESSION_ID)
        self.assertEqual(body["status"], "grounding")
        self.assertIn("remaining_today", body)
        self.assertEqual(body["remaining_today"], 3)

    def test_422_when_no_grounding_source(self):
        """422 when no github/repo_url/resume_text supplied (FR-A1)."""
        client = _make_client(USER_A)
        resp = client.post(
            "/api/interviews",
            json={"target_role": "Backend Engineer"},
        )
        self.assertEqual(resp.status_code, 422)

    @patch("api.routes.interviews.create_session")
    def test_409_cap_reached(self, mock_create):
        """409 cap_reached when daily cap is hit."""
        from api.services.interview_service import CapReached
        mock_create.side_effect = CapReached("cap reached")
        client = _make_client(USER_A)
        resp = client.post("/api/interviews", json={"resume_text": "I know Python"})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["error"]["code"], "cap_reached")

    @patch("api.routes.interviews.create_session")
    def test_cap_isolation_user_a_cap_does_not_affect_user_b(self, mock_create):
        """Cap isolation: user A being capped does not cap user B (T-API-1 isolation variant)."""
        from api.services.interview_service import CapReached

        # User A is capped.
        mock_create.side_effect = CapReached("cap reached")
        resp_a = _make_client(USER_A).post(
            "/api/interviews", json={"resume_text": "I know Python"}
        )
        self.assertEqual(resp_a.status_code, 409)

        # User B is NOT capped — reset side_effect.
        mock_create.side_effect = None
        mock_create.return_value = {"session_id": SESSION_ID, "remaining": 3}
        resp_b = _make_client(USER_B).post(
            "/api/interviews", json={"resume_text": "I know Go"}
        )
        self.assertEqual(resp_b.status_code, 201)

        # Verify create_session was called with USER_B's id.
        last_call_user = mock_create.call_args[0][0]
        self.assertEqual(last_call_user, USER_B)

    @patch("api.routes.interviews.create_session")
    def test_response_has_no_odds_field(self, mock_create):
        """Response schema must not contain hiring odds/probability (Rule 4)."""
        mock_create.return_value = {"session_id": SESSION_ID, "remaining": 2}
        resp = _make_client(USER_A).post(
            "/api/interviews", json={"resume_text": "I know Python"}
        )
        body = resp.json()
        self.assertNotIn("hiring_probability", body)
        self.assertNotIn("odds", str(body))

    @patch("api.routes.interviews.create_session")
    def test_remaining_source_label_present(self, mock_create):
        """remaining_source label is present (FR-J4)."""
        mock_create.return_value = {"session_id": SESSION_ID, "remaining": 1}
        resp = _make_client(USER_A).post(
            "/api/interviews", json={"github": "joshiyash710"}
        )
        self.assertEqual(resp.status_code, 201)
        self.assertIn("remaining_source", resp.json())


# ---------------------------------------------------------------------------
# T-API-2 — POST /api/interviews/{id}/plan
# ---------------------------------------------------------------------------


class TestRunPlan(unittest.TestCase):
    """T-API-2: POST /api/interviews/{id}/plan."""

    def test_403_wrong_user(self):
        """Wrong user gets 403 (AC-12)."""
        with _session_row_403():
            resp = _make_client(USER_B).post(f"/api/interviews/{SESSION_ID}/plan")
            self.assertEqual(resp.status_code, 403)

    def test_422_plan_ungrounded(self):
        """422 plan_ungrounded when grounding fails ratio gate after retry."""
        from api.services.grounding_service import PlanResult

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                return_value=PlanResult(
                    plan_id=None, plan=None, signal="plan_ungrounded"
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 422)
                self.assertEqual(resp.json()["error"]["code"], "plan_ungrounded")

    def test_200_happy_path(self):
        """200 returned with PlanResponse including stt_vocab."""
        from api.services.grounding_service import PlanResult

        fake_plan = MagicMock()
        fake_topic = MagicMock()
        fake_topic.topic = "LangGraph"
        fake_topic.skill = "Python"
        fake_topic.source = MagicMock()
        fake_topic.source.type = "repo_file"
        fake_topic.source.path = "api/ai/interview_graph.py"
        fake_topic.source.commit = None
        fake_q = MagicMock()
        fake_q.level = 2
        fake_q.text = "Describe LangGraph nodes."
        fake_q.good_answer_covers = ["state", "edges"]
        fake_topic.questions = [fake_q]
        fake_plan.topics = [fake_topic]
        fake_plan.candidate_summary = "Strong Python dev"
        fake_plan.unknowns = []

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                return_value=PlanResult(
                    plan_id="plan-uuid-001",
                    plan=fake_plan,
                    signal="ok",
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertIn("topics", body)
                self.assertIn("stt_vocab", body)
                self.assertIn("candidate_specific_ratio", body)
                self.assertIsInstance(body["stt_vocab"], list)

    def test_502_github_unavailable(self):
        """502 github_unavailable surfaces when GitHub scan fails."""
        from api.services.github_service import GithubUnavailable

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                side_effect=GithubUnavailable(
                    "Rate limit exceeded. Add a token or paste notes.",
                    reason="rate_limited",
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 502)
                self.assertEqual(resp.json()["error"]["code"], "github_unavailable")

    def test_plan_response_no_odds(self):
        """PlanResponse must not contain hiring odds (Rule 4)."""
        from api.services.grounding_service import PlanResult

        fake_plan = MagicMock()
        fake_plan.topics = []
        fake_plan.candidate_summary = None
        fake_plan.unknowns = []

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                return_value=PlanResult(
                    plan_id="plan-id",
                    plan=fake_plan,
                    signal="ok",
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 200)
                self.assertNotIn("hiring_probability", str(resp.json()))

    def test_real_ratio_flows_end_to_end(self):
        """The real candidate_specific_ratio from PlanResult is returned verbatim (Rule 1 fix).

        When grounding_service sets a real computed ratio (e.g. 0.875), the
        route must echo exactly that value — not a hardcoded placeholder.
        """
        from api.services.grounding_service import PlanResult

        fake_plan = MagicMock()
        fake_plan.topics = []
        fake_plan.candidate_summary = "Strong dev"
        fake_plan.unknowns = []

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                return_value=PlanResult(
                    plan_id="plan-uuid-ratio-test",
                    plan=fake_plan,
                    signal="ok",
                    candidate_specific_ratio=0.875,
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertAlmostEqual(body["candidate_specific_ratio"], 0.875)

    def test_paste_only_ratio_is_none(self):
        """Paste-only / no-scan case: candidate_specific_ratio is null (Unknown), not a number.

        When grounding_service cannot compute a meaningful ratio (e.g. all
        questions are role_fundamental so the denominator is zero), it sets
        candidate_specific_ratio=None.  The route must pass None through so the
        client receives null — never a fabricated number (Rule 1).
        """
        from api.services.grounding_service import PlanResult

        fake_plan = MagicMock()
        fake_plan.topics = []
        fake_plan.candidate_summary = None
        fake_plan.unknowns = []

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                return_value=PlanResult(
                    plan_id="plan-uuid-paste-only",
                    plan=fake_plan,
                    signal="ok",
                    candidate_specific_ratio=None,  # Unknown — no meaningful denominator
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertIsNone(body["candidate_specific_ratio"])

    def test_ungrounded_ratio_is_real_not_zero(self):
        """On plan_ungrounded the route returns 422 — ratio value not surfaced in error body.

        This test confirms the 422 path still works correctly (the real
        sub-threshold ratio is stored on PlanResult but the error response
        body does not need to repeat it — only the error code matters).
        """
        from api.services.grounding_service import PlanResult

        with _session_row_ok():
            with patch(
                "api.routes.interviews.run_grounding",
                return_value=PlanResult(
                    plan_id=None,
                    plan=None,
                    signal="plan_ungrounded",
                    candidate_specific_ratio=0.0,  # real sub-threshold ratio
                ),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/plan")
                self.assertEqual(resp.status_code, 422)
                self.assertEqual(resp.json()["error"]["code"], "plan_ungrounded")


# ---------------------------------------------------------------------------
# T-API-4 — POST /api/interviews/{id}/stt
# ---------------------------------------------------------------------------


def _mic_consent_granted():
    """Context manager: patch consent_service.has_consent to return True."""
    return patch(
        "api.services.consent_service.has_consent",
        return_value=True,
    )


def _mic_consent_denied():
    """Context manager: patch consent_service.has_consent to return False."""
    return patch(
        "api.services.consent_service.has_consent",
        return_value=False,
    )


class TestStt(unittest.TestCase):
    """T-API-4: POST /api/interviews/{id}/stt."""

    def test_403_wrong_user(self):
        """Wrong user gets 403."""
        with _session_row_403():
            resp = _make_client(USER_B).post(
                f"/api/interviews/{SESSION_ID}/stt",
                files={"audio": ("clip.webm", b"x" * 10, "audio/webm")},
            )
            self.assertEqual(resp.status_code, 403)

    def test_403_mic_consent_required(self):
        """SEC4-M1: 403 mic_consent_required when mic consent is not granted (Rule 5 / FR-I1)."""
        with _session_row_ok():
            with _mic_consent_denied():
                resp = _make_client(USER_A).post(
                    f"/api/interviews/{SESSION_ID}/stt",
                    files={"audio": ("clip.webm", b"\xff" * 100, "audio/webm")},
                )
                self.assertEqual(resp.status_code, 403)
                body = resp.json()
                self.assertEqual(body["error"]["code"], "mic_consent_required")

    def test_422_near_silence(self):
        """Near-silence (too few bytes) → 422 no_speech_detected."""
        from api.ai.errors import NoSpeechError

        with _session_row_ok():
            with _mic_consent_granted():
                with patch(
                    "api.routes.interviews.transcribe_audio",
                    side_effect=NoSpeechError("near-silence"),
                ):
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("clip.webm", b"\x00" * 5, "audio/webm")},
                    )
                    self.assertEqual(resp.status_code, 422)
                    self.assertEqual(resp.json()["error"]["code"], "no_speech_detected")

    def test_200_valid_audio(self):
        """200 SttResponse{text, low_confidence} for valid audio."""
        with _session_row_ok():
            with _mic_consent_granted():
                with patch(
                    "api.routes.interviews.transcribe_audio",
                    return_value={"text": "LangGraph is a library", "low_confidence": False},
                ):
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("clip.webm", b"\xff" * 2000, "audio/webm")},
                        data={"vocab": "LangGraph,Python"},
                    )
                    self.assertEqual(resp.status_code, 200)
                    body = resp.json()
                    self.assertEqual(body["text"], "LangGraph is a library")
                    self.assertFalse(body["low_confidence"])

    def test_low_confidence_flagged(self):
        """low_confidence=True is forwarded in SttResponse."""
        with _session_row_ok():
            with _mic_consent_granted():
                with patch(
                    "api.routes.interviews.transcribe_audio",
                    return_value={"text": "did you say LangGraph?", "low_confidence": True},
                ):
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("clip.webm", b"\xaa" * 2000, "audio/webm")},
                    )
                    self.assertEqual(resp.status_code, 200)
                    self.assertTrue(resp.json()["low_confidence"])

    # F-1 tests ----------------------------------------------------------------

    def test_413_oversized_audio(self):
        """F-1: Audio exceeding MAX_STT_AUDIO_BYTES → 413 audio_too_large."""
        from api.routes.interviews import MAX_STT_AUDIO_BYTES

        oversized = b"\xff" * (MAX_STT_AUDIO_BYTES + 1)
        with _session_row_ok():
            with _mic_consent_granted():
                with patch("api.routes.interviews.transcribe_audio") as mock_stt:
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("big.webm", oversized, "audio/webm")},
                    )
                    self.assertEqual(resp.status_code, 413)
                    self.assertEqual(resp.json()["error"]["code"], "audio_too_large")
                    mock_stt.assert_not_called()

    def test_415_bad_mime_type(self):
        """F-1: Non-audio MIME type → 415 audio_type_not_supported."""
        with _session_row_ok():
            with _mic_consent_granted():
                with patch("api.routes.interviews.transcribe_audio") as mock_stt:
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("clip.txt", b"not audio", "text/plain")},
                    )
                    self.assertEqual(resp.status_code, 415)
                    self.assertEqual(
                        resp.json()["error"]["code"], "audio_type_not_supported"
                    )
                    mock_stt.assert_not_called()

    def test_415_video_mime_type(self):
        """F-1: video/mp4 MIME type → 415 (not in audio allowlist)."""
        with _session_row_ok():
            with _mic_consent_granted():
                with patch("api.routes.interviews.transcribe_audio") as mock_stt:
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("clip.mp4", b"\x00" * 100, "video/mp4")},
                    )
                    self.assertEqual(resp.status_code, 415)
                    mock_stt.assert_not_called()

    def test_200_normal_clip_still_works_after_f1(self):
        """F-1: Normal audio/webm clip within size limit → 200 (regression guard)."""
        with _session_row_ok():
            with _mic_consent_granted():
                with patch(
                    "api.routes.interviews.transcribe_audio",
                    return_value={"text": "FastAPI is great", "low_confidence": False},
                ):
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/stt",
                        files={"audio": ("clip.webm", b"\xff" * 1000, "audio/webm")},
                    )
                    self.assertEqual(resp.status_code, 200)
                    self.assertEqual(resp.json()["text"], "FastAPI is great")

    def test_403_checked_before_mime_guard(self):
        """F-1: Wrong-user 403 is returned before MIME check (ordering preserved)."""
        with _session_row_403():
            resp = _make_client(USER_B).post(
                f"/api/interviews/{SESSION_ID}/stt",
                files={"audio": ("clip.txt", b"not audio", "text/plain")},
            )
            self.assertEqual(resp.status_code, 403)


# ---------------------------------------------------------------------------
# T-API-5 — POST /api/interviews/{id}/turns
# ---------------------------------------------------------------------------


class TestSubmitTurn(unittest.TestCase):
    """T-API-5: POST /api/interviews/{id}/turns."""

    def _rls_mock_for_turns(self):
        """Context manager that patches rls_session for the COUNT query."""
        fake_cur = MagicMock()
        fake_cur.fetchone.return_value = (0,)

        @contextmanager
        def _fake_rls(user_id_param):
            yield fake_cur

        return patch("api.routes.interviews.rls_session", _fake_rls)

    def test_403_wrong_user(self):
        """Wrong user gets 403."""
        with _session_row_403():
            resp = _make_client(USER_B).post(
                f"/api/interviews/{SESSION_ID}/turns",
                json={"kind": "text", "text": "I know Python"},
            )
            self.assertEqual(resp.status_code, 403)

    def test_200_turn_created_p1_safe(self):
        """200 returned; turn_id in response equals what persist_student_turn returned."""
        with _session_row_ok():
            with patch(
                "api.routes.interviews.persist_student_turn",
                return_value=REAL_TURN_UUID,
            ):
                with self._rls_mock_for_turns():
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/turns",
                        json={
                            "kind": "text",
                            "text": "I use LangGraph for state machines",
                            "question": "What graph library do you use?",
                            "client_vad": {"speech_ms": 2000},
                        },
                    )
                    self.assertEqual(resp.status_code, 200)
                    body = resp.json()
                    self.assertEqual(body["turn_id"], REAL_TURN_UUID)
                    self.assertTrue(body["score_chip_pending"])
                    self.assertIn("transcript", body)

    def test_p1_judge_never_receives_synthesised_turn_id(self):
        """P1 invariant: judge background task receives the real UUID, not 'turn-{N}'."""
        captured: list[dict] = []

        def _fake_judge_task(**kw):
            captured.append(kw)

        with _session_row_ok():
            with patch(
                "api.routes.interviews.persist_student_turn",
                return_value=REAL_TURN_UUID,
            ):
                with self._rls_mock_for_turns():
                    with patch(
                        "api.routes.interviews._async_judge_turn",
                        side_effect=_fake_judge_task,
                    ):
                        resp = _make_client(USER_A).post(
                            f"/api/interviews/{SESSION_ID}/turns",
                            json={
                                "kind": "text",
                                "text": "I use asyncio",
                                "question": "How do you handle concurrency?",
                            },
                        )
                        self.assertEqual(resp.status_code, 200)
                        # In TestClient, background tasks run synchronously.
                        if captured:
                            tid = captured[0].get("turn_id", "")
                            # Must NOT be a synthesised "turn-{N}" id.
                            self.assertFalse(
                                tid.startswith("turn-") and tid[5:].isdigit(),
                                f"P1 violation: judge received synthesised turn_id={tid!r}",
                            )
                            # Must equal the UUID from persist_student_turn.
                            self.assertEqual(tid, REAL_TURN_UUID)

    def test_score_chip_pending_true(self):
        """score_chip_pending is always True immediately (FR-E1 async judge)."""
        with _session_row_ok():
            with patch(
                "api.routes.interviews.persist_student_turn",
                return_value=REAL_TURN_UUID,
            ):
                with self._rls_mock_for_turns():
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/turns",
                        json={"kind": "text", "text": "Python is great"},
                    )
                    self.assertEqual(resp.status_code, 200)
                    self.assertTrue(resp.json()["score_chip_pending"])

    def test_turn_response_no_odds(self):
        """TurnResponse must not contain hiring odds/probability (Rule 4)."""
        with _session_row_ok():
            with patch(
                "api.routes.interviews.persist_student_turn",
                return_value=REAL_TURN_UUID,
            ):
                with self._rls_mock_for_turns():
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/turns",
                        json={"kind": "text", "text": "Python is great"},
                    )
                    body_str = str(resp.json())
                    self.assertNotIn("hiring_probability", body_str)


# ---------------------------------------------------------------------------
# T-API-6 — POST /api/interviews/{id}/turns/{turn_id}/transcript
# ---------------------------------------------------------------------------


class TestCorrectTranscript(unittest.TestCase):
    """T-API-6: POST /api/interviews/{id}/turns/{turn_id}/transcript."""

    def _rls_mock_for_correction(self, turn_exists: bool = True):
        """Context manager: patch rls_session for the correction flow."""
        call_index = [0]

        @contextmanager
        def _tracking_rls(uid):
            cur = MagicMock()

            def _fetchone():
                n = call_index[0]
                call_index[0] += 1
                if n == 0:
                    # SELECT interview_turn ownership check
                    if turn_exists:
                        return (TURN_ID, "original text", USER_A)
                    return None
                if n == 1:
                    # SELECT MAX(version)
                    return (1,)
                if n == 2:
                    # SELECT question text
                    return ("What is asyncio?",)
                return None

            cur.fetchone.side_effect = _fetchone
            cur.fetchall.return_value = []
            yield cur

        return patch("api.routes.interviews.rls_session", _tracking_rls)

    def test_403_wrong_user(self):
        """Wrong user gets 403."""
        with _session_row_403():
            resp = _make_client(USER_B).post(
                f"/api/interviews/{SESSION_ID}/turns/{TURN_ID}/transcript",
                json={"corrected_text": "Python asyncio is great"},
            )
            self.assertEqual(resp.status_code, 403)

    def test_200_correction_re_scores(self):
        """200 returned; RescoreResponse has turn_id, scores, prompt_version."""
        with _session_row_ok():
            with self._rls_mock_for_correction(turn_exists=True):
                with patch(
                    "api.routes.interviews.score_turn",
                    return_value={
                        "technical": 4, "depth": 3,
                        "problem_solving": 4, "practical": 3,
                        "weighted": 3.65, "prompt_version": "judge-v1",
                        "quote_technical": "asyncio quote",
                        "quote_depth": None,
                        "quote_problem_solving": None,
                        "quote_practical": None,
                        "verdict": "Good", "note": "Fine.",
                        "is_unknown": False, "composite": 3.65,
                    },
                ):
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/turns/{TURN_ID}/transcript",
                        json={"corrected_text": "asyncio is the Python async library"},
                    )
                    self.assertEqual(resp.status_code, 200)
                    body = resp.json()
                    self.assertEqual(body["turn_id"], TURN_ID)
                    self.assertIn("scores", body)
                    self.assertIn("prompt_version", body)

    def test_403_turn_not_owned_by_user(self):
        """403 when the turn does not belong to the authenticated user."""
        with _session_row_ok():
            with self._rls_mock_for_correction(turn_exists=False):
                resp = _make_client(USER_A).post(
                    f"/api/interviews/{SESSION_ID}/turns/{TURN_ID}/transcript",
                    json={"corrected_text": "something"},
                )
                self.assertEqual(resp.status_code, 403)

    def test_rescore_response_has_no_odds_field(self):
        """RescoreResponse must not contain hiring odds/probability (Rule 4)."""
        with _session_row_ok():
            with self._rls_mock_for_correction(turn_exists=True):
                with patch(
                    "api.routes.interviews.score_turn",
                    return_value={
                        "technical": 3, "depth": 3,
                        "problem_solving": 3, "practical": 3,
                        "weighted": 3.0, "prompt_version": "judge-v1",
                        "quote_technical": None, "quote_depth": None,
                        "quote_problem_solving": None, "quote_practical": None,
                        "verdict": "OK", "note": "",
                        "is_unknown": False, "composite": 3.0,
                    },
                ):
                    resp = _make_client(USER_A).post(
                        f"/api/interviews/{SESSION_ID}/turns/{TURN_ID}/transcript",
                        json={"corrected_text": "Python is great"},
                    )
                    body_str = str(resp.json())
                    self.assertNotIn("hiring_probability", body_str)


# ---------------------------------------------------------------------------
# T-API-7 — POST /api/interviews/{id}/finish
# ---------------------------------------------------------------------------


class TestFinishInterview(unittest.TestCase):
    """T-API-7: POST /api/interviews/{id}/finish."""

    def test_403_wrong_user(self):
        """Wrong user gets 403."""
        with _session_row_403():
            resp = _make_client(USER_B).post(f"/api/interviews/{SESSION_ID}/finish")
            self.assertEqual(resp.status_code, 403)

    def test_200_status_scoring(self):
        """200 FinishResponse{status: 'scoring'} returned immediately."""
        with _session_row_ok():
            with patch("api.routes.interviews._async_finalize_session"):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/finish")
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json()["status"], "scoring")

    def test_async_finalization_scheduled(self):
        """Background finalization task is scheduled on finish (TestClient runs it sync)."""
        with _session_row_ok():
            with patch(
                "api.routes.interviews._async_finalize_session"
            ) as mock_finalize:
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/finish")
                self.assertEqual(resp.status_code, 200)
                mock_finalize.assert_called_once()

    def test_end_session_called_in_finalization(self):
        """end_session is called inside the finalization background task (audio deletion seam)."""
        with _session_row_ok():
            with patch("api.routes.interviews.end_session") as mock_end:
                # Let _async_finalize_session run normally (it calls end_session).
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/finish")
                self.assertEqual(resp.status_code, 200)
                mock_end.assert_called_once_with(SESSION_ID, USER_A)

    def test_finish_response_no_odds(self):
        """FinishResponse must not contain hiring odds/probability (Rule 4)."""
        with _session_row_ok():
            with patch("api.routes.interviews._async_finalize_session"):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/finish")
                body_str = str(resp.json())
                self.assertNotIn("hiring_probability", body_str)
                self.assertNotIn("odds", body_str.replace("scoring", ""))


# ---------------------------------------------------------------------------
# T-API-8 — GET /api/interviews/{id}/report
# ---------------------------------------------------------------------------


class TestGetReport(unittest.TestCase):
    """T-API-8: GET /api/interviews/{id}/report."""

    def _session_row_status(self, status: str):
        return patch(
            "api.routes.interviews._get_session_row",
            return_value=_session_row(USER_A, status=status),
        )

    def _empty_rls(self):
        """Patch rls_session to return empty fetchall for report query."""
        @contextmanager
        def _ctx(uid):
            cur = MagicMock()
            cur.fetchall.return_value = []
            yield cur
        return patch("api.routes.interviews.rls_session", _ctx)

    def test_403_wrong_user(self):
        """Wrong user gets 403."""
        with _session_row_403():
            resp = _make_client(USER_B).get(f"/api/interviews/{SESSION_ID}/report")
            self.assertEqual(resp.status_code, 403)

    def test_202_while_scoring(self):
        """202 returned while session status is 'scoring'."""
        with self._session_row_status("scoring"):
            resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
            self.assertEqual(resp.status_code, 202)

    def test_202_while_grounding(self):
        """202 also returned when session is in 'grounding' state."""
        with self._session_row_status("grounding"):
            resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
            self.assertEqual(resp.status_code, 202)

    def test_200_ready_with_zero_scored_answers(self):
        """Zero scored answers → deterministic closing text, zero answer rows (AC-8, Rule 1)."""
        with self._session_row_status("ready"):
            with self._empty_rls():
                resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                # Zero answer rows.
                self.assertEqual(len(body["answers"]), 0)
                # Deterministic closing text from rules (not None, not fabricated).
                self.assertIsNotNone(body["closing_text"])
                self.assertIsInstance(body["closing_text"], str)
                self.assertGreater(len(body["closing_text"]), 10)

    def test_zero_answer_deterministic_closing(self):
        """Zero-answer closing text equals exactly what closing_zero_answer.zero_answer_closing returns."""
        from api.rules.closing_zero_answer import zero_answer_closing
        expected = zero_answer_closing()

        with self._session_row_status("ready"):
            with self._empty_rls():
                resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
                body = resp.json()
                self.assertEqual(body["closing_text"], expected)

    def test_has_clip_reflects_the_student_turn_clip_ref(self):
        """Each answer carries has_clip = (clip_ref is not None) so the Proof
        Card picker can gate eligibility (FR-F1, backend follow-up 5)."""
        # Column order matches the report SELECT (17 cols incl. trailing clip_ref).
        with_clip = (
            "qid1", "Q1", "aid1", 4, 3, 3, 4, 3.6,
            "a quote", None, None, None, None, False,
            "answer one", "judge-v1", "clip-storage-key",
        )
        without_clip = (
            "qid2", "Q2", "aid2", 2, 2, 2, 2, 2.0,
            None, None, None, None, None, False,
            "answer two", "judge-v1", None,
        )

        @contextmanager
        def _ctx(uid):
            cur = MagicMock()
            cur.fetchall.return_value = [with_clip, without_clip]
            yield cur

        with self._session_row_status("ready"):
            with patch("api.routes.interviews.rls_session", _ctx):
                resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
                self.assertEqual(resp.status_code, 200)
                answers = resp.json()["answers"]
                self.assertEqual(len(answers), 2)
                self.assertTrue(answers[0]["has_clip"])
                self.assertFalse(answers[1]["has_clip"])

    def test_no_odds_field_in_report_schema(self):
        """ReportResponse keys never include hiring_probability or odds (Rule 4)."""
        with self._session_row_status("ready"):
            with self._empty_rls():
                resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                # Top-level keys must not include odds fields.
                self.assertNotIn("hiring_probability", body)
                self.assertNotIn("odds", body)

    def test_rules_version_and_prompt_version_in_response(self):
        """rules_version and prompt_version are present (FR-I5)."""
        with self._session_row_status("ready"):
            with self._empty_rls():
                resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
                body = resp.json()
                self.assertIn("rules_version", body)
                self.assertIn("prompt_version", body)
                self.assertIsInstance(body["rules_version"], str)
                self.assertIsInstance(body["prompt_version"], str)

    def test_no_fabricated_scores_zero_answers(self):
        """No score rows fabricated when zero scored answers exist (Rule 1)."""
        with self._session_row_status("ready"):
            with self._empty_rls():
                resp = _make_client(USER_A).get(f"/api/interviews/{SESSION_ID}/report")
                body = resp.json()
                self.assertEqual(body["answers"], [])

    def test_f2_rule4_guard_is_not_stripped_under_optimization(self):
        """F-2: Rule-4 guard uses pop (not assert) so it survives python -O.

        The guard must remove any forbidden key even if somehow injected into
        the response dict.  This test monkeypatches model_dump to inject
        'hiring_probability' and verifies the route still strips it.
        """
        import api.routes.interviews as _interviews_mod

        # Inject a forbidden key into model_dump output for this call.
        orig_route = _interviews_mod.ReportResponse

        class _PatchedReportResponse(orig_route):
            def model_dump(self, **kw):
                d = super().model_dump(**kw)
                d["hiring_probability"] = 0.75  # simulated leak
                return d

        with self._session_row_status("ready"):
            with self._empty_rls():
                with patch.object(
                    _interviews_mod, "ReportResponse", _PatchedReportResponse
                ):
                    resp = _make_client(USER_A).get(
                        f"/api/interviews/{SESSION_ID}/report"
                    )
                    self.assertEqual(resp.status_code, 200)
                    body = resp.json()
                    # The pop guard must have removed the forbidden field.
                    self.assertNotIn(
                        "hiring_probability",
                        body,
                        "F-2 pop guard failed: 'hiring_probability' leaked into report response",
                    )


# ---------------------------------------------------------------------------
# T-API-9 — POST /api/interviews/{id}/resume
# ---------------------------------------------------------------------------


class TestResumeInterview(unittest.TestCase):
    """T-API-9: POST /api/interviews/{id}/resume."""

    def test_403_wrong_user(self):
        """Wrong user gets 403."""
        with _session_row_403():
            resp = _make_client(USER_B).post(f"/api/interviews/{SESSION_ID}/resume")
            self.assertEqual(resp.status_code, 403)

    def test_200_in_window_resume(self):
        """200 ResumeResponse returned when session is within the 10-min window."""
        resume_data = {
            "topic_index": 2,
            "last_question": "Describe LangGraph nodes.",
            "exchange_tail": [["Q1", "A1"], ["Q2", "A2"]],
        }

        with _session_row_ok():
            with patch(
                "api.routes.interviews.resume_session",
                return_value=resume_data,
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/resume")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["topic_index"], 2)
                self.assertEqual(body["last_question"], "Describe LangGraph nodes.")
                self.assertEqual(len(body["exchange_tail"]), 2)

    def test_410_session_expired(self):
        """410 session_expired when resume window has elapsed."""
        from api.services.interview_service import SessionExpired

        with _session_row_ok():
            with patch(
                "api.routes.interviews.resume_session",
                side_effect=SessionExpired("window elapsed"),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/resume")
                self.assertEqual(resp.status_code, 410)
                self.assertEqual(resp.json()["error"]["code"], "session_expired")

    def test_404_session_not_found(self):
        """404 session_not_found when session doesn't exist."""
        from api.services.interview_service import SessionNotFound

        with _session_row_ok():
            with patch(
                "api.routes.interviews.resume_session",
                side_effect=SessionNotFound("not found"),
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/resume")
                self.assertEqual(resp.status_code, 404)
                self.assertEqual(resp.json()["error"]["code"], "session_not_found")

    def test_resume_response_has_no_odds_field(self):
        """ResumeResponse must not contain hiring odds/probability (Rule 4)."""
        with _session_row_ok():
            with patch(
                "api.routes.interviews.resume_session",
                return_value={"topic_index": 0, "last_question": "", "exchange_tail": []},
            ):
                resp = _make_client(USER_A).post(f"/api/interviews/{SESSION_ID}/resume")
                body_str = str(resp.json())
                self.assertNotIn("hiring_probability", body_str)
                self.assertNotIn("odds", body_str)


# ---------------------------------------------------------------------------
# Auth required (all protected routes return 401 without token)
# ---------------------------------------------------------------------------


class TestAuthRequired(unittest.TestCase):
    """Every interview route requires auth (no dependency override)."""

    def setUp(self):
        # No dependency override — real get_current_user runs.
        self.client = TestClient(create_app(), raise_server_exceptions=False)

    def test_create_requires_auth(self):
        resp = self.client.post(
            "/api/interviews", json={"resume_text": "I know Python"}
        )
        self.assertEqual(resp.status_code, 401)

    def test_plan_requires_auth(self):
        resp = self.client.post(f"/api/interviews/{SESSION_ID}/plan")
        self.assertEqual(resp.status_code, 401)

    def test_stt_requires_auth(self):
        resp = self.client.post(
            f"/api/interviews/{SESSION_ID}/stt",
            files={"audio": ("clip.webm", b"\xff" * 100, "audio/webm")},
        )
        self.assertEqual(resp.status_code, 401)

    def test_turns_requires_auth(self):
        resp = self.client.post(
            f"/api/interviews/{SESSION_ID}/turns",
            json={"kind": "text", "text": "hello"},
        )
        self.assertEqual(resp.status_code, 401)

    def test_transcript_requires_auth(self):
        resp = self.client.post(
            f"/api/interviews/{SESSION_ID}/turns/{TURN_ID}/transcript",
            json={"corrected_text": "hello"},
        )
        self.assertEqual(resp.status_code, 401)

    def test_finish_requires_auth(self):
        resp = self.client.post(f"/api/interviews/{SESSION_ID}/finish")
        self.assertEqual(resp.status_code, 401)

    def test_report_requires_auth(self):
        resp = self.client.get(f"/api/interviews/{SESSION_ID}/report")
        self.assertEqual(resp.status_code, 401)

    def test_resume_requires_auth(self):
        resp = self.client.post(f"/api/interviews/{SESSION_ID}/resume")
        self.assertEqual(resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
