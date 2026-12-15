"""Pydantic request/response models for interview turns.

Covers T-API-4 (STT), T-API-5 (turns), T-API-6 (transcript correction).

No hiring-odds / probability field may appear in any response model
(Constitution Rule 4 — absolute prohibition).
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# T-API-4 — POST /api/interviews/{id}/stt
# ---------------------------------------------------------------------------


class SttResponse(BaseModel):
    """STT transcription result (spec §11.4)."""

    text: str
    low_confidence: bool


# ---------------------------------------------------------------------------
# T-API-5 — POST /api/interviews/{id}/turns
# ---------------------------------------------------------------------------


class ClientVad(BaseModel):
    """Client-side VAD measurements sent with each turn."""

    speech_ms: int = 0  # milliseconds of detected speech


class TurnRequest(BaseModel):
    """Request body for submitting a completed student turn (spec §11.3 companion)."""

    kind: Literal["audio", "text"]
    audio_ref: Optional[str] = None   # storage key when kind="audio"
    text: Optional[str] = None        # student text when kind="text"
    client_vad: ClientVad = ClientVad()

    # question/transcript for judging — the client echoes back what was shown
    question: Optional[str] = None    # the interviewer question text


class TurnResponse(BaseModel):
    """Immediate response after recording a student turn (spec §11.3).

    Judge runs asynchronously; score_chip_pending is always True at this point.
    No hiring odds / probability field (Rule 4).
    """

    turn_id: str
    transcript: str
    score_chip_pending: bool = True


# ---------------------------------------------------------------------------
# T-API-6 — POST /api/interviews/{id}/turns/{turn_id}/transcript
# ---------------------------------------------------------------------------


class TranscriptCorrectionRequest(BaseModel):
    """Request body for correcting a turn transcript (spec §11.5)."""

    corrected_text: str


class RescoreResponse(BaseModel):
    """Response after a transcript correction + re-score (spec §11.5).

    No hiring odds / probability field (Rule 4).
    """

    turn_id: str
    scores: dict  # FourPartScore-like dict
    prompt_version: str
