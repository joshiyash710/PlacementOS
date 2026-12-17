"""Unit tests for the AI-eval harnesses (T-EVAL-2 / T-EVAL-4).

These exercise the harness LOGIC with scripted ``FakeWorkflowLLM`` outputs — no
network, no real provider. They prove the harness correctly passes clean output
and fails grounding / specificity / injection / odds / fabrication violations.
The real-model robustness runs are a later owner/spend-gated sub-wave.
"""
