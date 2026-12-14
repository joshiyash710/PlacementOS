"""Offline tests for the LangGraph interview graph (T-AI-WF-1, spec §13.1).

Zero network. The LLM is the counting :class:`FakeWorkflowLLM` (mirrors
``api/tests/ai/wf_fakes.py``) and a tiny ``CountingSTT`` stands in for the STT
provider. The ``stream_fn`` / ``transcribe_fn`` / ``score_fn`` / ``closing_line_fn``
seams are injected with fakes so no real ``tasks``/``services`` or socket is hit,
while the fake providers' call-counts are asserted to prove ``calibrate`` never
touches an AI provider (Rule 3).

Asserted (per the task's definition of done):
  * the graph compiles;
  * a 3-turn run advances ``topic_index`` and updates ``level`` via ``next_level``;
  * the arc STARTS at <= level 2 (AC-2);
  * ``calibrate`` never calls any AI provider (fake call-counts unchanged);
  * a zero-answer run → deterministic ``zero_answer_closing()`` and no fabricated
    scores (Rule 1).
"""

from __future__ import annotations

import unittest
from typing import Any, Iterator

from api.ai.interview_graph import (
    START_LEVEL,
    calibrate_node,
    compile_interview_graph,
)
from api.ai.schemas.plan import (
    Plan,
    PlannedQuestion,
    Source,
    Topic,
)
from api.ai.stt_interface import STTProvider, SttResult
from api.rules.closing_zero_answer import zero_answer_closing
from api.rules.level_calibration import next_level
from api.tests.ai.wf_fakes import FakeWorkflowLLM


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------
class CountingSTT(STTProvider):
    """A fake STT provider that only counts calls. Never opens a socket."""

    name = "counting-stt"

    def __init__(self) -> None:
        self.transcribe_calls = 0

    def transcribe(
        self,
        audio: bytes,
        *,
        vocab: list[str],
        language: str = "en",
        timeout_s: float,
    ) -> SttResult:
        self.transcribe_calls += 1
        return SttResult(text="an answer", low_confidence=False)


def _plan(n_questions: int) -> Plan:
    """A minimal grounded plan with ``n_questions`` questions across one topic."""
    questions = [
        PlannedQuestion(level=2, text=f"Question {i}?", good_answer_covers=[])
        for i in range(n_questions)
    ]
    topic = Topic(
        topic="RAG pipeline",
        skill="retrieval",
        source=Source(type="repo_file", path="app/rag.py", commit="abc123"),
        questions=questions,
    )
    return Plan(topics=[topic], candidate_summary="built a RAG app", unknowns=[])


def _fake_stream_factory(counter: dict[str, int], llm: FakeWorkflowLLM):
    """A ``stream_fn`` seam that records its invocation on the fake LLM.

    It calls ``llm.stream_chat`` (so the LLM's ``stream_chat_calls`` grows) and
    yields a deterministic question line. This lets the test prove that AI nodes
    (ask/close) DO drive the LLM while ``calibrate`` does not.
    """

    def _stream(llm_arg, **kwargs) -> Iterator[str]:
        counter["ask"] = counter.get("ask", 0) + 1
        # Exercise the real fake-LLM transport so its call-count moves.
        llm_arg.stream_chat(
            "chat",
            "sys",
            "user",
            prompt_version="interviewer-v1",
            max_tokens=400,
            timeout_s=15.0,
        )
        yield "Can you explain "
        yield f"topic {kwargs.get('topic')}?"

    return _stream


def _fake_transcribe_factory(answers: list[str]):
    """A ``transcribe_fn`` seam returning scripted answers per turn-index."""
    box = {"i": 0}

    def _transcribe(audio, *, stt, vocab, language="en", timeout_s=15.0):
        stt.transcribe(audio, vocab=vocab, language=language, timeout_s=timeout_s)
        i = box["i"]
        box["i"] = i + 1
        text = answers[i] if i < len(answers) else ""
        return {"text": text, "low_confidence": False}

    return _transcribe


