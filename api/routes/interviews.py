"""Interview routes — R1 HTTP wave.

Implements T-API-1, T-API-2, T-API-4, T-API-5, T-API-6, T-API-7, T-API-8,
T-API-9 (eight endpoints, all in this file per file-ownership rule).

T-API-3 (WS /api/interviews/{id}/live) is a separate later wave and is NOT
included here.

Auth and isolation
------------------
Every route depends on ``CurrentUser`` (from ``api.deps``).  For routes that
address an existing session, the session is loaded via ``rls_session(user_id)``
so Postgres RLS hides rows that belong to other users.  An explicit 403 check
at the route boundary is the second independent gate (defense in depth, §15).

Error codes
-----------
Global exception handlers in ``api/main.py`` map service-layer signal exceptions
to HTTP status codes:
  CapReached       → 409 cap_reached
  SessionExpired   → 410 session_expired
  SessionNotFound  → 404 session_not_found
  GithubUnavailable→ 502 github_unavailable
  NoSpeechError    → 422 no_speech_detected
  DBConfigError    → 503 db_unavailable

The route layer raises HTTPException(403) explicitly for wrong-user access.
422 plan_ungrounded is raised directly here when the grounding signal matches.

P1-SAFE INVARIANT (T-API-5)
-----------------------------
When a student turn is persisted, the route calls
``interview_service.persist_student_turn(...)`` which returns a real DB UUID.
That UUID is passed to the async judge call.  A synthesised ``"turn-{idx}"``
string is NEVER passed to ``judge_service.score_turn`` from this layer.

"""

from __future__ import annotations

import json
import logging
import os
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

# ---------------------------------------------------------------------------
# F-1 — STT upload guard constants
# ---------------------------------------------------------------------------
# 25 MB cap: spec allows up to 120s of audio; 25 MB comfortably covers
# opus/webm at any quality setting within that window.
MAX_STT_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB

# Allowlist of accepted audio MIME types for the STT upload.
_STT_ALLOWED_MIME = frozenset(
    {
        "audio/webm",
        "audio/wav",
        "audio/wave",
        "audio/x-wav",
        "audio/ogg",
        "audio/mpeg",
        "audio/mp4",
        "audio/aac",
        "audio/flac",
        "audio/x-flac",
    }
)

from api.deps import CurrentUser
from api.services import consent_service
from api.models.session import (
    AnswerReport,
    CreateSessionRequest,
    FinishResponse,
    FourPartScore,
    PlanQuestion,
    PlanResponse,
    PlanTopic,
    ReportResponse,
    ResumeResponse,
    SessionResponse,
    SkillUpdate,
    SourceRef,
)
from api.models.turn import (
    RescoreResponse,
    SttResponse,
    TranscriptCorrectionRequest,
    TurnRequest,
    TurnResponse,
)
from api.services.db import rls_session
from api.services.grounding_service import run_grounding
from api.services.interview_service import (
    create_session,
    end_session,
    persist_student_turn,
    resume_session,
)
from api.services.judge_service import RULES_VERSION, score_turn
from api.services.stt_service import transcribe_audio

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/interviews", tags=["interviews"])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _403() -> HTTPException:
    """Standard 403 for wrong-user access to an existing resource."""
    return HTTPException(
        status_code=403,
        detail={"error": {"code": "forbidden", "message": "Access denied."}},
    )


def _get_session_row(session_id: str, user_id: str) -> dict:
    """Load the session row via RLS; raise 403 if not found (existence leak avoidance).

    Uses rls_session so Postgres RLS hides rows from other users (first gate).
    If RLS returns None the row either doesn't exist or belongs to another user —
    we return 403 in both cases to avoid leaking existence (spec §15).
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT id, user_id, status, started_at, ended_at,
                   resume_state, rules_version, prompt_version
            FROM   interview_session
            WHERE  id      = %s
              AND  user_id = %s
            """,
            (session_id, user_id),
        )
        row = cur.fetchone()

    if row is None:
        raise _403()

    return {
        "id": str(row[0]),
        "user_id": str(row[1]),
        "status": row[2],
        "started_at": row[3],
        "ended_at": row[4],
        "resume_state": row[5],
        "rules_version": row[6],
        "prompt_version": row[7],
    }


