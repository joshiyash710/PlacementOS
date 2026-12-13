"""Tests for provider selection by LLM_PROVIDER config (T-AI-IFACE-1)."""

from __future__ import annotations

import unittest
from unittest import mock

from api.ai.provider_config import (
    DEFAULT_LLM_PROVIDER,
    ProviderConfigError,
    get_llm,
    get_stt,
)
from api.ai.providers.gemini_provider import GeminiLLMProvider
from api.ai.providers.groq_provider import GroqLLMProvider
from api.ai.providers.groq_whisper import GroqWhisperProvider


class ProviderSelection(unittest.TestCase):
    def test_default_is_groq(self):
        self.assertEqual(DEFAULT_LLM_PROVIDER, "groq")
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": "k"}, clear=True):
            self.assertIsInstance(get_llm(), GroqLLMProvider)

    def test_env_selects_gemini(self):
        env = {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k"}
        with mock.patch.dict("os.environ", env, clear=True):
            self.assertIsInstance(get_llm(), GeminiLLMProvider)

    def test_explicit_override_beats_env(self):
        env = {"LLM_PROVIDER": "gemini", "GROQ_API_KEY": "k"}
        with mock.patch.dict("os.environ", env, clear=True):
            self.assertIsInstance(get_llm(provider="groq"), GroqLLMProvider)

    def test_unknown_provider_raises(self):
        with mock.patch.dict("os.environ", {"LLM_PROVIDER": "openai"}, clear=True):
            with self.assertRaises(ProviderConfigError):
                get_llm()

    def test_missing_key_raises_without_leaking_value(self):
        with mock.patch.dict("os.environ", {"LLM_PROVIDER": "groq"}, clear=True):
            with self.assertRaises(ProviderConfigError) as ctx:
                get_llm()
        self.assertIn("GROQ_API_KEY", str(ctx.exception))

    def test_model_override_env(self):
        env = {"GROQ_API_KEY": "k", "GROQ_CHAT_MODEL": "openai/custom"}
        with mock.patch.dict("os.environ", env, clear=True):
            self.assertEqual(get_llm().model, "openai/custom")


class SttSelection(unittest.TestCase):
    def test_default_stt_model(self):
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": "k"}, clear=True):
            stt = get_stt()
        self.assertIsInstance(stt, GroqWhisperProvider)
        self.assertEqual(stt.model, "whisper-large-v3-turbo")

    def test_stt_model_override(self):
        env = {"GROQ_API_KEY": "k", "STT_MODEL": "whisper-large-v3"}
        with mock.patch.dict("os.environ", env, clear=True):
            self.assertEqual(get_stt().model, "whisper-large-v3")


if __name__ == "__main__":
    unittest.main()
