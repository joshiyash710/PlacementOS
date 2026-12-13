"""The ``ai_runs`` observability sink (Constitution 15, spec 12.10 / FR-J7).

Every AI call logs EXACTLY six fields — ``task, model, prompt_version, tokens,
ms, ok`` — and **never any personal text** (no transcript, no resume, no answer,
no quote). That invariant is made *structurally* impossible to violate here:
``AiRunRecord`` is a frozen dataclass with those six fields and nothing else,
and ``AiRunSink.record`` only accepts an ``AiRunRecord``. There is no free-text
content field to pass, so a caller cannot smuggle personal text into the log.

A Supabase-backed sink that writes the ``ai_run`` table comes later (service
layer); this module only defines the content-free contract plus two trivial
sinks (null + in-memory) so the providers are testable without a DB.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, fields
from typing import Literal

# The six tasks the interview feature logs (spec 12.10).
AiTask = Literal["plan", "chat", "stt", "judge", "coach", "card"]

# The exact, frozen set of allowed field names. Enforced by a module-level
# assertion below so a future edit that adds a field trips immediately.
ALLOWED_FIELDS = frozenset(
    {"task", "model", "prompt_version", "tokens", "ms", "ok"}
)


@dataclass(frozen=True)
class AiRunRecord:
    """One row of ``ai_runs``. SIX fields only — no content column exists.

    - ``task``: which AI task ran (plan|chat|stt|judge|coach|card).
    - ``model``: the concrete model id (e.g. ``openai/gpt-oss-120b``).
    - ``prompt_version``: version of the prompt that produced the call.
    - ``tokens``: total tokens used (0 when the provider did not report usage).
    - ``ms``: wall-clock duration in milliseconds.
    - ``ok``: whether the call succeeded (False on error / failed validation).

    There is deliberately NO field for text, content, answer, quote, transcript,
    or resume. Do not add one (a CI lint also asserts this — spec 19 / T-PRIV-2).
    """

    task: str
    model: str
    prompt_version: str
    tokens: int
    ms: int
    ok: bool


# Fail loudly at import time if anyone adds a seventh (e.g. content) field.
assert {f.name for f in fields(AiRunRecord)} == ALLOWED_FIELDS, (
    "ai_runs record must carry ONLY the six content-free fields "
    "(Constitution 15 / FR-J7) — a field was added or renamed."
)


class AiRunSink(ABC):
    """Injectable destination for ``ai_runs`` records.

    The interface accepts only an :class:`AiRunRecord`, so it is structurally
    impossible to pass personal text through it. Providers depend on this
    abstraction, not on a concrete DB, so the layer is testable without Supabase.
    """

    @abstractmethod
    def record(self, run: AiRunRecord) -> None:  # pragma: no cover - interface
        """Persist one content-free run record."""
        raise NotImplementedError


class NullAiRunSink(AiRunSink):
    """Default no-op sink. Used when no observability sink is wired yet."""

    def record(self, run: AiRunRecord) -> None:
        return None


class InMemoryAiRunSink(AiRunSink):
    """Collects records in a list. For tests and local inspection only."""

    def __init__(self) -> None:
        self.runs: list[AiRunRecord] = []

    def record(self, run: AiRunRecord) -> None:
        self.runs.append(run)