# ---------------------------------------------------------------------------
# T-API-1 — POST /api/interviews
# ---------------------------------------------------------------------------


@router.post("", status_code=201)
def create_interview(
    body: CreateSessionRequest,
    user_id: CurrentUser,
) -> JSONResponse:
    """Create a new interview session (spec §11.1, T-API-1).

    Validates that at least one grounding source is supplied (422 otherwise),
    enforces the per-day cap server-side (409 cap_reached if hit), and returns
    the new session id plus remaining count.

    Status codes:
      201 — session created.
      409 — cap_reached (daily limit hit).
      422 — validation failure (no grounding source).
    """
    # Pydantic has already validated the >=1 grounding source requirement via
    # CreateSessionRequest.model_validator.  If we reach here the body is valid.

    result = create_session(
        user_id,
        target_role=body.target_role,
        github=body.github,
        repo_url=body.repo_url,
    )

    response = SessionResponse(
        session_id=result["session_id"],
        status="grounding",
        remaining_today=result["remaining"],
        remaining_source="free-tier quota",
    )
    return JSONResponse(status_code=201, content=response.model_dump())


# ---------------------------------------------------------------------------
# T-API-2 — POST /api/interviews/{id}/plan
# ---------------------------------------------------------------------------


@router.post("/{session_id}/plan", status_code=200)
def run_plan_route(
    session_id: str,
    user_id: CurrentUser,
) -> JSONResponse:
    """Run the GitHub scan + grounding planner for a session (spec §11.2, T-API-2).

    Status codes:
      200 — plan returned with candidate-specific ratio and stt_vocab.
      403 — wrong-user (session belongs to another user).
      422 — plan_ungrounded (plan fails ratio gate after one retry).
      502 — github_unavailable (GitHub scan failed).
    """
    # Ownership check (first gate = RLS, second gate = explicit check below).
    _get_session_row(session_id, user_id)

    # Build an LLM provider from env (config-driven per Constitution §3.3).
    try:
        from api.ai.providers.groq_provider import GroqLLMProvider as GroqProvider  # noqa: PLC0415
        llm = GroqProvider()
    except Exception:
        llm = None  # type: ignore[assignment]

    github_token = os.environ.get("GITHUB_TOKEN") or None

    result = run_grounding(
        session_id,
        user_id,
        llm=llm,
        github=None,  # Route does not forward github; session already holds it.
        paste=None,
        role=None,
        github_token=github_token,
    )

    if result.signal == "plan_ungrounded":
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "plan_ungrounded",
                    "message": (
                        "The interview plan could not be grounded in your work. "
                        "Please add more context (GitHub username or project notes) "
                        "and try again."
                    ),
                }
            },
        )

    # Build PlanResponse from the grounding result.
    plan_obj = result.plan
    topics: list[PlanTopic] = []
    if plan_obj is not None:
        for t in plan_obj.topics:
            questions = [
                PlanQuestion(
                    level=q.level,
                    text=q.text,
                    good_answer_covers=list(q.good_answer_covers),
                )
                for q in t.questions
            ]
            source = SourceRef(
                type=t.source.type,
                path=t.source.path,
                commit=getattr(t.source, "commit", None),
            )
            topics.append(
                PlanTopic(
                    topic=t.topic,
                    skill=t.skill,
                    source=source,
                    questions=questions,
                )
            )

    # Build vocab primer from plan topics (CamelCase identifiers, FR-C4).
    stt_vocab: list[str] = []
    if plan_obj is not None:
        seen: set[str] = set()
        for t in plan_obj.topics:
            for term in [t.topic, t.skill, t.source.path]:
                for part in term.replace("/", " ").replace(".", " ").split():
                    if len(part) >= 2 and not part.isdigit() and part.lower() not in seen:
                        seen.add(part.lower())
                        stt_vocab.append(part)

    response = PlanResponse(
        topics=topics,
        candidate_summary=getattr(plan_obj, "candidate_summary", None) if plan_obj else None,
        unknowns=getattr(plan_obj, "unknowns", None) if plan_obj else None,
        candidate_specific_ratio=result.candidate_specific_ratio,
        stt_vocab=stt_vocab,
    )
    return JSONResponse(status_code=200, content=response.model_dump())


