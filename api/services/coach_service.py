"""Private coaching-sheet service (T-SVC-6, spec §11.9 / §12.9, FR-G1..G4).

What this service does
----------------------
After an interview ends, this service produces the student's **private**
coaching sheet: a grounded self-introduction plus per-question coaching
(what a strong answer covers, specific improvements, one practice item).

It does so in exactly ONE batched LLM call over ALL (question, answer) pairs
(FR-G1) — never a per-question loop — and persists the result owner-only to
the ``coaching_sheet`` table (spec §12.9).

Strict layering (Constitution §3.4, spec §10)
---------------------------------------------
    routes/  →  services/  →  rules/ + ai/  →  db

* The LLM call is delegated to ``api.ai.tasks.run_coach`` (the ai/ layer),
  whose prompt already forbids inventing employers/roles/projects (Rule 1) and
  any hiring language (Rule 4), and whose output schema (``CoachingSheet``) is
  already validated inside the provider. This service does NOT re-validate and
  does NOT compute any verdict, status, or eligibility (Rule 3 / FR-E7): those
  live in ``api/rules/`` and are not touched here.

PRIVACY INVARIANT — THIS IS THE CRITICAL CONTRACT (FR-G3, Constitution §7.1)
---------------------------------------------------------------------------
``coaching_sheet`` is **private**. It must NEVER be joined into, projected by,
or exposed through any public/shareable route. The Proof Card and any
recruiter-facing projection must never read this table.

This module structurally enforces that invariant three ways:

  1. Every read and write goes through ``rls_session(user_id)`` — owner-only
     Row-Level Security. A non-owner simply sees zero rows.
  2. The only read accessor exposed, :func:`get_coaching_sheet`, REQUIRES a
     ``user_id`` and returns the sheet solely to its owner. There is no
     function here that takes "a session id" alone, no "by user list" bulk
     accessor, and nothing a public projection could consume (it cannot
     supply the owner's authenticated ``user_id`` for a stranger's row).
  3. The returned value is the in-memory ``CoachingSheet`` pydantic model
     (the same private shape the ai/ layer produced) — not a dict wired into
     any serializer a public route uses.

A route that renders a public Proof Card has no legitimate reason to import
anything from this module.
"""

from __future__ import annotations

import logging

from psycopg.types.json import Json

from api.ai.llm_interface import LLMProvider
from api.ai.schemas.coach import CoachingSheet
from api.ai.tasks import COACH_PROMPT_VERSION, run_coach
from api.services.db import rls_session

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API (for route wiring, T-ROUTE-*)
# ---------------------------------------------------------------------------


def generate_coaching(
    session_id: str,
    user_id: str,
    *,
    llm: LLMProvider,
    qa_pairs: list[tuple[str, str]],
    dossier: str,
) -> CoachingSheet:
    """Generate and persist the private coaching sheet for one interview.

    Produces the whole sheet in a SINGLE batched LLM call over every
    (question, answer) pair (FR-G1), then writes it owner-only to
    ``coaching_sheet`` and returns the validated :class:`CoachingSheet`.

    Single-batched-call guarantee (FR-G1)
    --------------------------------------
    This function calls :func:`api.ai.tasks.run_coach` exactly once. ``run_coach``
    packs all pairs into one prompt → one ``complete_json`` call. There is no
    per-pair loop here or in the ai/ layer, so the call count is independent of
    ``len(qa_pairs)``.

    Private-only persistence (FR-G3)
    --------------------------------
    The write goes through ``rls_session(user_id)`` so the row is owned by, and
    visible only to, ``user_id``. ``coaching_json`` is stored as jsonb via the
    psycopg ``Json`` adapter; ``introduction`` is stored in its own column
    (spec §12.9). ``prompt_version`` is stamped for provenance
    (Constitution §7.4).

    Parameters
    ----------
    session_id:
        UUID string of the ``interview_session`` this coaching belongs to.
    user_id:
        Authenticated owner UUID string (``auth.uid()``). The row is written
        and read only as this user. Never logged, never interpolated into SQL.
    llm:
        The configured provider from ``api.ai.provider_config.get_llm``. Passed
        in (not constructed here) so the provider stays swappable by config and
        tests can inject a fake.
    qa_pairs:
        Every (question, answer) pair from the interview. Packed into the one
        batched coach call.
    dossier:
        The grounded background string the self-intro and improvements must be
        rooted in (FR-G2). Treated as untrusted data by the prompt.

    Returns
    -------
    CoachingSheet
        The validated private coaching sheet (owner-facing shape).
    """
    # 1) ONE batched AI call over ALL pairs (FR-G1). No per-pair loop.
    sheet: CoachingSheet = run_coach(llm, qa_pairs=qa_pairs, dossier=dossier)

    # 2) Persist owner-only via RLS. coaching_json is the per-question list
    #    (jsonb); introduction gets its own column (spec §12.9).
    coaching_payload = [item.model_dump(mode="json") for item in sheet.coaching]

    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO coaching_sheet
                (user_id, session_id, introduction, coaching_json, prompt_version)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                user_id,
                session_id,
                sheet.introduction,
                Json(coaching_payload),
                COACH_PROMPT_VERSION,
            ),
        )
        row = cur.fetchone()

    # No personal text in logs (Constitution §15 / §18): counts + ids only.
    logger.info(
        "coach_service.generate_coaching persisted private sheet "
        "session=%s row=%s pairs=%d items=%d prompt_version=%s",
        session_id,
        row[0] if row else None,
        len(qa_pairs),
        len(sheet.coaching),
        COACH_PROMPT_VERSION,
    )
    return sheet


def get_coaching_sheet(session_id: str, user_id: str) -> CoachingSheet | None:
    """Return the private coaching sheet for a session — OWNER ONLY.

    This is the ONLY read accessor. It requires the authenticated ``user_id``
    and reads through ``rls_session(user_id)``, so a non-owner (or a public
    projection that cannot supply the owner's ``user_id``) gets nothing.

    Returns the most recent sheet for the session, or ``None`` if the owner has
    no coaching sheet for it (or the caller is not the owner — RLS yields zero
    rows, which is indistinguishable from "none" by design, FR-G3).

    Parameters
    ----------
    session_id:
        UUID string of the interview session.
    user_id:
        Authenticated owner UUID string. Never logged, never interpolated.

    Returns
    -------
    CoachingSheet | None
        The reconstructed private sheet, or ``None`` if not visible to this
        user.
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT introduction, coaching_json
            FROM coaching_sheet
            WHERE session_id = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (session_id,),
        )
        row = cur.fetchone()

    if row is None:
        return None

    introduction, coaching_json = row
    # psycopg returns jsonb as already-parsed Python objects (list of dicts).
    return CoachingSheet.model_validate(
        {"introduction": introduction, "coaching": coaching_json or []}
    )
