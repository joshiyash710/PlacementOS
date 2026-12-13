"""A mockable fake :class:`LLMProvider` for the AI-workflow caller tests.

Zero network. ``complete_json`` returns a scripted dict (validated against the
caller's schema, so schema invariants like the judge quote-or-null rule are
exercised for real) or raises a scripted exception. ``stream_chat`` yields
scripted deltas. Every call is recorded so tests can assert call-count (e.g. the
coach is exactly ONE batched call) and arguments (task, prompt_version, budgets).
"""

from __future__ import annotations

from typing import Any, Iterator

from pydantic import BaseModel

from api.ai.llm_interface import LLMProvider


class FakeWorkflowLLM(LLMProvider):
    """Scriptable fake. Not a real transport — it never opens a socket."""

    name = "fake"

    def __init__(
        self,
        *,
        json_results: list[dict[str, Any] | Exception] | None = None,
        stream_deltas: list[str] | None = None,
    ) -> None:
        # Each entry is either a dict (fed to schema.model_validate) or an
        # Exception to raise, consumed in order per complete_json call.
        self._json_results = list(json_results or [])
        self._stream_deltas = list(stream_deltas or [])
        self.complete_json_calls: list[dict[str, Any]] = []
        self.stream_chat_calls: list[dict[str, Any]] = []

    def complete_json(
        self,
        task: str,
        system: str,
        user: str,
        schema: type[BaseModel],
        *,
        prompt_version: str,
        max_tokens: int,
        timeout_s: float,
        temperature: float = 0.0,
        seed: int | None = None,
    ) -> BaseModel:
        self.complete_json_calls.append(
            {
                "task": task,
                "system": system,
                "user": user,
                "schema": schema,
                "prompt_version": prompt_version,
                "max_tokens": max_tokens,
                "timeout_s": timeout_s,
                "temperature": temperature,
                "seed": seed,
            }
        )
        if not self._json_results:
            raise AssertionError("FakeWorkflowLLM: no scripted json_result left")
        nxt = self._json_results.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        # Validate against the real schema so schema invariants are exercised.
        return schema.model_validate(nxt)

    def stream_chat(
        self,
        task: str,
        system: str,
        user: str,
        *,
        prompt_version: str,
        max_tokens: int,
        timeout_s: float,
    ) -> Iterator[str]:
        self.stream_chat_calls.append(
            {
                "task": task,
                "system": system,
                "user": user,
                "prompt_version": prompt_version,
                "max_tokens": max_tokens,
                "timeout_s": timeout_s,
            }
        )
        return iter(list(self._stream_deltas))
