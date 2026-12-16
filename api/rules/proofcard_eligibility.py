"""
Proof Card eligibility rules for the AI-interview pipeline.

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

A Proof Card may only be issued when BOTH conditions hold (FR-F1, BG §3.1 OQ-D):
    1. The weighted composite score is >= 3.5.
    2. A clip (recorded evidence segment) exists for the session.
"""

# Single source of truth for the Proof Card eligibility threshold (FR-F1).
# Import this constant wherever the 3.5 boundary is needed; never inline it.
ELIGIBILITY_THRESHOLD: float = 3.5


def is_eligible(weighted_score: float, has_clip: bool) -> bool:
    """Return True if the interview session qualifies for a Proof Card.

    Parameters
    ----------
    weighted_score:
        The composite weighted score for the session (output of
        ``score_aggregate.weighted``).
    has_clip:
        Whether a clip (recorded evidence) was captured during the session.

    Returns
    -------
    bool
        True if and only if weighted_score >= 3.5 AND has_clip is True.
    """
    return bool(weighted_score >= ELIGIBILITY_THRESHOLD and has_clip)