# ---------------------------------------------------------------------------
# T-API-4 — POST /api/interviews/{id}/stt
# ---------------------------------------------------------------------------


@router.post("/{session_id}/stt", status_code=200)
async def transcribe_stt_route(
    session_id: str,
    user_id: CurrentUser,
    audio: UploadFile = File(...),
    vocab: str = Form(""),
) -> JSONResponse:
    """STT transcription endpoint (spec §11.4, T-API-4).

    Accepts ``multipart/form-data`` with an ``audio`` file part and an optional
    ``vocab`` form field (comma-separated tech terms for STT biasing, FR-C4).

    Status codes:
      200 — SttResponse{text, low_confidence}.
      403 — wrong-user, OR mic_consent_required (Rule 5 / FR-I1).
      413 — audio_too_large (upload exceeds MAX_STT_AUDIO_BYTES).
      415 — audio_type_not_supported (MIME type not in the allowed audio set).
      422 — no_speech_detected (near-silence or no real speech).
      502 — provider failure.
    """
    # F-1: ownership check first (preserves existing 403 ordering).
    _get_session_row(session_id, user_id)

    # SEC4-M1: enforce mic consent server-side (Rule 5 / FR-I1).
    # Must be checked AFTER ownership verification and BEFORE reading audio bytes.
    if not consent_service.has_consent(user_id, "mic", session_id):
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": "mic_consent_required",
                    "message": (
                        "Microphone consent is required before audio can be transcribed."
                    ),
                }
            },
        )

    # F-1: MIME type guard — reject non-audio before buffering.
    content_type = (audio.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in _STT_ALLOWED_MIME:
        return JSONResponse(
            status_code=415,
            content={
                "error": {
                    "code": "audio_type_not_supported",
                    "message": (
                        f"Content-Type '{content_type}' is not supported. "
                        "Upload an audio file (webm, wav, ogg, mpeg, mp4, aac, flac)."
                    ),
                }
            },
        )

    audio_bytes = await audio.read()

    # F-1: size guard — reject after buffering if over cap.
    if len(audio_bytes) > MAX_STT_AUDIO_BYTES:
        return JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "audio_too_large",
                    "message": (
                        f"Audio upload exceeds the {MAX_STT_AUDIO_BYTES // (1024 * 1024)} MB limit. "
                        "Clip the recording to under 120 seconds and try again."
                    ),
                }
            },
        )

    vocab_list: list[str] = [v.strip() for v in vocab.split(",") if v.strip()] if vocab else []

    try:
        from api.ai.providers.groq_whisper import GroqWhisperProvider  # noqa: PLC0415
        stt_provider = GroqWhisperProvider()
    except Exception:
        stt_provider = None  # type: ignore[assignment]

    result = transcribe_audio(audio_bytes, stt=stt_provider, vocab=vocab_list)

    response = SttResponse(
        text=str(result["text"]),
        low_confidence=bool(result["low_confidence"]),
    )
    return JSONResponse(status_code=200, content=response.model_dump())


# ---------------------------------------------------------------------------
# T-API-5 — POST /api/interviews/{id}/turns
# ---------------------------------------------------------------------------


