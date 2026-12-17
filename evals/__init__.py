"""PlacementOS AI evaluation harnesses (spec §20).

Each subpackage is a provider-injectable harness: every entry point takes an
``LLMProvider`` so the SAME code runs against the scriptable
:class:`api.tests.ai.wf_fakes.FakeWorkflowLLM` (unit tests, zero spend) or a real
provider (an owner/spend-gated live run, NOT exercised by the unit suite).

Subpackages:
* :mod:`evals.planner` — T-EVAL-2 planner grounding eval (AC-1 / FR-A3).
* :mod:`evals.hostile` — T-EVAL-4 hostile-file eval (AC-14 / spec §13.8).
"""
