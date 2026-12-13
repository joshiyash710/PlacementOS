"""
Daily interview cap rules for the AI-interview pipeline.

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

Free-tier cap (BG §6.4 / AC-13): 4 AI interviews per student per day.
"""

INTERVIEW_DAILY_CAP: int = 4


def remaining(used_today: int, cap: int = INTERVIEW_DAILY_CAP) -> int:
    """Return the number of interviews the student may still run today.

    Parameters
    ----------
    used_today:
        Number of interviews already consumed today.
    cap:
        Daily cap (defaults to ``INTERVIEW_DAILY_CAP``).  Callers may
        override for custom caps (e.g. paid tier).

    Returns
    -------
    int
        ``max(0, cap - used_today)`` — never negative.
    """
    return max(0, cap - used_today)


def is_capped(used_today: int, cap: int = INTERVIEW_DAILY_CAP) -> bool:
    """Return True when the student has reached or exceeded the daily cap.

    Parameters
    ----------
    used_today:
        Number of interviews already consumed today.
    cap:
        Daily cap (defaults to ``INTERVIEW_DAILY_CAP``).

    Returns
    -------
    bool
        True if ``used_today >= cap``.
    """
    return bool(used_today >= cap)
