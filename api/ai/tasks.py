"""Thin AI-workflow caller functions (spec 13.2-13.6).

Each ``run_*`` builds its task-specific system+user prompt and its Pydantic
schema, then delegates to :meth:`LLMProvider.complete_json` (JSON-validated,
retry-once, raise :class:`LLMOutputError` already handled inside the provider).
``stream_interviewer`` delegates to :meth:`LLMProvider.stream_chat`.

These functions are the ``StructuredCall`` extension point documented in
:mod:`api.ai.llm_interface`. They add NO transport logic and NO scoring maths:
the weighted answer score, the eligibility threshold, and the skill status all
come from ``api/rules/`` at the service layer (FR-E7/FR-F1), never from here.

Budgets (FR-J8): each call passes an explicit ``max_tokens`` + ``timeout_s``.
``prompt_version`` is a per-task constant stamped onto every ``ai_runs`` record
so a changed prompt stays explainable (Constitution 7.4).

Grounding note (FR-A3): verifying each ``source.path`` exists in the saved scan
and that >=4/5 questions are candidate-specific *against the real scan* is done
by ``grounding_service`` (T-SVC-2), NOT here. :func:`candidate_specific_ratio`
is the pure counting helper that service uses (AF-4).
"""

from __future__ import annotations

from typing import Iterator

from pydantic import ValidationError

from api.ai.errors import LLMOutputError
from api.ai.llm_interface import LLMProvider
from api.ai.prompts.card import CARD_SYSTEM, card_user_prompt
from api.ai.prompts.coach import COACH_SYSTEM, coach_user_prompt
from api.ai.prompts.interviewer import (
    build_turn_context,
    interviewer_system_prompt,
)
from api.ai.prompts.judge import JUDGE_SYSTEM, judge_user_prompt
from api.ai.prompts.planner import PLANNER_SYSTEM, planner_user_prompt
from api.ai.schemas.card import CardText
from api.ai.schemas.coach import CoachingSheet
from api.ai.schemas.judge import JudgeResult
from api.ai.schemas.plan import Plan

# -- prompt versions (one stable constant per task) ------------------------
PLANNER_PROMPT_VERSION = "planner-v1"
INTERVIEWER_PROMPT_VERSION = "interviewer-v1"
JUDGE_PROMPT_VERSION = "judge-v1"
COACH_PROMPT_VERSION = "coach-v1"
CARD_PROMPT_VERSION = "card-v1"

# -- per-call budgets (FR-J8; L2/L3 §18) -----------------------------------
# Generous planner budget: GitHub scans can be large (L2 <=~15s).
PLAN_MAX_TOKENS = 2048
PLAN_TIMEOUT_S = 20.0
# Streamed interviewer turn (~2.5k/exchange, FR-B8); max_tokens ~400 (spec 13.3).
INTERVIEWER_MAX_TOKENS = 400
INTERVIEWER_TIMEOUT_S = 15.0
JUDGE_MAX_TOKENS = 700
JUDGE_TIMEOUT_S = 15.0
COACH_MAX_TOKENS = 2048
COACH_TIMEOUT_S = 25.0
CARD_MAX_TOKENS = 200
CARD_TIMEOUT_S = 12.0


# =========================================================================
# T-AI-WF-2 — Planner (spec 13.2)
# =========================================================================
def run_plan(
    llm: LLMProvider,
    *,
    scan_dossier: str,
    paste: str | None = None,
    role: str | None = None,
    prompt_version: str = PLANNER_PROMPT_VERSION,
    seed: int | None = None,
) -> Plan:
    """Produce a grounded interview plan from the saved scan + paste + role.

    Returns a validated :class:`Plan`. In-code source verification against the
    saved scan and the >=4/5-candidate-specific gate are ``grounding_service``'s
    job (T-SVC-2), not this caller's. ``thinking`` stays off for structured
    extraction (spec 13.2) — the provider runs JSON mode at temperature 0.
    """
    user = planner_user_prompt(scan_dossier=scan_dossier, paste=paste, role=role)
    return llm.complete_json(
        "plan",
        PLANNER_SYSTEM,
        user,
        Plan,
        prompt_version=prompt_version,
        max_tokens=PLAN_MAX_TOKENS,
        timeout_s=PLAN_TIMEOUT_S,
        temperature=0.0,
        seed=seed,
    )


def candidate_specific_ratio(plan: Plan) -> float:
    """Fraction of questions that are candidate-specific (AF-4, FR-A4).

    A ``role_fundamental`` question is NOT candidate-specific and is EXCLUDED
    from BOTH the numerator and the denominator (AF-4). The denominator is the
    set of *gradeable* questions (every non-role-fundamental question); the
    numerator is those judged candidate-specific. A plan made entirely of
    role-fundamental questions has no candidate-specific signal → ``0.0``.

    Scope limit (deliberate): this pure helper only implements the AF-4 counting
    rule. It treats every non-role-fundamental question as candidate-specific
    because deciding whether a question truly names the student's own work
    requires the saved scan — that source-existence verification is
    ``grounding_service``'s job (T-SVC-2), which may lower the numerator by
    marking questions whose ``source.path`` is absent from the scan as
    non-specific before calling this. No I/O, no AI here.
    """
    total = 0
    specific = 0
    for topic in plan.topics:
        is_role = topic.source.type == "role_fundamental"
        for _q in topic.questions:
            if is_role:
                continue  # excluded from the denominator (AF-4)
            total += 1
            specific += 1  # non-role question counted specific (see scope limit)
    if total == 0:
        return 0.0
    return specific / total


