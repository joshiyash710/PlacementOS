"""
Closing message rules for zero-answer interview sessions.

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.
Constitution Rule 1: never invent — no fabricated scores, no fabricated turns.

Used when the student ends a session before answering any question,
or when no answer could be detected (FR-H3).
"""

_CLOSING_TEXT = (
    "No questions were answered in this session, so nothing can be assessed yet. "
    "Please start a new session when you are ready and answer at least one question "
    "so your skills can be evaluated."
)


def zero_answer_closing() -> str:
    """Return a fixed, honest closing statement for a zero-answer session.

    The same string is returned on every call (fully deterministic).
    The string contains no score ratios, no fabricated answer count, and
    no hiring-outcome language.

    Returns
    -------
    str
        A plain-language message acknowledging that no answers were recorded
        and that no assessment can be made.
    """
    return _CLOSING_TEXT
