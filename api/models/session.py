"""Pydantic request/response models for interview sessions.

Covers T-API-1, T-API-2, T-API-7, T-API-8, T-API-9.

IMPORTANT: No hiring-odds / probability field may appear in any response model
(Constitution Rule 4 — absolute prohibition).
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, model_validator


# ---------------------------------------------------------------------------
# Shared sub-models
# ---------------------------------------------------------------------------


class ConsentFlags(BaseModel):
    """Four separate granular consent signals required at session creation.

    Each is independently controlled (FR-I1 — one blanket consent is a violation).
    """

    mic: bool = True
    save_recording: bool = False
    keep_clip: bool = False
    publish_clip: bool = False


class SourceRef(BaseModel):
    """Grounding source reference embedded in a plan topic."""

    type: str  # "repo_file" | "readme" | "resume" | "role_fundamental"
    path: str
    commit: Optional[str] = None


class PlanQuestion(BaseModel):
    """One planned question within a topic."""

    level: int  # 1–4
    text: str
    good_answer_covers: list[str]


class PlanTopic(BaseModel):
    """One grounded topic in the interview plan."""

    topic: str
    skill: str
    source: SourceRef
    questions: list[PlanQuestion]


# ---------------------------------------------------------------------------
# T-API-1 — POST /api/interviews
# ---------------------------------------------------------------------------


class CreateSessionRequest(BaseModel):
    """Request body for creating a new interview session (spec §11.1).

    At least one of github, repo_url, or resume_text is required (FR-A1).
    target_role and consents are optional.
    """

    github: Optional[str] = None
    repo_url: Optional[str] = None
    resume_text: Optional[str] = None
    target_role: Optional[str] = None
    consents: ConsentFlags = ConsentFlags()

    @model_validator(mode="after")
    def _require_grounding_source(self) -> "CreateSessionRequest":
        """Enforce FR-A1: at least one grounding source must be supplied."""
        if not self.github and not self.repo_url and not self.resume_text:
            raise ValueError(
                "At least one grounding source is required: "
                "provide github, repo_url, or resume_text."
            )
        return self


class SessionResponse(BaseModel):
    """Response after a successful session creation (spec §11.1).

    No hiring odds or probability field (Rule 4).
    """

    session_id: str
    status: str = "grounding"
    remaining_today: int
    remaining_source: str = "free-tier quota"


# ---------------------------------------------------------------------------
# T-API-2 — POST /api/interviews/{id}/plan
# ---------------------------------------------------------------------------


class PlanResponse(BaseModel):
    """Response from the grounding planner (spec §11.2).

    No odds field (Rule 4).

    ``candidate_specific_ratio`` is the real verified-specific / total-non-role
    fraction computed by grounding_service.  It is None (Unknown) when no
    meaningful denominator exists (paste-only / all-role-fundamental plan).
    Never a fabricated number (Rule 1).
    """

    topics: list[PlanTopic]
    candidate_summary: Optional[str] = None
    unknowns: Optional[list[str]] = None
    candidate_specific_ratio: Optional[float] = None
    stt_vocab: list[str]


# ---------------------------------------------------------------------------
# T-API-7 — POST /api/interviews/{id}/finish
# ---------------------------------------------------------------------------


class FinishResponse(BaseModel):
    """Immediate response after requesting session finish (spec §11.7)."""

    status: str  # "scoring"


# ---------------------------------------------------------------------------
# T-API-8 — GET /api/interviews/{id}/report
# ---------------------------------------------------------------------------


class FourPartScore(BaseModel):
    """Four-part judge scores for one student turn (spec §12.6, FR-E2).

    No hiring odds or probability field anywhere (Rule 4).
    """

    technical: Optional[int] = None   # 0–5; None when unscored
    depth: Optional[int] = None
    problem_solving: Optional[int] = None
    practical: Optional[int] = None
    weighted: Optional[float] = None  # rules-computed weighted composite


class AnswerReport(BaseModel):
    """Per-answer entry in the final report (spec §11.7)."""

    turn_id: str
    question: str
    answer: str
    scores: FourPartScore
    quotes: dict[str, Optional[str]]  # technical/depth/problem_solving/practical
    verdict: Optional[str] = None
    # Whether a clip was kept for this answer. Drives Proof Card eligibility in
    # the picker (weighted >= 3.5 AND has_clip, FR-F1). Presence only — the clip
    # storage key is never exposed in the report.
    has_clip: bool = False


class SkillUpdate(BaseModel):
    """Deterministic skill-status delta (rules-derived, never AI-fabricated)."""

    skill: str
    old_status: Optional[str] = None
    new_status: Optional[str] = None
    date: Optional[str] = None
    rules_version: str


class ReportResponse(BaseModel):
    """Full interview report (spec §11.7, FR-E4, FR-H3).

    202 → polling still needed; 200 → this model.

    No hiring odds, no probability field (Rule 4 — whitelist discipline).
    """

    answers: list[AnswerReport]
    skill_updates: list[SkillUpdate]
    closing_text: Optional[str] = None
    prompt_version: str
    rules_version: str


# ---------------------------------------------------------------------------
# T-API-9 — POST /api/interviews/{id}/resume
# ---------------------------------------------------------------------------


class ResumeResponse(BaseModel):
    """State returned when resuming a dropped session (spec §11.8)."""

    topic_index: int
    last_question: str
    exchange_tail: list  # list of [question, answer] pairs
