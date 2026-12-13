"""Unit tests for the Groq Whisper STT provider (T-AI-IFACE-2). No real calls."""

from __future__ import annotations

import unittest
from unittest import mock

from api.ai.ai_runs import InMemoryAiRunSink
from api.ai.errors import NoSpeechError, ProviderError
from api.ai.providers.groq_whisper import (
    MIN_AUDIO_BYTES,
    VOCAB_PROMPT_MAX_CHARS,
    GroqWhisperProvider,
    build_vocab_prompt,
    is_junk,
)
from api.tests.ai.fakes import FakeHTTPError, FakeWhisperClient

# A payload comfortably above the near-silence backstop.
REAL_AUDIO = b"\x00\x01" * (MIN_AUDIO_BYTES)


def _provider(client, sink=None):
    return GroqWhisperProvider(api_key="dummy", sink=sink, client=client)


class NearSilence(unittest.TestCase):
    def test_tiny_payload_raises_no_speech_and_never_calls_whisper(self):
        client = FakeWhisperClient(texts=["should not be used"])
        p = _provider(client)
        with self.assertRaises(NoSpeechError):
            p.transcribe(b"\x00" * 10, vocab=[], timeout_s=5.0)
        self.assertEqual(len(client.calls), 0)  # nothing sent to Whisper

    def test_empty_payload_raises_no_speech(self):
        p = _provider(FakeWhisperClient())
        with self.assertRaises(NoSpeechError):
            p.transcribe(b"", vocab=[], timeout_s=5.0)


class JunkFilter(unittest.TestCase):
    def test_known_junk_token_filtered_to_empty_low_confidence(self):
        client = FakeWhisperClient(texts=["Thank you for watching"])
        p = _provider(client)
        result = p.transcribe(REAL_AUDIO, vocab=[], timeout_s=5.0)
        self.assertEqual(result.text, "")
        self.assertTrue(result.low_confidence)

    def test_repetition_echo_filtered(self):
        client = FakeWhisperClient(texts=["you you you you"])
        p = _provider(client)
        result = p.transcribe(REAL_AUDIO, vocab=[], timeout_s=5.0)
        self.assertEqual(result.text, "")
        self.assertTrue(result.low_confidence)

    def test_real_transcript_passes(self):
        client = FakeWhisperClient(texts=["I used a mutex to guard the cache."])
        p = _provider(client)
        result = p.transcribe(REAL_AUDIO, vocab=["mutex"], timeout_s=5.0)
        self.assertIn("mutex", result.text)
        self.assertFalse(result.low_confidence)

    def test_is_junk_helper(self):
        self.assertTrue(is_junk(""))
        self.assertTrue(is_junk("you"))
        self.assertTrue(is_junk("THANKS for watching"))
        self.assertFalse(is_junk("I built a REST API with FastAPI."))


class VocabPrompt(unittest.TestCase):
    def test_includes_base_and_caller_terms(self):
        prompt = build_vocab_prompt(["MyRepoName", "pgvector"])
        self.assertIn("FastAPI", prompt)  # base glossary term
        self.assertIn("MyRepoName", prompt)
        self.assertIn("pgvector", prompt)

    def test_dedupes_case_insensitively(self):
        prompt = build_vocab_prompt(["fastapi", "FastAPI"])
        # "FastAPI" is already in the base glossary; the caller dupes dropped.
        self.assertEqual(prompt.lower().count("fastapi"), 1)

    def test_capped_near_whisper_window(self):
        prompt = build_vocab_prompt([f"Term{i}" for i in range(500)])
        self.assertLessEqual(len(prompt), VOCAB_PROMPT_MAX_CHARS)

    def test_prompt_passed_to_whisper(self):
        client = FakeWhisperClient(texts=["a real sentence here"])
        p = _provider(client)
        p.transcribe(REAL_AUDIO, vocab=["LangGraph"], timeout_s=5.0)
        self.assertIn("LangGraph", client.calls[0]["prompt"])
        self.assertEqual(client.calls[0]["language"], "en")
        self.assertEqual(client.calls[0]["timeout"], 5.0)


class Retry(unittest.TestCase):
    def test_retry_once_on_503_then_succeeds(self):
        client = FakeWhisperClient(
            texts=["a real sentence here"], errors=[FakeHTTPError(503), None]
        )
        p = _provider(client)
        with mock.patch("api.ai.retry.time.sleep"):
            result = p.transcribe(REAL_AUDIO, vocab=[], timeout_s=5.0)
        self.assertIn("real sentence", result.text)
        self.assertEqual(len(client.calls), 2)

    def test_non_retryable_raises_provider_error(self):
        client = FakeWhisperClient(errors=[FakeHTTPError(401)])
        p = _provider(client)
        with self.assertRaises(ProviderError):
            p.transcribe(REAL_AUDIO, vocab=[], timeout_s=5.0)


class Logging(unittest.TestCase):
    def test_logs_content_free_stt_record(self):
        client = FakeWhisperClient(texts=["a real sentence here"])
        sink = InMemoryAiRunSink()
        p = _provider(client, sink)
        p.transcribe(REAL_AUDIO, vocab=[], timeout_s=5.0)
        self.assertEqual(len(sink.runs), 1)
        rec = sink.runs[0]
        self.assertEqual(rec.task, "stt")
        self.assertEqual(rec.model, "whisper-large-v3-turbo")
        self.assertTrue(rec.ok)
        self.assertEqual(rec.tokens, 0)

    def test_near_silence_does_not_log(self):
        # NoSpeechError is raised before any provider call / timing block.
        sink = InMemoryAiRunSink()
        p = _provider(FakeWhisperClient(), sink)
        with self.assertRaises(NoSpeechError):
            p.transcribe(b"", vocab=[], timeout_s=5.0)
        self.assertEqual(sink.runs, [])


if __name__ == "__main__":
    unittest.main()
