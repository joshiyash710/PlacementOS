"""Speech-to-text service wrapping the STT provider interface.

Spec references: §11.4, §13.7, FR-C2..C5/C7, AC-3.

This service is a thin adapter between the route layer and the STT provider.
It enforces the two server-side backstops (near-silence rejection and junk
filtering) even if the provider's own backstop misfires, then returns a
plain dict that the route can serialize directly.

Public API
----------
    transcribe_audio(
        audio: bytes,
        *,
        stt: STTProvider,
        vocab: list[str],
        language: str = "en",
        timeout_s: float = 15.0,
    ) -> dict[str, object]

Returned dict shape (mirrors api.ai.stt_interface.SttResult):
    {
        "text": str,              — transcript (may be "" if near-silence/junk)
        "low_confidence": bool,   — True if result is suspect
    }

Raises
------
    NoSpeechError   — when input is near-silence (< MIN_AUDIO_BYTES) or when the
                      provider raises NoSpeechError.  Route maps this to a 422
                      with code "no_speech_detected".

No DB writes happen here.  This service is stateless and idempotent.
"""

from __future__ import annotations

import logging

from api.ai.errors import NoSpeechError
from api.ai.providers.groq_whisper import JUNK_TOKENS, MIN_AUDIO_BYTES, is_junk
from api.ai.stt_interface import STTProvider, SttResult

logger = logging.getLogger(__name__)

# Default timeout passed to the provider if the caller does not specify one.
DEFAULT_TIMEOUT_S = 15.0


def transcribe_audio(
    audio: bytes,
    *,
    stt: STTProvider,
    vocab: list[str],
    language: str = "en",
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, object]:
    """Transcribe ``audio`` using the injected STT provider.

    Acts as a service-layer wrapper with two server-side backstops
    that guard against near-silence and Whisper junk hallucinations
    (FR-C2 / FR-C5 / spec §13.7):

    Backstop 1 — near-silence (FR-C2):
        Input bytes below MIN_AUDIO_BYTES are rejected immediately with
        ``NoSpeechError`` without calling the provider.  The provider
        also gates on this, but we apply the same check here as an
        independent layer.

    Backstop 2 — junk filtering (FR-C5):
        If the provider returns a transcript that is a known Whisper
        junk/echo token (see groq_whisper.JUNK_TOKENS), the service
        replaces it with an empty string and sets ``low_confidence=True``.
        The provider already does this internally; this layer is an
        independent re-check in case a different STT provider is wired in.

    Parameters
    ----------
    audio:
        Raw audio bytes from the client (webm/opus or similar).
    stt:
        An :class:`~api.ai.stt_interface.STTProvider` instance, injected by
        the route layer so this service is testable without real keys.
    vocab:
        List of CamelCase/identifier TERMS (not prose) from the interview
        plan's vocab primer.  Passed to the provider to bias Whisper toward
        domain vocabulary (FR-C4).
    language:
        BCP-47 language code.  Defaults to ``"en"`` (spec FR-C3).
    timeout_s:
        Wall-clock timeout in seconds for the STT call.  Enforced by the
        provider; defaults to DEFAULT_TIMEOUT_S.

    Returns
    -------
    dict
        ``{"text": str, "low_confidence": bool}`` — always present.
        ``text`` is ``""`` and ``low_confidence`` is ``True`` when input is
        junk.  ``text`` is never ``None``.

    Raises
    ------
    NoSpeechError
        When ``audio`` is near-silence (Backstop 1) or when the provider
        raises it (the provider's own Backstop 1).  Routes map this to a
        422 ``no_speech_detected`` response.
    ProviderError / ProviderTimeoutError
        Re-raised from the provider on upstream transport failures.
    """
    # Service-level Backstop 1: near-silence (FR-C2).
    # This is an independent check; the provider also does it, but having it
    # here means the service never calls the provider for silent audio even if
    # the caller passes a different STT implementation that forgets to check.
    if not audio or len(audio) < MIN_AUDIO_BYTES:
        logger.debug(
            "stt_service: near-silence rejected at service level (%d bytes)",
            len(audio) if audio else 0,
        )
        raise NoSpeechError(
            f"Audio payload is too short ({len(audio) if audio else 0} bytes) "
            f"to contain real speech; near-silence rejected."
        )

    result: SttResult = stt.transcribe(
        audio,
        vocab=vocab,
        language=language,
        timeout_s=timeout_s,
    )

    # Service-level Backstop 2: junk filtering (FR-C5).
    # Re-check the transcript against JUNK_TOKENS in case a different provider
    # skips its own junk filter.
    text = result.text
    low_confidence = result.low_confidence

    if is_junk(text):
        logger.debug(
            "stt_service: transcript classified as junk at service level, "
            "replacing with empty string"
        )
        text = ""
        low_confidence = True

    return {"text": text, "low_confidence": low_confidence}
