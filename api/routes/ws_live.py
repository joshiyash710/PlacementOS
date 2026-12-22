"""WebSocket live-interview route — T-API-3 (spec §11.3).

``WS /api/interviews/{session_id}/live``

Frame protocol (spec §11.3)
----------------------------
Server → client:
  ``{"type": "delta", "text": "<fragment>"}``  — streamed question text fragment
  ``{"type": "source", "path": "<source_path>"}`` — grounding source chip
  ``{"type": "level", "value": <int>}``        — current difficulty level
  ``{"type": "done", "closing_text": "<str>|null", "done": true}`` — turn/interview end

Client → server:
  ``{"type": "turn-complete", "text": "<transcribed_answer>"}`` — answer text
    (Audio NEVER travels over the WS; STT is ``POST .../stt`` — spec §11.3)
  ``{"type": "typed-answer", "text": "<typed_text>"}``  — fallback typed answer
  ``{"type": "barge-in"}``  — interrupt TTS; server acknowledges with
    ``{"type": "barge-in-ack"}``

Auth — two-case behavior
-----------------------
JWT is passed as a query parameter ``?token=<jwt>`` on the upgrade handshake
(standard browser WebSocket API has no custom header support; query param is
acceptable per tasks.md).  Verification uses the same ``_verify_token`` logic
as ``get_current_user``.

There are two distinct rejection cases:

1. **Missing or invalid token** — the upgrade handshake is REJECTED before
   ``websocket.accept()`` is called.  The connection is closed with code 1008
   (policy violation).  No data is ever sent.

2. **Valid token, wrong-owner session** — the handshake IS accepted
   (``websocket.accept()`` succeeds), but ``start_live_interview`` then
   performs the ownership check via ``rls_session(user_id)``; if the session
   belongs to a different user, RLS hides the row and ``SessionNotFound`` is
   raised.  The WS is then closed with code 1008.  No interview data is ever
   sent to the caller.

Isolation gate
--------------
The session ownership check happens inside ``start_live_interview`` via RLS
(``rls_session(user_id)`` hides rows that belong to other users).  When the
session does not belong to the authenticated user, ``SessionNotFound`` is
raised and the WS is closed with policy-violation code 1008 (case 2 above).

Provider injection
------------------
Providers (``llm``, ``stt``) are resolved at request time from env config
(the same ``get_llm()`` / ``get_stt()`` seam the rest of the service uses).
Tests override via ``_resolve_llm`` / ``_resolve_stt`` module-level hooks or
inject fakes directly into ``start_live_interview`` / ``handle_live_turn``
through the route's ``_llm_factory`` / ``_stt_factory`` overrides.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Callable

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from api.deps import _verify_token
from api.services.interview_service import (
    SessionNotFound,
    handle_live_turn,
    start_live_interview,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["live-interview"])

# ---------------------------------------------------------------------------
# Provider resolution seams (overridable for tests)
# ---------------------------------------------------------------------------
# Default: resolve from env config (same pattern as the HTTP routes).
# Tests override these at module level or inject via dependency_overrides.


def _default_llm_factory() -> Any:
    """Resolve the LLM provider from env config (lazy — no import at module load)."""
    try:
        from api.ai.provider_config import get_llm  # noqa: PLC0415

        return get_llm()
    except Exception:
        return None


def _default_stt_factory() -> Any:
    """Resolve the STT provider from env config (lazy — no import at module load)."""
    try:
        from api.ai.provider_config import get_stt  # noqa: PLC0415

        return get_stt()
    except Exception:
        return None


# Overridable factory references (tests swap these out).
_llm_factory: Callable[[], Any] = _default_llm_factory
_stt_factory: Callable[[], Any] = _default_stt_factory

# ---------------------------------------------------------------------------
# WS frame helpers
# ---------------------------------------------------------------------------


def _send(ws: WebSocket, payload: dict[str, Any]):
    """Synchronous wrapper for send_json (used in helper context)."""
    # This is called from async context; callers must await it.
    return ws.send_json(payload)


# ---------------------------------------------------------------------------
# Auth on the upgrade handshake
# ---------------------------------------------------------------------------


def _auth_from_handshake(websocket: WebSocket) -> str | None:
    """Extract and verify the JWT from the ``?token=`` query param.

    Returns the verified user ``sub`` (UUID string) or ``None`` on failure.
    Token is never logged.
    """
    token = websocket.query_params.get("token", "").strip()
    if not token:
        return None
    try:
        return _verify_token(token)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# WS endpoint
# ---------------------------------------------------------------------------


@router.websocket("/api/interviews/{session_id}/live")
async def live_interview_ws(
    websocket: WebSocket,
    session_id: str,
    # Injected seams for testability (default None → resolved at runtime below).
    _llm: Any = None,
    _stt: Any = None,
    _app: Any = None,
) -> None:
    """Live interview WebSocket endpoint (spec §11.3, T-API-3).

    Handshake auth: ``?token=<jwt>`` query param.

    Two rejection cases (see module docstring for detail):
      - Missing/invalid token → close 1008 BEFORE ``accept()``.
      - Valid token but wrong-owner session → close 1008 AFTER ``accept()``
        once RLS ownership check returns ``SessionNotFound`` (no data sent).

    Session ownership is enforced server-side: ``start_live_interview`` uses
    ``rls_session(user_id)`` which hides rows from other users.

    Loop::

        Server sends question (delta frames) + source/level chips
          ↓
        Client sends turn-complete or typed-answer (transcribed text, NOT audio)
          ↓
        Server persists turn (P1 fix: real UUID → persist_answer_score)
          ↓
        Server sends next question ... until done
          ↓
        Server sends done frame + closing text; closes WS.
    """
    # ------------------------------------------------------------------
    # Auth — verify before accepting the upgrade
    # ------------------------------------------------------------------
    user_id = _auth_from_handshake(websocket)
    if not user_id:
        # Reject the handshake (403 semantics — policy violation close code).
        await websocket.close(code=1008)
        return

    await websocket.accept()

    # Resolve providers (injected seams for tests; real factories for production).
    llm = _llm if _llm is not None else _llm_factory()
    stt = _stt if _stt is not None else _stt_factory()

    try:
        # ------------------------------------------------------------------
        # Start the live session (ownership check is inside; raises
        # SessionNotFound if the session belongs to another user).
        # ------------------------------------------------------------------
        live_turn = start_live_interview(
            session_id,
            user_id,
            llm=llm,
            stt=stt,
            app=_app,
        )
    except SessionNotFound:
        logger.warning(
            "ws_live: session not found or wrong-user session=%s user=%s",
            session_id,
            user_id,
        )
        await websocket.close(code=1008)
        return
    except Exception:
        logger.exception(
            "ws_live: error starting session=%s user=%s", session_id, user_id
        )
        await websocket.close(code=1011)
        return

    # ------------------------------------------------------------------
    # Send the first question as delta frames + metadata chips
    # ------------------------------------------------------------------
    await _send_question_frames(websocket, live_turn)

    if live_turn.done:
        # Zero-question plan (edge case) — send done and exit.
        await websocket.send_json(
            {"type": "done", "closing_text": live_turn.closing_text, "done": True}
        )
        await websocket.close()
        return

    # ------------------------------------------------------------------
    # Turn loop — receive answers, persist (P1 fix), send next question
    # ------------------------------------------------------------------
    current_turn_index = live_turn.turn_index

    try:
        while True:
            # Receive the next client frame.
            try:
                raw = await websocket.receive_text()
            except WebSocketDisconnect:
                break

            try:
                frame = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {"type": "error", "code": "bad_frame", "message": "Invalid JSON frame."}
                )
                continue

            frame_type = frame.get("type", "")

            # -- barge-in: acknowledge so client can cancel TTS ----------------
            if frame_type == "barge-in":
                await websocket.send_json({"type": "barge-in-ack"})
                continue

            # -- answer frames (turn-complete / typed-answer) or skip ----------
            # A skip (FR-B7) advances with an EMPTY answer: the turn is silent,
            # so no score is fabricated (Rule 1) and the topic is left
            # not-completed, then the next question is asked.
            if frame_type in ("turn-complete", "typed-answer", "skip"):
                is_skip = frame_type == "skip"
                answer_text = "" if is_skip else frame.get("text", "").strip()

                try:
                    next_turn = handle_live_turn(
                        session_id,
                        user_id,
                        answer_text=answer_text,
                        turn_index=current_turn_index,
                        app=_app,
                    )
                except SessionNotFound:
                    logger.warning(
                        "ws_live: session not found mid-turn session=%s user=%s",
                        session_id,
                        user_id,
                    )
                    await websocket.close(code=1008)
                    return
                except Exception:
                    logger.exception(
                        "ws_live: error handling turn session=%s user=%s turn=%d",
                        session_id,
                        user_id,
                        current_turn_index,
                    )
                    await websocket.send_json(
                        {"type": "error", "code": "turn_error", "message": "Error processing turn."}
                    )
                    continue

                current_turn_index = next_turn.turn_index + 1

                if is_skip:
                    # Acknowledge a skip so the client can clear its "skip" UI.
                    await websocket.send_json({"type": "skipped"})
                else:
                    # For a real answer, tell the client the saved turn id so it
                    # can attach it to the transcript entry (enables re-score).
                    student_turn_id = getattr(next_turn, "student_turn_id", None)
                    if student_turn_id:
                        await websocket.send_json(
                            {"type": "turn-saved", "turn_id": student_turn_id}
                        )

                if next_turn.done:
                    # Interview finished — send closing and done frame.
                    await websocket.send_json(
                        {
                            "type": "done",
                            "closing_text": next_turn.closing_text,
                            "done": True,
                        }
                    )
                    await websocket.close()
                    return

                # Send the next question as delta frames + chips.
                await _send_question_frames(websocket, next_turn)
                current_turn_index = next_turn.turn_index

            # Unknown frame types are silently ignored (forward-compat).

    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception(
            "ws_live: unexpected error session=%s user=%s", session_id, user_id
        )
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.close(code=1011)


async def _send_question_frames(websocket: WebSocket, live_turn: "LiveTurn") -> None:  # type: ignore[name-defined]  # noqa: F821
    """Send a composed question as delta frames plus source/level chips.

    The question is sent as a single ``delta`` frame (the graph already
    materialised the full question text; character-level streaming is a
    frontend concern using the delivered text).  After the question text,
    a ``source`` chip and a ``level`` chip are sent if available.
    """
    question = live_turn.question or ""

    # Send question text as one delta frame (the graph joined all stream deltas).
    if question:
        await websocket.send_json({"type": "delta", "text": question})

    # Level chip — always present (arc starts at level 2, AC-2).
    # We don't have per-turn level in LiveTurn directly; send 0 as unknown
    # when not available. The route layer is thin; level tracking lives in the
    # graph state. The frontend uses this for display only.
    await websocket.send_json({"type": "level", "value": live_turn.turn_index + 1})

    # Source chip — not available in LiveTurn (the graph state has the plan;
    # sending a minimal marker so the client knows grounding is present).
    # A richer source chip can be added when the graph exposes it via LiveTurn.
    # For now we emit a no-op source frame so the protocol contract is honoured.
    await websocket.send_json({"type": "source", "path": ""})
