"""Proof Card text schema (spec 13.6 / FR-F4, Rules 1 & 4).

The AI writes ONLY the skill label + factual claim, grounded strictly in the
Q&A. Two hard validators *raise* on violation:

- ``skill`` <= 6 words,
- ``claim`` <= 28 words.

On any validation/LLM failure the caller returns a deterministic,
question-derived label via :func:`api.ai.tasks.fallback_card_text`, so card
creation never hard-fails (FR-F4). The score + rules-derived status come from
``api/rules/``, not from this schema (FR-F1).
"""

from __future__ import annotations

from pydantic import BaseModel, field_validator

SKILL_MAX_WORDS = 6
CLAIM_MAX_WORDS = 28


def _word_count(text: str) -> int:
    return len(text.split())


class CardText(BaseModel):
    """The AI-written label + claim for a Proof Card.

    Raises on an over-length ``skill`` (>6 words) or ``claim`` (>28 words). The
    length caps keep the public card honest and scannable (FR-F3b).
    """

    skill: str
    claim: str

    @field_validator("skill")
    @classmethod
    def _skill_within_six_words(cls, v: str) -> str:
        if _word_count(v) > SKILL_MAX_WORDS:
            raise ValueError(
                f"skill must be <= {SKILL_MAX_WORDS} words (got {_word_count(v)})"
            )
        return v

    @field_validator("claim")
    @classmethod
    def _claim_within_twentyeight_words(cls, v: str) -> str:
        if _word_count(v) > CLAIM_MAX_WORDS:
            raise ValueError(
                f"claim must be <= {CLAIM_MAX_WORDS} words (got {_word_count(v)})"
            )
        return v
