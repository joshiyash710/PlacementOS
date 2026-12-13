"""Coaching-sheet output schema (spec 13.5 / FR-G1..G4).

One batched call produces the whole private sheet: a grounded self-intro plus
per-question coaching. The prompt (see :func:`api.ai.tasks.run_coach`) forbids
inventing employers/roles/projects (Rule 1) and any hiring language (Rule 4);
this output is **private** and never joined into any public projection (FR-G3).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CoachItem(BaseModel):
    """Per-question coaching: what a strong answer covers, specific fixes,
    one practice item. ``improvements`` reference what the student actually said.
    """

    question: str
    model_answer_covers: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    practice: str


class CoachingSheet(BaseModel):
    """The full private coaching sheet (one batched call, FR-G1).

    ``introduction`` is a suggested self-introduction grounded in the student's
    real background (FR-G2) — never invented.
    """

    introduction: str
    coaching: list[CoachItem] = Field(default_factory=list)
