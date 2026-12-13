"""Pydantic output schemas for the interview AI workflow (spec 13.2-13.6).

These are the *contract* types the thin caller functions in
:mod:`api.ai.tasks` hand to :meth:`LLMProvider.complete_json`, which validates
the model's JSON against them (retry-once-then-raise is already done inside the
provider). They encode the Rule-1 invariants structurally where possible:

- :class:`JudgeResult` — a scored part with no supporting quote is coerced to
  ``score=None`` (unscoreable), so the LLM cannot assert a number it cannot
  back with the student's own words (spec 13.4 / FR-E2 / Rule 1).
- :class:`CardText` — ``skill`` <= 6 words and ``claim`` <= 28 words are hard
  validators that *raise* on violation (spec 13.6 / FR-F4); the caller falls
  back to a deterministic question-derived label so card creation never
  hard-fails.

No scoring maths lives here — the weighted score + skill status come from
``api/rules/`` in the service layer (FR-E7), never from the AI.
"""

from __future__ import annotations

from api.ai.schemas.card import CardText
from api.ai.schemas.coach import CoachingSheet, CoachItem
from api.ai.schemas.judge import JudgeResult, Part
from api.ai.schemas.plan import Plan, PlannedQuestion, Source, Topic

__all__ = [
    "Plan",
    "Topic",
    "Source",
    "PlannedQuestion",
    "JudgeResult",
    "Part",
    "CoachingSheet",
    "CoachItem",
    "CardText",
]
