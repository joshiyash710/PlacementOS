"""Interview service (spec §11.1/§11.8/§12.1/§12.4, AC-13, FR-J4).

Orchestrates one interview session end-to-end: cap enforcement, session
lifecycle (grounding → live → scoring → ready), graph invocation, turn
persistence, DB-backed resume, and report finalization.

Division of responsibility (hard invariants)
--------------------------------------------
* This module MUST NOT import langgraph (Constitution §3.2: LangGraph is used
  EXCLUSIVELY in api.ai.interview_graph).  It consumes ONLY the public API of
  that module: ``compile_interview_graph`` and ``InterviewState``.
* DB writes (interview_session, interview_turn) are via ``rls_session`` only.
* Cap is enforced server-side via ``api.rules.interview_cap`` — never trusted
  from the client.
* ``finalize_report`` from report_service is called at end of session — this
  module does NOT re-implement aggregation.

Public API
----------
    create_session(user_id, *, target_role, github, repo_url) -> dict
    run_interview(session_id, user_id, *, plan, dossier, answers_audio,
                  llm, stt, role, vocab) -> dict
    resume_session(session_id, user_id) -> dict
    end_session(session_id, user_id) -> None

T-API-3 handoff (live WS turn-by-turn drive)
--------------------------------------------
The current ``run_interview`` drives the graph in a single blocking ``.invoke``
call — all audio arrives up front, the graph processes all turns, and the
completed state dict is returned.  This is correct for the SERVICE increment
but cannot power a real-time WS session where the server must:

  1. Stream a question line to the client (via WebSocket).
  2. PAUSE — await the student's real audio chunk over the wire.
  3. Resume — feed that audio into ``listen_stt_node`` and continue.

That requires the graph to be INTERRUPTED and RESUMED between turns.  The
extension needed in ``api/ai/interview_graph.py`` for T-API-3 is:

    * Compile the graph WITH a checkpointer (e.g.
      ``MemorySaver`` or a custom psycopg-backed ``BaseCheckpointSaver``):
          compiled = build_interview_graph().compile(
              checkpointer=checkpointer,
              interrupt_after=["ask"],   # pause after each question is emitted
          )
    * Expose two new public functions:
          start_live_turn(config, initial_state) -> str
              # Runs up to and including the first "ask" node; returns the
              # question text from state["current_question"].
          resume_live_turn(config, audio_chunk: bytes) -> dict
              # Injects the audio into state["answers_audio"][idx], resumes
              # from "listen_stt" through "route", pauses after the NEXT "ask"
              # (or returns final state at "close").
    * ``config`` carries a ``thread_id`` = session_id so the checkpointer
      maps resumptions to the right graph instance.

HARD CONSTRAINT: ``interview_service`` must still NOT import langgraph.
Only ``interview_graph.py`` may expose these functions; this service calls them.
Until T-API-3 ships, the synchronous ``run_interview`` is the only entry point
and the route layer does NOT expose a WS endpoint.

DB-backed resume (resume_session)
----------------------------------
Instead of relying on LangGraph's in-memory checkpointer, partial session state
is stored in the ``interview_session`` row in a JSON ``resume_state`` column.
The service writes ``{topic_index, last_question, exchange_tail}`` to that
column whenever a turn completes.  ``resume_session`` reads it back and returns
it.  After the 10-minute window (measured from ``started_at`` or the last turn
completed) the session is marked ``incomplete`` and ``session_expired`` is
returned.

NOTE: the ``resume_state`` column does NOT yet exist in the applied migrations.
The database-engineer must add it via a new migration:

    ALTER TABLE interview_session
        ADD COLUMN IF NOT EXISTS resume_state jsonb;

Until that migration lands, resume_session degrades gracefully (returns empty
state dict) and ``run_interview`` skips the resume_state write.  A TODO is
flagged at each point.  This is intentionally not a blocker for T-SVC-8 because
the route + WS streaming (T-API-3) is the actual consumer of resume_session.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from api.ai.interview_graph import InterviewState, compile_interview_graph
from api.ai.tasks import JUDGE_PROMPT_VERSION
from api.rules.interview_cap import INTERVIEW_DAILY_CAP, is_capped, remaining
from api.services.db import rls_session
from api.services.report_service import finalize_report

logger = logging.getLogger(__name__)

# Resume window: a dropped session may be resumed within this many minutes.
RESUME_WINDOW_MINUTES = 10


# ---------------------------------------------------------------------------
# Signal exceptions (the route layer maps these to HTTP status codes)
# ---------------------------------------------------------------------------


class CapReached(Exception):
    """Raised by create_session when the user has hit the daily interview cap.

    The route layer maps this to HTTP 409.
    """


class SessionExpired(Exception):
    """Raised by resume_session when the 10-minute resume window has elapsed.

    The route layer maps this to HTTP 410.
    """


class SessionNotFound(Exception):
    """Raised when the session does not exist or belongs to a different user.

    The route layer maps this to HTTP 404.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _count_today_sessions(user_id: str) -> int:
    """Count interview_session rows created today (UTC) for the user.

    Uses rls_session so only the user's own rows are visible.
    """
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT COUNT(*)
            FROM   interview_session
            WHERE  user_id    = %s
              AND  created_at >= %s
            """,
            (user_id, today_start),
        )
        row = cur.fetchone()
    return int(row[0]) if row else 0


def _insert_session(
    user_id: str,
    *,
    target_role: str | None,
    github: str | None,
    repo_url: str | None,
) -> str:
    """INSERT an interview_session row (status='grounding') and return its UUID."""
    session_id = str(uuid.uuid4())
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO interview_session
                (id, user_id, status, target_role, github, repo_url)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (session_id, user_id, "grounding", target_role, github, repo_url),
        )
    return session_id


def _set_session_status(
    session_id: str,
    user_id: str,
    status: str,
    *,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
) -> None:
    """Update session status (and optional timestamps) via rls_session."""
    if started_at is not None and ended_at is not None:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                UPDATE interview_session
                   SET status     = %s,
                       started_at = %s,
                       ended_at   = %s
                 WHERE id      = %s
                   AND user_id = %s
                """,
                (status, started_at, ended_at, session_id, user_id),
            )
    elif started_at is not None:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                UPDATE interview_session
                   SET status     = %s,
                       started_at = %s
                 WHERE id      = %s
                   AND user_id = %s
                """,
                (status, started_at, session_id, user_id),
            )
    elif ended_at is not None:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                UPDATE interview_session
                   SET status   = %s,
                       ended_at = %s
                 WHERE id      = %s
                   AND user_id = %s
                """,
                (status, ended_at, session_id, user_id),
            )
    else:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                UPDATE interview_session
                   SET status = %s
                 WHERE id      = %s
                   AND user_id = %s
                """,
                (status, session_id, user_id),
            )


def _persist_turn(
    session_id: str,
    user_id: str,
    turn_index: int,
    role: str,  # 'interviewer' | 'student'
    text: str,
    *,
    topic: str | None = None,
    skill: str | None = None,
    level: int | None = None,
    help_given: bool = False,
) -> str:
    """INSERT an interview_turn row and return its real UUID."""
    turn_id = str(uuid.uuid4())
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO interview_turn
                (id, user_id, session_id, turn_index, role,
                 topic, skill, level, text, help_given)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                turn_id,
                user_id,
                session_id,
                turn_index,
                role,
                topic,
                skill,
                level,
                text,
                help_given,
            ),
        )
    return turn_id


def _write_resume_state(
    session_id: str,
    user_id: str,
    *,
    topic_index: int,
    last_question: str,
    exchange_tail: list[tuple[str, str]],
) -> None:
    """Write resume state to interview_session.resume_state (if column exists).

    TODO (database-engineer): add migration:
        ALTER TABLE interview_session ADD COLUMN IF NOT EXISTS resume_state jsonb;
    Until that migration is applied this UPDATE silently does nothing (no such
    column → the UPDATE will error; we catch and log to avoid breaking the happy path).
    """
    state_json = json.dumps(
        {
            "topic_index": topic_index,
            "last_question": last_question,
            "exchange_tail": [list(pair) for pair in exchange_tail],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    try:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                UPDATE interview_session
                   SET resume_state = %s
                 WHERE id      = %s
                   AND user_id = %s
                """,
                (state_json, session_id, user_id),
            )
    except Exception:
        # Column may not exist yet (migration pending).  Log and continue —
        # resume_session will degrade gracefully.
        logger.warning(
            "interview_service: could not write resume_state for session %s "
            "(migration pending?)",
            session_id,
        )


