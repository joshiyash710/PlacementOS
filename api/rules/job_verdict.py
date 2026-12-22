"""
Job-verdict rules (Release 1 — "know where you stand", BG §3).

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains. Rule 4: NO hiring odds — this
returns an actionable verdict (Apply now / Prepare first / Stretch / Skip /
Uncertain), never a probability of being hired.

BG §3 job-verdict rule (eligibility first, then average must-have points):
  - Fails a stated eligibility rule (CGPA, batch, …) → Skip, naming the rule.
  - Avg must-have points >= 0.60 AND <= 1 gap            → Apply now
  - Avg >= 0.35                                          → Prepare first
  - Lower                                                → Stretch
  - An unclear eligibility rule → verdict kept, but flagged Uncertain so the
    student is asked to confirm (never silently decided).

A must-have whose points are below GAP_THRESHOLD counts as a gap.
"""

from __future__ import annotations

RULES_VERSION = "r1-rules-v1"

GAP_THRESHOLD = 0.5  # a must-have below this is a "gap" (BG §3)
APPLY_NOW_MIN_AVG = 0.60
PREPARE_FIRST_MIN_AVG = 0.35
MAX_GAPS_FOR_APPLY = 1


def job_verdict(
    must_have_points: list[float],
    *,
    failed_rules: list[str] | None = None,
    unclear_rules: list[str] | None = None,
) -> dict:
    """Return the deterministic application verdict for one job.

    Parameters
    ----------
    must_have_points:
        One points value (0.0–1.0) per must-have skill the job requires, from
        the skill-status points table. Empty when the job lists no must-haves.
    failed_rules:
        Stated eligibility rules the student fails (e.g. "CGPA >= 7.0",
        "2026 batch"). Any failure forces a Skip, naming the rule(s).
    unclear_rules:
        Stated eligibility rules that could not be evaluated. These do not
        change the verdict but flag it Uncertain (ask the student to confirm).

    Returns
    -------
    dict with keys:
        verdict            : "Apply now" | "Prepare first" | "Stretch" | "Skip"
        avg_points         : float          # mean must-have points (0.0 if none)
        gaps               : int            # count of must-haves below threshold
        uncertain          : bool           # an eligibility rule is unclear
        confirm_rules      : list[str]      # unclear rules to confirm
        reason             : str            # short, source-naming explanation
        rules_version      : str
    """
    failed = list(failed_rules or [])
    unclear = list(unclear_rules or [])

    # Eligibility gate first: a failed stated rule means Skip (BG §3), and the
    # reason names the rule so nothing is hidden (Rule 2).
    if failed:
        return {
            "verdict": "Skip",
            "avg_points": _avg(must_have_points),
            "gaps": _gaps(must_have_points),
            "uncertain": bool(unclear),
            "confirm_rules": unclear,
            "reason": "Does not meet: " + "; ".join(failed),
            "rules_version": RULES_VERSION,
        }

    # A job that lists no must-have skills has nothing to fall short on.
    if not must_have_points:
        return {
            "verdict": "Apply now",
            "avg_points": 1.0,
            "gaps": 0,
            "uncertain": bool(unclear),
            "confirm_rules": unclear,
            "reason": "No must-have skills required.",
            "rules_version": RULES_VERSION,
        }

    avg = _avg(must_have_points)
    gaps = _gaps(must_have_points)

    if avg >= APPLY_NOW_MIN_AVG and gaps <= MAX_GAPS_FOR_APPLY:
        verdict = "Apply now"
        reason = f"Strong match (avg {avg:.2f}, {gaps} gap{'s' if gaps != 1 else ''})."
    elif avg >= PREPARE_FIRST_MIN_AVG:
        verdict = "Prepare first"
        reason = f"Partial match (avg {avg:.2f}, {gaps} gap{'s' if gaps != 1 else ''}); close the gaps first."
    else:
        verdict = "Stretch"
        reason = f"Weak match (avg {avg:.2f}); a stretch for now."

    return {
        "verdict": verdict,
        "avg_points": avg,
        "gaps": gaps,
        "uncertain": bool(unclear),
        "confirm_rules": unclear,
        "reason": reason,
        "rules_version": RULES_VERSION,
    }


def _avg(points: list[float]) -> float:
    """Mean of the must-have points; 0.0 when the job lists no must-haves."""
    return sum(points) / len(points) if points else 0.0


def _gaps(points: list[float]) -> int:
    """Count of must-haves below the gap threshold."""
    return sum(1 for p in points if p < GAP_THRESHOLD)
