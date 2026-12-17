"""Database connection context managers for the services layer.

Two context managers are provided, matching the two access patterns the spec
requires (spec §10, §15; Constitution §3.4, §7, §11.1):

    rls_session(user_id)   — standard per-user access.  Opens a psycopg
                             connection, starts a transaction, and runs two
                             SET-LOCAL statements before yielding the cursor
                             so that RLS on EVERY table is enforced by the DB
                             as the authenticated user.  Any exception rolls
                             the transaction back; success commits.

    service_session()      — privileged access that BYPASSES RLS.  For use
                             ONLY by the three legitimately cross-user
                             operations: account deletion cascade (T-SVC-10),
                             full data export (T-SVC-9), and scheduled
                             retention jobs.  Every other service MUST use
                             rls_session instead.

RLS wiring detail (rls_session)
--------------------------------
The Supabase/Postgres RLS policies use ``auth.uid()`` to scope rows to the
owning user.  ``auth.uid()`` reads from ``request.jwt.claims``, which must be
set as a transaction-local configuration value.  The pattern is:

    SET LOCAL role authenticated;
    SELECT set_config('request.jwt.claims', $1, true);

where $1 is ``json.dumps({"sub": user_id})``.  The ``true`` flag on
``set_config`` makes it transaction-local (reset on COMMIT/ROLLBACK, not on
function return).  The user_id is ALWAYS passed as a bound parameter — it is
NEVER string-interpolated into SQL.

This is the same mechanism validated in the live RLS isolation test before
CHECKPOINT-1 (see db/migrations and memory notes); the ``role authenticated``
+ JWT claims approach makes RLS active so a wrong user simply sees zero rows
(defense in depth).  Routes are still expected to do an explicit ownership
403 re-check at the service call boundary (spec §15) so a programming error
that skips rls_session does not silently expose data — the route check is a
second, independent gate.

Availability
------------
DATABASE_URL is read from the environment.  A missing or empty value raises
``DBConfigError`` immediately, clearly, without logging the value.  The URL
itself is never logged.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Generator

import psycopg


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class DBConfigError(Exception):
    """DATABASE_URL is missing or empty; raised at context-manager entry.

    Callers (services) should let this propagate to the route layer, which
    will map it to a 503 Service Unavailable.  Never log the URL value.
    """


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _get_database_url() -> str:
    """Return DATABASE_URL from env; raise DBConfigError if absent."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise DBConfigError(
            "DATABASE_URL is not set.  "
            "Add it to api/.env (see api/.env.example).  "
            "The value is NEVER logged."
        )
    return url


def _fetchone(cursor: psycopg.Cursor, query: str, params=None):
    """Execute *query* and return the first row, or None.

    Thin convenience that keeps service code readable; does not add logic.
    Parameters are always passed bound (never interpolated).
    """
    cursor.execute(query, params)
    return cursor.fetchone()


def _fetchall(cursor: psycopg.Cursor, query: str, params=None) -> list:
    """Execute *query* and return all rows as a list (empty list if none).

    Thin convenience; parameters are always passed bound.
    """
    cursor.execute(query, params)
    return cursor.fetchall()


# ---------------------------------------------------------------------------
# Public context managers
# ---------------------------------------------------------------------------


@contextmanager
def rls_session(user_id: str) -> Generator[psycopg.Cursor, None, None]:
    """Open a transaction that enforces RLS as the given authenticated user.

    Usage::

        from api.services.db import rls_session

        with rls_session(user_id) as cur:
            cur.execute("SELECT * FROM interview_session WHERE id = %s", (sid,))
            row = cur.fetchone()

    How it works
    ------------
    1. Opens a psycopg connection to DATABASE_URL.
    2. Within an autocommit-disabled transaction:
       a. ``SET LOCAL role authenticated`` — switches the transaction's
          effective role so the ``authenticated`` privilege set applies and
          Postgres evaluates RLS policies.
       b. ``SELECT set_config('request.jwt.claims', %s, true)`` — sets the
          JWT claims transaction-locally (the ``true`` flag makes it local to
          the transaction, not just the function call).  The JSON payload
          ``{"sub": user_id}`` is passed as a **bound parameter** so
          user_id is NEVER interpolated into SQL.  This makes
          ``auth.uid()`` resolve to user_id inside every RLS policy.
    3. Yields the cursor.  The caller issues queries normally.
    4. On normal exit: COMMIT.  On exception: ROLLBACK, then re-raise.

    Security note
    -------------
    A wrong user simply sees zero rows because RLS denies them.  Routes are
    still expected to do an explicit ownership 403 re-check (spec §15) as a
    second, independent gate so that a future mistake (e.g. a service
    forgetting rls_session) does not silently serve another user's data.

    Parameters
    ----------
    user_id:
        The authenticated user's UUID string as returned by the JWT
        (``auth.uid()`` in Postgres, ``sub`` claim in the token).
        Never logged, never interpolated into SQL.
    """
    url = _get_database_url()
    claims_json = json.dumps({"sub": user_id})

    with psycopg.connect(url) as conn:
        conn.autocommit = False
        try:
            with conn.cursor() as cur:
                # 1. Become the authenticated role so RLS policies apply.
                cur.execute("SET LOCAL role authenticated;")
                # 2. Set JWT claims transaction-locally so auth.uid() works.
                #    user_id is ALWAYS a bound parameter — NEVER interpolated.
                cur.execute(
                    "SELECT set_config('request.jwt.claims', %s, true);",
                    (claims_json,),
                )
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise


@contextmanager
def service_session() -> Generator[psycopg.Cursor, None, None]:
    """Open a privileged connection that BYPASSES RLS.

    WARNING — THIS BYPASSES ROW-LEVEL SECURITY.
    ============================================
    This context manager connects with the full DATABASE_URL credentials and
    does NOT set a restricted role or JWT claims.  On Supabase the
    service-role key (used in DATABASE_URL for server-side access) bypasses
    RLS entirely, so queries here can read and write ANY row regardless of
    user_id.

    Use ONLY for the three operations that legitimately require cross-user
    access and have been explicitly approved in the spec:

        * account deletion cascade   (T-SVC-10, spec §11.13 / FR-I4)
        * full data export ZIP        (T-SVC-9,  spec §11.13 / FR-I4)
        * scheduled audio retention   (T-PRIV-1, spec §12.12 / FR-I3)
        * keep-alive ``SELECT 1``     (T-PRIV-3, OQ-G) — reads NO user data; it
          only needs a connection, so the RLS-bypass concern does not apply.

    Every other service MUST use ``rls_session`` instead.  Using this
    context manager outside the three approved operations is a security
    defect and a constitutional violation (Constitution §11.1).

    Commits on success; rolls back and re-raises on exception.
    """
    url = _get_database_url()

    with psycopg.connect(url) as conn:
        conn.autocommit = False
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
