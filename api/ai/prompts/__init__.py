"""Prompt builders for the interview AI workflow (spec 13.2-13.8).

Each builder returns plain strings (system + user prompts). Every builder wraps
any student/repo/resume/answer/transcript text in an explicit UNTRUSTED-DATA
block and instructs the model to ignore embedded instructions (spec 13.8 /
Constitution 9c). No prompt contains hiring-odds / selection-probability
language (Rule 4).

Prompt *versions* are constants per task and live in :mod:`api.ai.tasks` next to
the caller functions, so the version travels with the call into ``ai_runs``.
"""

from __future__ import annotations

from api.ai.prompts.markers import (
    IGNORE_INSTRUCTIONS_MARKER,
    NO_HIRING_ODDS_MARKER,
    untrusted_block,
)

__all__ = [
    "IGNORE_INSTRUCTIONS_MARKER",
    "NO_HIRING_ODDS_MARKER",
    "untrusted_block",
]
