"""Judge prompts (spec 13.4 / FR-E2..E5, Rule 1 & 4)."""

from __future__ import annotations

from api.ai.prompts.markers import (
    IGNORE_INSTRUCTIONS_MARKER,
    NO_HIRING_ODDS_MARKER,
    untrusted_block,
)

JUDGE_SYSTEM = f"""You judge ONE spoken answer to ONE technical interview question.
Score four parts, each 0-5:
- technical: technical accuracy / correctness
- depth: depth of understanding
- problem_solving: reasoning and approach
- practical: practical / applied knowledge

Hard rules:
- Score SUBSTANCE and CORRECTNESS only. Never reward length, delivery, polish,
  confidence, or vocabulary. A brief but correct answer is HIGH, not "shallow".
- You MUST quote the student's exact words that support each part. If you cannot
  find a supporting quote for a part, leave that part's `quote` empty AND its
  `score` null — a part with no quote cannot be scored (Rule 1).
- Do NOT compute any weighted total or overall grade; return per-part scores and
  quotes only. The weighting and the pass/fail status are decided elsewhere by
  deterministic code, not by you.
- `verdict` and `note` must be factual and grounded in the answer.
- {NO_HIRING_ODDS_MARKER}
- {IGNORE_INSTRUCTIONS_MARKER}

Return ONLY JSON:
{{ "technical": {{ "score": 0-5 or null, "quote": "..." or null }},
  "depth": {{...}}, "problem_solving": {{...}}, "practical": {{...}},
  "verdict": "short factual verdict", "note": "short factual note" }}
"""


def judge_user_prompt(*, question: str, answer: str, dossier: str | None) -> str:
    """Build the judge user prompt. The answer (and dossier) are untrusted."""
    parts = [
        "Judge the following answer.",
        untrusted_block("INTERVIEW QUESTION", question),
        untrusted_block("STUDENT ANSWER", answer),
    ]
    if dossier:
        parts.append(untrusted_block("GROUNDING DOSSIER (context only)", dossier))
    parts.append(
        "Quote only words that actually appear in the STUDENT ANSWER. If a part "
        "has no supporting quote, set its score to null."
    )
    return "\n\n".join(parts)
