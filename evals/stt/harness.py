"""STT accuracy eval harness (T-EVAL-1, spec §20 / AC-3).

Provider-injectable: the caller passes any :class:`~api.ai.stt_interface.STTProvider`
so unit tests run against a fake (zero network) and the gated live step runs
against the real Groq Whisper provider. This module adds NO transport logic and
NO vendor knowledge — it only orchestrates the term list, the audio clips, the
normalisation, and the aggregate gate.

Gate (AC-3): at least ``PASS_RATIO`` (80%) of the 25 tech terms must transcribe
correctly for the STT provider to clear the eval bar.

Scoring a single term
---------------------
For each term the harness reads ``audio/<slug>.wav`` and calls the injected
provider's :meth:`transcribe`, passing the full 25-term list as the vocab primer
(mirroring the product STT path, which biases Whisper toward domain vocabulary).
The term and the returned transcript are both normalised (casefold + strip
surrounding/duplicate whitespace + strip punctuation). A term is scored CORRECT
when its normalised form equals the normalised transcript OR appears as a
whitespace-delimited token span inside it (so a correct term embedded in a
sentence transcript still counts).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from api.ai.stt_interface import STTProvider

# AC-3 aggregate bar: >= 80% of terms transcribed correctly.
PASS_RATIO = 0.80

# Per-term transcription timeout for the provider (seconds). The fake ignores it;
# the real provider enforces it. Generous because clips are tiny.
TERM_TIMEOUT_S = 30.0

_EVAL_DIR = Path(__file__).resolve().parent
_TERMS_FILE = _EVAL_DIR / "tech_terms.txt"
_AUDIO_DIR = _EVAL_DIR / "audio"

# Matches any character that is not a letter, digit, or whitespace. Used to drop
# punctuation (periods, commas, quotes) before comparison so "Redis." == "redis".
_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
_WS_RE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Casefold, strip punctuation, and collapse whitespace.

    Unicode-normalised (NFKC) first so e.g. a non-breaking hyphen folds to a
    plain one. Returns a single-spaced, lowercased, punctuation-free string.
    """
    if not text:
        return ""
    folded = unicodedata.normalize("NFKC", text).casefold()
    no_punct = _PUNCT_RE.sub(" ", folded)
    return _WS_RE.sub(" ", no_punct).strip()


def term_slug(term: str) -> str:
    """Map a term to its audio filename slug (lowercased, e.g. 'PostgreSQL' -> 'postgresql')."""
    return term.strip().lower()


def load_terms(terms_file: Path | None = None) -> list[str]:
    """Read the tech-term list (one term per line, blanks ignored)."""
    path = terms_file or _TERMS_FILE
    lines = path.read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip()]


def term_matches(term: str, transcript: str) -> bool:
    """True if the normalised term equals or is a token-span of the transcript.

    Token-span (not substring) matching avoids false positives like "oauth"
    matching inside an unrelated longer word, while still crediting a term that
    appears within a sentence transcript.
    """
    n_term = normalize(term)
    n_tr = normalize(transcript)
    if not n_term:
        return False
    if n_term == n_tr:
        return True
    # Whitespace-delimited span match: " term " inside " transcript ".
    return f" {n_term} " in f" {n_tr} "


@dataclass
class TermResult:
    """Per-term outcome."""

    term: str
    transcript: str
    passed: bool


@dataclass
class SttEvalReport:
    """Aggregate STT eval report (AC-3)."""

    results: list[TermResult] = field(default_factory=list)
    total: int = 0
    correct: int = 0

    @property
    def ratio(self) -> float:
        if self.total == 0:
            return 0.0
        return self.correct / self.total

    @property
    def passed(self) -> bool:
        """Clears the AC-3 bar: >= PASS_RATIO of terms correct (and at least one term)."""
        return self.total > 0 and self.ratio >= PASS_RATIO


def run_stt_eval(
    provider: STTProvider,
    *,
    terms_file: Path | None = None,
    audio_dir: Path | None = None,
    timeout_s: float = TERM_TIMEOUT_S,
) -> SttEvalReport:
    """Run the 25-term STT accuracy eval against ``provider``.

    For each term: read ``audio/<slug>.wav``, transcribe (passing the full term
    list as the vocab primer, mirroring the product path), score with
    :func:`term_matches`, and aggregate against the AC-3 bar.

    Raises
    ------
    FileNotFoundError
        If the term list or any term's audio clip is missing — the eval must
        never silently skip a term (which would inflate the ratio).
    """
    a_dir = audio_dir or _AUDIO_DIR
    terms = load_terms(terms_file)
    report = SttEvalReport()

    for term in terms:
        clip = a_dir / f"{term_slug(term)}.wav"
        if not clip.exists():
            raise FileNotFoundError(f"STT eval: missing audio clip for term '{term}': {clip}")
        audio = clip.read_bytes()
        result = provider.transcribe(
            audio,
            vocab=terms,  # full term list as the vocab primer (product path)
            language="en",
            timeout_s=timeout_s,
        )
        transcript = result.text if result is not None else ""
        passed = term_matches(term, transcript)
        report.results.append(TermResult(term=term, transcript=transcript, passed=passed))
        report.total += 1
        if passed:
            report.correct += 1

    return report
