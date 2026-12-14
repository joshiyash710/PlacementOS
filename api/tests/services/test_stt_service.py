"""Unit tests for api/services/stt_service.py — offline.

All tests use a fake STTProvider (no real network, no Groq SDK).

Coverage targets
----------------
T-SVC-3 acceptance criteria:
- Near-silence (audio bytes < MIN_AUDIO_BYTES) → NoSpeechError raised.
- Empty bytes → NoSpeechError raised.
- Known junk token (e.g. "thank you") → filtered to empty string, low_confidence=True.
- Valid transcript → returned as-is.
- Low-confidence transcript (very short) → low_confidence=True propagated.
- Provider raises NoSpeechError → re-raised by service.
- Vocab list is passed through to the provider.
- Isolation: service does not call rls_session (stateless).
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from api.ai.errors import NoSpeechError, ProviderError
from api.ai.providers.groq_whisper import MIN_AUDIO_BYTES
from api.ai.stt_interface import SttResult, STTProvider
from api.services.stt_service import transcribe_audio


# ---------------------------------------------------------------------------
# Fake STT provider for tests
# ---------------------------------------------------------------------------

class FakeSTT(STTProvider):
    """Scriptable fake STT provider — zero network."""

    name = "fake-stt"

    def __init__(
        self,
        *,
        results: list[SttResult | Exception] | None = None,
    ) -> None:
        self._results = list(results or [])
        self.calls: list[dict] = []

    def transcribe(
        self,
        audio: bytes,
        *,
        vocab: list[str],
        language: str = "en",
        timeout_s: float,
    ) -> SttResult:
        self.calls.append({
            "audio_len": len(audio),
            "vocab": list(vocab),
            "language": language,
            "timeout_s": timeout_s,
        })
        if not self._results:
            raise AssertionError("FakeSTT: no scripted result left")
        nxt = self._results.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


REAL_AUDIO = b"\x00" * MIN_AUDIO_BYTES  # exactly at the threshold
BIG_AUDIO = b"\x00" * (MIN_AUDIO_BYTES + 500)
TINY_AUDIO = b"\x00" * (MIN_AUDIO_BYTES - 1)


# ---------------------------------------------------------------------------
# Test: near-silence rejection
# ---------------------------------------------------------------------------

class TestNearSilenceRejection(unittest.TestCase):

    def test_empty_bytes_raises_no_speech_error(self):
        stt = FakeSTT()
        with self.assertRaises(NoSpeechError):
            transcribe_audio(b"", stt=stt, vocab=[])

    def test_none_bytes_raises_no_speech_error(self):
        stt = FakeSTT()
        with self.assertRaises(NoSpeechError):
            transcribe_audio(None, stt=stt, vocab=[])  # type: ignore[arg-type]

    def test_tiny_audio_raises_no_speech_error(self):
        """Audio below MIN_AUDIO_BYTES is rejected at the service level."""
        stt = FakeSTT()
        with self.assertRaises(NoSpeechError):
            transcribe_audio(TINY_AUDIO, stt=stt, vocab=[])

    def test_provider_not_called_on_tiny_audio(self):
        """Provider must NOT be invoked for near-silent input."""
        stt = FakeSTT(results=[SttResult(text="hello", low_confidence=False)])
        try:
            transcribe_audio(TINY_AUDIO, stt=stt, vocab=[])
        except NoSpeechError:
            pass
        self.assertEqual(len(stt.calls), 0, "Provider should not be called for tiny audio")

    def test_no_speech_error_message_mentions_bytes(self):
        stt = FakeSTT()
        try:
            transcribe_audio(TINY_AUDIO, stt=stt, vocab=[])
            self.fail("Expected NoSpeechError")
        except NoSpeechError as exc:
            self.assertIn(str(len(TINY_AUDIO)), str(exc))

    def test_provider_no_speech_error_re_raised(self):
        """If the provider raises NoSpeechError for big audio, the service re-raises it."""
        stt = FakeSTT(results=[NoSpeechError("provider silence detection")])
        with self.assertRaises(NoSpeechError):
            transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])


# ---------------------------------------------------------------------------
# Test: junk token filtering
# ---------------------------------------------------------------------------

class TestJunkFiltering(unittest.TestCase):

    def test_thank_you_filtered(self):
        """'thank you' is a known Whisper junk token — service filters it."""
        stt = FakeSTT(results=[SttResult(text="thank you", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], "")
        self.assertTrue(result["low_confidence"])

    def test_thanks_for_watching_filtered(self):
        stt = FakeSTT(results=[SttResult(text="thanks for watching", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], "")
        self.assertTrue(result["low_confidence"])

    def test_blank_audio_token_filtered(self):
        stt = FakeSTT(results=[SttResult(text="[blank_audio]", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], "")
        self.assertTrue(result["low_confidence"])

    def test_pure_repetition_filtered(self):
        """'you you you you' is repetition junk — filtered by is_junk."""
        stt = FakeSTT(results=[SttResult(text="you you you you", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], "")
        self.assertTrue(result["low_confidence"])

    def test_ellipsis_filtered(self):
        stt = FakeSTT(results=[SttResult(text="...", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], "")
        self.assertTrue(result["low_confidence"])

    def test_valid_transcript_not_filtered(self):
        """A real answer transcript is returned unchanged."""
        transcript = "I used FastAPI with SQLAlchemy and deployed it on Kubernetes."
        stt = FakeSTT(results=[SttResult(text=transcript, low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], transcript)
        self.assertFalse(result["low_confidence"])


# ---------------------------------------------------------------------------
# Test: low_confidence propagation
# ---------------------------------------------------------------------------

class TestLowConfidencePropagation(unittest.TestCase):

    def test_provider_low_confidence_propagated(self):
        """If the provider marks a result low_confidence, the service echoes it."""
        stt = FakeSTT(results=[SttResult(text="ok", low_confidence=True)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertTrue(result["low_confidence"])

    def test_provider_high_confidence_propagated(self):
        stt = FakeSTT(results=[SttResult(text="A good answer about REST APIs.", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertFalse(result["low_confidence"])


# ---------------------------------------------------------------------------
# Test: vocab passed through
# ---------------------------------------------------------------------------

class TestVocabPassthrough(unittest.TestCase):

    def test_vocab_passed_to_provider(self):
        """Vocab terms are forwarded to the provider unchanged."""
        vocab = ["Kubernetes", "FastAPI", "PostgreSQL"]
        stt = FakeSTT(results=[SttResult(text="answer about Kubernetes", low_confidence=False)])
        transcribe_audio(BIG_AUDIO, stt=stt, vocab=vocab)
        self.assertEqual(stt.calls[0]["vocab"], vocab)

    def test_empty_vocab_allowed(self):
        stt = FakeSTT(results=[SttResult(text="simple answer", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertEqual(result["text"], "simple answer")


# ---------------------------------------------------------------------------
# Test: timeout parameter forwarded
# ---------------------------------------------------------------------------

class TestTimeoutForwarded(unittest.TestCase):

    def test_timeout_forwarded_to_provider(self):
        stt = FakeSTT(results=[SttResult(text="answer", low_confidence=False)])
        transcribe_audio(BIG_AUDIO, stt=stt, vocab=[], timeout_s=20.0)
        self.assertEqual(stt.calls[0]["timeout_s"], 20.0)

    def test_default_timeout_applied(self):
        stt = FakeSTT(results=[SttResult(text="answer", low_confidence=False)])
        transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        # DEFAULT_TIMEOUT_S is 15.0.
        self.assertEqual(stt.calls[0]["timeout_s"], 15.0)


# ---------------------------------------------------------------------------
# Test: provider error re-raised
# ---------------------------------------------------------------------------

class TestProviderErrorReraised(unittest.TestCase):

    def test_provider_error_propagates(self):
        """ProviderError from the STT provider is not swallowed."""
        stt = FakeSTT(results=[ProviderError("groq down", provider="groq", status=503)])
        with self.assertRaises(ProviderError):
            transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])


# ---------------------------------------------------------------------------
# Test: return shape
# ---------------------------------------------------------------------------

class TestReturnShape(unittest.TestCase):

    def test_returns_dict_with_text_and_low_confidence(self):
        stt = FakeSTT(results=[SttResult(text="hello world", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertIn("text", result)
        self.assertIn("low_confidence", result)

    def test_text_is_never_none(self):
        stt = FakeSTT(results=[SttResult(text="", low_confidence=True)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertIsNotNone(result["text"])

    def test_text_is_string(self):
        stt = FakeSTT(results=[SttResult(text="answer", low_confidence=False)])
        result = transcribe_audio(BIG_AUDIO, stt=stt, vocab=[])
        self.assertIsInstance(result["text"], str)


if __name__ == "__main__":
    unittest.main()
