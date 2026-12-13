"""Provider selection factory (Constitution 3.3, spec 13 / OQ-F).

The concrete LLM/STT provider is chosen HERE from configuration, never at a
call site — so a provider swap is a config change and the rest of the code does
not care which vendor is live (free-tier limits change often).

Env:
  - ``LLM_PROVIDER`` — ``"groq"`` (default) | ``"gemini"``. Default is ``groq``
    per the manager's C-1 capacity note (Gemini Flash's free tier is ~20/day).
    OQ-F (production planner provider) remains open; keeping this swappable is
    the whole point — do NOT hardcode a provider at a call site.
  - ``GROQ_API_KEY`` / ``GEMINI_API_KEY`` — read from env ONLY. Never logged,
    never committed (Constitution 11.2). A missing key raises at construction.
  - ``GROQ_CHAT_MODEL`` — optional override of the Groq chat model.
  - ``GEMINI_MODEL`` — optional override of the Gemini model.
  - ``STT_MODEL`` — optional override (default ``whisper-large-v3-turbo``;
    ``whisper-large-v3`` for higher accuracy — FR-C3).
"""

from __future__ import annotations

import os

from api.ai.ai_runs import AiRunSink, NullAiRunSink
from api.ai.llm_interface import LLMProvider
from api.ai.providers.gemini_provider import GeminiLLMProvider
from api.ai.providers.groq_provider import GroqLLMProvider
from api.ai.providers.groq_whisper import GroqWhisperProvider
from api.ai.stt_interface import STTProvider

DEFAULT_LLM_PROVIDER = "groq"


class ProviderConfigError(RuntimeError):
    """A required key/config is missing or the provider name is unknown.

    The message names the missing *variable*, never a key value (keys are never
    logged or echoed).
    """


def _require_env(name: str) -> str:
    val = os.environ.get(name)
    if not val or not val.strip():
        raise ProviderConfigError(f"{name} is not set (required, env-only)")
    return val.strip()


def get_llm(
    *,
    sink: AiRunSink | None = None,
    provider: str | None = None,
) -> LLMProvider:
    """Construct the configured LLM provider.

    ``provider`` overrides the ``LLM_PROVIDER`` env var (mainly for tests);
    production call sites pass nothing and let config decide.
    """
    sink = sink or NullAiRunSink()
    name = (provider or os.environ.get("LLM_PROVIDER") or DEFAULT_LLM_PROVIDER)
    name = name.strip().lower()

    if name == "groq":
        model = os.environ.get("GROQ_CHAT_MODEL", "").strip() or None
        kwargs = {"api_key": _require_env("GROQ_API_KEY"), "sink": sink}
        if model:
            kwargs["model"] = model
        return GroqLLMProvider(**kwargs)

    if name == "gemini":
        model = os.environ.get("GEMINI_MODEL", "").strip() or None
        kwargs = {"api_key": _require_env("GEMINI_API_KEY"), "sink": sink}
        if model:
            kwargs["model"] = model
        return GeminiLLMProvider(**kwargs)

    raise ProviderConfigError(
        f"unknown LLM_PROVIDER {name!r} (expected 'groq' or 'gemini')"
    )


def get_stt(*, sink: AiRunSink | None = None) -> STTProvider:
    """Construct the configured STT provider (Groq Whisper today).

    Model defaults to ``whisper-large-v3-turbo``; set ``STT_MODEL`` to override
    (e.g. ``whisper-large-v3`` for higher accuracy — FR-C3).
    """
    sink = sink or NullAiRunSink()
    model = os.environ.get("STT_MODEL", "").strip() or None
    kwargs = {"api_key": _require_env("GROQ_API_KEY"), "sink": sink}
    if model:
        kwargs["model"] = model
    return GroqWhisperProvider(**kwargs)
