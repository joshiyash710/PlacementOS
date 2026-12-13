"""
Score aggregation rules for the AI-interview pipeline.

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains.

Weights (BG §3 / FR-E):
    Technical      35%
    Depth          25%
    Problem-solving 20%
    Practical       20%

Each dimension is scored 0–5 (inclusive integers).
"""


def weighted(
    technical: int,
    depth: int,
    problem_solving: int,
    practical: int,
) -> float:
    """Return the weighted composite score for a single interview answer.

    Parameters
    ----------
    technical:
        Score for technical accuracy (0–5 inclusive).
    depth:
        Score for depth of explanation (0–5 inclusive).
    problem_solving:
        Score for problem-solving approach (0–5 inclusive).
    practical:
        Score for practical applicability (0–5 inclusive).

    Returns
    -------
    float
        Weighted sum: 0.35*technical + 0.25*depth + 0.20*problem_solving
        + 0.20*practical.

    Raises
    ------
    ValueError
        If any input is outside the closed interval [0, 5].
    """
    for name, value in (
        ("technical", technical),
        ("depth", depth),
        ("problem_solving", problem_solving),
        ("practical", practical),
    ):
        if value < 0 or value > 5:
            raise ValueError(
                f"Score '{name}' must be in [0, 5]; got {value}."
            )

    return float(
        0.35 * technical
        + 0.25 * depth
        + 0.20 * problem_solving
        + 0.20 * practical
    )
