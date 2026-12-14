"""Judge service (spec §11, FR-E1/E2/E7, AC-4, migration 0003).

Runs the AI judge for a single interview turn, computes the weighted composite
score via ``api/rules/score_aggregate.weighted``, and persists the
``answer_score`` row.

Design rules
------------
* ``run_judge`` (from ``api.ai.tasks``) returns a ``JudgeResult`` with four
  ``Part`` objects.  Each ``Part`` has ``score`` (int|None) and ``quote``
  (str|None).  The schema coerces a scored-without-quote part to
  ``score=None`` (Rule 1) so we never store a fabricated score.
* The weighted composite is computed by ``score_aggregate.weighted``.  Parts
  with ``score=None`` substitute 0 for the composite calculation (treating an
  unscored part as a zero contribution rather than failing the whole answer).
* On repeated invalid JSON (``LLMOutputError`` after the provider's retry),
  ``is_unknown=True`` is stored and all part scores are ``None`` (Rule 1 —
  never fabricate a score, Constitution §9a).
* The function is designed to be callable cleanly from an async/parallel
  context (FR-E1); the LangGraph graph wires concurrency at a higher level.

Public function
---------------
``score_turn(...)`` — the single entry point for the route/graph layer.

Returns a dict with all ``answer_score`` column values plus the computed
composite so the caller does not need to re-read the DB row.
"""

from __future__ import annotations

import logging
from typing import Any

from api.ai.errors import LLMOutputError
from api.ai.llm_interface import LLMProvider
from api.ai.tasks import JUDGE_PROMPT_VERSION, run_judge
from api.rules.score_aggregate import weighted
from api.services.db import rls_session

logger = logging.getLogger(__name__)

# Rules version stamped onto every answer_score row for provenance.
RULES_VERSION = "ai-interview-rules-v1"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def score_turn(
    *,
    llm: LLMProvider,
    user_id: str,
    turn_id: str,
    question: str,
    answer: str,
    dossier: str | None = None,
    prompt_version: str = JUDGE_PROMPT_VERSION,
    rules_version: str = RULES_VERSION,
) -> dict[str, Any]:
    """Judge *answer* for the given *turn_id* and persist the ``answer_score``.

    Parameters
    ----------
    llm:
        The LLM provider instance.  Injected by the caller so this function
        is testable without real network.
    user_id:
        UUID string of the authenticated student (used for RLS).
    turn_id:
        UUID of the ``interview_turn`` whose answer is being judged.  Used as
        the foreign key in the ``answer_score`` insert.
    question:
        The verbatim question text.
    answer:
        The verbatim student answer text (corrected transcript).
    dossier:
        Optional GitHub dossier / scan context (passed to the judge prompt for
        grounded scoring; ``None`` is accepted).
    prompt_version:
        Judge prompt version for provenance (default ``"judge-v1"``).
    rules_version:
        Rules module version for provenance (default from ``skill_status``).

    Returns
    -------
    dict
        All fields that were persisted in ``answer_score``, plus:
        * ``composite`` (float | None) — the ``weighted(...)`` score, or
          ``None`` when ``is_unknown=True`` (all parts are None).

    Notes
    -----
    * On ``LLMOutputError`` → all part scores / quotes are ``None`` and
      ``is_unknown=True``.  The DB row is still persisted so the turn is
      tracked.
    * Parts with ``score=None`` (quote missing or LLM failure) contribute 0
      to the composite rather than raising an exception, keeping the interview
      flow uninterrupted (FR-E1).
    """
    is_unknown = False
    tech_score: int | None = None
    depth_score: int | None = None
    ps_score: int | None = None
    prac_score: int | None = None
    tech_quote: str | None = None
    depth_quote: str | None = None
    ps_quote: str | None = None
    prac_quote: str | None = None
    verdict_text: str | None = None
    note_text: str | None = None
    composite: float | None = None

    try:
        result = run_judge(
            llm,
            question=question,
            answer=answer,
            dossier=dossier,
            prompt_version=prompt_version,
        )
        tech_score = result.technical.score
        depth_score = result.depth.score
        ps_score = result.problem_solving.score
        prac_score = result.practical.score
        tech_quote = result.technical.quote
        depth_quote = result.depth.quote
        ps_quote = result.problem_solving.quote
        prac_quote = result.practical.quote
        verdict_text = result.verdict
        note_text = result.note

        # Compute weighted composite (Rule 3: rules decide, AI explains).
        # Parts with None score contribute 0 (unscored = zero evidence).
        composite = weighted(
            technical=tech_score if tech_score is not None else 0,
            depth=depth_score if depth_score is not None else 0,
            problem_solving=ps_score if ps_score is not None else 0,
            practical=prac_score if prac_score is not None else 0,
        )

    except LLMOutputError:
        # Rule 1: on repeated invalid JSON, mark is_unknown — do not fabricate.
        is_unknown = True
        composite = None
        logger.warning(
            "judge_service.score_turn: LLMOutputError for turn=%s; "
            "marking is_unknown=True",
            turn_id,
        )

    # Persist the answer_score row via RLS-enforced session.
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO answer_score (
                user_id, turn_id,
                technical, depth, problem_solving, practical,
                weighted,
                quote_technical, quote_depth,
                quote_problem_solving, quote_practical,
                verdict, note,
                prompt_version, rules_version,
                is_unknown
            ) VALUES (
                %s, %s,
                %s, %s, %s, %s,
                %s,
                %s, %s,
                %s, %s,
                %s, %s,
                %s, %s,
                %s
            )
            """,
            (
                user_id,
                turn_id,
                tech_score,
                depth_score,
                ps_score,
                prac_score,
                composite,
                tech_quote,
                depth_quote,
                ps_quote,
                prac_quote,
                verdict_text,
                note_text,
                prompt_version,
                rules_version,
                is_unknown,
            ),
        )

    logger.info(
        "judge_service.score_turn: user=%s turn=%s composite=%s is_unknown=%s",
        user_id,
        turn_id,
        composite,
        is_unknown,
    )

    return {
        "user_id": user_id,
        "turn_id": turn_id,
        "technical": tech_score,
        "depth": depth_score,
        "problem_solving": ps_score,
        "practical": prac_score,
        "weighted": composite,
        "quote_technical": tech_quote,
        "quote_depth": depth_quote,
        "quote_problem_solving": ps_quote,
        "quote_practical": prac_quote,
        "verdict": verdict_text,
        "note": note_text,
        "prompt_version": prompt_version,
        "rules_version": rules_version,
        "is_unknown": is_unknown,
        # Convenience alias
        "composite": composite,
    }
