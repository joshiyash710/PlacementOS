"""Latency and throughput review queries (T-EVAL-6, spec §19, NFR L1).

Provides two read-only aggregate queries against the ``ai_run`` and
``interview_session`` tables:

    first_word_p50_p90(limit_days)
        P50 / P90 of first-word ``chat`` latency from ``ai_run.ms``.
        Returns numeric percentiles (not log strings) so callers can compare
        against the 1 500 ms target directly.

    per_day_session_counts(limit_days)
        Per-day interview session counts from ``interview_session``.

Both use ``service_session`` (read-only aggregates; approved for cross-user
aggregate reads — no row-level user data is returned).  Bound parameters are
used throughout; no string interpolation into SQL.

SINK REALITY
------------
The ``ai_run`` table is populated by the AiRunSink wired in the application.
The default sink is ``NullAiRunSink`` (no DB persistence).  ``first_word_p50_p90``
queries the ``ai_run`` table directly — it becomes live (returns real percentiles)
once a DB-backed AiRunSink is wired to persist records.  Until then the table
may be empty and this function returns ``None`` for both percentiles.

The measurement instrumentation in ``interview_service`` IS active regardless of
which sink is configured — records are emitted to whatever sink the route layer
injects.  Swapping in a DB sink requires no code change here or in
``interview_service``.
"""

from __future__ import annotations

import logging
from typing import Any

from api.services.db import service_session

logger = logging.getLogger(__name__)

# Target from spec §19 / NFR L1.
FIRST_WORD_TARGET_MS = 1_500


def first_word_p50_p90(limit_days: int = 7) -> dict[str, Any]:
    """Return p50 and p90 of first-word chat latency from ``ai_run.ms``.

    Reads ``ai_run`` rows where ``task = 'chat'`` and ``ok = true`` within
    the last *limit_days* days (UTC).  Returns percentiles as plain ``int``
    values in milliseconds, or ``None`` when the table has no qualifying rows
    (e.g. while the DB sink is not yet wired).

    Parameters
    ----------
    limit_days:
        How many calendar days back to include (default 7, matching the spec
        §19 weekly review cadence).

    Returns
    -------
    dict
        ``{"p50_ms": int | None, "p90_ms": int | None, "sample_count": int,
           "target_ms": int, "within_target": bool | None}``

        ``within_target`` is ``True`` when ``p90_ms <= FIRST_WORD_TARGET_MS``,
        ``False`` when it exceeds the target, and ``None`` when there is no data.

    Notes
    -----
    Uses ``PERCENTILE_CONT`` (continuous), which interpolates between adjacent
    rows — this gives a stable number even for small samples and is consistent
    with industry-standard p-value definitions.

    service_session is approved for read-only aggregate queries that do not
    return any per-user row-level content (Constitution §11.1 / db.py docstring).
    Bound parameters only; no SQL interpolation of limit_days.
    """
    with service_session() as cur:
        cur.execute(
            """
            SELECT
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ms)::int AS p50_ms,
                PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY ms)::int AS p90_ms,
                COUNT(*)::int AS sample_count
            FROM ai_run
            WHERE task       = %s
              AND ok          = true
              AND created_at >= NOW() AT TIME ZONE 'UTC' - (%s || ' days')::interval
            """,
            ("chat", str(limit_days)),
        )
        row = cur.fetchone()

    if row is None:
        p50, p90, count = None, None, 0
    else:
        p50, p90, count = row[0], row[1], row[2]

    # Coerce Decimal / float to int (psycopg may return Decimal for aggregates).
    if p50 is not None:
        p50 = int(p50)
    if p90 is not None:
        p90 = int(p90)
    if count is not None:
        count = int(count)
    else:
        count = 0

    within_target: bool | None = None
    if p90 is not None:
        within_target = p90 <= FIRST_WORD_TARGET_MS

    logger.info(
        "latency_review.first_word_p50_p90: days=%d sample=%d p50=%s p90=%s target=%d",
        limit_days,
        count,
        p50,
        p90,
        FIRST_WORD_TARGET_MS,
    )

    return {
        "p50_ms": p50,
        "p90_ms": p90,
        "sample_count": count,
        "target_ms": FIRST_WORD_TARGET_MS,
        "within_target": within_target,
    }


def per_day_session_counts(limit_days: int = 7) -> list[dict[str, Any]]:
    """Return per-day interview session counts for the last *limit_days* days.

    Counts ``interview_session`` rows grouped by UTC date, newest first.
    Returns a list of ``{"date": str (ISO), "count": int}`` dicts.  An empty
    list means no sessions in the window.

    Parameters
    ----------
    limit_days:
        How many calendar days back to include (default 7).

    Returns
    -------
    list[dict]
        Rows ordered newest-first: ``[{"date": "2026-12-17", "count": 5}, ...]``

    Notes
    -----
    Uses service_session for the cross-user count aggregate.  No row-level user
    data is returned — only the total count per day.  Bound parameters only.
    """
    with service_session() as cur:
        cur.execute(
            """
            SELECT
                (created_at AT TIME ZONE 'UTC')::date AS day,
                COUNT(*)::int AS cnt
            FROM interview_session
            WHERE created_at >= NOW() AT TIME ZONE 'UTC' - (%s || ' days')::interval
            GROUP BY day
            ORDER BY day DESC
            """,
            (str(limit_days),),
        )
        rows = cur.fetchall()

    result: list[dict[str, Any]] = []
    for row in rows:
        result.append({"date": str(row[0]), "count": int(row[1])})

    logger.info(
        "latency_review.per_day_session_counts: days=%d rows=%d",
        limit_days,
        len(result),
    )

    return result