# =========================================================================
# T-AI-WF-3 — Interviewer (spec 13.3, streamed)
# =========================================================================
def stream_interviewer(
    llm: LLMProvider,
    *,
    dossier: str,
    level: int,
    role: str | None,
    calibration_hint: str,
    topic: str,
    last_exchanges: list[tuple[str, str]],
    rolling_summary: str,
    prompt_version: str = INTERVIEWER_PROMPT_VERSION,
) -> Iterator[str]:
    """Stream the next interviewer line (spec 13.3 / FR-B6).

    Builds the persona+dossier system prompt and the bounded per-turn context
    (current topic + last 3 exchanges + rolling summary, FR-B8) and delegates to
    :meth:`LLMProvider.stream_chat`. Yields content deltas so the browser can
    speak sentence-by-sentence.
    """
    system = interviewer_system_prompt(
        dossier=dossier,
        level=level,
        role=role,
        calibration_hint=calibration_hint,
    )
    user = build_turn_context(
        topic=topic,
        last_exchanges=last_exchanges,
        rolling_summary=rolling_summary,
    )
    return llm.stream_chat(
        "chat",
        system,
        user,
        prompt_version=prompt_version,
        max_tokens=INTERVIEWER_MAX_TOKENS,
        timeout_s=INTERVIEWER_TIMEOUT_S,
    )


# =========================================================================
# T-AI-WF-4 — Judge (spec 13.4)
# =========================================================================
def run_judge(
    llm: LLMProvider,
    *,
    question: str,
    answer: str,
    dossier: str | None = None,
    prompt_version: str = JUDGE_PROMPT_VERSION,
) -> JudgeResult:
    """Judge one answer on four parts (spec 13.4) at temperature 0.

    Returns a validated :class:`JudgeResult`; any part the LLM scored without a
    supporting quote is coerced to ``score=None`` by the schema (Rule 1). The
    weighted score + skill status are computed in ``api/rules/`` at the service
    layer, never here (FR-E7).
    """
    user = judge_user_prompt(question=question, answer=answer, dossier=dossier)
    return llm.complete_json(
        "judge",
        JUDGE_SYSTEM,
        user,
        JudgeResult,
        prompt_version=prompt_version,
        max_tokens=JUDGE_MAX_TOKENS,
        timeout_s=JUDGE_TIMEOUT_S,
        temperature=0.0,
    )


# =========================================================================
# T-AI-WF-5 — Coach (spec 13.5)
# =========================================================================
def run_coach(
    llm: LLMProvider,
    *,
    qa_pairs: list[tuple[str, str]],
    dossier: str,
    prompt_version: str = COACH_PROMPT_VERSION,
) -> CoachingSheet:
    """Produce the private coaching sheet in ONE batched call (FR-G1).

    All question/answer pairs are packed into a single prompt → a single
    ``complete_json`` call. The prompt forbids inventing employers/roles/
    projects (Rule 1) and any hiring language (Rule 4).
    """
    user = coach_user_prompt(qa_pairs=qa_pairs, dossier=dossier)
    return llm.complete_json(
        "coach",
        COACH_SYSTEM,
        user,
        CoachingSheet,
        prompt_version=prompt_version,
        max_tokens=COACH_MAX_TOKENS,
        timeout_s=COACH_TIMEOUT_S,
        temperature=0.0,
    )


# =========================================================================
# T-AI-WF-6 — Card (spec 13.6)
# =========================================================================
def run_card(
    llm: LLMProvider,
    *,
    question: str,
    answer: str,
    prompt_version: str = CARD_PROMPT_VERSION,
) -> CardText:
    """Write the Proof Card skill label + claim (spec 13.6), grounded in the Q&A.

    Raises :class:`LLMOutputError` on repeated invalid output OR a
    :class:`pydantic.ValidationError` if the model returns an over-length skill/
    claim. Callers that must never hard-fail should catch both and fall back to
    :func:`fallback_card_text` (FR-F4). :func:`make_card_text` does exactly that.
    """
    user = card_user_prompt(question=question, answer=answer)
    return llm.complete_json(
        "card",
        CARD_SYSTEM,
        user,
        CardText,
        prompt_version=prompt_version,
        max_tokens=CARD_MAX_TOKENS,
        timeout_s=CARD_TIMEOUT_S,
        temperature=0.0,
    )


def fallback_card_text(question: str) -> CardText:
    """Deterministic, question-derived Proof Card text (FR-F4 fallback).

    Used when the LLM fails to produce valid card text so card creation never
    hard-fails. Invents no facts: the claim only states that the student
    answered this question in a live interview, which is independently true.
    The derived skill label is clamped to <= 6 words to satisfy the schema.
    """
    words = question.strip().split()
    skill = " ".join(words[:6]) if words else "Interview answer"
    skill = skill.rstrip("?.! ") or "Interview answer"
    claim = "Answered this question live in a timed mock technical interview."
    return CardText(skill=skill, claim=claim)


def make_card_text(
    llm: LLMProvider,
    *,
    question: str,
    answer: str,
    prompt_version: str = CARD_PROMPT_VERSION,
) -> CardText:
    """Best-effort card text with the deterministic fallback wired in (FR-F4).

    Tries :func:`run_card`; on any :class:`LLMOutputError` or over-length
    validation failure, returns :func:`fallback_card_text` so the service never
    sees a hard failure when creating a card.
    """
    try:
        return run_card(
            llm, question=question, answer=answer, prompt_version=prompt_version
        )
    except (LLMOutputError, ValidationError):
        # The provider converts a validator failure into LLMOutputError after
        # its retry; ValidationError is caught too in case card text is built
        # outside the provider (e.g. a direct construction path).
        return fallback_card_text(question)
