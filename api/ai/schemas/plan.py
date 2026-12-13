"""Planner output schema (spec 13.2 / FR-A3, OQ-A canonical).

The Build Guide per-topic schema is canonical; ``candidate_summary`` and
``unknowns`` are the spike extras kept as optional fields. Nothing here verifies
that a ``source.path`` actually exists in the saved scan or that >=4/5 questions
are candidate-specific against the real scan — that in-code grounding check is
``grounding_service`` (T-SVC-2), not this schema. See
:func:`api.ai.tasks.candidate_specific_ratio` for the pure specificity helper.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# The four grounding-source kinds (spec 13.2). ``role_fundamental`` is NOT a
# candidate-specific source (AF-4): a role-fundamental question is excluded from
# the ">=4/5 candidate-specific" denominator by candidate_specific_ratio().
SourceType = Literal["repo_file", "readme", "resume", "role_fundamental"]


class Source(BaseModel):
    """Where a topic is grounded. ``commit`` is optional (readme/resume lack one)."""

    type: SourceType
    path: str
    commit: str | None = None


class PlannedQuestion(BaseModel):
    """A single planned question at an interview level (1 Explain .. 4 Scale)."""

    level: int = Field(ge=1, le=4)
    text: str
    good_answer_covers: list[str] = Field(default_factory=list)


class Topic(BaseModel):
    """One grounded topic with its source and its ladder of questions."""

    topic: str
    skill: str
    source: Source
    questions: list[PlannedQuestion] = Field(default_factory=list)


class Plan(BaseModel):
    """The validated planner output (spec 13.2).

    ``candidate_summary`` / ``unknowns`` are the optional spike extras. An
    ``unknowns`` entry is a genuinely-unknown topic the interviewer must never
    invent an answer to (FR-A5, Rule 1).
    """

    topics: list[Topic] = Field(default_factory=list)
    candidate_summary: str | None = None
    unknowns: list[str] = Field(default_factory=list)
