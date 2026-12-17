"""Full-audio retention job (T-PRIV-1, spec §12.12 / FR-I3, Constitution §11.4).

After an interview report is ready and the clip-pick window (~24h) has passed,
the full audio recording must be deleted. Only chosen clips persist:
``proof_card.clip_ref`` clips, and recordings the student explicitly consented to
keep (``save_recording`` consent). This module is the SCHEDULED JOB that finds
expired sessions and drives deletion through
``deletion_service.delete_full_audio_objects`` — it holds no deletion SQL itself
(the ``deletion_service.py`` module owns every storage/audio delete; spec
shared-ownership note).

Cross-user access
-----------------
This job runs server-side with no single-user context, so it uses
``service_session()`` (RLS bypass) — one of exactly three approved uses
(see ``api/services/db.service_session``). Every statement is still scoped by an
explicit ``WHERE … = %s`` bound parameter for defence in depth; ``user_id`` and
ids are NEVER interpolated into SQL.

Retention rule (spec §12.12)
----------------------------
Delete full audio for a session WHEN all hold::

    interview_session.status          = 'ready'
    interview_session.full_audio_deleted_at IS NULL
    interview_session.ended_at        < now() - <window>      (default 24h)
    NOT (student holds active save_recording consent)          # keep-recording

THEN: ``delete_full_audio_objects(session_id, user_id)`` (storage object removed,
``interview_turn.audio_ref`` nulled) and ``full_audio_deleted_at = now()``.

Chosen clips are untouched: they live under a different storage prefix and are
referenced by ``proof_card.clip_ref``, which this job never reads or deletes.

Scheduler wiring (GitHub Actions cron / Render scheduled task) is DEFERRED to the
devops increment — no CI pipeline exists yet. ``run_audio_retention()`` is the
callable a scheduler invokes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from api.services.db import service_session
from api.services.deletion_service import delete_full_audio_objects

logger = logging.getLogger(__name__)

# Clip-pick window: full audio is retained this long after the report so the
# student can choose which answers to keep as clips (Constitution §11.4).
RETENTION_WINDOW_HOURS = 24

# Scope that, when granted, means the student chose to keep their recording;
# such sessions are skipped by the retention job (spec §12.12, FR-I1).
KEEP_RECORDING_SCOPE = "save_recording"


@dataclass
class RetentionResult:
    """Outcome of one retention run (for logging / scheduler assertions).

    Attributes
    ----------
    sessions_scanned:
        Number of expired sessions the query returned this run.
    sessions_deleted:
        session_ids whose full audio was deleted + marked ``full_audio_deleted_at``.
    sessions_kept_consent:
        session_ids skipped because ``save_recording`` consent is active.
    sessions_storage_unwired:
        session_ids whose storage delete was a no-op (storage not wired yet):
        NOT marked ``full_audio_deleted_at``, so they stay re-eligible for a
        later run once storage is wired (prevents a false "deleted" stamp —
        FR-I3 / Constitution §11.4).
    errors:
        Per-session non-fatal errors. Empty list == full success.
    """

    sessions_scanned: int = 0
    sessions_deleted: list[str] = field(default_factory=list)
    sessions_kept_consent: list[str] = field(default_factory=list)
    sessions_storage_unwired: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        """True when no per-session error was recorded."""
        return len(self.errors) == 0


def run_audio_retention(*, window_hours: int = RETENTION_WINDOW_HOURS) -> RetentionResult:
    """Delete full audio for every session past its clip-pick window.

    Parameters
    ----------
    window_hours:
        Hours after ``ended_at`` before full audio is eligible for deletion.
        Defaults to :data:`RETENTION_WINDOW_HOURS` (24h). Passed as a bound
        parameter to the query.

    Returns
    -------
    RetentionResult
        Scan/delete/skip counts and any per-session errors.
    """
    result = RetentionResult()
    with service_session() as cur:
        expired = _find_expired_sessions(cur, window_hours)
        result.sessions_scanned = len(expired)
        for session_id, user_id in expired:
            try:
                if _keep_recording_active(cur, user_id, session_id):
                    result.sessions_kept_consent.append(session_id)
                    logger.info(
                        "audio_retention: save_recording consent active — "
                        "keeping full audio for session=%s",
                        session_id,
                    )
                    continue
                # deletion_service owns the storage/audio delete (shared-ownership
                # note): remove the storage object + null interview_turn.audio_ref.
                # Only stamp full_audio_deleted_at when the storage object was
                # ACTUALLY removed — a no-op (unwired) delete must leave the
                # session re-eligible, never falsely marked (FR-I3 / §11.4).
                if delete_full_audio_objects(session_id, user_id):
                    _mark_deleted(cur, session_id, user_id)
                    result.sessions_deleted.append(session_id)
                    logger.info(
                        "audio_retention: deleted full audio for session=%s",
                        session_id,
                    )
                else:
                    result.sessions_storage_unwired.append(session_id)
                    logger.warning(
                        "audio_retention: storage not wired — session=%s left "
                        "unmarked and re-eligible",
                        session_id,
                    )
            except Exception as exc:  # noqa: BLE001 - one bad session must not abort the run
                result.errors.append(f"session {session_id}: {exc}")
                logger.error(
                    "audio_retention: failed for session=%s: %s", session_id, exc
                )
    return result


# ---------------------------------------------------------------------------
# Internal query helpers (all ids/params bound, never interpolated)
# ---------------------------------------------------------------------------


def _find_expired_sessions(cur: Any, window_hours: int) -> list[tuple[str, str]]:
    """Return ``(session_id, user_id)`` for sessions past the clip-pick window.

    Uses the ``idx_interview_session_retention`` partial index (migration 0005):
    status='ready', full_audio_deleted_at IS NULL, ended_at older than the window.
    """
    cur.execute(
        """
        SELECT id, user_id
        FROM interview_session
        WHERE status = 'ready'
          AND full_audio_deleted_at IS NULL
          AND ended_at IS NOT NULL
          AND ended_at < now() - make_interval(hours => %s)
        """,
        (window_hours,),
    )
    return [(str(row[0]), str(row[1])) for row in cur.fetchall()]


def _keep_recording_active(cur: Any, user_id: str, session_id: str) -> bool:
    """True when the student's latest ``save_recording`` grant is ``granted``.

    Mirrors ``consent_service.has_consent`` latest-row-wins semantics: a
    session-scoped row beats a global (session_id IS NULL) row. No row → False
    (default is no consent; FR-I1), so audio is eligible for deletion.
    """
    cur.execute(
        """
        SELECT granted
        FROM consent_grant
        WHERE user_id = %s
          AND scope = %s
          AND (session_id = %s OR session_id IS NULL)
        ORDER BY created_at DESC, session_id NULLS LAST
        LIMIT 1
        """,
        (user_id, KEEP_RECORDING_SCOPE, session_id),
    )
    row = cur.fetchone()
    if row is None:
        return False
    return bool(row[0])


def _mark_deleted(cur: Any, session_id: str, user_id: str) -> None:
    """Stamp ``full_audio_deleted_at = now()`` for a deleted session.

    Scoped by both id and user_id (bound params) for defence in depth under the
    RLS-bypassing service_session.
    """
    cur.execute(
        "UPDATE interview_session SET full_audio_deleted_at = now()"
        " WHERE id = %s AND user_id = %s",
        (session_id, user_id),
    )
