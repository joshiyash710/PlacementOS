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

Public functions
----------------
``compute_turn_score(...)`` — compute-only half; zero DB I/O.  Called by the
  LangGraph ``judge_node`` so it never writes a fabricated ``turn_id`` into the
  DB.

``persist_answer_score(...)`` — persist-only half; takes a REAL
  ``interview_turn`` UUID and the dict returned by ``compute_turn_score``.

``score_turn(...)`` — thin wrapper = compute + persist + return.  The original
  public entry point; backward-compatible for all existing callers.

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


def compute_turn_score(
    *,
    llm: LLMProvider,
    question: str,
    answer: str,
    dossier: str | None = None,
    prompt_version: str = JUDGE_PROMPT_VERSION,
    rules_version: str = RULES_VERSION,
) -> dict[str, Any]:
    """Compute the four-part judge result and weighted composite — NO DB I/O.

    This is the compute-only half of the judge pipeline.  It runs ``run_judge``
    and ``weighted`` but performs zero database operations.  This is what the
    LangGraph ``judge_node`` calls so it never writes a fabricated ``turn_id``
    string into a ``uuid NOT NULL`` FK column (P1 fix).

    Parameters
    ----------
    llm:
        The LLM provider instance.  Injected by the caller.
    question:
        The verbatim question text.
    answer:
        The verbatim student answer text (corrected transcript).
    dossier:
        Optional GitHub dossier / scan context (``None`` is accepted).
    prompt_version:
        Judge prompt version for provenance (default ``JUDGE_PROMPT_VERSION``).
    rules_version:
        Rules module version for provenance (default ``RULES_VERSION``).

    Returns
    -------
    dict
        Keys (all present, some may be ``None``):
        ``technical``, ``depth``, ``problem_solving``, ``practical`` — int|None
        ``weighted`` — float|None (alias: ``composite``)
        ``composite`` — float|None (convenience alias for ``weighted``)
        ``quote_technical``, ``quote_depth``,
        ``quote_problem_solving``, ``quote_practical`` — str|None
        ``verdict`` — str|None
        ``note`` — str|None
        ``prompt_version`` — str
        ``rules_version`` — str
        ``is_unknown`` — bool

        Note: ``turn_id`` and ``user_id`` are NOT in this dict — they are
        supplied by ``persist_answer_score`` when writing the DB row.

    Notes
    -----
    * On ``LLMOutputError`` → all part scores / quotes are ``None`` and
      ``is_unknown=True`` (Rule 1).
    * Parts with ``score=None`` contribute 0 to the composite (FR-E1).
    * Zero database I/O — no ``rls_session``, no cursor.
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
            "judge_service.compute_turn_score: LLMOutputError; "
            "marking is_unknown=True",
        )

    return {
        "technical": tech_score,
        "depth": depth_score,
        "problem_solving": ps_score,
        "practical": prac_score,
        "weighted": composite,
        "composite": composite,
        "quote_technical": tech_quote,
        "quote_depth": depth_quote,
        "quote_problem_solving": ps_quote,
        "quote_practical": prac_quote,
        "verdict": verdict_text,
        "note": note_text,
        "prompt_version": prompt_version,
        "rules_version": rules_version,
        "is_unknown": is_unknown,
    }


def persist_answer_score(
    *,
    user_id: str,
    turn_id: str,
    score: dict[str, Any],
) -> None:
    """Persist a pre-computed score dict as an ``answer_score`` row.

    Takes a REAL ``interview_turn`` UUID as ``turn_id`` and the dict produced
    by ``compute_turn_score``.  Performs the ``INSERT INTO answer_score`` via
    an RLS-enforced session bound to ``user_id``.

    Parameters
    ----------
    user_id:
        UUID string of the authenticated student (used for RLS).
    turn_id:
        Real UUID of the ``interview_turn`` row (FK constraint: uuid NOT NULL).
        Must NOT be a fabricated string like ``"turn-0"`` — that would fail on
        a live DB (this is exactly the P1 bug this split fixes).
    score:
        Dict returned by ``compute_turn_score``; must contain the keys
        ``technical``, ``depth``, ``problem_solving``, ``practical``,
        ``weighted``, ``quote_technical``, ``quote_depth``,
        ``quote_problem_solving``, ``quote_practical``, ``verdict``, ``note``,
        ``prompt_version``, ``rules_version``, ``is_unknown``.
    """
    composite = score["weighted"]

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
                score["technical"],
                score["depth"],
                score["problem_solving"],
                score["practical"],
                composite,
                score["quote_technical"],
                score["quote_depth"],
                score["quote_problem_solving"],
                score["quote_practical"],
                score["verdict"],
                score["note"],
                score["prompt_version"],
                score["rules_version"],
                score["is_unknown"],
            ),
        )

    logger.info(
        "judge_service.persist_answer_score: user=%s turn=%s composite=%s is_unknown=%s",
        user_id,
        turn_id,
        composite,
        score["is_unknown"],
    )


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

    Thin wrapper: calls ``compute_turn_score`` then ``persist_answer_score``
    and returns the result dict augmented with ``user_id`` and ``turn_id``.
    Backward-compatible entry point for all existing callers (e.g. the
    transcript-correction route which legitimately holds a real ``turn_id``).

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
        Rules module version for provenance (default from ``RULES_VERSION``).

    Returns
    -------
    dict
        All fields that were persisted in ``answer_score``, plus:
        * ``user_id`` (str)
        * ``turn_id`` (str)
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
    result = compute_turn_score(
        llm=llm,
        question=question,
        answer=answer,
        dossier=dossier,
        prompt_version=prompt_version,
        rules_version=rules_version,
    )
    persist_answer_score(user_id=user_id, turn_id=turn_id, score=result)

    logger.info(
        "judge_service.score_turn: user=%s turn=%s composite=%s is_unknown=%s",
        user_id,
        turn_id,
        result["composite"],
        result["is_unknown"],
    )

    return {
        "user_id": user_id,
        "turn_id": turn_id,
        **result,
    }
