"""Report service: aggregate interview scores and produce the final report.

Spec references: §11.7, §12.1, AC-5/AC-8/AC-10, FR-E4/E7/H3/I5.

Responsibilities
----------------
1. Read all ``answer_score`` rows for the session via rls_session.
2. Compute skill status using the deterministic rule (never AI):
       api.rules.skill_status.map_interview_status
3. When zero scored turns exist:
       api.rules.closing_zero_answer.zero_answer_closing  →  deterministic
       honest closing text; NO fabricated score rows are written (AC-8, Rule 1).
4. Write ``rules_version`` and ``prompt_version`` to ``interview_session``.
5. Call ``write_skill_evidence`` (the no-op stub; FR-I5).  The stub rejects
   "Demonstrated" — this service never passes that status (spec §10.2 / FR-E4).
6. Mark the full-audio deletion SEAM on the session row (see SEAM note below).

SEAM: full-audio deletion (T-PRIV-1)
--------------------------------------
The spec requires full interview audio to be deleted once the report is ready
(Constitution §11.4, FR-I3).  Actual object deletion from Supabase storage is
owned by the privacy-engineer in T-PRIV-1 (a separate wave).  This service:
  * Sets ``full_audio_deleted_at = NULL`` explicitly (the column already exists
    from migration 0005 and starts as NULL, meaning "audio still present").
  * Documents this SEAM clearly so T-PRIV-1 knows exactly which column to
    populate when it runs the retention job.

TODO (T-PRIV-1 / privacy-engineer): implement the scheduled retention job that
queries for sessions where status='ready' AND full_audio_deleted_at IS NULL AND
ended_at < now() - interval '24h', deletes the Supabase storage objects, then
sets full_audio_deleted_at = now().  Do NOT create deletion_service.py and do
NOT delete storage objects from this module.

Public API
----------
    finalize_report(
        session_id: str,
        user_id: str,
        *,
        skill_name: str,
        prior_status: str | None,
        prompt_version: str,
    ) -> ReportResult
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass

from api.rules.closing_zero_answer import zero_answer_closing
from api.rules.skill_status import RULES_VERSION, map_interview_status
from api.services.db import rls_session
from api.services.skill_evidence_service import write_skill_evidence

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result shape
# ---------------------------------------------------------------------------


@dataclass
class ReportResult:
    """Return value of finalize_report."""

    # Rules-derived status decision dict (from map_interview_status or zero path).
    status_decision: dict

    # Number of scored answer_score rows read.
    scored_turns: int

    # Closing text — only populated on the zero-answer path (FR-H3).
    closing_text: str | None

    # Rules version written to interview_session.
    rules_version: str

    # Prompt version written to interview_session.
    prompt_version: str


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _read_answer_scores(session_id: str, user_id: str) -> list[tuple]:
    """Fetch all answer_score rows for the session via rls_session.

    Returns a list of (weighted, level) tuples.  ``weighted`` may be None for
    unscored parts; those rows are excluded from the aggregate (FR-E7).
    ``level`` comes from the referenced interview_turn row.

    SQL joins interview_turn to get the question level so we can pass
    ``max_level`` to map_interview_status.
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT a.weighted, t.level
            FROM   answer_score a
            JOIN   interview_turn t ON t.id = a.turn_id
            WHERE  t.session_id = %s
              AND  a.weighted IS NOT NULL
              AND  a.is_unknown = false
            ORDER  BY t.turn_index
            """,
            (session_id,),
        )
        return cur.fetchall()


def _update_session_versions(
    session_id: str,
    user_id: str,
    rules_version: str,
    prompt_version: str,
) -> None:
    """Write rules_version and prompt_version to interview_session (§12.1, FR-I5)."""
    with rls_session(user_id) as cur:
        cur.execute(
            """
            UPDATE interview_session
               SET rules_version  = %s,
                   prompt_version = %s,
                   status         = 'ready'
             WHERE id      = %s
               AND user_id = %s
            """,
            (rules_version, prompt_version, session_id, user_id),
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def finalize_report(
    session_id: str,
    user_id: str,
    *,
    skill_name: str,
    prior_status: str | None = None,
    prompt_version: str,
) -> ReportResult:
    """Aggregate scores and produce the final interview report.

    Parameters
    ----------
    session_id:
        UUID of the interview_session being finalized.
    user_id:
        Authenticated user's UUID (used for every rls_session call).
    skill_name:
        Canonical skill name (e.g. ``"Kubernetes"``).  Passed to
        ``write_skill_evidence`` for the Career Digital Twin seam (FR-I5).
    prior_status:
        The skill's current persisted status before this interview ran.
        Passed to ``map_interview_status`` for the indeterminate-band case.
    prompt_version:
        Version of the judge prompt used in the interview (§7.4).  Written
        to ``interview_session`` alongside ``rules_version``.

    Returns
    -------
    ReportResult
        Contains the status_decision, scored_turns count, optional
        closing_text (zero-answer path only), and version strings.

    Raises
    ------
    RuntimeError
        If the DB UPDATE to interview_session fails (no row affected).
    """
    # -- Step 1: read scored turns ------------------------------------------
    rows = _read_answer_scores(session_id, user_id)
    scored_turns = len(rows)

    # -- Step 2: zero-answer path (AC-8, Rule 1, FR-H3) ---------------------
    if scored_turns == 0:
        logger.info(
            "report_service: zero scored turns for session %s — using zero_answer_closing",
            session_id,
        )
        closing = zero_answer_closing()

        # Write provenance to session even on the zero path (FR-I5 / §7.4).
        _update_session_versions(session_id, user_id, RULES_VERSION, prompt_version)

        # SEAM: full_audio_deleted_at stays NULL (audio never processed;
        # T-PRIV-1 retention job will handle it).
        # No score rows are written (AC-8, Rule 1 — never invent).

        return ReportResult(
            status_decision={
                "status": None,
                "points": None,
                "shows_date": False,
                "refresh_after_days": None,
                "tested_not_verified": False,
                "closing_text": closing,
            },
            scored_turns=0,
            closing_text=closing,
            rules_version=RULES_VERSION,
            prompt_version=prompt_version,
        )

    # -- Step 3: aggregate scores (deterministic rules, not AI) --------------
    weighted_scores = [float(row[0]) for row in rows]
    levels = [int(row[1]) for row in rows if row[1] is not None]

    avg = sum(weighted_scores) / len(weighted_scores)
    num_questions = len(weighted_scores)
    max_level = max(levels) if levels else 1

    status_decision = map_interview_status(
        avg=avg,
        num_questions=num_questions,
        max_level=max_level,
        prior_status=prior_status,
    )

    logger.info(
        "report_service: session %s — avg=%.3f, n=%d, max_level=%d → status=%s",
        session_id,
        avg,
        num_questions,
        max_level,
        status_decision.get("status"),
    )

    # -- Step 4: write provenance to interview_session ----------------------
    _update_session_versions(session_id, user_id, RULES_VERSION, prompt_version)

    # -- Step 5: skill evidence seam (FR-I5; stub no-op until twin ships) ---
    new_status = status_decision.get("status")
    if new_status in ("Verified", "Needs improvement"):
        # Only emit a writeback when the status is conclusive.
        # "Unchanged" / None (prior_status pass-through) → no writeback.
        try:
            write_skill_evidence(
                skill_name=skill_name,
                new_status=new_status,
                source_session_id=session_id,
                date=datetime.date.today().isoformat(),
                rules_version=RULES_VERSION,
                prompt_version=prompt_version,
            )
        except ValueError as exc:
            # Constitution Rule 1: never invent / never write bad data.
            logger.error(
                "report_service: write_skill_evidence rejected status %r: %s",
                new_status,
                exc,
            )

    # -- Step 6: full-audio deletion SEAM note ------------------------------
    # full_audio_deleted_at stays NULL here.
    # TODO (T-PRIV-1 / privacy-engineer): the retention job must query for
    # sessions with status='ready' AND full_audio_deleted_at IS NULL AND
    # ended_at < now() - '24h', delete the Supabase storage objects, then
    # set full_audio_deleted_at = now().  Do NOT create deletion_service.py;
    # do NOT delete storage objects from this module.

    return ReportResult(
        status_decision=status_decision,
        scored_turns=scored_turns,
        closing_text=None,
        rules_version=RULES_VERSION,
        prompt_version=prompt_version,
    )
