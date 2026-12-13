"""
Question-level calibration rules for the AI-interview pipeline.

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

Calibration considers the mean of the last up-to-4 entries in ``recent_scores``
to decide whether to increment, decrement, or hold the current difficulty level.
The result is clamped to the closed interval [1, 4].
"""

_MIN_LEVEL = 1
_MAX_LEVEL = 4
_WINDOW_SIZE = 4
_STRONG_THRESHOLD = 4.0
_WEAK_THRESHOLD = 2.0


def next_level(current_level: int, recent_scores: list[float]) -> int:
    """Return the next question difficulty level based on recent performance.

    Parameters
    ----------
    current_level:
        The student's current question difficulty level (1–4).
    recent_scores:
        A list of recent composite scores (floats).  Only the last
        ``_WINDOW_SIZE`` (4) entries are considered.  An empty list
        leaves the level unchanged.

    Returns
    -------
    int
        New level clamped to [1, 4]:
            - mean >= 4.0  → current_level + 1 (strong window)
            - mean <= 2.0  → current_level - 1 (weak window)
            - otherwise    → current_level unchanged
    """
    if not recent_scores:
        return current_level

    window = recent_scores[-_WINDOW_SIZE:]
    mean = sum(window) / len(window)

    if mean >= _STRONG_THRESHOLD:
        new_level = current_level + 1
    elif mean <= _WEAK_THRESHOLD:
        new_level = current_level - 1
    else:
        new_level = current_level

    return max(_MIN_LEVEL, min(_MAX_LEVEL, new_level))
