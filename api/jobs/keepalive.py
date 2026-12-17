"""Supabase free-tier keep-alive (T-PRIV-3, OQ-G).

A Supabase free-tier project pauses after ~1 week with no activity. A tiny
periodic query keeps it warm during the R2 build cycle. This module provides the
callable primitive (:func:`ping_db`) that a scheduler invokes.

Scheduler wiring is DEFERRED (owner decision 2026-12-17): no CI pipeline exists
yet, so the GitHub Actions cron / Render scheduled task that calls ``ping_db`` on
a schedule is documented in ``docs/ops/keepalive.md`` and will be wired in the
devops increment. Until then this primitive can be run manually to keep the DB
warm.
"""

from __future__ import annotations

import logging

from api.services.db import service_session

logger = logging.getLogger(__name__)


def ping_db() -> bool:
    """Run a trivial ``SELECT 1`` to keep the Supabase project from idling.

    Uses ``service_session`` purely to open a connection; ``SELECT 1`` reads no
    table, so the RLS-bypass warning on that helper does not apply (no user data
    is touched — it is the approved no-data keep-alive use).

    Returns
    -------
    bool
        ``True`` on a successful round-trip; ``False`` if the connection or query
        fails. Never raises, so a scheduler step records the failure (and can
        alert) without crashing the whole scheduled run.
    """
    try:
        with service_session() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        logger.info("keepalive.ping_db: ok")
        return True
    except Exception as exc:  # noqa: BLE001 - keep-alive must never crash the scheduler
        logger.error("keepalive.ping_db: failed: %s", exc)
        return False
