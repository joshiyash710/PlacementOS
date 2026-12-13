"""Groq LLM provider (chat) behind :class:`~api.ai.llm_interface.LLMProvider`.

Uses the ``groq`` SDK (1.7.0). Proven shapes from the spike:
  - chat model ``openai/gpt-oss-120b`` via ``chat.completions.create``;
  - ``response_format={"type": "json_object"}`` for structured extraction;
  - a normal ``User-Agent`` header (Groq sits behind Cloudflare, which blocks
    the default "Python-urllib"/SDK UA with error 1010);
  - retry once with backoff on 429/500/502/503;
  - IPv4 preference applied before any socket is opened.

This provider enforces ``timeout_s`` + ``max_tokens``, validates ``complete_json``
output against the caller's Pydantic schema (retry once on validation failure,
then raise :class:`LLMOutputError`), and logs one content-free ``ai_runs`` record
per call.
"""

from __future__ import annotations

import json
import time
from typing import Any, Iterator

from pydantic import BaseModel, ValidationError

from api.ai.ai_runs import AiRunRecord, AiRunSink, NullAiRunSink
from api.ai.errors import LLMOutputError, ProviderError, ProviderTimeoutError
from api.ai.llm_interface import LLMProvider, TModel
from api.ai.net import prefer_ipv4
from api.ai.retry import call_with_retry

#: Normal User-Agent — Groq's Cloudflare blocks the default SDK/urllib UA.
USER_AGENT = "PlacementOS/1.0 (+api)"

DEFAULT_CHAT_MODEL = "openai/gpt-oss-120b"


def _status_of(exc: BaseException) -> int | None:
    """Best-effort HTTP status extraction across groq SDK exception shapes."""
    for attr in ("status_code", "status", "code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        val = getattr(resp, "status_code", None)
        if isinstance(val, int):
            return val
    return None


def _is_timeout(exc: BaseException) -> bool:
    name = type(exc).__name__.lower()
    return "timeout" in name


class GroqLLMProvider(LLMProvider):
    name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_CHAT_MODEL,
        sink: AiRunSink | None = None,
        client: Any | None = None,
    ) -> None:
        prefer_ipv4()
        self.model = model
        self.sink = sink or NullAiRunSink()
        if client is not None:
            self._client = client
        else:  # pragma: no cover - constructs a real SDK client; not unit-tested
            from groq import Groq

            self._client = Groq(
                api_key=api_key,
                default_headers={"User-Agent": USER_AGENT},
            )

    # -- structured JSON call -------------------------------------------------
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
        t0 = time.monotonic()
        tokens = 0
        ok = False
        try:
            # Validation-retry loop: up to 2 attempts to get schema-valid JSON.
            # Each attempt internally does the transport retry-once on 429/5xx.
            last_validation_err: Exception | None = None
            for _attempt in range(2):
                raw, used = self._one_completion(
                    system=system,
                    user=user,
                    max_tokens=max_tokens,
                    timeout_s=timeout_s,
                    temperature=temperature,
                    seed=seed,
                    json_mode=True,
                )
                tokens = used  # last attempt's usage is what we log
                try:
                    parsed = json.loads(raw)
                    result = schema.model_validate(parsed)
                    ok = True
                    return result
                except (json.JSONDecodeError, ValidationError) as ve:
                    last_validation_err = ve
                    continue
            # Both attempts produced output that failed to validate.
            raise LLMOutputError(
                f"groq {task}: output failed schema validation after one retry"
            ) from last_validation_err
        finally:
            self._log(task, prompt_version, tokens, t0, ok)

    # -- streamed chat --------------------------------------------------------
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
        return self._stream_chat_impl(
            task,
            system,
            user,
            prompt_version=prompt_version,
            max_tokens=max_tokens,
            timeout_s=timeout_s,
        )

    def _stream_chat_impl(
        self,
        task: str,
        system: str,
        user: str,
        *,
        prompt_version: str,
        max_tokens: int,
        timeout_s: float,
    ) -> Iterator[str]:
        t0 = time.monotonic()
        ok = False
        try:
            stream = self._create(
                system=system,
                user=user,
                max_tokens=max_tokens,
                timeout_s=timeout_s,
                temperature=0.8,
                seed=None,
                json_mode=False,
                stream=True,
            )
            for chunk in stream:
                delta = _delta_text(chunk)
                if delta:
                    yield delta
            ok = True
        finally:
            # Streaming responses do not reliably carry a token count; log 0.
            self._log(task, prompt_version, 0, t0, ok)

    # -- internals ------------------------------------------------------------
    def _one_completion(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int,
        timeout_s: float,
        temperature: float,
        seed: int | None,
        json_mode: bool,
    ) -> tuple[str, int]:
        resp = self._create(
            system=system,
            user=user,
            max_tokens=max_tokens,
            timeout_s=timeout_s,
            temperature=temperature,
            seed=seed,
            json_mode=json_mode,
            stream=False,
        )
        content = resp.choices[0].message.content or ""
        used = 0
        usage = getattr(resp, "usage", None)
        if usage is not None:
            used = int(getattr(usage, "total_tokens", 0) or 0)
        return content, used

    def _create(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int,
        timeout_s: float,
        temperature: float,
        seed: int | None,
        json_mode: bool,
        stream: bool,
    ):
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout_s,
            "stream": stream,
        }
        if seed is not None:
            kwargs["seed"] = seed
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        def _do():
            return self._client.chat.completions.create(**kwargs)

        try:
            return call_with_retry(
                _do,
                provider=self.name,
                get_status=_status_of,
                is_timeout=_is_timeout,
            )
        except BaseException as exc:  # noqa: BLE001 - wrap into typed error
            status = _status_of(exc)
            if _is_timeout(exc):
                raise ProviderTimeoutError(
                    "groq chat timed out",
                    provider=self.name,
                    status=status,
                ) from exc
            raise ProviderError(
                "groq chat failed",
                provider=self.name,
                status=status,
            ) from exc

    def _log(
        self,
        task: str,
        prompt_version: str,
        tokens: int,
        t0: float,
        ok: bool,
    ) -> None:
        ms = int((time.monotonic() - t0) * 1000)
        self.sink.record(
            AiRunRecord(
                task=task,
                model=self.model,
                prompt_version=prompt_version,
                tokens=tokens,
                ms=ms,
                ok=ok,
            )
        )


def _delta_text(chunk: Any) -> str:
    """Extract the content delta from a streamed chat chunk, defensively."""
    try:
        return chunk.choices[0].delta.content or ""
    except (AttributeError, IndexError, TypeError):
        return ""
