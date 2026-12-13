"""
Skill status rules for the AI-interview pipeline.

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

BG §3.1 defines three outcome bands:
  Verified         : avg >= 3.5 AND num_questions >= 2 AND max_level >= 3
  Needs improvement: avg < 2.5
  Unchanged (tested, not verified): everything else — the interview does not
      change the existing status; tested_not_verified flag is set True.
"""

RULES_VERSION = "ai-interview-rules-v1"


def map_interview_status(
    avg: float,
    num_questions: int,
    max_level: int,
    prior_status: str | None = None,
) -> dict:
    """Return a status-decision dict based on interview aggregate scores.

    Parameters
    ----------
    avg:
        Mean score across all evaluated dimensions for the interview session
        (0.0 – 5.0).
    num_questions:
        Number of questions that were scored in this session.
    max_level:
        Highest question difficulty level attempted in this session (1–4).
    prior_status:
        The skill's current persisted status before this interview ran.
        Passed through unchanged when the interview result falls in the
        indeterminate band.

    Returns
    -------
    dict with keys:
        status               : str | None
        points               : float | None
        shows_date           : bool
        refresh_after_days   : int | None
        tested_not_verified  : bool
    """
    # Branch 1: Verified — all three gating conditions must hold.
    # "Demonstrated" is never emitted here; computed output is "Verified".
    if avg >= 3.5 and num_questions >= 2 and max_level >= 3:
        return {
            "status": "Verified",
            "points": 1.0,
            "shows_date": True,
            "refresh_after_days": 180,
            "tested_not_verified": False,
        }

    # Branch 2: Needs improvement — strict avg threshold below 2.5.
    # "Demonstrated" is never emitted here; computed output is "Needs improvement".
    if avg < 2.5:
        return {
            "status": "Needs improvement",
            "points": 0.4,
            "shows_date": False,
            "refresh_after_days": None,
            "tested_not_verified": False,
        }

    # Branch 3: Indeterminate band — either:
    #   (a) 2.5 <= avg < 3.5  (mid-range score), or
    #   (b) avg >= 3.5 but num_questions < 2 or max_level < 3
    #       (high score but insufficient evidence for Verified).
    # The interview does NOT change the status; pass prior through unchanged.
    # points is None — the caller resolves points from the prior status.
    return {
        "status": prior_status,
        "points": None,
        "shows_date": False,
        "refresh_after_days": None,
        "tested_not_verified": True,
    }
