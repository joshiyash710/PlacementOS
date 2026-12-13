"""Judge output schema (spec 13.4 / FR-E2, Rule 1).

Four weighted parts, each scored 0-5 with a supporting quote. The Rule-1
invariant is structural: **a part with a non-null score MUST carry a non-empty
quote; otherwise the score is coerced to None (unscoreable).** The AI can never
assert a number it cannot back with the student's own words.

This schema does NOT compute the weighted combination or the skill status —
that is deterministic code in ``api/rules/`` at the service layer (FR-E7). The
judge returns raw per-part scores + quotes + a factual, non-hiring note only.
"""

from __future__ import annotations

from pydantic import BaseModel, model_validator


class Part(BaseModel):
    """One of the four judged parts (0-5) with its supporting quote.

    Invariant (FR-E2 / Rule 1): if ``quote`` is absent/blank, ``score`` is forced
    to ``None`` so the part is treated as unscoreable rather than fabricated. A
    valid scored part therefore always has both a 0-5 score and a real quote.
    """

    score: int | None = None
    quote: str | None = None

    @model_validator(mode="after")
    def _quote_or_unscoreable(self) -> "Part":
        # Normalise a blank/whitespace quote to None first.
        if self.quote is not None and self.quote.strip() == "":
            object.__setattr__(self, "quote", None)
        # Rule 1: no quote -> cannot score this part. Coerce score to None.
        if self.score is not None and self.quote is None:
            object.__setattr__(self, "score", None)
        # Range check only applies when a score survived.
        if self.score is not None and not (0 <= self.score <= 5):
            raise ValueError("Part.score must be between 0 and 5")
        return self

    @property
    def is_scored(self) -> bool:
        """True only when this part has both a score and a supporting quote."""
        return self.score is not None and self.quote is not None


class JudgeResult(BaseModel):
    """The four-part judge verdict (spec 13.4).

    ``verdict`` and ``note`` are factual, grounded, and carry no hiring language
    or selection odds (FR-E5 / Rule 4) — the prompt forbids it; the service may
    additionally scan for odds phrasing.
    """

    technical: Part
    depth: Part
    problem_solving: Part
    practical: Part
    verdict: str
    note: str
