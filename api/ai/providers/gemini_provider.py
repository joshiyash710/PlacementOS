"""Gemini LLM provider behind :class:`~api.ai.llm_interface.LLMProvider`.

Uses the ``google-genai`` SDK (3.9.0). Proven shapes from the spike:
  - model ``gemini-flash-latest`` (the only name that resolved on the dev key);
  - JSON output via ``response_mime_type="application/json"``;
  - thinking disabled for structured extraction (removes real latency);
  - retry once with backoff on 429/500/503;
  - IPv4 preference applied before any socket is opened.

PRIVACY (FR-J9, T-PRIV-4): free-tier Gemini output may be human-reviewed by
Google. Until a paid tier + data-protection review, route only owner/consented
anonymised data through this provider (Constitution 11.6).

Enforces ``timeout_s`` + ``max_tokens`` (as ``max_output_tokens``), validates
``complete_json`` against the caller's schema (retry once, then raise
:class:`LLMOutputError`), and logs one content-free ``ai_runs`` record per call.
"""

from __future__ import annotations

import json
import time
from typing import Any, Iterator

from pydantic import ValidationError

from api.ai.ai_runs import AiRunRecord, AiRunSink, NullAiRunSink
from api.ai.errors import LLMOutputError, ProviderError, ProviderTimeoutError
from api.ai.llm_interface import LLMProvider, TModel
from api.ai.net import prefer_ipv4
from api.ai.retry import call_with_retry

USER_AGENT = "PlacementOS/1.0 (+api)"
DEFAULT_MODEL = "gemini-flash-latest"


def _status_of(exc: BaseException) -> int | None:
    for attr in ("status_code", "code", "status"):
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
    return "timeout" in type(exc).__name__.lower()


class GeminiLLMProvider(LLMProvider):
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_MODEL,
        sink: AiRunSink | None = None,
        client: Any | None = None,
    ) -> None:
        prefer_ipv4()
        self.model = model
        self.sink = sink or NullAiRunSink()
        if client is not None:
            self._client = client
        else:  # pragma: no cover - constructs a real SDK client; not unit-tested
            from google import genai

            self._client = genai.Client(api_key=api_key)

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
            last_validation_err: Exception | None = None
            for _attempt in range(2):
                raw, used = self._one_completion(
                    system=system,
                    user=user,
                    max_tokens=max_tokens,
                    timeout_s=timeout_s,
                    temperature=temperature,
                    seed=seed,
                )
                tokens = used
                try:
                    parsed = json.loads(raw)
                    result = schema.model_validate(parsed)
                    ok = True
                    return result
                except (json.JSONDecodeError, ValidationError) as ve:
                    last_validation_err = ve
                    continue
            raise LLMOutputError(
                f"gemini {task}: output failed schema validation after one retry"
            ) from last_validation_err
        finally:
            self._log(task, prompt_version, tokens, t0, ok)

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
        return self._stream_impl(
            task,
            system,
            user,
            prompt_version=prompt_version,
            max_tokens=max_tokens,
            timeout_s=timeout_s,
        )

    def _stream_impl(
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
            stream = self._generate(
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
                delta = getattr(chunk, "text", "") or ""
                if delta:
                    yield delta
            ok = True
        finally:
            self._log(task, prompt_version, 0, t0, ok)

    def _one_completion(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int,
        timeout_s: float,
        temperature: float,
        seed: int | None,
    ) -> tuple[str, int]:
        resp = self._generate(
            system=system,
            user=user,
            max_tokens=max_tokens,
            timeout_s=timeout_s,
            temperature=temperature,
            seed=seed,
            json_mode=True,
            stream=False,
        )
        content = getattr(resp, "text", None) or ""
        used = 0
        meta = getattr(resp, "usage_metadata", None)
        if meta is not None:
            used = int(getattr(meta, "total_token_count", 0) or 0)
        return content, used

    def _generate(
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
        config: dict[str, Any] = {
            "system_instruction": system,
            "temperature": temperature,
            "max_output_tokens": max_tokens,
            # Explicit per-call time limit (ms) — Constitution 9d.
            "http_options": {"timeout": int(timeout_s * 1000)},
        }
        if json_mode:
            config["response_mime_type"] = "application/json"
            # Structured extraction needs no chain-of-thought (spike).
            config["thinking_config"] = {"thinking_budget": 0}
        if seed is not None:
            config["seed"] = seed

        def _do():
            if stream:
                return self._client.models.generate_content_stream(
                    model=self.model, contents=user, config=config
                )
            return self._client.models.generate_content(
                model=self.model, contents=user, config=config
            )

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
                    "gemini generate timed out",
                    provider=self.name,
                    status=status,
                ) from exc
            raise ProviderError(
                "gemini generate failed",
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
