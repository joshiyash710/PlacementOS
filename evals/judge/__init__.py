"""Judge agreement eval (T-EVAL-3): judge-vs-human score agreement (spec §20 / AC-4).

``scored_answers.jsonl`` is the gold set — one JSON object per line. Each row has
``question`` and ``answer`` (a transcribed interview answer) plus a ``human_score``
(the HUMAN reference composite, 0..5) that the harness compares the AI judge
against. The gate (AC-4): the weighted judge score must be within 1 point of the
human score on >= 80% of >= 30 scored pairs.

IMPORTANT — gold-set integrity (never fabricate human scores):
  * The one real pair on disk (spike card ``924e760a``) is seeded with its real
    ``question``/``answer`` but ``human_score: null`` — the spike's AI score is NOT
    a human reference, so the owner MUST add a real human score.
  * Two rows are CLEARLY-MARKED templates (``"_template": true`` + placeholder
    text) that only show the required shape; the harness ignores them.
  * The owner must add the remaining ~30 real pairs with their own human scores
    before this eval can produce a meaningful pass/fail (until then the harness
    reports ``insufficient_gold_data``).
"""
