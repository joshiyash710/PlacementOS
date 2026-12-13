"""The single internal STT interface (Constitution 3.3, spec FR-C7/J1).

All speech-to-text goes through :meth:`STTProvider.transcribe`, never a
hardcoded endpoint. Groq Whisper is the only concrete implementation today
(:mod:`api.ai.providers.groq_whisper`); a swap is a config change.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SttResult:
    """Result of one transcription.

    - ``text``: the transcript (empty string is possible if nothing usable).
    - ``low_confidence``: True when the result is suspect (short / near the
      junk-filter boundary) → the UI surfaces "Did you say X?" with an editable
      transcript entry (spec FR-C8, E-2).
    """

    text: str
    low_confidence: bool


class STTProvider(ABC):
    """Abstract STT transport. One concrete subclass per vendor."""

    #: Short, stable provider name used in error payloads (e.g. "groq").
    name: str

    @abstractmethod
    def transcribe(
        self,
        audio: bytes,
        *,
        vocab: list[str],
        language: str = "en",
        timeout_s: float,
    ) -> SttResult:
        """Transcribe ``audio`` to text.

        Contract (enforced by the implementation, spec 13.7 / FR-C2/C4/C5):
          - near-silence / no-real-speech input is rejected with
            :class:`~api.ai.errors.NoSpeechError` as a server-side backstop —
            it is never sent to Whisper, which hallucinates on silence;
          - ``vocab`` is a list of short TERMS (CamelCase/acronyms/identifiers,
            NOT prose — the caller guarantees terms); the implementation builds
            and caps the Whisper prompt near its ~224-token window;
          - known Whisper junk/echo tokens are filtered; an all-junk result is
            empty with ``low_confidence=True``;
          - ``timeout_s`` is enforced and retried once with backoff on transient
            upstream errors;
          - one content-free ``ai_runs`` record (task ``stt``) is logged.
        """
        raise NotImplementedError
