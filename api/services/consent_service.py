"""Consent management service (spec §11.12 / §12.8, FR-I1, migration 0003).

The ``consent_grant`` table is APPEND-ONLY by design (Constitution §11.3,
migration 0003 comment).  There is no UPDATE or DELETE RLS policy on that
table.  Every call to this service either INSERTs a new row or SELECTs the
latest row for a given (user_id, scope) pair.

Design principles
-----------------
* Append-only INSERT — revocation is a new row with ``granted=False``, never
  an UPDATE.  The full history is auditable.
* Latest-row-wins — ``has_consent`` returns the ``granted`` flag from the row
  with the highest ``created_at`` for the given user + scope (+ optional
  session_id filter).
* Granular consent — five independent scopes:
      mic | save_recording | keep_clip | publish_clip | github_scan
  each scoped separately (Constitution §11.3, FR-I1).  ``github_scan`` is
  profile-scoped (session_id NULL — GitHub Check spec §15 / FR-1, C-2); the
  other four are interview-session scoped.
* No silent failures — wrong scope raises ``ValueError`` before any DB touch.
* Every public function takes ``user_id`` and uses ``rls_session`` so RLS is
  enforced at the DB level (Constitution §11.1).
"""

from __future__ import annotations

import logging

from api.services.db import rls_session

logger = logging.getLogger(__name__)

# The scopes defined in the migration CHECK constraint (0003 + 0009).
# Reject anything else before touching the DB.
VALID_SCOPES: frozenset[str] = frozenset(
    {"mic", "save_recording", "keep_clip", "publish_clip", "github_scan"}
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def record_consent(
    user_id: str,
    scope: str,
    granted: bool,
    session_id: str | None = None,
) -> None:
    """Append a consent row for *user_id* with the given *scope* and *granted*.

    This is an INSERT-only operation.  It never updates an existing row.
    A revocation is recorded as a new row with ``granted=False``.

    Parameters
    ----------
    user_id:
        UUID string of the authenticated student.  Passed as a bound
        parameter only — never interpolated into SQL.
    scope:
        One of ``"mic"``, ``"save_recording"``, ``"keep_clip"``,
        ``"publish_clip"``, ``"github_scan"``.  Raises ``ValueError`` for any
        other value.
    granted:
        ``True`` = student granted consent; ``False`` = student revoked.
    session_id:
        Optional UUID string of the ``interview_session`` this consent row is
        linked to.  ``None`` when consent is recorded before the session
        exists (e.g. the pre-interview setup screen).

    Raises
    ------
    ValueError
        If *scope* is not one of the four valid scopes.
    """
    _validate_scope(scope)
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO consent_grant (user_id, scope, granted, session_id)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, scope, granted, session_id),
        )
    logger.info(
        "consent_service.record_consent: user=%s scope=%s granted=%s",
        user_id,
        scope,
        granted,
    )


def has_consent(
    user_id: str,
    scope: str,
    session_id: str | None = None,
) -> bool:
    """Return whether the student currently holds consent for *scope*.

    "Currently" means the ``granted`` value of the **latest** (highest
    ``created_at``) row for this ``(user_id, scope)`` pair.  When
    ``session_id`` is provided the query additionally filters to rows that
    either match the session or have ``session_id IS NULL``; this lets a
    per-session revocation take precedence over a global grant.

    If no row exists for the scope the student has never consented → returns
    ``False`` (FR-I1: default is no consent).

    Parameters
    ----------
    user_id:
        UUID string of the authenticated student.
    scope:
        One of the four valid scopes; raises ``ValueError`` otherwise.
    session_id:
        When supplied, the query favours session-scoped rows over global
        (session_id IS NULL) rows via ``ORDER BY session_id NULLS LAST``.
        When ``None``, any latest row for the user+scope wins.

    Returns
    -------
    bool
        ``True`` if the latest consent row for this scope has
        ``granted = True``, ``False`` otherwise (including no row found).

    Raises
    ------
    ValueError
        If *scope* is not one of the four valid scopes.
    """
    _validate_scope(scope)
    with rls_session(user_id) as cur:
        if session_id is not None:
            # Prefer session-specific rows; fall back to global (NULL session)
            # rows.  Order by session_id NULLS LAST so an explicit session row
            # beats a global row when both have similar timestamps.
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
                (user_id, scope, session_id),
            )
        else:
            cur.execute(
                """
                SELECT granted
                FROM consent_grant
                WHERE user_id = %s
                  AND scope = %s
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (user_id, scope),
            )
        row = cur.fetchone()
    if row is None:
        return False
    return bool(row[0])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _validate_scope(scope: str) -> None:
    """Raise ``ValueError`` if *scope* is not a recognised consent scope.

    Called before any DB interaction so malformed scopes are caught at the
    service boundary (Constitution §18 — no silent failures).
    """
    if scope not in VALID_SCOPES:
        raise ValueError(
            f"Invalid consent scope {scope!r}.  "
            f"Allowed: {sorted(VALID_SCOPES)}."
        )
