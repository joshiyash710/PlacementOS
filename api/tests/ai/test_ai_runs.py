"""Tests that the ai_runs sink is STRUCTURALLY content-free (FR-J7, 12.10)."""

from __future__ import annotations

import dataclasses
import unittest

from api.ai.ai_runs import (
    ALLOWED_FIELDS,
    AiRunRecord,
    InMemoryAiRunSink,
    NullAiRunSink,
)


class AiRunRecordShape(unittest.TestCase):
    def test_record_has_exactly_the_six_fields(self):
        names = {f.name for f in dataclasses.fields(AiRunRecord)}
        self.assertEqual(names, {"task", "model", "prompt_version", "tokens", "ms", "ok"})
        self.assertEqual(names, set(ALLOWED_FIELDS))

    def test_no_personal_text_field_exists(self):
        names = {f.name for f in dataclasses.fields(AiRunRecord)}
        for forbidden in ("text", "content", "answer", "quote", "transcript", "resume", "prompt"):
            self.assertNotIn(forbidden, names)

    def test_record_is_frozen(self):
        rec = AiRunRecord("plan", "m", "v1", 10, 5, True)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            rec.task = "judge"  # type: ignore[misc]

    def test_cannot_add_extra_field(self):
        with self.assertRaises(TypeError):
            AiRunRecord("plan", "m", "v1", 10, 5, True, "secret text")  # type: ignore[call-arg]


class Sinks(unittest.TestCase):
    def test_null_sink_is_noop(self):
        self.assertIsNone(NullAiRunSink().record(AiRunRecord("plan", "m", "v", 0, 0, True)))

    def test_in_memory_sink_collects(self):
        sink = InMemoryAiRunSink()
        rec = AiRunRecord("stt", "whisper-large-v3-turbo", "stt-v1", 0, 12, True)
        sink.record(rec)
        self.assertEqual(sink.runs, [rec])


if __name__ == "__main__":
    unittest.main()
