"""
Skill-evidence precedence rule (Release 1 — GitHub Check, IMPL §3 / BG §3).

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

A skill can carry evidence from several sources at once — an interview result
(a test), a GitHub repo signal, and a resume claim. IMPL §3 ranks them by
**source**, strongest first:

    interview (test)  >  github (repo)  >  resume (claim)

The student's *effective* status for a skill is the status of the
highest-precedence source **present** — regardless of points. This is the
C-7 decision made explicit: an interview ``Needs improvement`` (0.4 points)
outranks a github ``Demonstrated`` (0.8 points), because a tested outcome is
stronger evidence than a repo signal. It follows (C-5 / Constitution §7.5)
that GitHub Check, which only ever writes the ``github`` layer, can never move
the effective status of a skill that already has an interview layer — the
precedence here guarantees the interview layer always wins.

Points per status come from the IMPL §3 table and are owned here, so this rule
is the single source of truth for the effective (status, points) a skill shows.
"""

from __future__ import annotations

RULES_VERSION = "r1-rules-v1"

# IMPL §3: strongest source first. Higher number = higher precedence.
SOURCE_PRECEDENCE: dict[str, int] = {
    "interview": 3,  # a test result
    "github": 2,     # a repo signal
    "resume": 1,     # a claim
}

# IMPL §3 points table — the canonical status → points mapping.
STATUS_POINTS: dict[str, float] = {
    "Verified": 1.0,
    "Demonstrated": 0.8,
    "Needs improvement": 0.4,
    "Claimed": 0.3,
    "Unknown": 0.0,
}


def effective_status(layers: list[dict]) -> dict:
    """Return the effective skill status across one skill's evidence layers.

    Parameters
    ----------
    layers:
        Zero or more evidence layers for a **single** skill, each a dict with:
          ``source`` : one of ``"interview"``, ``"github"``, ``"resume"``.
          ``status`` : one of the IMPL §3 statuses (see ``STATUS_POINTS``).
        Any ``points`` on the input is ignored — points are derived from the
        status here so this rule is the single source of truth (IMPL §3). The
        ``skill_evidence`` ``UNIQUE(user_id, skill, source)`` constraint means
        at most one layer per source, so there are no intra-source ties.

    Returns
    -------
    dict with keys:
        status         : str        # effective status (``"Unknown"`` if no layers)
        points         : float      # IMPL §3 points for that status
        source         : str | None # the deciding source (``None`` if no layers)
        rules_version  : str

    Raises
    ------
    ValueError
        If a layer carries an unrecognised ``source`` or ``status`` (catches
        caller bugs loudly rather than silently mis-ranking — Rule 1).
    """
    if not layers:
        return _result("Unknown", None)

    best = None
    best_rank = -1
    for layer in layers:
        source = layer["source"]
        status = layer["status"]
        if source not in SOURCE_PRECEDENCE:
            raise ValueError(
                f"Unknown evidence source {source!r}. "
                f"Allowed: {sorted(SOURCE_PRECEDENCE)}."
            )
        if status not in STATUS_POINTS:
            raise ValueError(
                f"Unknown skill status {status!r}. "
                f"Allowed: {sorted(STATUS_POINTS)}."
            )
        rank = SOURCE_PRECEDENCE[source]
        if rank > best_rank:
            best_rank = rank
            best = (source, status)

    source, status = best
    return _result(status, source)


def _result(status: str, source: str | None) -> dict:
    """Build the result dict with the canonical IMPL §3 points for ``status``."""
    return {
        "status": status,
        "points": STATUS_POINTS[status],
        "source": source,
        "rules_version": RULES_VERSION,
    }
