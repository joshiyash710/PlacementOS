"""Live AI smoke test — SKIPPED by default (spec 20; manager runs with keys).

This is the ONLY test in the suite that makes real network calls. It is skipped
unless BOTH are set:
  - ``RUN_LIVE_AI=1``
  - the provider's key (``GROQ_API_KEY`` for the default groq provider).

Run (PowerShell):
    $env:RUN_LIVE_AI=1; $env:GROQ_API_KEY="..."; \
      .venv/Scripts/python.exe -m unittest api.tests.ai.live.test_live_smoke -v

Run (bash):
    RUN_LIVE_AI=1 GROQ_API_KEY=... \
      .venv/Scripts/python.exe -m unittest api.tests.ai.live.test_live_smoke -v

It exercises a tiny real plan + a real judge end-to-end against the live
provider and asserts the contracts hold (plan parses; judge honours the
quote-or-null rule). A 200/valid-JSON is not proof of quality — the ≥30-answer
judge eval and the repositories/hostile-file evals in ``evals/`` are the quality
gate (spec 20). This smoke only proves the wiring + schemas round-trip live.
"""

from __future__ import annotations

import os
import unittest

from api.ai.ai_runs import InMemoryAiRunSink
from api.ai.schemas.card import CardText
from api.ai.schemas.judge import JudgeResult
from api.ai.schemas.plan import Plan
from api.ai.tasks import (
    candidate_specific_ratio,
    make_card_text,
    run_judge,
    run_plan,
)

_RUN_LIVE = os.environ.get("RUN_LIVE_AI") == "1"
_HAS_KEY = bool(os.environ.get("GROQ_API_KEY") or os.environ.get("GEMINI_API_KEY"))

_SCAN = (
    "repos:\n"
    "- name: mini-rag  (non-fork)\n"
    "  description: A small retrieval-augmented-generation demo.\n"
    "  languages: Python 95%, Dockerfile 5%\n"
    "  files: [src/rag.py, src/index.py, README.md]\n"
    "  readme: Uses FAISS for the vector index; embeddings via sentence-transformers.\n"
)


@unittest.skipUnless(
    _RUN_LIVE and _HAS_KEY,
    "live AI smoke skipped (set RUN_LIVE_AI=1 and a provider key to run)",
)
class LiveSmoke(unittest.TestCase):
    def setUp(self) -> None:
        from api.ai.provider_config import get_llm

        self.sink = InMemoryAiRunSink()
        self.llm = get_llm(sink=self.sink)

    def test_live_plan(self):
        plan = run_plan(self.llm, scan_dossier=_SCAN, paste=None, role=None)
        self.assertIsInstance(plan, Plan)
        self.assertGreater(len(plan.topics), 0)
        # Ratio is a float in [0,1]; grounding verification is the service's job.
        self.assertGreaterEqual(candidate_specific_ratio(plan), 0.0)
        self.assertTrue(any(r.task == "plan" and r.ok for r in self.sink.runs))

    def test_live_judge_quote_rule(self):
        result = run_judge(
            self.llm,
            question="Why did you choose FAISS for the vector index?",
            answer="I used FAISS because it is fast for approximate nearest "
            "neighbour search and runs in-process without a separate service.",
        )
        self.assertIsInstance(result, JudgeResult)
        # Any scored part MUST carry a non-empty quote (Rule 1).
        for part in (
            result.technical,
            result.depth,
            result.problem_solving,
            result.practical,
        ):
            if part.score is not None:
                self.assertTrue(part.quote and part.quote.strip())

    def test_live_card(self):
        card = make_card_text(
            self.llm,
            question="Why did you choose FAISS for the vector index?",
            answer="I used FAISS for fast approximate nearest neighbour search.",
        )
        self.assertIsInstance(card, CardText)
        self.assertLessEqual(len(card.skill.split()), 6)
        self.assertLessEqual(len(card.claim.split()), 28)


if __name__ == "__main__":
    unittest.main()
