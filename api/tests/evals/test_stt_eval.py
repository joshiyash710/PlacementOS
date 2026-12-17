"""Unit tests for the STT accuracy-eval harness (T-EVAL-1, spec §20 / AC-3).

No network: all STT calls go through a scripted fake ``STTProvider``. The REAL
Groq Whisper accuracy run is a later gated live step and is NOT exercised here.

Prove the harness:
  * scores a term CORRECT when its normalised form equals/appears-in the
    transcript, and INCORRECT otherwise;
  * normalisation handles case, punctuation and embedded-in-sentence hits;
  * PASSES at >= 80% term accuracy (AC-3) and FAILS below the bar;
  * forwards the full 25-term list as the vocab primer (product path);
  * raises if an audio clip is missing (never silently skips a term).

Also asserts the on-disk dataset: 25 terms, 25 clips, each a 16kHz-mono WAV.
"""

from __future__ import annotations

import unittest
import wave
from pathlib import Path

from api.ai.stt_interface import SttResult, STTProvider
from evals.stt.harness import (
    PASS_RATIO,
    normalize,
    run_stt_eval,
    term_matches,
    term_slug,
    load_terms,
)

_EVAL_DIR = Path(__file__).resolve().parents[3] / "evals" / "stt"
_AUDIO_DIR = _EVAL_DIR / "audio"


class ScriptedSTT(STTProvider):
    """Fake STT keyed by term slug → transcript. Zero network.

    The harness calls transcribe once per term in list order; we map the audio
    bytes back to the term by reading the clip->slug relationship is not visible
    here, so instead we return transcripts positionally from a queue, recording
    the vocab primer that was passed.
    """

    name = "scripted-stt"

    def __init__(self, transcripts: list[str]) -> None:
        self._transcripts = list(transcripts)
        self.vocab_seen: list[list[str]] = []
        self.calls = 0

    def transcribe(self, audio, *, vocab, language="en", timeout_s):  # noqa: ANN001
        self.vocab_seen.append(list(vocab))
        self.calls += 1
        if not self._transcripts:
            raise AssertionError("ScriptedSTT: no scripted transcript left")
        return SttResult(text=self._transcripts.pop(0), low_confidence=False)


class PerfectSTT(STTProvider):
    """Echoes the term as a correct transcript — needs the real term list.

    We re-derive the term from positional order against the on-disk list, so
    this provider reproduces a 100%-accurate run without touching the network.
    """

    name = "perfect-stt"

    def __init__(self, terms: list[str]) -> None:
        self._terms = list(terms)
        self._i = 0

    def transcribe(self, audio, *, vocab, language="en", timeout_s):  # noqa: ANN001
        term = self._terms[self._i]
        self._i += 1
        return SttResult(text=term, low_confidence=False)


# ---------------------------------------------------------------------------
# Normalisation + single-term matching
# ---------------------------------------------------------------------------

class Normalisation(unittest.TestCase):
    def test_casefold(self):
        self.assertEqual(normalize("PostgreSQL"), "postgresql")

    def test_strips_trailing_punctuation(self):
        self.assertEqual(normalize("Redis."), "redis")
        self.assertEqual(normalize("Kafka,"), "kafka")

    def test_collapses_whitespace(self):
        self.assertEqual(normalize("  web   socket  "), "web socket")

    def test_empty(self):
        self.assertEqual(normalize(""), "")


class TermMatching(unittest.TestCase):
    def test_exact_case_insensitive(self):
        self.assertTrue(term_matches("Kubernetes", "kubernetes"))

    def test_punctuation_tolerant(self):
        self.assertTrue(term_matches("Redis", "I used Redis."))

    def test_embedded_in_sentence(self):
        self.assertTrue(
            term_matches("Docker", "we containerised it with docker and shipped")
        )

    def test_wrong_term_fails(self):
        self.assertFalse(term_matches("GraphQL", "I built a REST API"))

    def test_no_spurious_substring_match(self):
        # "oauth" must NOT match inside an unrelated longer token.
        self.assertFalse(term_matches("OAuth", "the authorization flow"))

    def test_empty_term_never_matches(self):
        self.assertFalse(term_matches("", "anything"))


# ---------------------------------------------------------------------------
# Aggregate gate (AC-3)
# ---------------------------------------------------------------------------

class AggregateGate(unittest.TestCase):
    def test_pass_ratio_constant_is_eighty_percent(self):
        self.assertAlmostEqual(PASS_RATIO, 0.80)

    def test_perfect_run_passes(self):
        terms = load_terms()
        provider = PerfectSTT(terms)
        report = run_stt_eval(provider)
        self.assertEqual(report.total, len(terms))
        self.assertEqual(report.correct, len(terms))
        self.assertAlmostEqual(report.ratio, 1.0)
        self.assertTrue(report.passed)

    def test_exactly_eighty_percent_passes(self):
        terms = load_terms()
        n = len(terms)  # 25
        n_correct = 20  # 20/25 = 0.80 == bar
        # Correct transcripts for the first n_correct terms (in list order),
        # garbage for the rest.
        transcripts = list(terms[:n_correct]) + ["xxxxx"] * (n - n_correct)
        report = run_stt_eval(ScriptedSTT(transcripts))
        self.assertEqual(report.correct, n_correct)
        self.assertAlmostEqual(report.ratio, n_correct / n)
        self.assertTrue(report.passed)

    def test_below_eighty_percent_fails(self):
        terms = load_terms()
        n = len(terms)
        n_correct = 19  # 19/25 = 0.76 < 0.80
        transcripts = list(terms[:n_correct]) + ["xxxxx"] * (n - n_correct)
        report = run_stt_eval(ScriptedSTT(transcripts))
        self.assertEqual(report.correct, n_correct)
        self.assertFalse(report.passed)

    def test_vocab_primer_is_full_term_list(self):
        terms = load_terms()
        provider = ScriptedSTT(list(terms))
        run_stt_eval(provider)
        # Every transcribe call received the full term list as the vocab primer.
        self.assertTrue(provider.vocab_seen)
        for seen in provider.vocab_seen:
            self.assertEqual(seen, terms)


# ---------------------------------------------------------------------------
# On-disk dataset integrity (left as-is by this task — only verified)
# ---------------------------------------------------------------------------

class Dataset(unittest.TestCase):
    def test_twentyfive_terms(self):
        self.assertEqual(len(load_terms()), 25)

    def test_all_terms_have_a_clip(self):
        for term in load_terms():
            clip = _AUDIO_DIR / f"{term_slug(term)}.wav"
            self.assertTrue(clip.exists(), f"missing clip for {term}: {clip}")

    def test_all_clips_are_16khz_mono(self):
        for term in load_terms():
            clip = _AUDIO_DIR / f"{term_slug(term)}.wav"
            with wave.open(str(clip), "rb") as w:
                self.assertEqual(w.getframerate(), 16000, f"{clip} not 16kHz")
                self.assertEqual(w.getnchannels(), 1, f"{clip} not mono")

    def test_missing_clip_raises(self):
        # Point the harness at an empty audio dir → first term's clip is absent.
        empty = Path(__file__).resolve().parent
        with self.assertRaises(FileNotFoundError):
            run_stt_eval(ScriptedSTT(["x"]), audio_dir=empty / "__no_such_audio_dir__")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