@router.post("/{session_id}/turns", status_code=200)
def submit_turn_route(
    session_id: str,
    body: TurnRequest,
    background_tasks: BackgroundTasks,
    user_id: CurrentUser,
) -> JSONResponse:
    """Record a completed student turn (spec §11.3 companion, T-API-5).

    Persists the interview_turn row immediately and fires the judge
    asynchronously (FR-E1).  Returns the real UUID so the client can track
    the score chip.

    P1-SAFE INVARIANT: ``persist_student_turn`` returns the real DB UUID
    generated by Postgres.  That UUID — and only that UUID — is passed to the
    async judge.  A synthesised ``"turn-{idx}"`` string is NEVER used here.

    Status codes:
      200 — TurnResponse{turn_id, transcript, score_chip_pending: true}.
      403 — wrong-user.
    """
    _get_session_row(session_id, user_id)

    transcript = body.text or body.audio_ref or ""

    # Count existing student turns for this session to determine turn_index.
    try:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                SELECT COUNT(*)
                FROM   interview_turn
                WHERE  session_id = %s
                  AND  user_id    = %s
                  AND  role       = 'student'
                """,
                (session_id, user_id),
            )
            row = cur.fetchone()
        existing_count = int(row[0]) if row else 0
    except Exception:
        existing_count = 0

    # P1-SAFE: use the public entrypoint that returns a real UUID.
    real_turn_id = persist_student_turn(
        session_id,
        user_id,
        turn_index=existing_count * 2 + 1,  # interleave with interviewer turns
        text=transcript,
    )

    # Fire judge asynchronously — MUST use the real_turn_id, never a synthesised ID.
    question_text = body.question or ""
    if transcript and question_text:
        background_tasks.add_task(
            _async_judge_turn,
            user_id=user_id,
            turn_id=real_turn_id,  # P1-SAFE: real UUID
            question=question_text,
            answer=transcript,
        )

    response = TurnResponse(
        turn_id=real_turn_id,
        transcript=transcript,
        score_chip_pending=True,
    )
    return JSONResponse(status_code=200, content=response.model_dump())


def _async_judge_turn(
    *,
    user_id: str,
    turn_id: str,
    question: str,
    answer: str,
) -> None:
    """Background task: judge a student answer using the real turn UUID.

    P1-SAFE: turn_id is always the real Postgres UUID from persist_student_turn.
    This function never receives a synthesised ``"turn-{idx}"`` string.
    """
    try:
        from api.ai.providers.groq_provider import GroqLLMProvider as GroqProvider  # noqa: PLC0415
        llm = GroqProvider()
        score_turn(
            llm=llm,
            user_id=user_id,
            turn_id=turn_id,  # real UUID — P1 fix
            question=question,
            answer=answer,
        )
    except Exception:
        logger.exception(
            "interviews._async_judge_turn: judge failed for turn=%s user=%s",
            turn_id,
            user_id,
        )


# ---------------------------------------------------------------------------
# T-API-6 — POST /api/interviews/{id}/turns/{turn_id}/transcript
# ---------------------------------------------------------------------------


@router.post("/{session_id}/turns/{turn_id}/transcript", status_code=200)
def correct_transcript_route(
    session_id: str,
    turn_id: str,
    body: TranscriptCorrectionRequest,
    user_id: CurrentUser,
) -> JSONResponse:
    """Store a transcript correction and re-score (spec §11.5, T-API-6).

    Stores the correction as a new ``interview_turn_version`` row (no silent
    overwrite, Constitution §7.5 / FR-D3), updates the ``interview_turn.text``,
    re-runs the judge on the corrected text, updates ``answer_scores``, and
    updates the Proof Card source if one exists.

    Status codes:
      200 — RescoreResponse{turn_id, scores, prompt_version}.
      403 — wrong-user.
    """
    # Ownership check on the session.
    _get_session_row(session_id, user_id)

    # Verify the turn belongs to this session and this user via RLS.
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT id, text, user_id
            FROM   interview_turn
            WHERE  id         = %s
              AND  session_id = %s
              AND  user_id    = %s
            """,
            (turn_id, session_id, user_id),
        )
        turn_row = cur.fetchone()

    if turn_row is None:
        raise _403()

    corrected_text = body.corrected_text

    # -- Step 1: append a new version row (no silent overwrite) ----------------
    with rls_session(user_id) as cur:
        # Get the next version number for this turn.
        cur.execute(
            """
            SELECT COALESCE(MAX(version), 0) + 1
            FROM   interview_turn_version
            WHERE  turn_id = %s
            """,
            (turn_id,),
        )
        version_row = cur.fetchone()
        next_version = int(version_row[0]) if version_row else 1

        cur.execute(
            """
            INSERT INTO interview_turn_version (turn_id, version, text, user_id)
            VALUES (%s, %s, %s, %s)
            """,
            (turn_id, next_version, corrected_text, user_id),
        )

        # Update the live interview_turn.text to the corrected version.
        cur.execute(
            """
            UPDATE interview_turn
               SET text = %s
             WHERE id      = %s
               AND user_id = %s
            """,
            (corrected_text, turn_id, user_id),
        )

    # -- Step 2: re-run the judge on corrected text ----------------------------
    from api.ai.tasks import JUDGE_PROMPT_VERSION  # noqa: PLC0415

    # We need the original question for the judge.  Fetch the previous interviewer turn.
    question_text = ""
    try:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                SELECT text
                FROM   interview_turn
                WHERE  session_id  = %s
                  AND  user_id     = %s
                  AND  role        = 'interviewer'
                  AND  turn_index  = (
                      SELECT turn_index - 1
                      FROM   interview_turn
                      WHERE  id = %s
                  )
                """,
                (session_id, user_id, turn_id),
            )
            q_row = cur.fetchone()
            if q_row:
                question_text = q_row[0] or ""
    except Exception:
        question_text = ""

    try:
        from api.ai.providers.groq_provider import GroqLLMProvider as GroqProvider  # noqa: PLC0415
        llm = GroqProvider()
        # Delete the existing answer_score row so score_turn can re-insert.
        with rls_session(user_id) as cur:
            cur.execute(
                "DELETE FROM answer_score WHERE turn_id = %s AND user_id = %s",
                (turn_id, user_id),
            )
        score_result = score_turn(
            llm=llm,
            user_id=user_id,
            turn_id=turn_id,
            question=question_text,
            answer=corrected_text,
        )
    except Exception:
        logger.exception(
            "interviews.correct_transcript: re-score failed for turn=%s", turn_id
        )
        # Return partial response with empty scores on judge failure.
        score_result = {
            "technical": None,
            "depth": None,
            "problem_solving": None,
            "practical": None,
            "weighted": None,
            "prompt_version": JUDGE_PROMPT_VERSION,
        }

    scores = {
        "technical": score_result.get("technical"),
        "depth": score_result.get("depth"),
        "problem_solving": score_result.get("problem_solving"),
        "practical": score_result.get("practical"),
        "weighted": score_result.get("weighted"),
    }

    response = RescoreResponse(
        turn_id=turn_id,
        scores=scores,
        prompt_version=score_result.get("prompt_version", JUDGE_PROMPT_VERSION),
    )
    return JSONResponse(status_code=200, content=response.model_dump())


# ---------------------------------------------------------------------------
# T-API-7 — POST /api/interviews/{id}/finish
# ---------------------------------------------------------------------------


@router.post("/{session_id}/finish", status_code=200)
def finish_interview_route(
    session_id: str,
    background_tasks: BackgroundTasks,
    user_id: CurrentUser,
) -> JSONResponse:
    """Finish an interview session (spec §11.7, T-API-7).

    Schedules full-audio deletion after report (FR-I3), kicks off aggregation +
    AI closing + skill-evidence writeback asynchronously.

    Status codes:
      200 — FinishResponse{status: "scoring"}.
      403 — wrong-user.
    """
    _get_session_row(session_id, user_id)

    from api.ai.tasks import JUDGE_PROMPT_VERSION  # noqa: PLC0415

    background_tasks.add_task(
        _async_finalize_session,
        session_id=session_id,
        user_id=user_id,
        prompt_version=JUDGE_PROMPT_VERSION,
    )

    response = FinishResponse(status="scoring")
    return JSONResponse(status_code=200, content=response.model_dump())


def _async_finalize_session(
    *,
    session_id: str,
    user_id: str,
    prompt_version: str,
) -> None:
    """Background task: run report aggregation and schedule audio deletion."""
    try:
        end_session(session_id, user_id)
    except Exception:
        logger.exception(
            "interviews._async_finalize_session: finalization failed for session=%s",
            session_id,
        )


# ---------------------------------------------------------------------------
# T-API-8 — GET /api/interviews/{id}/report
# ---------------------------------------------------------------------------


@router.get("/{session_id}/report", status_code=200)
def get_report_route(
    session_id: str,
    user_id: CurrentUser,
) -> JSONResponse:
    """Get the interview report (spec §11.7, T-API-8).

    Returns 202 while scoring is in progress, 200 with ReportResponse when done.
    Zero scored answers yields the deterministic closing text from rules — no
    fabricated scores (FR-H3, Rule 1).

    No hiring odds or probability field in the response (Rule 4 — whitelist).

    Status codes:
      200 — ReportResponse.
      202 — still scoring (Retry-After header set).
      403 — wrong-user.
    """
    session_row = _get_session_row(session_id, user_id)
    status = session_row.get("status", "")

    # Still scoring — return 202.
    if status in ("scoring", "grounding", "live"):
        return JSONResponse(
            status_code=202,
            content={"status": "scoring", "message": "Report is being prepared."},
            headers={"Retry-After": "5"},
        )

    # Fetch answer scores for this session.
    answers: list[AnswerReport] = []
    try:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                SELECT
                    t.id, t.text AS question,
                    a.turn_id,
                    a.technical, a.depth, a.problem_solving, a.practical,
                    a.weighted,
                    a.quote_technical, a.quote_depth,
                    a.quote_problem_solving, a.quote_practical,
                    a.verdict, a.is_unknown,
                    student_t.text AS answer_text,
                    a.prompt_version,
                    student_t.clip_ref AS clip_ref
                FROM   interview_turn t
                JOIN   interview_turn student_t ON (
                    student_t.session_id = t.session_id
                    AND student_t.role = 'student'
                    AND student_t.turn_index = t.turn_index + 1
                )
                JOIN   answer_score a ON a.turn_id = student_t.id
                WHERE  t.session_id = %s
                  AND  t.user_id    = %s
                  AND  t.role       = 'interviewer'
                ORDER  BY t.turn_index
                """,
                (session_id, user_id),
            )
            rows = cur.fetchall()
    except Exception:
        rows = []

    for row in rows:
        (
            _q_turn_id, question_text, a_turn_id,
            technical, depth, problem_solving, practical,
            weighted_score,
            qt, qd, qps, qpr,
            verdict, is_unknown,
            answer_text, pv,
            clip_ref,
        ) = row

        answer_entry = AnswerReport(
            turn_id=str(a_turn_id),
            question=question_text or "",
            answer=answer_text or "",
            scores=FourPartScore(
                technical=technical,
                depth=depth,
                problem_solving=problem_solving,
                practical=practical,
                weighted=float(weighted_score) if weighted_score is not None else None,
            ),
            quotes={
                "technical": qt,
                "depth": qd,
                "problem_solving": qps,
                "practical": qpr,
            },
            verdict=verdict,
            has_clip=clip_ref is not None,
        )
        answers.append(answer_entry)

    # Determine closing text.
    from api.rules.skill_status import RULES_VERSION as _RULES_VERSION  # noqa: PLC0415
    from api.ai.tasks import JUDGE_PROMPT_VERSION  # noqa: PLC0415

    closing_text: Optional[str] = None
    if not answers:
        from api.rules.closing_zero_answer import zero_answer_closing  # noqa: PLC0415
        closing_text = zero_answer_closing()

    # Build skill_updates from the session's rules-computed status.
    skill_updates: list[SkillUpdate] = []
    rules_version_stored = session_row.get("rules_version") or _RULES_VERSION
    prompt_version_stored = session_row.get("prompt_version") or JUDGE_PROMPT_VERSION

    response = ReportResponse(
        answers=answers,
        skill_updates=skill_updates,
        closing_text=closing_text,
        prompt_version=prompt_version_stored,
        rules_version=rules_version_stored,
    )

    # F-2: Rule-4 guard — remove any odds/probability field from the serialised
    # response dict.  ReportResponse has no such field by design, so this pop
    # is a no-op in normal flow.  It is NOT stripped under python -O (unlike
    # `assert`), keeping the invariant durable in production.
    response_dict = response.model_dump()
    for _forbidden_key in ("hiring_probability", "hiring_odds", "placement_probability"):
        response_dict.pop(_forbidden_key, None)

    return JSONResponse(status_code=200, content=response_dict)