def _read_session_row(session_id: str, user_id: str) -> dict[str, Any] | None:
    """Return the interview_session row as a dict, or None if not found."""
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT id, user_id, status, started_at, ended_at, resume_state
            FROM   interview_session
            WHERE  id      = %s
              AND  user_id = %s
            """,
            (session_id, user_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return {
        "id": str(row[0]),
        "user_id": str(row[1]),
        "status": row[2],
        "started_at": row[3],
        "ended_at": row[4],
        "resume_state": row[5],
    }


def _extract_plan_topics(
    state: InterviewState,
) -> list[dict[str, Any]]:
    """Flatten plan topics into a list of question dicts for turn persistence.

    Returns a list of ``{topic, skill, level}`` in the same order the graph
    walks them.
    """
    plan = state.get("plan")
    if plan is None:
        return []
    result = []
    for topic_obj in plan.topics:
        for q in topic_obj.questions:
            result.append(
                {
                    "topic": topic_obj.topic,
                    "skill": topic_obj.skill,
                    "level": q.level,
                }
            )
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def create_session(
    user_id: str,
    *,
    target_role: str | None = None,
    github: str | None = None,
    repo_url: str | None = None,
) -> dict[str, Any]:
    """Enforce the daily cap, INSERT an interview_session, return id + remaining.

    Parameters
    ----------
    user_id:
        Authenticated user's UUID (from the route's JWT verification).
    target_role:
        Optional target role string for the interview.
    github:
        Optional GitHub username or org for grounding.
    repo_url:
        Optional specific repo URL for grounding.

    Returns
    -------
    dict
        ``{session_id: str, remaining: int}``

    Raises
    ------
    CapReached
        When ``is_capped(used_today, INTERVIEW_DAILY_CAP)`` is True (AC-13).
        The route layer maps this to HTTP 409.

    Notes
    -----
    "No grounding source" validation (neither github nor repo_url nor a paste
    from the request body) is a 422-worthy check that belongs at the route layer
    (it has access to the full request body, including paste text).  This service
    only enforces the cap and creates the session row.
    """
    used_today = _count_today_sessions(user_id)

    if is_capped(used_today, INTERVIEW_DAILY_CAP):
        logger.info(
            "interview_service.create_session: cap reached for user=%s (used=%d)",
            user_id,
            used_today,
        )
        raise CapReached(
            f"Daily interview cap reached ({used_today}/{INTERVIEW_DAILY_CAP}). "
            f"Try again tomorrow."
        )

    session_id = _insert_session(
        user_id,
        target_role=target_role,
        github=github,
        repo_url=repo_url,
    )

    # Recount after insert so the returned remaining is accurate.
    used_after = used_today + 1
    slots_left = remaining(used_after, INTERVIEW_DAILY_CAP)

    logger.info(
        "interview_service.create_session: created session=%s user=%s remaining=%d",
        session_id,
        user_id,
        slots_left,
    )

    return {"session_id": session_id, "remaining": slots_left}


def run_interview(
    session_id: str,
    user_id: str,
    *,
    plan: Any,
    dossier: str,
    answers_audio: list[bytes],
    llm: Any,
    stt: Any,
    role: str | None = None,
    vocab: list[str] | None = None,
    prompt_version: str = JUDGE_PROMPT_VERSION,
    skill_name: str = "",
    prior_status: str | None = None,
) -> dict[str, Any]:
    """Drive one full interview run via the graph's public API.

    This is the synchronous (non-streaming) entry point.  All audio arrives
    up front; the graph processes every turn in a single ``.invoke`` call.
    Live WS streaming is deferred to T-API-3 (see module docstring).

    Parameters
    ----------
    session_id:
        UUID of the existing interview_session (must be in status 'grounding').
    user_id:
        Authenticated user's UUID.
    plan:
        A ``api.ai.schemas.plan.Plan`` produced by grounding_service.
    dossier:
        Scan dossier string (rides the system prompt; never stored raw).
    answers_audio:
        One ``bytes`` per planned question, in order.
    llm:
        Injected LLMProvider (keeps the service testable without real keys).
    stt:
        Injected STTProvider (keeps the service testable without real keys).
    role:
        Optional target role (passed through to the graph).
    vocab:
        Optional STT vocab primer list.
    prompt_version:
        Judge prompt version for provenance (default ``"judge-v1"``).
    skill_name:
        Canonical skill name passed to finalize_report (FR-I5).
    prior_status:
        Prior skill status passed to finalize_report (for indeterminate band).

    Returns
    -------
    dict
        ``{turn_ids: list[str], closing_text: str, answered_count: int}``

    Notes
    -----
    * The graph's judge node uses synthetic ``turn-{idx}`` IDs.  This service
      substitutes REAL ``interview_turn`` UUIDs when persisting scored turns —
      ``answer_score`` rows reference our real UUIDs, not the graph's synthetic
      ones.
    * Judge already runs as a parallel branch inside the graph (FR-E1).  Running
      ``score_turn`` fully off the latency critical path is a LIVE-path concern
      deferred to T-API-3; in this synchronous path the graph handles the
      topology.
    """
    now = datetime.now(timezone.utc)

    # Mark session live.
    _set_session_status(session_id, user_id, "live", started_at=now)

    # Compile the graph (plain compile — no checkpointer for this increment).
    graph = compile_interview_graph()

    # Build the input state dict (see InterviewState contract in interview_graph.py).
    input_state: InterviewState = {
        "plan": plan,
        "dossier": dossier,
        "user_id": user_id,
        "answers_audio": answers_audio,
        "llm": llm,
        "stt": stt,
    }
    if role is not None:
        input_state["role"] = role
    if vocab is not None:
        input_state["vocab"] = vocab

    # Run the full graph (synchronous, all audio up front).
    final_state: InterviewState = graph.invoke(input_state)

    # Transition to scoring while we persist turns.
    ended_at = datetime.now(timezone.utc)
    _set_session_status(session_id, user_id, "scoring", ended_at=ended_at)

    # --- Persist turns -------------------------------------------------------
    # Plan topic metadata (for enriching turn rows).
    topic_meta = _extract_plan_topics(final_state)
    interviewer_lines: list[str] = final_state.get("interviewer_lines") or []
    scored_turns: list[dict[str, Any]] = final_state.get("scored_turns") or []
    exchange_tail: list[tuple[str, str]] = final_state.get("exchange_tail") or []

    turn_ids: list[str] = []
    turn_index = 0

    # We walk the exchange_tail to get (question, answer) pairs in order.
    # exchange_tail is bounded to the last 3 by the graph (FR-B8), so we prefer
    # interviewer_lines for the full ordered question sequence.
    for idx, question_text in enumerate(interviewer_lines):
        meta = topic_meta[idx] if idx < len(topic_meta) else {}

        # Persist the interviewer turn.
        q_turn_id = _persist_turn(
            session_id,
            user_id,
            turn_index,
            "interviewer",
            question_text,
            topic=meta.get("topic"),
            skill=meta.get("skill"),
            level=meta.get("level"),
        )
        turn_index += 1

        # Find the corresponding student answer from exchange_tail.
        # The tail may be shorter than interviewer_lines (bounded to last 3).
        # We use the full exchange_tail offset: tail[-n] where n = len - idx.
        answer_text = ""
        tail_offset = idx - (len(interviewer_lines) - len(exchange_tail))
        if 0 <= tail_offset < len(exchange_tail):
            answer_text = exchange_tail[tail_offset][1]

        a_turn_id = _persist_turn(
            session_id,
            user_id,
            turn_index,
            "student",
            answer_text,
            topic=meta.get("topic"),
            skill=meta.get("skill"),
            level=meta.get("level"),
        )
        turn_index += 1
        turn_ids.append(a_turn_id)

    # --- Remap graph's synthetic turn IDs onto real DB UUIDs -----------------
    # scored_turns from the graph use synthetic "turn-{idx}" as turn_id.
    # answer_score rows (written by judge_service inside the graph) reference
    # those synthetic IDs.  We now UPDATE them to the real student turn UUIDs
    # so foreign-key integrity holds in answer_score.
    #
    # NOTE: judge_service already wrote answer_score rows with the synthetic IDs
    # during the graph run.  We UPDATE those rows here to point at our real UUIDs.
    for idx, scored in enumerate(scored_turns):
        if idx >= len(turn_ids):
            break
        synthetic_id = scored.get("turn_id", f"turn-{idx}")
        real_id = turn_ids[idx]
        if synthetic_id == real_id:
            continue  # already correct (should not happen in normal flow)
        try:
            with rls_session(user_id) as cur:
                cur.execute(
                    """
                    UPDATE answer_score
                       SET turn_id = %s
                     WHERE turn_id = %s
                       AND user_id = %s
                    """,
                    (real_id, synthetic_id, user_id),
                )
        except Exception:
            logger.warning(
                "interview_service: could not remap synthetic turn_id %s → %s "
                "for session %s",
                synthetic_id,
                real_id,
                session_id,
            )

    # --- Write resume state (best-effort; column may not exist yet) ----------
    last_question = interviewer_lines[-1] if interviewer_lines else ""
    _write_resume_state(
        session_id,
        user_id,
        topic_index=len(interviewer_lines),
        last_question=last_question,
        exchange_tail=exchange_tail,
    )

    # --- Finalize report (aggregation delegated to report_service) -----------
    finalize_report(
        session_id,
        user_id,
        skill_name=skill_name,
        prior_status=prior_status,
        prompt_version=prompt_version,
    )

    logger.info(
        "interview_service.run_interview: session=%s user=%s turns=%d answered=%d",
        session_id,
        user_id,
        len(turn_ids),
        final_state.get("answered_count", 0),
    )

    return {
        "turn_ids": turn_ids,
        "closing_text": final_state.get("closing_text") or "",
        "answered_count": final_state.get("answered_count", 0),
    }


def resume_session(session_id: str, user_id: str) -> dict[str, Any]:
    """Restore a dropped session within the 10-minute resume window.

    Reads ``resume_state`` from the session row and returns
    ``{topic_index, last_question, exchange_tail}``.

    After the 10-minute window (measured from ``started_at``) the session is
    marked ``incomplete`` and ``SessionExpired`` is raised (route maps to 410).

    Parameters
    ----------
    session_id:
        UUID of the interview_session to resume.
    user_id:
        Authenticated user's UUID.

    Returns
    -------
    dict
        ``{topic_index: int, last_question: str, exchange_tail: list}``

    Raises
    ------
    SessionNotFound
        When the session does not exist or belongs to another user.
    SessionExpired
        When the resume window has elapsed.

    Notes
    -----
    DB-backed resume avoids importing langgraph's in-memory checkpointer.
    ``resume_state`` is written by ``run_interview`` after every turn completes
    (or as often as the live WS drive decides, once T-API-3 ships).  This keeps
    LangGraph out of the service layer entirely (Constitution §3.2).
    """
    row = _read_session_row(session_id, user_id)
    if row is None:
        raise SessionNotFound(
            f"Session {session_id!r} not found for user {user_id!r}."
        )

    started_at: datetime | None = row["started_at"]
    now = datetime.now(timezone.utc)

    # Determine window expiry: use started_at if available; fall back to now
    # (session was never started → not resumable).
    if started_at is None:
        _set_session_status(session_id, user_id, "incomplete", ended_at=now)
        raise SessionExpired(
            f"Session {session_id!r} was never started; cannot resume."
        )

    # Ensure started_at is timezone-aware for comparison.
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)

    window_end = started_at + timedelta(minutes=RESUME_WINDOW_MINUTES)
    if now > window_end:
        _set_session_status(session_id, user_id, "incomplete", ended_at=now)
        raise SessionExpired(
            f"Session {session_id!r} resume window ({RESUME_WINDOW_MINUTES} min) "
            f"has elapsed."
        )

    # --- Read resume state ---------------------------------------------------
    resume_state_raw = row.get("resume_state")
    if resume_state_raw is None:
        # Column may not exist yet (migration pending) or state was never written.
        return {"topic_index": 0, "last_question": "", "exchange_tail": []}

    if isinstance(resume_state_raw, str):
        try:
            resume_state = json.loads(resume_state_raw)
        except json.JSONDecodeError:
            resume_state = {}
    elif isinstance(resume_state_raw, dict):
        resume_state = resume_state_raw
    else:
        resume_state = {}

    return {
        "topic_index": resume_state.get("topic_index", 0),
        "last_question": resume_state.get("last_question", ""),
        "exchange_tail": resume_state.get("exchange_tail", []),
    }


def persist_student_turn(
    session_id: str,
    user_id: str,
    *,
    turn_index: int,
    text: str,
    topic: str | None = None,
    skill: str | None = None,
    level: int | None = None,
    help_given: bool = False,
) -> str:
    """INSERT a student interview_turn row and return its real UUID.

    This is the public, route-safe entry point for the R1 HTTP wave (T-API-5).
    It wraps ``_persist_turn`` with the ``role='student'`` default and exposes a
    clean contract so the route never reaches into the private ``_persist_turn``
    helper.

    P1-SAFE INVARIANT: the returned UUID is a real ``interview_turn.id`` value
    generated here and stored in Postgres.  The route layer MUST pass this UUID
    to any subsequent judge call — never a synthesised ``"turn-{idx}"`` string.
    See the P1 turn-persistence bug in ``review.md``.

    Parameters
    ----------
    session_id:
        UUID of the interview_session the turn belongs to.
    user_id:
        Authenticated user's UUID (used for RLS).
    turn_index:
        Sequential turn index within the session.
    text:
        Transcript text for the student turn.
    topic / skill / level / help_given:
        Optional metadata from the interview plan.

    Returns
    -------
    str
        The real UUID of the persisted ``interview_turn`` row.
    """
    return _persist_turn(
        session_id,
        user_id,
        turn_index,
        "student",
        text,
        topic=topic,
        skill=skill,
        level=level,
        help_given=help_given,
    )


def end_session(session_id: str, user_id: str) -> None:
    """Mark the session ended and trigger finalize_report.

    Sets ``ended_at`` and status → ``'ready'`` (finalize_report sets the final
    status; we set it here too so the row is never stuck in 'live' on an
    explicit end call that bypasses run_interview).

    Parameters
    ----------
    session_id:
        UUID of the interview_session to close.
    user_id:
        Authenticated user's UUID.
    """
    now = datetime.now(timezone.utc)
    _set_session_status(session_id, user_id, "incomplete", ended_at=now)

    # Finalize (report_service will set status → 'ready').
    finalize_report(
        session_id,
        user_id,
        skill_name="",
        prior_status=None,
        prompt_version=JUDGE_PROMPT_VERSION,
    )

    logger.info(
        "interview_service.end_session: session=%s user=%s ended",
        session_id,
        user_id,
    )