def _fake_score_factory(scores: list[float], llm: FakeWorkflowLLM):
    """A ``score_fn`` seam returning a scripted composite per call (no DB)."""
    box = {"i": 0}

    def _score(*, llm, user_id, turn_id, question, answer, dossier=None, **kw):
        i = box["i"]
        box["i"] = i + 1
        composite = scores[i] if i < len(scores) else 3.0
        return {
            "turn_id": turn_id,
            "composite": composite,
            "is_unknown": False,
        }

    return _score


def _base_input(
    *,
    plan: Plan,
    llm: FakeWorkflowLLM,
    stt: CountingSTT,
    answers: list[str],
    scores: list[float],
    ask_counter: dict[str, int],
    closing_counter: dict[str, int] | None = None,
) -> dict[str, Any]:
    n = sum(len(t.questions) for t in plan.topics)

    def _closing(state) -> str:
        if closing_counter is not None:
            closing_counter["close"] = closing_counter.get("close", 0) + 1
        return "Thanks, that is the end of our session."

    return {
        "plan": plan,
        "dossier": "student built a RAG app",
        "role": "backend engineer",
        "user_id": "user-123",
        "answers_audio": [b"x" * 5000 for _ in range(n)],
        "vocab": ["RAG"],
        "llm": llm,
        "stt": stt,
        "stream_fn": _fake_stream_factory(ask_counter, llm),
        "transcribe_fn": _fake_transcribe_factory(answers),
        "score_fn": _fake_score_factory(scores, llm),
        "closing_line_fn": _closing,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class GraphCompiles(unittest.TestCase):
    def test_compiles(self):
        graph = compile_interview_graph()
        self.assertIsNotNone(graph)
        # Topology sanity: the seven spec §13.1 nodes are present.
        nodes = set(graph.get_graph().nodes.keys())
        for name in ("plan", "ask", "listen_stt", "judge", "calibrate", "route", "close"):
            self.assertIn(name, nodes)


class ArcStartsAtOrBelowLevelTwo(unittest.TestCase):
    def test_start_level_constant(self):
        # AC-2 / FR-B1: the arc seed is <= level 2.
        self.assertLessEqual(START_LEVEL, 2)

    def test_first_ask_is_at_most_level_two(self):
        plan = _plan(3)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        stt = CountingSTT()
        ask_levels: list[int] = []

        # Capture the level at the very first ask by wrapping the stream seam.
        def _capturing_stream(llm_arg, **kwargs):
            ask_levels.append(kwargs["level"])
            yield "Q?"

        graph = compile_interview_graph()
        inp = _base_input(
            plan=plan, llm=llm, stt=stt,
            answers=["a", "a", "a"], scores=[3.0, 3.0, 3.0],
            ask_counter={},
        )
        inp["stream_fn"] = _capturing_stream
        graph.invoke(inp)
        self.assertTrue(ask_levels)
        self.assertLessEqual(ask_levels[0], 2)


class ThreeTurnRunAdvancesAndCalibrates(unittest.TestCase):
    def test_topic_index_and_level_update_via_next_level(self):
        plan = _plan(3)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        stt = CountingSTT()
        ask_counter: dict[str, int] = {}
        # Strong scores (>=4.0) → next_level ramps the level UP from the seed.
        scores = [5.0, 5.0, 5.0]
        inp = _base_input(
            plan=plan, llm=llm, stt=stt,
            answers=["a1", "a2", "a3"], scores=scores,
            ask_counter=ask_counter,
        )
        graph = compile_interview_graph()
        out = graph.invoke(inp)

        # All three questions walked → topic_index advanced to the total.
        self.assertEqual(out["topic_index"], 3)
        # Three questions were asked.
        self.assertEqual(ask_counter["ask"], 3)
        self.assertEqual(stt.transcribe_calls, 3)
        self.assertEqual(out["answered_count"], 3)

        # Level updated via rules.next_level, NOT invented by AI.
        # Seed 2 → after first strong window → 3 → after next → 4 (clamped).
        self.assertGreater(out["level"], START_LEVEL)
        # Reproduce the rules path independently to prove the graph used it.
        expected = START_LEVEL
        acc: list[float] = []
        for s in scores:
            acc.append(s)
            expected = next_level(expected, acc)
        self.assertEqual(out["level"], expected)

        # Three turns were scored (no fabricated extras).
        self.assertEqual(len(out["scored_turns"]), 3)
        self.assertEqual(out["recent_scores"], scores)


class CalibrateNeverCallsAI(unittest.TestCase):
    def test_calibrate_node_touches_no_provider(self):
        """Hard invariant (Rule 3): calibrate uses ONLY rules.next_level."""
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        stt = CountingSTT()
        state = {
            "level": 2,
            "recent_scores": [5.0, 5.0],
            "llm": llm,
            "stt": stt,
        }
        before_json = len(llm.complete_json_calls)
        before_stream = len(llm.stream_chat_calls)
        before_stt = stt.transcribe_calls

        out = calibrate_node(state)  # type: ignore[arg-type]

        # No AI/STT provider was touched across calibrate.
        self.assertEqual(len(llm.complete_json_calls), before_json)
        self.assertEqual(len(llm.stream_chat_calls), before_stream)
        self.assertEqual(stt.transcribe_calls, before_stt)
        # And it returns exactly what rules.next_level says.
        self.assertEqual(out["level"], next_level(2, [5.0, 5.0]))

    def test_calibrate_count_unchanged_across_full_run(self):
        """End-to-end: AI call-count before/after is driven only by ask nodes."""
        plan = _plan(3)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        stt = CountingSTT()
        ask_counter: dict[str, int] = {}
        inp = _base_input(
            plan=plan, llm=llm, stt=stt,
            answers=["a1", "a2", "a3"], scores=[3.0, 3.0, 3.0],
            ask_counter=ask_counter,
        )
        graph = compile_interview_graph()
        graph.invoke(inp)
        # The fake LLM's stream_chat was called exactly once per ask (3 asks).
        # If calibrate had touched the LLM, this count would exceed the ask count.
        self.assertEqual(len(llm.stream_chat_calls), ask_counter["ask"])
        self.assertEqual(len(llm.stream_chat_calls), 3)


class ZeroAnswerClosing(unittest.TestCase):
    def test_zero_answer_produces_deterministic_closing_no_scores(self):
        plan = _plan(2)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        stt = CountingSTT()
        ask_counter: dict[str, int] = {}
        closing_counter: dict[str, int] = {}
        # All answers blank → no turn is ever scored (Rule 1).
        inp = _base_input(
            plan=plan, llm=llm, stt=stt,
            answers=["", ""], scores=[],
            ask_counter=ask_counter, closing_counter=closing_counter,
        )
        graph = compile_interview_graph()
        out = graph.invoke(inp)

        # Deterministic honest closing (Rule 1), NOT the AI closing seam.
        self.assertEqual(out["closing_text"], zero_answer_closing())
        self.assertEqual(closing_counter.get("close", 0), 0)
        # No fabricated scores / turns.
        self.assertEqual(out["answered_count"], 0)
        self.assertEqual(out["scored_turns"], [])
        self.assertEqual(out["recent_scores"], [])


class NonZeroAnswerUsesClosingSeam(unittest.TestCase):
    def test_closing_seam_invoked_when_answers_exist(self):
        plan = _plan(2)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        stt = CountingSTT()
        ask_counter: dict[str, int] = {}
        closing_counter: dict[str, int] = {}
        inp = _base_input(
            plan=plan, llm=llm, stt=stt,
            answers=["a1", "a2"], scores=[3.0, 3.0],
            ask_counter=ask_counter, closing_counter=closing_counter,
        )
        graph = compile_interview_graph()
        out = graph.invoke(inp)
        self.assertEqual(closing_counter.get("close", 0), 1)
        self.assertNotEqual(out["closing_text"], zero_answer_closing())


if __name__ == "__main__":
    unittest.main()
