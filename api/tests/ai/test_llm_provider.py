"""Unit tests for the LLM provider layer (T-AI-IFACE-1). No real API calls."""

from __future__ import annotations

import unittest
from unittest import mock

from api.ai.ai_runs import InMemoryAiRunSink
from api.ai.errors import LLMOutputError, ProviderError, ProviderTimeoutError
from api.ai.providers.groq_provider import GroqLLMProvider
from api.tests.ai.fakes import (
    FakeGroqClient,
    FakeHTTPError,
    FakeTimeoutError,
    PlanLike,
    stream_chunk,
)

VALID_JSON = '{"topic": "RAG pipeline", "skill": "retrieval"}'
INVALID_JSON = '{"topic": "RAG pipeline"}'  # missing required "skill"


def _provider(client, sink=None):
    # api_key is a dummy; the fake client is injected so no network is used.
    return GroqLLMProvider(api_key="dummy", sink=sink, client=client)


class CompleteJsonHappyPath(unittest.TestCase):
    def test_returns_validated_model(self):
        client = FakeGroqClient(contents=[VALID_JSON], tokens=[123])
        sink = InMemoryAiRunSink()
        p = _provider(client, sink)
        result = p.complete_json(
            "plan", "sys", "usr", PlanLike,
            prompt_version="plan-v1", max_tokens=400, timeout_s=15.0,
        )
        self.assertIsInstance(result, PlanLike)
        self.assertEqual(result.skill, "retrieval")

    def test_timeout_and_max_tokens_passed_through(self):
        client = FakeGroqClient(contents=[VALID_JSON], tokens=[10])
        p = _provider(client)
        p.complete_json(
            "plan", "sys", "usr", PlanLike,
            prompt_version="plan-v1", max_tokens=321, timeout_s=9.5, seed=7,
        )
        call = client.calls[0]
        self.assertEqual(call["max_tokens"], 321)
        self.assertEqual(call["timeout"], 9.5)
        self.assertEqual(call["seed"], 7)
        self.assertEqual(call["response_format"], {"type": "json_object"})


class CompleteJsonRetry(unittest.TestCase):
    def test_retry_fires_once_on_429_then_succeeds(self):
        # First create() raises 429, second returns valid JSON.
        client = FakeGroqClient(
            contents=[VALID_JSON],
            tokens=[5],
            errors=[FakeHTTPError(429), None],
        )
        p = _provider(client)
        with mock.patch("api.ai.retry.time.sleep") as slept:
            result = p.complete_json(
                "judge", "sys", "usr", PlanLike,
                prompt_version="judge-v1", max_tokens=400, timeout_s=10.0,
            )
        self.assertEqual(result.topic, "RAG pipeline")
        self.assertEqual(len(client.calls), 2)  # exactly one retry
        self.assertEqual(slept.call_count, 1)

    def test_retry_fires_once_on_503(self):
        client = FakeGroqClient(
            contents=[VALID_JSON], tokens=[5], errors=[FakeHTTPError(503), None]
        )
        p = _provider(client)
        with mock.patch("api.ai.retry.time.sleep"):
            p.complete_json(
                "judge", "s", "u", PlanLike,
                prompt_version="v", max_tokens=1, timeout_s=1.0,
            )
        self.assertEqual(len(client.calls), 2)

    def test_two_429s_raises_provider_error_after_one_retry(self):
        client = FakeGroqClient(errors=[FakeHTTPError(429), FakeHTTPError(429)])
        p = _provider(client)
        with mock.patch("api.ai.retry.time.sleep"):
            with self.assertRaises(ProviderError):
                p.complete_json(
                    "judge", "s", "u", PlanLike,
                    prompt_version="v", max_tokens=1, timeout_s=1.0,
                )
        self.assertEqual(len(client.calls), 2)

    def test_non_retryable_400_raises_immediately(self):
        client = FakeGroqClient(errors=[FakeHTTPError(400)])
        p = _provider(client)
        with self.assertRaises(ProviderError):
            p.complete_json(
                "judge", "s", "u", PlanLike,
                prompt_version="v", max_tokens=1, timeout_s=1.0,
            )
        self.assertEqual(len(client.calls), 1)  # no retry on 400

    def test_timeout_raises_provider_timeout_error(self):
        client = FakeGroqClient(errors=[FakeTimeoutError(), FakeTimeoutError()])
        p = _provider(client)
        with mock.patch("api.ai.retry.time.sleep"):
            with self.assertRaises(ProviderTimeoutError):
                p.complete_json(
                    "judge", "s", "u", PlanLike,
                    prompt_version="v", max_tokens=1, timeout_s=1.0,
                )


class CompleteJsonValidation(unittest.TestCase):
    def test_invalid_json_retries_once_then_raises_llm_output_error(self):
        # Both attempts return schema-invalid JSON → one validation retry → raise.
        client = FakeGroqClient(contents=[INVALID_JSON, INVALID_JSON], tokens=[1, 1])
        sink = InMemoryAiRunSink()
        p = _provider(client, sink)
        with self.assertRaises(LLMOutputError):
            p.complete_json(
                "judge", "s", "u", PlanLike,
                prompt_version="judge-v2", max_tokens=1, timeout_s=1.0,
            )
        self.assertEqual(len(client.calls), 2)  # one validation retry
        self.assertFalse(sink.runs[0].ok)  # logged as a failure

    def test_invalid_then_valid_recovers(self):
        client = FakeGroqClient(contents=[INVALID_JSON, VALID_JSON], tokens=[1, 2])
        p = _provider(client)
        result = p.complete_json(
            "judge", "s", "u", PlanLike,
            prompt_version="v", max_tokens=1, timeout_s=1.0,
        )
        self.assertEqual(result.skill, "retrieval")
        self.assertEqual(len(client.calls), 2)


class Logging(unittest.TestCase):
    def test_logs_content_free_record_on_success(self):
        client = FakeGroqClient(contents=[VALID_JSON], tokens=[99])
        sink = InMemoryAiRunSink()
        p = _provider(client, sink)
        p.complete_json(
            "plan", "sys", "usr", PlanLike,
            prompt_version="plan-v3", max_tokens=400, timeout_s=15.0,
        )
        self.assertEqual(len(sink.runs), 1)
        rec = sink.runs[0]
        self.assertEqual(rec.task, "plan")
        self.assertEqual(rec.prompt_version, "plan-v3")
        self.assertEqual(rec.tokens, 99)
        self.assertEqual(rec.model, "openai/gpt-oss-120b")
        self.assertTrue(rec.ok)

    def test_stream_logs_one_record(self):
        client = FakeGroqClient(stream_chunks=[stream_chunk("hi")])
        sink = InMemoryAiRunSink()
        p = _provider(client, sink)
        list(
            p.stream_chat(
                "chat", "sys", "usr",
                prompt_version="chat-v1", max_tokens=400, timeout_s=10.0,
            )
        )
        self.assertEqual(len(sink.runs), 1)
        self.assertEqual(sink.runs[0].task, "chat")
        self.assertTrue(sink.runs[0].ok)


class StreamChat(unittest.TestCase):
    def test_yields_deltas(self):
        client = FakeGroqClient(
            stream_chunks=[stream_chunk("Hello "), stream_chunk("world")]
        )
        p = _provider(client)
        out = list(
            p.stream_chat(
                "chat", "sys", "usr",
                prompt_version="chat-v1", max_tokens=400, timeout_s=10.0,
            )
        )
        self.assertEqual("".join(out), "Hello world")
        self.assertTrue(client.calls[0]["stream"])


if __name__ == "__main__":
    unittest.main()
