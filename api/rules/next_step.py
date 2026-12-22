"""
One-next-step priority rules (Release 1, BG §3).

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

BG §3 priority formula (higher = do this first):

    Priority = (1 - points) * job_share * weight * urgency / sqrt(hours)

  where
    points    : current skill points (0.0–1.0) — less proven ⇒ more valuable
    job_share : fraction of the student's saved jobs asking for this skill
    weight    : 1.0 for a must-have, 0.5 for a nice-to-have
    urgency   : 1 + (14 - days_left)/14, floored at 1.0
    hours     : estimated hours to improve the skill (the sqrt dampens big asks)

The numbers are starting values to be tuned after real students (BG §11.3).
"""

from __future__ import annotations

import math

RULES_VERSION = "r1-rules-v1"

WEIGHT_MUST_HAVE = 1.0
WEIGHT_NICE_TO_HAVE = 0.5
URGENCY_WINDOW_DAYS = 14


def urgency(days_left: int) -> float:
    """Deadline urgency multiplier, floored at 1.0 (BG §3).

    Ramps from 1.0 (>= 14 days out, or no deadline) up as the deadline nears.
    """
    return max(1.0, 1 + (URGENCY_WINDOW_DAYS - days_left) / URGENCY_WINDOW_DAYS)


def step_priority(
    *,
    points: float,
    job_share: float,
    weight: float,
    days_left: int,
    hours: float,
) -> float:
    """Return the priority score for one candidate next step (higher first).

    Raises
    ------
    ValueError
        If ``hours`` is not positive (the formula divides by ``sqrt(hours)``).
    """
    if hours <= 0:
        raise ValueError("hours must be positive (the formula divides by sqrt(hours)).")
    return (1 - points) * job_share * weight * urgency(days_left) / math.sqrt(hours)


def rank_steps(candidates: list[dict]) -> list[dict]:
    """Score and sort candidate steps by priority (highest first).

    Each candidate dict must carry: ``points``, ``job_share``, ``weight``,
    ``days_left``, ``hours`` (and may carry anything else, e.g. a label). A
    ``priority`` key is added to each returned dict. Ties keep input order
    (stable sort), so the caller's own ordering is the deterministic tiebreak.
    """
    scored = [
        {
            **candidate,
            "priority": step_priority(
                points=candidate["points"],
                job_share=candidate["job_share"],
                weight=candidate["weight"],
                days_left=candidate["days_left"],
                hours=candidate["hours"],
            ),
        }
        for candidate in candidates
    ]
    return sorted(scored, key=lambda c: c["priority"], reverse=True)
