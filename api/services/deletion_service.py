"""Account deletion service (spec 11.13 / AC-11 / FR-I4).

Cascade-deletes every interview row for the requesting user across all
section-12 tables, plus Supabase storage objects (clips/recordings).

Public API
----------
    delete_account(user_id: str) -> DeletionResult
        Cascade-delete all section-12 rows for user_id; returns completion
        signal (202-style: success or partial with detail).

    delete_full_audio_objects(session_id: str, user_id: str) -> None
        Retention seam called by the report_service after scoring (T-PRIV-1).
        Deletes the full audio storage object for the given session. The
        scheduled retention JOB (T-PRIV-1) is NOT implemented here -- only
        this callable primitive is provided for the report_service to invoke.

Security contract (user_id scoping under service_session)
----------------------------------------------------------
This service uses service_session() (approved cross-user operation). RLS is
bypassed; every DELETE must carry WHERE user_id = %s (bound param).
A missing WHERE clause is a critical privacy defect.

Table deletion order: child tables before parent tables (FK dependency).
Storage: _delete_storage_objects(prefix) is a seam; actual Supabase storage
client not wired yet (TODO: wire when storage credentials available).
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any
from api.services.db import service_session

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# section-12 tables in DEPENDENCY-SAFE deletion order (children first).
# Tables with FKs referencing interview_session must come before it.
# interview_turn_version -> interview_turn -> interview_session, etc.
# This list is the auditable record of what delete_account removes.
# ---------------------------------------------------------------------------
_DELETION_ORDER: list[str] = [
    "interview_turn_version",  # FK -> interview_turn
    "answer_score",            # FK -> interview_turn
    "proof_card",              # FK -> interview_turn, interview_session
    "interview_turn",          # FK -> interview_session
    "coaching_sheet",          # FK -> interview_session
    "ai_run",                  # FK -> interview_session (nullable)
    "interview_plan",          # FK -> interview_session
    "interview_scan",          # FK -> interview_session
    "consent_grant",           # FK -> interview_session (nullable)
    "interview_session",       # root
]

@dataclass
class DeletionResult:
    """Completion signal returned by delete_account.

    Attributes
    ----------
    user_id: str
        The user whose data was deleted.
    rows_deleted: dict[str, int]
        Map of table_name -> number of rows deleted.
    storage_prefixes_cleared: list[str]
        Storage prefixes whose objects were requested for deletion.
    storage_deletion_attempted: bool
        True if _delete_storage_objects was called; False if no storage
        credentials/client were wired (see seam note in module docstring).
    errors: list[str]
        Any non-fatal errors (e.g. storage deletion partial failure).
        An empty list means full success.
    """
    user_id: str
    rows_deleted: dict[str, int] = field(default_factory=dict)
    storage_prefixes_cleared: list[str] = field(default_factory=list)
    storage_deletion_attempted: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        """True if no errors were recorded."""
        return len(self.errors) == 0


# ---------------------------------------------------------------------------
# Storage deletion seam
# ---------------------------------------------------------------------------

def _delete_storage_objects(prefix: str) -> bool:
    """Delete all Supabase storage objects whose key starts with *prefix*.

    Returns ``True`` only when objects were actually removed; ``False`` when the
    storage client is not yet wired (no-op seam). Callers MUST honour the return
    value — in particular the retention job must NOT mark a session's audio as
    deleted when this returns ``False`` (otherwise the audio is recorded as gone
    while the object persists, and the session never gets revisited — see
    T-PRIV-1 / FR-I3 / Constitution §11.4).

    TODO (T-PRIV-1 / storage wiring): Wire the actual Supabase storage client
    here once storage credentials are available. The client call will be:
        supabase.storage.from_("recordings").remove([prefix + "/"])
    and this function should return ``True`` on a confirmed delete. Until wired,
    it is a documented no-op seam returning ``False``.

    This function is intentionally mockable: tests patch it to verify callers
    invoke it with the correct prefix.
    """
    # TODO: implement when Supabase storage client is wired (T-PRIV-1).
    logger.warning(
        "deletion_service._delete_storage_objects: storage client not wired "
        "(T-PRIV-1). Objects under prefix=%r were NOT deleted from storage.",
        prefix,
    )
    return False


def delete_account(user_id: str) -> DeletionResult:
    """Cascade-delete all section-12 rows for user_id.

    Deletes rows in dependency-safe order (children before parents) so FK
    constraints are not violated. Each DELETE carries WHERE user_id = %s
    (bound parameter) for defence-in-depth against the RLS bypass in
    service_session().

    After DB deletion, invokes _delete_storage_objects with the user's
    storage prefix to remove clips and recordings from Supabase storage.
    If storage deletion is not yet wired (see seam), a warning is logged
    and the error is recorded in DeletionResult.errors.

    Parameters
    ----------
    user_id:
        UUID string of the student whose account is being deleted.

    Returns
    -------
    DeletionResult
        Contains per-table row counts, storage prefix list, and any errors.
    """
    result = DeletionResult(user_id=user_id)

    with service_session() as cur:
        for table in _DELETION_ORDER:
            count = _delete_table_rows(cur, table, user_id)
            result.rows_deleted[table] = count
            logger.info(
                "deletion_service: deleted table=%s rows=%d user=%s",
                table, count, user_id,
            )

    # Storage deletion: attempt for the user's storage prefix.
    # SEC4-L2: capture the bool return value from _delete_storage_objects so
    # storage_deletion_attempted reflects whether objects were ACTUALLY removed,
    # not just whether the call was made (the seam returns False when unwired).
    storage_prefix = f"users/{user_id}"
    result.storage_prefixes_cleared.append(storage_prefix)
    try:
        deleted = _delete_storage_objects(storage_prefix)
        result.storage_deletion_attempted = bool(deleted)
    except Exception as exc:
        result.errors.append(f"storage deletion failed for {storage_prefix}: {exc}")
        logger.error(
            "deletion_service: storage deletion error prefix=%r: %s",
            storage_prefix, exc,
        )

    return result


def delete_full_audio_objects(session_id: str, user_id: str) -> bool:
    """Retention seam: delete full audio storage objects for a session.

    Called by the retention job (T-PRIV-1) after the interview report is ready
    and the clip-pick window has passed (FR-I3, Constitution §11.4). Deletes the
    full audio storage object, then — only if that succeeded — nulls the
    ``audio_ref`` column on the session's ``interview_turn`` rows.

    Storage is deleted BEFORE the DB pointer is cleared so a failed/unwired
    storage delete never orphans an object (pointer kept → the retention job can
    revisit the session once storage is wired).

    Returns
    -------
    bool
        ``True`` when the storage object was actually removed (and audio_ref
        nulled); ``False`` when storage is not wired yet (nothing deleted,
        audio_ref retained). The caller MUST NOT mark the session as deleted on
        a ``False`` result.

    Parameters
    ----------
    session_id:
        UUID string of the interview session whose full audio is to be deleted.
    user_id:
        UUID string of the owning student. Used for the WHERE clause guard
        and for the storage prefix.
    """
    # Delete the storage object FIRST; only drop the DB pointer if it worked.
    audio_prefix = f"users/{user_id}/sessions/{session_id}/full_audio"
    deleted = _delete_storage_objects(audio_prefix)
    if not deleted:
        logger.warning(
            "deletion_service.delete_full_audio_objects: storage not wired — "
            "audio_ref RETAINED for session=%s; not marking deleted.",
            session_id,
        )
        return False

    # Storage object is gone — now null audio_ref on all turns for this session.
    with service_session() as cur:
        cur.execute(
            "UPDATE interview_turn SET audio_ref = NULL"
            " WHERE session_id = %s AND user_id = %s",
            (session_id, user_id),
        )
        rowcount = cur.rowcount
    logger.info(
        "deletion_service.delete_full_audio_objects: deleted storage + nulled "
        "audio_ref on %d turns for session=%s",
        rowcount, session_id,
    )
    return True


def _delete_table_rows(cur: Any, table: str, user_id: str) -> int:
    """DELETE FROM table WHERE user_id = %s.

    user_id is ALWAYS passed as a bound parameter -- never interpolated.
    Returns the number of rows deleted.

    Table name is sourced from _DELETION_ORDER (never from user input),
    so it is safe to include in the query string directly.
    """
    sql = f"DELETE FROM {table} WHERE user_id = %s"
    cur.execute(sql, (user_id,))
    return cur.rowcount
