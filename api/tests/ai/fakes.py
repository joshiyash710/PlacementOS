"""Fake SDK clients + a schema for unit tests (no real network calls).

These mimic the minimal surface the providers use so tests exercise retry,
timeout, token-passthrough, validation, and logging WITHOUT touching Groq or
Gemini. Nothing here opens a socket.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from pydantic import BaseModel


class PlanLike(BaseModel):
    """A small schema standing in for a real T-AI-WF plan/judge schema."""

    topic: str
    skill: str


class FakeHTTPError(Exception):
    """Mimics an SDK HTTP error carrying a status code."""

    def __init__(self, status_code: int, message: str = "upstream error") -> None:
        super().__init__(message)
        self.status_code = status_code


class FakeTimeoutError(Exception):
    """Name contains 'timeout' so the providers' _is_timeout() detects it."""


def _chat_response(content: str, total_tokens: int) -> Any:
    message = SimpleNamespace(content=content)
    choice = SimpleNamespace(message=message)
    usage = SimpleNamespace(total_tokens=total_tokens)
    return SimpleNamespace(choices=[choice], usage=usage)


class FakeGroqCompletions:
    def __init__(self, parent: "FakeGroqClient") -> None:
        self._p = parent

    def create(self, **kwargs: Any) -> Any:
        self._p.calls.append(kwargs)
        # Raise a scripted error for this attempt if one is queued.
        if self._p.errors:
            err = self._p.errors.pop(0)
            if err is not None:
                raise err
        if kwargs.get("stream"):
            return iter(self._p.stream_chunks)
        content = self._p.contents.pop(0) if self._p.contents else "{}"
        tokens = self._p.tokens.pop(0) if self._p.tokens else 0
        return _chat_response(content, tokens)


class FakeGroqChat:
    def __init__(self, parent: "FakeGroqClient") -> None:
        self.completions = FakeGroqCompletions(parent)


class FakeGroqClient:
    """Configurable fake of ``groq.Groq`` chat surface.

    - ``contents``: queued JSON strings returned per non-stream create().
    - ``tokens``: queued total_tokens per create().
    - ``errors``: queued exceptions (or None to not raise) per create(), applied
      in order — lets a test script "429 then success".
    - ``stream_chunks``: chunks yielded for a stream=True create().
    """

    def __init__(
        self,
        *,
        contents: list[str] | None = None,
        tokens: list[int] | None = None,
        errors: list[Exception | None] | None = None,
        stream_chunks: list[Any] | None = None,
    ) -> None:
        self.contents = list(contents or [])
        self.tokens = list(tokens or [])
        self.errors = list(errors or [])
        self.stream_chunks = list(stream_chunks or [])
        self.calls: list[dict[str, Any]] = []
        self.chat = FakeGroqChat(self)


def stream_chunk(text: str) -> Any:
    delta = SimpleNamespace(content=text)
    choice = SimpleNamespace(delta=delta)
    return SimpleNamespace(choices=[choice])


# -- Whisper fake ---------------------------------------------------------


class FakeTranscriptions:
    def __init__(self, parent: "FakeWhisperClient") -> None:
        self._p = parent

    def create(self, **kwargs: Any) -> Any:
        self._p.calls.append(kwargs)
        if self._p.errors:
            err = self._p.errors.pop(0)
            if err is not None:
                raise err
        text = self._p.texts.pop(0) if self._p.texts else ""
        return SimpleNamespace(text=text)


class FakeWhisperAudio:
    def __init__(self, parent: "FakeWhisperClient") -> None:
        self.transcriptions = FakeTranscriptions(parent)


class FakeWhisperClient:
    def __init__(
        self,
        *,
        texts: list[str] | None = None,
        errors: list[Exception | None] | None = None,
    ) -> None:
        self.texts = list(texts or [])
        self.errors = list(errors or [])
        self.calls: list[dict[str, Any]] = []
        self.audio = FakeWhisperAudio(self)
