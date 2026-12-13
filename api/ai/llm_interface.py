"""The single internal LLM interface (Constitution 3.3, spec FR-J1).

All LLM calls in the product go through :class:`LLMProvider`. Groq and Gemini
are concrete implementations behind it; a provider swap is a config change
(see :mod:`api.ai.provider_config`), never a call-site change.

Two primitive methods only:

* :meth:`LLMProvider.complete_json` — a schema-validated structured call. The
  feature-specific helpers (``plan`` / ``judge`` / ``coach`` / ``card``, spec
  13.2-13.6) are thin callers of this with their own system/user prompt and
  Pydantic schema; they belong to T-AI-WF and are intentionally NOT implemented
  here. See :class:`StructuredCall` for the documented extension point.
* :meth:`LLMProvider.stream_chat` — the streamed interviewer reply (spec 13.3).

Every implementation MUST (Constitution 9, spec 13 / FR-J3/J7/J8):
  - enforce the explicit ``timeout_s`` and ``max_tokens`` budget;
  - retry once with backoff on 429/500/502/503, else raise a typed error;
  - validate ``complete_json`` output against ``schema``, retry once on
    validation failure, then raise :class:`~api.ai.errors.LLMOutputError`
    (never return unvalidated output);
  - log one content-free ``ai_runs`` record per call (the six fields only).

NOTE (FR-J9, T-PRIV-4): free-tier Gemini output may be human-reviewed by Google.
Until a paid tier + data-protection review, only owner/consented anonymised data
may be routed through the Gemini provider (Constitution 11.6).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterator, Protocol, TypeVar

from pydantic import BaseModel

TModel = TypeVar("TModel", bound=BaseModel)


class StructuredCall(Protocol):
    """Documented extension point for the T-AI-WF helpers.

    A ``plan()`` / ``judge()`` / ``coach()`` / ``card()`` helper is just a
    callable that builds its task-specific ``system`` + ``user`` prompt and
    its Pydantic ``schema``, then delegates to
    :meth:`LLMProvider.complete_json`. Keeping those prompts out of this
    transport layer is deliberate: the interface knows nothing about interview
    semantics, only about validated JSON transport.
    """

    def __call__(self, provider: "LLMProvider", **kwargs) -> BaseModel: ...


class LLMProvider(ABC):
    """Abstract LLM transport. One concrete subclass per vendor."""

    #: Short, stable provider name used in error payloads (e.g. "groq").
    name: str

    @abstractmethod
    def complete_json(
        self,
        task: str,
        system: str,
        user: str,
        schema: type[TModel],
        *,
        prompt_version: str,
        max_tokens: int,
        timeout_s: float,
        temperature: float = 0.0,
        seed: int | None = None,
    ) -> TModel:
        """Run a structured call and return an instance of ``schema``.

        Contract (enforced by every implementation):
          - the provider is asked for a JSON object;
          - the response is parsed and validated against ``schema``;
          - on a transport error with status in {429,500,502,503} the call is
            retried exactly once with backoff, then a
            :class:`~api.ai.errors.ProviderError` is raised;
          - on a JSON-parse / schema-validation failure the call is retried
            exactly once, then :class:`~api.ai.errors.LLMOutputError` is raised;
          - ``timeout_s`` and ``max_tokens`` are passed through and enforced;
          - exactly one content-free ``ai_runs`` record is logged (ok reflects
            the final outcome).

        ``task`` is one of the six ``ai_runs`` tasks. ``prompt_version`` is
        stamped on the log so a changed prompt is explainable (Constitution 7.4).
        """
        raise NotImplementedError

    @abstractmethod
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
        """Yield content deltas as the model generates them (spec 13.3 / FR-B6).

        Used only by the interviewer turn so the browser can speak the first
        sentence while the rest is still being written. Enforces the same
        ``timeout_s`` / ``max_tokens`` budget and logs one ``ai_runs`` record
        when the stream completes (or fails).
        """
        raise NotImplementedError
