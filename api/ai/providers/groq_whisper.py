"""Groq Whisper STT provider behind :class:`~api.ai.stt_interface.STTProvider`.

Uses the ``groq`` SDK (1.7.0) ``audio.transcriptions.create``. Proven shapes
from the spike:
  - default model ``whisper-large-v3-turbo`` (env override ``STT_MODEL`` →
    ``whisper-large-v3`` for higher accuracy, FR-C3);
  - ``language="en"`` to avoid misdetection;
  - a tech-term vocab primer built from short TERMS, capped near Whisper's
    ~224-token window (prose makes Whisper echo the prompt — FR-C4);
  - a normal ``User-Agent`` (Cloudflare);
  - retry once with backoff on 429/500/502/503;
  - IPv4 preference.

Server-side backstops (the client gates too):
  - near-silence / tiny payloads are rejected with
    :class:`~api.ai.errors.NoSpeechError` and never sent to Whisper (FR-C2/E-3);
  - known Whisper junk/echo tokens are filtered (FR-C5/E-4); an all-junk result
    is empty with ``low_confidence=True``.

Logs one content-free ``ai_runs`` record (task ``stt``) per call.
"""

from __future__ import annotations

import io
import time
from typing import Any

from api.ai.ai_runs import AiRunRecord, AiRunSink, NullAiRunSink
from api.ai.errors import NoSpeechError, ProviderError, ProviderTimeoutError
from api.ai.net import prefer_ipv4
from api.ai.retry import call_with_retry
from api.ai.stt_interface import SttResult, STTProvider

USER_AGENT = "PlacementOS/1.0 (+api)"
DEFAULT_STT_MODEL = "whisper-large-v3-turbo"

#: Minimum payload size (bytes) below which we treat input as near-silence and
#: never send it to Whisper. A ~600ms gate at 16kHz mono 16-bit is ~19KB of raw
#: PCM; encoded webm/opus of real speech is well above this. The client also
#: gates on a speech-duration VAD; this is only a coarse backstop.
MIN_AUDIO_BYTES = 1500

#: Base glossary primer (short TERMS only, never prose) — from the spike. The
#: caller appends the plan's repo/library/topic terms via ``vocab``.
STT_VOCAB_BASE: tuple[str, ...] = (
    "API", "REST", "GraphQL", "WebSocket", "PostgreSQL", "Redis", "Docker",
    "Kubernetes", "CI/CD", "OAuth", "JWT", "LangChain", "LangGraph", "RAG",
    "embeddings", "idempotent", "latency", "throughput", "concurrency", "mutex",
    "async", "schema", "migration", "index", "cache", "React", "TypeScript",
    "FastAPI", "Next.js", "Supabase", "Gemini", "Groq", "Whisper",
)

#: Hard cap on the primer length (characters). Whisper's prompt window is
#: ~224 tokens; ~900 chars keeps us safely under it (spike used [:900]).
VOCAB_PROMPT_MAX_CHARS = 900

#: Known Whisper hallucination/junk tokens (lowercased) that appear on silence
#: or echo. An exact-match transcript equal to one of these is discarded.
JUNK_TOKENS: frozenset[str] = frozenset(
    {
        "you",
        "thank you",
        "thanks for watching",
        "thank you for watching",
        "please subscribe",
        "bye",
        ".",
        "...",
        "[blank_audio]",
        "[ Silence ]",
        "subtitles by the amara.org community",
    }
)


def build_vocab_prompt(vocab: list[str]) -> str:
    """Join the base glossary + caller terms into a capped, space-joined primer.

    ``vocab`` MUST be short terms (the caller guarantees this). We just de-dupe
    while preserving order, join with spaces, and cap near the ~224-token window.
    """
    seen: set[str] = set()
    terms: list[str] = []
    for term in list(STT_VOCAB_BASE) + list(vocab or []):
        t = (term or "").strip()
        if not t:
            continue
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        terms.append(t)
    return " ".join(terms)[:VOCAB_PROMPT_MAX_CHARS]


def is_junk(text: str) -> bool:
    """Whether a transcript is a known Whisper junk/echo artifact."""
    t = (text or "").strip().lower()
    if not t:
        return True
    if t in JUNK_TOKENS:
        return True
    # Pure repetition of a single short token (e.g. "you you you ...").
    words = t.split()
    if len(words) >= 3 and len(set(words)) == 1:
        return True
    return False


def _status_of(exc: BaseException) -> int | None:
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
    return "timeout" in type(exc).__name__.lower()


class GroqWhisperProvider(STTProvider):
    name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_STT_MODEL,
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

    def transcribe(
        self,
        audio: bytes,
        *,
        vocab: list[str],
        language: str = "en",
        timeout_s: float,
    ) -> SttResult:
        # Backstop 1: near-silence is never sent to Whisper (FR-C2).
        if audio is None or len(audio) < MIN_AUDIO_BYTES:
            raise NoSpeechError("near-silence input rejected before STT")

        prompt = build_vocab_prompt(vocab)
        t0 = time.monotonic()
        ok = False
        try:
            text = self._do_transcribe(
                audio=audio,
                prompt=prompt,
                language=language,
                timeout_s=timeout_s,
            )
            # Backstop 2: filter known Whisper junk/echo (FR-C5).
            if is_junk(text):
                ok = True  # the call itself succeeded; the content was junk
                return SttResult(text="", low_confidence=True)
            ok = True
            low_conf = len(text.strip()) < 3
            return SttResult(text=text.strip(), low_confidence=low_conf)
        finally:
            self._log(prompt_version="stt-v1", t0=t0, ok=ok)

    def _do_transcribe(
        self,
        *,
        audio: bytes,
        prompt: str,
        language: str,
        timeout_s: float,
    ) -> str:
        def _do():
            file_tuple = ("answer.webm", io.BytesIO(audio), "audio/webm")
            return self._client.audio.transcriptions.create(
                model=self.model,
                file=file_tuple,
                language=language,
                prompt=prompt,
                temperature=0,
                response_format="json",
                timeout=timeout_s,
            )

        try:
            resp = call_with_retry(
                _do,
                provider=self.name,
                get_status=_status_of,
                is_timeout=_is_timeout,
            )
        except BaseException as exc:  # noqa: BLE001 - wrap into typed error
            status = _status_of(exc)
            if _is_timeout(exc):
                raise ProviderTimeoutError(
                    "groq whisper timed out",
                    provider=self.name,
                    status=status,
                ) from exc
            raise ProviderError(
                "groq whisper failed",
                provider=self.name,
                status=status,
            ) from exc
        return _extract_text(resp)

    def _log(self, *, prompt_version: str, t0: float, ok: bool) -> None:
        ms = int((time.monotonic() - t0) * 1000)
        self.sink.record(
            AiRunRecord(
                task="stt",
                model=self.model,
                prompt_version=prompt_version,
                tokens=0,  # Whisper billing is by audio seconds, not tokens.
                ms=ms,
                ok=ok,
            )
        )


def _extract_text(resp: Any) -> str:
    """Extract ``text`` from the SDK response (object or dict), defensively."""
    text = getattr(resp, "text", None)
    if text is None and isinstance(resp, dict):
        text = resp.get("text")
    return (text or "").strip()
