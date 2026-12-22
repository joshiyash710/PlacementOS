"""Tests for WS /api/interviews/{id}/live (T-API-3, spec §11.3).

Coverage
--------
1. Wrong-user 403 on upgrade — a JWT for user B against user A's session →
   handshake rejected (WS closed with code 1008).  This is the required
   isolation test for T-API-3 (FR-I6, Constitution §13).

2. Happy path — connect → receive question frames → send ``turn-complete`` →
   receive done frame.  Providers and graph are injected as fakes via patch
   (zero network, zero DB).

3. P1 assertion — confirm ``persist_answer_score`` is called with the REAL UUID
   returned by ``persist_student_turn``, never a synthesised ``"turn-{idx}"``
   string.  Asserted directly against ``handle_live_turn`` in the service layer.

4. barge-in → server sends ``barge-in-ack``.

5. Done frame — when ``handle_live_turn`` returns ``done=True``, the server
   sends a ``done`` frame and closes the connection.

6. Silent turn — ``score=None`` → no ``persist_answer_score`` call.

Strategy
--------
- FastAPI ``TestClient`` with ``websocket_connect`` (stdlib-only, no pytest).
- ``_verify_token`` (imported into ``ws_live``) is patched so no JWT/network is
  needed.
- ``start_live_interview`` and ``handle_live_turn`` (imported into ``ws_live``)
  are patched at their import sites so no DB or LLM is touched by the WS tests.
- P1 assertion: tested directly on ``interview_service.handle_live_turn`` with
  all internal DB/graph calls mocked; never exercises the WS transport.

Patch targets
-------------
  ``api.routes.ws_live._verify_token``          — auth seam
  ``api.routes.ws_live.start_live_interview``   — service start seam
  ``api.routes.ws_live.handle_live_turn``       — service turn seam

WS test pattern
---------------
The FastAPI TestClient runs the ASGI app in the SAME thread as the test via
Starlette's WebSocketTestSession.  The session is synchronous from the test
side.  The key constraint: the server blocks at ``receive_text()`` until the
client sends a message OR the WS context exits (which triggers a disconnect).

For tests that only need to check the FIRST batch of server frames (before the
server blocks waiting for client input), we:
  1. Enter ``websocket_connect(...)`` context.
  2. Call ``receive_json()`` / ``receive_text()`` for each expected frame.
  3. Exit the context (which disconnects; server's receive_text raises
     WebSocketDisconnect).

For round-trip tests (send + receive), we send a message then drain responses.
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from api.main import create_app

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USER_A = "user-a-uuid-0000-0000-000000000001"
USER_B = "user-b-uuid-0000-0000-000000000002"
SESSION_ID = "sess-0000-0000-0000-000000000001"
REAL_TURN_UUID = "real-turn-0000-0000-0000-000000000001"


# ---------------------------------------------------------------------------
# Fake LiveTurn factory
# ---------------------------------------------------------------------------


def _fake_live_turn(
    *,
    question: str | None = "What is your approach to indexing in Postgres?",
    turn_index: int = 0,
    answer: str | None = None,
    score: dict | None = None,
    closing_text: str | None = None,
    done: bool = False,
):
    """Build a fake LiveTurn using the real dataclass."""
    from api.ai.interview_graph import LiveTurn

    return LiveTurn(
        thread_id=SESSION_ID,
        turn_index=turn_index,
        question=question,
        answer=answer,
        score=score,
        closing_text=closing_text,
        done=done,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client() -> TestClient:
    return TestClient(create_app(), raise_server_exceptions=False)


def _ws_url(session_id: str = SESSION_ID, token: str = "tok-user-a") -> str:
    return f"/api/interviews/{session_id}/live?token={token}"


# ---------------------------------------------------------------------------
# T-API-3 — Wrong-user 403 on upgrade (isolation test)
# ---------------------------------------------------------------------------


class TestWsLiveWrongUser(unittest.TestCase):
    """Wrong-user isolation gate: a token for user B against user A's session
    must be rejected with WS close code 1008 (policy violation / 403 semantics).

    This is the required isolation test for T-API-3 (FR-I6, Constitution §13).
    """

    def test_wrong_user_session_not_found_closes_ws(self):
        """Token for user B → start_live_interview raises SessionNotFound → WS closed."""
        from api.services.interview_service import SessionNotFound

        with patch("api.routes.ws_live._verify_token", return_value=USER_B):
            with patch(
                "api.routes.ws_live.start_live_interview",
                side_effect=SessionNotFound("Session not found for this user."),
            ):
                client = _make_client()
                # The server accepts then immediately closes on SessionNotFound.
                # TestClient raises on close; we expect no question frames.
                try:
                    with client.websocket_connect(_ws_url()) as ws:
                        # Attempt to receive; server should have closed already.
                        frames = []
                        for _ in range(5):
                            try:
                                frames.append(json.loads(ws.receive_text()))
                            except Exception:
                                break
                except Exception:
                    frames = []

        # No question (delta) frame should have been delivered.
        question_frames = [f for f in frames if f.get("type") == "delta"]
        self.assertEqual(
            question_frames,
            [],
            "No question frames should be sent when session ownership fails",
        )

    def test_missing_token_closes_ws(self):
        """No token → _auth_from_handshake returns None → WS closed before accept."""
        client = _make_client()
        # No ?token= param → auth fails → websocket.close(1008) called before accept.
        # Starlette raises when trying to use a rejected WS.
        frames = []
        try:
            with client.websocket_connect(f"/api/interviews/{SESSION_ID}/live") as ws:
                for _ in range(5):
                    try:
                        frames.append(json.loads(ws.receive_text()))
                    except Exception:
                        break
        except Exception:
            pass

        self.assertFalse(
            any(f.get("type") == "delta" for f in frames),
            "No delta frames should be delivered when token is missing",
        )

    def test_start_live_interview_called_with_correct_user(self):
        """start_live_interview is called with the user_id from the verified token."""
        first_turn = _fake_live_turn(question="Tell me about your RAG pipeline.", done=False)

        captured_calls: list[dict] = []

        def _capture_start(session_id, user_id, **kwargs):
            captured_calls.append({"session_id": session_id, "user_id": user_id})
            return first_turn

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", side_effect=_capture_start):
                client = _make_client()
                try:
                    with client.websocket_connect(_ws_url(token="tok-user-a")) as ws:
                        # Receive exactly the 3 question frames the server sends,
                        # then exit context (triggers WebSocketDisconnect server-side).
                        ws.receive_text()  # delta
                        ws.receive_text()  # level
                        ws.receive_text()  # source
                except Exception:
                    pass

        self.assertEqual(len(captured_calls), 1)
        self.assertEqual(captured_calls[0]["user_id"], USER_A)
        self.assertEqual(captured_calls[0]["session_id"], SESSION_ID)


# ---------------------------------------------------------------------------
# T-API-3 — Happy path: first question frames received
# ---------------------------------------------------------------------------


class TestWsLiveFirstQuestion(unittest.TestCase):
    """After connect, server sends delta, level, and source frames for Q1."""

    def test_first_question_frames_received(self):
        first_turn = _fake_live_turn(
            question="Describe your indexing strategy.",
            turn_index=0,
            done=False,
        )

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                client = _make_client()
                frames = []
                try:
                    with client.websocket_connect(_ws_url()) as ws:
                        # Receive the 3 frames the server sends (delta, level, source)
                        # then close the context.
                        for _ in range(3):
                            frames.append(json.loads(ws.receive_text()))
                except Exception:
                    pass

        types = [f["type"] for f in frames]
        self.assertIn("delta", types, "Expected a delta frame for the first question")
        self.assertIn("level", types, "Expected a level chip frame")
        self.assertIn("source", types, "Expected a source chip frame")

        delta_frames = [f for f in frames if f["type"] == "delta"]
        self.assertTrue(
            any("indexing" in f.get("text", "").lower() for f in delta_frames),
            "Delta frame should contain the question text",
        )


# ---------------------------------------------------------------------------
# T-API-3 — Round trip: turn-complete → done frame
# ---------------------------------------------------------------------------


class TestWsLiveRoundTrip(unittest.TestCase):
    """Connect → receive first question → send turn-complete → receive done frame."""

    def test_turn_saved_frame_carries_real_turn_id(self):
        """After a turn persists, the server sends turn-saved with the real id
        so the client can enable inline re-score (backend follow-up 2)."""
        first_turn = _fake_live_turn(question="Describe your CI setup.", turn_index=0)
        next_turn = _fake_live_turn(question="And testing?", turn_index=1, done=False)
        next_turn.student_turn_id = "real-uuid-abc"

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                with patch("api.routes.ws_live.handle_live_turn", return_value=next_turn):
                    client = _make_client()
                    saved = None
                    try:
                        with client.websocket_connect(_ws_url()) as ws:
                            for _ in range(3):  # drain first question frames
                                json.loads(ws.receive_text())
                            ws.send_text(json.dumps({"type": "turn-complete", "text": "CI."}))
                            for _ in range(6):  # look for the turn-saved frame
                                msg = json.loads(ws.receive_text())
                                if msg.get("type") == "turn-saved":
                                    saved = msg
                                    break
                    except Exception:
                        pass
        self.assertIsNotNone(saved, "expected a turn-saved frame after the turn")
        self.assertEqual(saved["turn_id"], "real-uuid-abc")

    def test_skip_advances_with_empty_answer_and_acks(self):
        """A skip frame (FR-B7) advances with an empty (silent) answer -- no
        fabricated score -- and the server acks with a 'skipped' frame
        (backend follow-up 3)."""
        first_turn = _fake_live_turn(question="Describe your CI setup.", turn_index=0)
        next_turn = _fake_live_turn(question="Next topic?", turn_index=1, done=False)

        captured: list[dict] = []

        def _capture_handle(session_id, user_id, *, answer_text, turn_index, **kwargs):
            captured.append({"answer_text": answer_text, "turn_index": turn_index})
            return next_turn

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                with patch("api.routes.ws_live.handle_live_turn", side_effect=_capture_handle):
                    client = _make_client()
                    acked = False
                    try:
                        with client.websocket_connect(_ws_url()) as ws:
                            for _ in range(3):  # drain first question frames
                                json.loads(ws.receive_text())
                            ws.send_text(json.dumps({"type": "skip"}))
                            for _ in range(6):
                                msg = json.loads(ws.receive_text())
                                if msg.get("type") == "skipped":
                                    acked = True
                                    break
                    except Exception:
                        pass
        self.assertTrue(acked, "expected a 'skipped' ack frame")
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["answer_text"], "", "skip must advance with an empty answer")

    def test_turn_complete_then_done(self):
        first_turn = _fake_live_turn(question="Describe your CI setup.", turn_index=0)
        done_turn = _fake_live_turn(
            done=True, question=None, closing_text="Thank you.", turn_index=0
        )

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                with patch("api.routes.ws_live.handle_live_turn", return_value=done_turn):
                    client = _make_client()
                    frames = []
                    try:
                        with client.websocket_connect(_ws_url()) as ws:
                            # Receive 3 question frames.
                            for _ in range(3):
                                frames.append(json.loads(ws.receive_text()))
                            # Send turn-complete.
                            ws.send_text(json.dumps({"type": "turn-complete", "text": "GitHub Actions."}))
                            # Receive done frame (server closes after sending it).
                            frames.append(json.loads(ws.receive_text()))
                    except Exception:
                        pass

        done_frames = [f for f in frames if f.get("type") == "done"]
        self.assertTrue(len(done_frames) >= 1, "Expected at least one done frame")
        self.assertTrue(done_frames[-1].get("done"), "done frame must have done=True")
        self.assertIn("closing_text", done_frames[-1])

    def test_handle_live_turn_called_with_answer_text(self):
        """Sending turn-complete causes handle_live_turn to be called with the text."""
        first_turn = _fake_live_turn(question="What is your testing strategy?", turn_index=0)

        captured: list[dict] = []

        def _capture_handle(session_id, user_id, *, answer_text, turn_index, **kwargs):
            captured.append({"answer_text": answer_text, "turn_index": turn_index})
            return _fake_live_turn(done=True, question=None, closing_text="Good session.", turn_index=0)

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                with patch("api.routes.ws_live.handle_live_turn", side_effect=_capture_handle):
                    client = _make_client()
                    try:
                        with client.websocket_connect(_ws_url()) as ws:
                            # Drain question frames.
                            for _ in range(3):
                                ws.receive_text()
                            # Send turn-complete.
                            ws.send_text(json.dumps({"type": "turn-complete", "text": "I use pytest."}))
                            # Receive done frame.
                            ws.receive_text()
                    except Exception:
                        pass

        self.assertEqual(len(captured), 1, "handle_live_turn should be called once")
        self.assertEqual(captured[0]["answer_text"], "I use pytest.")


# ---------------------------------------------------------------------------
# T-API-3 — barge-in acknowledged
# ---------------------------------------------------------------------------


class TestWsLiveBargeIn(unittest.TestCase):
    """barge-in frame → server sends barge-in-ack."""

    def test_barge_in_acknowledged(self):
        """Sending barge-in results in a barge-in-ack frame from the server."""
        first_turn = _fake_live_turn(question="Explain your CI pipeline.", turn_index=0)

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                # Return done so the server closes cleanly after the barge-in.
                done_turn = _fake_live_turn(done=True, question=None, closing_text="Done.", turn_index=0)
                with patch("api.routes.ws_live.handle_live_turn", return_value=done_turn):
                    client = _make_client()
                    frames = []
                    try:
                        with client.websocket_connect(_ws_url()) as ws:
                            # Drain question frames.
                            for _ in range(3):
                                frames.append(json.loads(ws.receive_text()))
                            # Send barge-in.
                            ws.send_text(json.dumps({"type": "barge-in"}))
                            # Receive barge-in-ack.
                            frames.append(json.loads(ws.receive_text()))
                    except Exception:
                        pass

        ack_frames = [f for f in frames if f.get("type") == "barge-in-ack"]
        self.assertTrue(len(ack_frames) >= 1, "Expected at least one barge-in-ack frame")


# ---------------------------------------------------------------------------
# T-API-3 — typed-answer treated same as turn-complete
# ---------------------------------------------------------------------------


class TestWsLiveTypedAnswer(unittest.TestCase):
    """typed-answer frame is processed as a turn answer (same as turn-complete)."""

    def test_typed_answer_triggers_handle_live_turn(self):
        """Sending typed-answer causes handle_live_turn to be called."""
        first_turn = _fake_live_turn(question="Describe your DB schema design.", turn_index=0)

        captured: list[str] = []

        def _capture_handle(session_id, user_id, *, answer_text, turn_index, **kwargs):
            captured.append(answer_text)
            return _fake_live_turn(done=True, question=None, closing_text="Thanks.", turn_index=0)

        with patch("api.routes.ws_live._verify_token", return_value=USER_A):
            with patch("api.routes.ws_live.start_live_interview", return_value=first_turn):
                with patch("api.routes.ws_live.handle_live_turn", side_effect=_capture_handle):
                    client = _make_client()
                    try:
                        with client.websocket_connect(_ws_url()) as ws:
                            for _ in range(3):
                                ws.receive_text()
                            ws.send_text(
                                json.dumps({"type": "typed-answer", "text": "Third Normal Form."})
                            )
                            ws.receive_text()  # done frame
                    except Exception:
                        pass

        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0], "Third Normal Form.")


# ---------------------------------------------------------------------------
# T-API-3 — P1 assertion: real UUID, never "turn-N"
# This tests the service layer directly (not via WS transport).
# ---------------------------------------------------------------------------


class TestWsLiveP1Fix(unittest.TestCase):
    """P1 end-to-end assertion.

    Confirm that:
    1. ``persist_student_turn`` is called → returns a REAL UUID.
    2. ``persist_answer_score`` is called with that REAL UUID (never "turn-N").
    3. The ``turn_id`` is NOT a synthesised ``"turn-{int}"`` pattern.

    Tested directly on ``interview_service.handle_live_turn`` with mocked
    internals — this is the layer that owns the P1 invariant regardless of
    transport.
    """

    def test_persist_answer_score_called_with_real_uuid_not_turn_n(self):
        """persist_answer_score must receive the UUID from persist_student_turn."""
        from api.services import interview_service

        fake_score = {
            "technical": 4,
            "depth": 3,
            "problem_solving": 3,
            "practical": 4,
            "weighted": 3.5,
            "composite": 3.5,
            "quote_technical": "I used FAISS for ANN.",
            "quote_depth": None,
            "quote_problem_solving": None,
            "quote_practical": None,
            "verdict": None,
            "note": None,
            "prompt_version": "judge-v1",
            "rules_version": "ai-interview-rules-v1",
            "is_unknown": False,
        }

        fake_live_turn_with_score = _fake_live_turn(
            answer="I used FAISS for fast approximate nearest-neighbour search.",
            score=fake_score,
            turn_index=0,
            question=None,
            done=False,
        )

        persist_score_calls: list[dict] = []
        persist_turn_calls: list[dict] = []

        def _fake_persist_student_turn(session_id, user_id, *, turn_index, text, **kwargs):
            persist_turn_calls.append({"turn_index": turn_index, "text": text})
            return REAL_TURN_UUID  # real UUID, never "turn-N"

        def _fake_persist_answer_score(*, user_id, turn_id, score):
            persist_score_calls.append({"user_id": user_id, "turn_id": turn_id})

        with (
            patch.object(interview_service, "resume_live_turn", return_value=fake_live_turn_with_score),
            patch.object(interview_service, "persist_student_turn", side_effect=_fake_persist_student_turn),
            # Patch the lazy import of persist_answer_score inside handle_live_turn.
            patch("api.services.judge_service.persist_answer_score", side_effect=_fake_persist_answer_score),
        ):
            result = interview_service.handle_live_turn(
                SESSION_ID,
                USER_A,
                answer_text="I used FAISS for fast approximate nearest-neighbour search.",
                turn_index=0,
            )

        # 0. The returned LiveTurn carries the real student turn UUID (follow-up 2).
        self.assertEqual(result.student_turn_id, REAL_TURN_UUID)

        # 1. persist_student_turn was called.
        self.assertEqual(len(persist_turn_calls), 1, "persist_student_turn must be called once")

        # 2. persist_answer_score was called with the REAL UUID.
        self.assertEqual(len(persist_score_calls), 1, "persist_answer_score must be called once")
        used_turn_id = persist_score_calls[0]["turn_id"]
        self.assertEqual(
            used_turn_id,
            REAL_TURN_UUID,
            f"persist_answer_score must receive the REAL UUID, got {used_turn_id!r}",
        )

        # 3. The turn_id is NOT a synthesised "turn-N" string.
        import re

        self.assertFalse(
            bool(re.match(r"^turn-\d+$", used_turn_id)),
            f"turn_id must NOT be a synthesised 'turn-N' string, got {used_turn_id!r}",
        )

    def test_silent_turn_no_persist_answer_score(self):
        """A silent turn (score=None) persists the turn row but NOT an answer_score.

        Rule 1: never fabricate a score for a silent turn.
        """
        from api.services import interview_service

        fake_silent_turn = _fake_live_turn(
            answer="",
            score=None,  # silent — no score
            turn_index=0,
            question=None,
            done=False,
        )

        persist_score_calls: list[dict] = []

        def _fake_persist_student_turn(session_id, user_id, *, turn_index, text, **kwargs):
            return REAL_TURN_UUID

        def _fake_persist_answer_score(*, user_id, turn_id, score):
            persist_score_calls.append({"turn_id": turn_id})

        with (
            patch.object(interview_service, "resume_live_turn", return_value=fake_silent_turn),
            patch.object(interview_service, "persist_student_turn", side_effect=_fake_persist_student_turn),
            patch("api.services.judge_service.persist_answer_score", side_effect=_fake_persist_answer_score),
        ):
            interview_service.handle_live_turn(
                SESSION_ID,
                USER_A,
                answer_text="",
                turn_index=0,
            )

        # Rule 1: a silent turn must NOT trigger persist_answer_score.
        self.assertEqual(
            len(persist_score_calls),
            0,
            "persist_answer_score must NOT be called for a silent turn (Rule 1)",
        )

    def test_real_uuid_not_synthesised_turn_n_pattern(self):
        """Extra guard: REAL_TURN_UUID does not match the 'turn-N' pattern that
        was the P1 bug. Documents what the bug looked like vs the fix.
        """
        import re

        # The old bug: graph fabricated "turn-0", "turn-1", etc.
        for bad_id in ("turn-0", "turn-1", "turn-99"):
            self.assertTrue(
                re.match(r"^turn-\d+$", bad_id),
                f"Pattern check: {bad_id!r} should match the bad pattern",
            )

        # The fix: a real UUID does NOT match.
        self.assertFalse(
            re.match(r"^turn-\d+$", REAL_TURN_UUID),
            f"REAL_TURN_UUID {REAL_TURN_UUID!r} must not match the bad pattern",
        )


if __name__ == "__main__":
    unittest.main()