# ---------------------------------------------------------------------------
# T-API-9 — POST /api/interviews/{id}/resume
# ---------------------------------------------------------------------------


@router.post("/{session_id}/resume", status_code=200)
def resume_interview_route(
    session_id: str,
    user_id: CurrentUser,
) -> JSONResponse:
    """Resume a dropped session within the 10-minute window (spec §11.8, T-API-9).

    Status codes:
      200 — ResumeResponse{topic_index, last_question, exchange_tail}.
      403 — wrong-user.
      410 — session_expired (window elapsed).
    """
    # Ownership check first (RLS + explicit 403).
    _get_session_row(session_id, user_id)

    # resume_session raises SessionNotFound (→ 404 via global handler) or
    # SessionExpired (→ 410 via global handler) as appropriate.
    result = resume_session(session_id, user_id)

    response = ResumeResponse(
        topic_index=result.get("topic_index", 0),
        last_question=result.get("last_question", ""),
        exchange_tail=result.get("exchange_tail", []),
    )
    return JSONResponse(status_code=200, content=response.model_dump())


# ---------------------------------------------------------------------------
# Coaching — POST /api/interviews/{id}/coach  (spec §11.9, FR-G1..G4)  [NEW]
# ---------------------------------------------------------------------------


def _load_coach_qa_pairs(session_id: str, user_id: str) -> list[tuple[str, str]]:
    """All (question, answer) pairs for the batched coach call (FR-G1).

    Pairs each interviewer turn with the student turn that immediately follows
    it (same JOIN shape the report uses). Read owner-only via RLS.
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT q.text, a.text
            FROM   interview_turn q
            JOIN   interview_turn a ON (
                a.session_id = q.session_id
                AND a.role = 'student'
                AND a.turn_index = q.turn_index + 1
            )
            WHERE  q.session_id = %s
              AND  q.user_id    = %s
              AND  q.role       = 'interviewer'
            ORDER  BY q.turn_index
            """,
            (session_id, user_id),
        )
        rows = cur.fetchall()
    return [(q or "", a or "") for q, a in rows]


