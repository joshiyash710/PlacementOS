"""Instrumentation test for first-word latency recording (T-EVAL-6).

Verifies that when ``start_live_interview`` drives a live turn, the first
non-empty delta from the stream_fn triggers a ``chat`` ai_run record with a
populated ``ms`` field stored in the injected sink.

No network, no real DB, no real LLM.  Uses:
  - ``InMemoryAiRunSink`` as the latency sink (in-memory, verifiable).
  - A fake ``stream_fn`` that yields two deltas ("Hello " and "world.").
  - ``interview_service._make_first_word_stream_fn`` directly (unit test).
  - Mocked ``start_live_session`` / ``_load_plan_and_dossier`` / ``rls_session``
    for the ``start_live_interview`` integration smoke.
"""

from __future__ import annotations

import time
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# Unit tests for _make_first_word_stream_fn
# ---------------------------------------------------------------------------


class TestMakeFirstWordStreamFn(unittest.TestCase):
    """Direct unit tests for the latency-wrapper helper."""

    def _get_helper(self):
        from api.services.interview_service import _make_first_word_stream_fn

        return _make_first_word_stream_fn

    def test_first_delta_triggers_chat_ai_run(self):
        """First non-empty delta causes one 'chat' record in the sink."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _fake_stream(llm, **kwargs):
            yield "Hello "
            yield "world."

        instrumented = make(_fake_stream, sink=sink, model="test-model")
        deltas = list(instrumented(None))

        self.assertEqual(deltas, ["Hello ", "world."])
        self.assertEqual(len(sink.runs), 1)
        run = sink.runs[0]
        self.assertEqual(run.task, "chat")
        self.assertEqual(run.model, "test-model")
        self.assertTrue(run.ok)
        # ms may be 0 on a very fast test run; we only assert it is a non-negative int.
        self.assertGreaterEqual(run.ms, 0)

    def test_ms_is_populated_integer(self):
        """ms must be a positive integer (milliseconds)."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _fake_stream(llm, **kwargs):
            yield "delta"

        instrumented = make(_fake_stream, sink=sink, model="m")
        list(instrumented(None))

        run = sink.runs[0]
        self.assertIsInstance(run.ms, int)
        self.assertGreaterEqual(run.ms, 0)

    def test_only_one_record_per_stream_regardless_of_delta_count(self):
        """The record is emitted ONCE per stream, on the first non-empty delta."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _fake_stream(llm, **kwargs):
            for word in ["a", "b", "c", "d", "e"]:
                yield word

        instrumented = make(_fake_stream, sink=sink, model="m")
        list(instrumented(None))

        self.assertEqual(len(sink.runs), 1)

    def test_empty_stream_records_ok_false(self):
        """An empty stream (no deltas) emits one record with ok=False."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _empty_stream(llm, **kwargs):
            return
            yield  # pragma: no cover — make it a generator

        instrumented = make(_empty_stream, sink=sink, model="m")
        deltas = list(instrumented(None))

        self.assertEqual(deltas, [])
        self.assertEqual(len(sink.runs), 1)
        self.assertFalse(sink.runs[0].ok)

    def test_empty_leading_deltas_skipped_for_timing(self):
        """Leading empty strings are not counted as 'first delta'."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _stream_with_empty_leader(llm, **kwargs):
            yield ""   # empty — should NOT trigger the record
            yield ""   # still empty
            yield "real content"

        instrumented = make(_stream_with_empty_leader, sink=sink, model="m")
        deltas = list(instrumented(None))

        self.assertEqual(deltas, ["", "", "real content"])
        self.assertEqual(len(sink.runs), 1)
        self.assertTrue(sink.runs[0].ok)

    def test_all_deltas_are_yielded_unchanged(self):
        """The wrapper must be transparent — no deltas lost or mutated."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()
        expected = ["Hello", " ", "world", "!"]

        def _fake_stream(llm, **kwargs):
            yield from expected

        instrumented = make(_fake_stream, sink=sink, model="m")
        got = list(instrumented(None))

        self.assertEqual(got, expected)

    def test_null_sink_does_not_raise(self):
        """NullAiRunSink is acceptable (default for production when DB not wired)."""
        from api.ai.ai_runs import NullAiRunSink

        sink = NullAiRunSink()
        make = self._get_helper()

        def _fake_stream(llm, **kwargs):
            yield "hi"

        instrumented = make(_fake_stream, sink=sink, model="m")
        deltas = list(instrumented(None))
        self.assertEqual(deltas, ["hi"])  # no exception raised

    def test_prompt_version_is_interviewer_v1(self):
        """The prompt_version on the latency record must be 'interviewer-v1'."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _fake_stream(llm, **kwargs):
            yield "q"

        instrumented = make(_fake_stream, sink=sink, model="m")
        list(instrumented(None))

        self.assertEqual(sink.runs[0].prompt_version, "interviewer-v1")

    def test_tokens_is_zero(self):
        """Streaming does not carry token usage; tokens must be 0."""
        from api.ai.ai_runs import InMemoryAiRunSink

        sink = InMemoryAiRunSink()
        make = self._get_helper()

        def _fake_stream(llm, **kwargs):
            yield "q"

        instrumented = make(_fake_stream, sink=sink, model="m")
        list(instrumented(None))

        self.assertEqual(sink.runs[0].tokens, 0)


# ---------------------------------------------------------------------------
# Integration smoke: start_live_interview wires the latency sink
# ---------------------------------------------------------------------------


class TestStartLiveInterviewLatencyWiring(unittest.TestCase):
    """Smoke test: start_live_interview emits a chat record via the sink."""

    def test_first_delta_recorded_via_latency_sink(self):
        """
        When start_live_interview is called with a latency_sink, the
        instrumented stream_fn must emit a 'chat' ai_run record on the first
        delta that the graph produces.
        """
        from api.ai.ai_runs import InMemoryAiRunSink
        from api.ai.interview_graph import LiveTurn

        sink = InMemoryAiRunSink()

        # Fake plan and dossier (just need the shapes, not real content).
        fake_plan = MagicMock()
        fake_dossier = "dossier"

        # fake live turn — simulates what start_live_session returns.
        fake_live_turn = LiveTurn(
            thread_id="sess-1",
            turn_index=0,
            question="Tell me about your project.",
            answer=None,
            score=None,
            closing_text=None,
            done=False,
        )

        # Capture the stream_fn that interview_service constructs and passes
        # to start_live_session so we can verify it emits a record.
        captured_stream_fn: list = []

        def _fake_start_live_session(**kwargs):
            fn = kwargs.get("stream_fn")
            if fn is not None:
                captured_stream_fn.append(fn)
                # Exercise the stream_fn so the sink gets the record.
                list(fn(None))
            return fake_live_turn

        fake_llm = MagicMock()
        fake_llm.model = "fake-model"

        @contextmanager
        def _fake_rls(user_id):
            cur = MagicMock()
            cur.fetchone.return_value = None
            yield cur

        with (
            patch(
                "api.services.interview_service._load_plan_and_dossier",
                return_value=(fake_plan, fake_dossier),
            ),
            patch(
                "api.services.interview_service._set_session_status",
            ),
            patch(
                "api.services.interview_service.start_live_session",
                side_effect=_fake_start_live_session,
            ),
        ):
            # Provide a fake stream_fn so the instrumented wrapper has
            # something to call that emits a delta.
            def _test_stream_fn(llm, **kwargs):
                yield "First question?"

            from api.services.interview_service import start_live_interview

            result = start_live_interview(
                "sess-1",
                "user-1",
                llm=fake_llm,
                stream_fn=_test_stream_fn,
                latency_sink=sink,
            )

        # The sink must have exactly one 'chat' record.
        self.assertEqual(len(sink.runs), 1)
        run = sink.runs[0]
        self.assertEqual(run.task, "chat")
        self.assertTrue(run.ok)
        self.assertGreaterEqual(run.ms, 0)

    def test_no_sink_uses_null_sink_silently(self):
        """When latency_sink is None, NullAiRunSink is used — no error raised."""
        from api.ai.interview_graph import LiveTurn

        fake_live_turn = LiveTurn(
            thread_id="sess-2",
            turn_index=0,
            question="Q?",
            answer=None,
            score=None,
            closing_text=None,
            done=False,
        )

        def _fake_start(**kwargs):
            fn = kwargs.get("stream_fn")
            if fn:
                list(fn(None))  # exercise to prove NullSink doesn't raise
            return fake_live_turn

        fake_llm = MagicMock()
        fake_llm.model = "fake-model"

        with (
            patch(
                "api.services.interview_service._load_plan_and_dossier",
                return_value=(MagicMock(), "dossier"),
            ),
            patch("api.services.interview_service._set_session_status"),
            patch(
                "api.services.interview_service.start_live_session",
                side_effect=_fake_start,
            ),
        ):

            def _stream(llm, **kwargs):
                yield "Q?"

            from api.services.interview_service import start_live_interview

            # Must not raise even though no sink is provided.
            start_live_interview(
                "sess-2",
                "user-2",
                llm=fake_llm,
                stream_fn=_stream,
                latency_sink=None,
            )


if __name__ == "__main__":
    unittest.main()
