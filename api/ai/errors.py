"""Typed errors for the AI provider layer.

Every failure path through ``llm.*`` / ``stt.*`` surfaces one of these so
callers (services, the LangGraph graph) can map a structured error to a
user-visible state (spec 16: E-9 invalid JSON, E-14 provider outage) without
ever fabricating content (Rule 1). None of these carry personal text.
"""

from __future__ import annotations


class AIError(Exception):
    """Base class for all AI-layer failures."""


class LLMOutputError(AIError):
    """The LLM returned output that failed schema validation after one retry.

    Raised ONLY after the single permitted retry (Constitution 9a) also failed
    to validate against the caller's Pydantic schema. Callers must never treat
    unvalidated output as a result — on this error the answer is marked Unknown
    or the task surfaces an error (spec 13, FR-E2).
    """


class ProviderError(AIError):
    """A transport/upstream failure from a provider (non-retryable or retries
    exhausted). Carries the provider name, an HTTP-ish status when known, and a
    short content-free detail. Maps to spec E-14 (provider outage)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        status: int | None = None,
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status = status
        self.detail = detail


class ProviderTimeoutError(ProviderError):
    """The call exceeded its explicit ``timeout_s`` budget (Constitution 9d)."""


class NoSpeechError(AIError):
    """The STT input was near-silence / contained no real speech.

    A server-side backstop (the client gates too) so near-silence is never sent
    to Whisper, which hallucinates on it (spec FR-C2, E-3). Maps to the API's
    422 ``no_speech_detected`` → the interviewer silently re-asks, no transcript
    entry is written.
    """