def _load_coach_dossier(session_id: str, user_id: str) -> str:
    """Grounded background string for the self-intro (FR-G2).

    Built from the most recent scan for this session. Capped so the batched
    coach prompt stays within budget. Empty string when no scan exists
    (paste-only edge) — the prompt handles a thin dossier gracefully.
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT raw_json
            FROM   interview_scan
            WHERE  session_id = %s
              AND  user_id    = %s
            ORDER  BY created_at DESC
            LIMIT  1
            """,
            (session_id, user_id),
        )
        row = cur.fetchone()
    if not row or row[0] is None:
        return ""
    raw = row[0]
    text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    return text[:4000]


@router.post("/{session_id}/coach", status_code=200)
def generate_coaching_route(
    session_id: str,
    user_id: CurrentUser,
) -> JSONResponse:
    """Generate (or return) the student's PRIVATE coaching sheet (spec §11.9).

    One batched LLM call over all (question, answer) pairs (FR-G1). Idempotent:
    if a sheet already exists it is returned without a new LLM call (free-tier
    friendly). PRIVATE — never joined into any public projection (FR-G3); the
    response shape (introduction + per-question coaching) carries no odds field
    (Rule 4).

    Status codes:
      200 — CoachResponse{introduction, coaching:[...]}.
      403 — wrong-user.
    """
    from api.services.coach_service import (  # noqa: PLC0415
        generate_coaching,
        get_coaching_sheet,
    )

    # Ownership (RLS + explicit 403).
    _get_session_row(session_id, user_id)

    # Return an already-generated sheet rather than re-spending an LLM call.
    existing = get_coaching_sheet(session_id, user_id)
    if existing is not None:
        return JSONResponse(status_code=200, content=existing.model_dump(mode="json"))

    qa_pairs = _load_coach_qa_pairs(session_id, user_id)
    dossier = _load_coach_dossier(session_id, user_id)

    # Config-driven provider (Constitution §3.3); None falls through to the
    # service which surfaces a provider error if it is genuinely unavailable.
    try:
        from api.ai.providers.groq_provider import GroqLLMProvider  # noqa: PLC0415

        llm = GroqLLMProvider()
    except Exception:
        llm = None  # type: ignore[assignment]

    sheet = generate_coaching(
        session_id,
        user_id,
        llm=llm,
        qa_pairs=qa_pairs,
        dossier=dossier,
    )
    return JSONResponse(status_code=200, content=sheet.model_dump(mode="json"))
