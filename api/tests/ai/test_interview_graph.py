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
    LiveTurn,
    calibrate_node,
    compile_interview_graph,
    compile_live_interview_graph,
    judge_node,
    resume_live_turn,
    start_live_session,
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


def _fake_score_factory(
    scores: list[float],
    llm: FakeWorkflowLLM,
    seen_kwargs: list[dict[str, Any]] | None = None,
):
    """A compute-only ``score_fn`` seam returning a scripted composite (no DB).

    Mirrors :func:`api.services.judge_service.compute_turn_score`: it is called with
    ``llm``, ``question``, ``answer``, ``dossier`` and NEVER a ``turn_id``/``user_id``.
    Optionally records every kwargs dict it receives so a test can assert the graph
    never passes a fabricated ``turn_id``.
    """
    box = {"i": 0}

    def _score(*, llm, question, answer, dossier=None, **kw):
        if seen_kwargs is not None:
            seen_kwargs.append(
                {"question": question, "answer": answer, "dossier": dossier, **kw}
            )
        i = box["i"]
        box["i"] = i + 1
        composite = scores[i] if i < len(scores) else 3.0
        return {
            "composite": composite,
            "is_unknown": False,
            "question": question,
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


class JudgeNodeIsComputeOnly(unittest.TestCase):
    """P1 fix: judge_node calls the compute-only seam with NO fabricated turn_id."""

    def test_judge_node_passes_no_turn_id_and_never_writes_db(self):
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        seen: list[dict[str, Any]] = []
        score_fn = _fake_score_factory([4.0], llm, seen_kwargs=seen)

        state = {
            "topic_index": 0,
            "current_question": "Explain retrieval.",
            "current_answer": "We chunk and embed documents.",
            "dossier": "built a RAG app",
            "llm": llm,
            "score_fn": score_fn,
            "scored_turns": [],
            "recent_scores": [],
        }
        out = judge_node(state)  # type: ignore[arg-type]

        # Exactly one compute call, and it carried NO turn_id / user_id.
        self.assertEqual(len(seen), 1)
        self.assertNotIn("turn_id", seen[0])
        self.assertNotIn("user_id", seen[0])
        # The computed dict is accumulated in-state (no DB write possible here).
        self.assertEqual(len(out["scored_turns"]), 1)
        self.assertNotIn("turn_id", out["scored_turns"][0])
        self.assertEqual(out["recent_scores"], [4.0])

    def test_judge_node_skips_silent_turn(self):
        """Rule 1: an empty answer is never scored (no fabrication)."""
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        seen: list[dict[str, Any]] = []
        score_fn = _fake_score_factory([4.0], llm, seen_kwargs=seen)
        state = {
            "topic_index": 0,
            "current_question": "Q?",
            "current_answer": "   ",
            "llm": llm,
            "score_fn": score_fn,
            "scored_turns": [],
            "recent_scores": [],
        }
        out = judge_node(state)  # type: ignore[arg-type]
        self.assertEqual(out, {})
        self.assertEqual(seen, [])


class LiveDriveInterruptsAfterAsk(unittest.TestCase):
    """The live graph pauses after ``ask`` and advances one turn per resume."""

    def _live_input(self, plan, llm, ask_counter, scores, seen=None):
        return dict(
            plan=plan,
            dossier="student built a RAG app",
            role="backend engineer",
            user_id="user-123",
            llm=llm,
            stt=CountingSTT(),
            vocab=["RAG"],
            stream_fn=_fake_stream_factory(ask_counter, llm),
            score_fn=_fake_score_factory(scores, llm, seen_kwargs=seen),
            closing_line_fn=lambda s: "Thanks, that is the end of our session.",
        )

    def test_start_pauses_after_first_ask(self):
        plan = _plan(3)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        ask_counter: dict[str, int] = {}
        app = compile_live_interview_graph()  # isolated checkpointer
        kw = self._live_input(plan, llm, ask_counter, [5.0, 5.0, 5.0])

        turn = start_live_session(app=app, **kw)

        self.assertIsInstance(turn, LiveTurn)
        self.assertFalse(turn.done)
        self.assertTrue(turn.question)  # first question composed
        self.assertIsNone(turn.answer)
        self.assertIsNone(turn.score)
        self.assertEqual(turn.turn_index, 0)
        # Exactly ONE ask happened — the graph did NOT run to completion.
        self.assertEqual(ask_counter["ask"], 1)

    def test_resume_scores_turn_and_composes_next_question(self):
        plan = _plan(3)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        ask_counter: dict[str, int] = {}
        seen: list[dict[str, Any]] = []
        app = compile_live_interview_graph()
        kw = self._live_input(plan, llm, ask_counter, [5.0, 5.0, 5.0], seen=seen)

        start = start_live_session(app=app, **kw)
        t1 = resume_live_turn(
            app=app, thread_id=start.thread_id, answer_text="we chunk and embed"
        )

        # This turn got a compute-only score (no turn_id) and a NEXT question.
        self.assertFalse(t1.done)
        self.assertEqual(t1.answer, "we chunk and embed")
        self.assertIsNotNone(t1.score)
        self.assertNotIn("turn_id", t1.score)
        self.assertEqual(t1.score["composite"], 5.0)
        self.assertTrue(t1.question)  # the second question is composed
        self.assertEqual(t1.turn_index, 0)
        # The judge seam saw NO fabricated turn_id.
        self.assertTrue(seen)
        self.assertNotIn("turn_id", seen[0])
        # Two asks total so far (start + after first resume), STT never touched
        # because the answer was injected as text (spec §11.3).
        self.assertEqual(ask_counter["ask"], 2)

    def test_loop_closes_after_planned_questions(self):
        plan = _plan(3)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        ask_counter: dict[str, int] = {}
        app = compile_live_interview_graph()
        kw = self._live_input(plan, llm, ask_counter, [5.0, 5.0, 5.0])

        start = start_live_session(app=app, **kw)
        scores: list[dict[str, Any]] = []
        last = None
        for i, ans in enumerate(["a1", "a2", "a3"]):
            last = resume_live_turn(
                app=app, thread_id=start.thread_id, answer_text=ans
            )
            if last.score is not None:
                scores.append(last.score)

        # After the 3 planned questions are answered, the arc closes.
        self.assertIsNotNone(last)
        self.assertTrue(last.done)
        self.assertIsNone(last.question)
        self.assertEqual(
            last.closing_text, "Thanks, that is the end of our session."
        )
        # Exactly 3 turns scored (no fabricated extras, Rule 1).
        self.assertEqual(len(scores), 3)
        # Exactly 3 asks — no stray extra question after close.
        self.assertEqual(ask_counter["ask"], 3)

    def test_silent_live_turn_scores_nothing(self):
        """Rule 1 on the live path: an empty injected answer yields no score."""
        plan = _plan(2)
        llm = FakeWorkflowLLM(stream_deltas=["x"])
        ask_counter: dict[str, int] = {}
        app = compile_live_interview_graph()
        kw = self._live_input(plan, llm, ask_counter, [])

        start = start_live_session(app=app, **kw)
        t1 = resume_live_turn(app=app, thread_id=start.thread_id, answer_text="")
        self.assertIsNone(t1.score)
        self.assertEqual(t1.answer, "")


if __name__ == "__main__":
    unittest.main()
