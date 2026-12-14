"""Skill evidence writeback interface to the Career Digital Twin (T-UPSTREAM-1).

This module exposes the boundary the interview module uses to write verified
skill evidence back to the student's Career Digital Twin profile.

PENDING REAL IMPLEMENTATION — STUB ONLY
========================================
The Career Digital Twin is a named upstream dependency (spec §22, NG-6).  Its
table (``skill_evidence``), schema, and RLS policies are owned by the twin's
own spec and migrations; they do not exist yet.  This service exposes the
correct typed contract so the interview services (T-SVC-5 report_service,
T-SVC-6 proofcard_service) can call it without hard-depending on the twin.

Both functions are intentional no-ops until the twin ships.  They log a
structured message so it is obvious in development that the writeback did not
persist, and they return immediately so the caller's flow is unaffected.

Constitutional invariants honoured here
----------------------------------------
* Rule 1 (Never invent): a no-op is correct — no fabricated evidence is written.
* Constitution §7.5: a previously-Verified skill may only be downgraded after
  explicit student confirmation.  The real implementation MUST enforce this;
  the caller is responsible for obtaining confirmation before passing a lower
  status.  This stub documents the contract but cannot enforce the confirmation
  step (there is no DB to compare against).
* Constitution §11.2: no secrets are logged or hardcoded here.
* Constitution §4: type hints on all public functions.

Usage in services
-----------------
    from api.services.skill_evidence_service import (
        write_skill_evidence,
        set_interview_report_id,
    )

    # In report_service, after deterministic aggregation:
    write_skill_evidence(
        skill_name="Kubernetes",
        new_status="Verified",
        source_session_id=str(session_id),
        date=today_iso,
        rules_version=RULES_VERSION,
        prompt_version=prompt_version,
    )
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# Skill status values the interview module can emit (spec §10.2 / FR-E4).
# Note: "Demonstrated" is NEVER an interview outcome (spec §10.2 / FR-E4).
_VALID_STATUSES = frozenset(
    {"Verified", "Needs improvement", "Unchanged"}
)


def write_skill_evidence(
    skill_name: str,
    new_status: str,
    source_session_id: str,
    date: str,
    rules_version: str,
    prompt_version: str,
) -> None:
    """Write a skill evidence row to the Career Digital Twin profile.

    Pending real implementation when the Career Digital Twin ships.
    The interview MUST NOT hard-depend on the real twin.

    Parameters
    ----------
    skill_name:
        Canonical skill name (normalised; e.g. ``"Kubernetes"`` not ``"k8s"``).
    new_status:
        One of ``"Verified"``, ``"Needs improvement"``, or ``"Unchanged"``.
        ``"Demonstrated"`` is NEVER valid here — that is a repository signal,
        not an interview outcome (spec §10.2 / FR-E4).
    source_session_id:
        UUID string of the ``interview_session`` that produced this evidence.
        Stored as provenance so the evidence is independently traceable
        (Constitution §12, Rule 2).
    date:
        ISO-8601 date string (``"YYYY-MM-DD"``) of the interview.
    rules_version:
        Version string of the ``api/rules/`` module that produced the status
        determination (Constitution §7.4, FR-I5).
    prompt_version:
        Version string of the judge prompt used in the interview (§7.4).

    Returns
    -------
    None
        Always.  No side effects in this stub.
    """
    if new_status not in _VALID_STATUSES:
        # Surface a clear error rather than silently writing bad data later.
        raise ValueError(
            f"new_status={new_status!r} is not a valid interview outcome.  "
            f"Allowed: {sorted(_VALID_STATUSES)}.  "
            f"'Demonstrated' is a repository signal, never an interview outcome."
        )

    logger.info(
        "skill_evidence_service.write_skill_evidence called (no-op stub) — "
        "pending Career Digital Twin implementation.  "
        "skill=%s status=%s session=%s date=%s rules_version=%s",
        skill_name,
        new_status,
        source_session_id,
        date,
        rules_version,
        # prompt_version deliberately omitted from this log line to keep it
        # concise; it is not sensitive but adds no value here.
    )
    # No DB write until the Career Digital Twin ships.
    return None


def set_interview_report_id(
    profile_id: str,
    report_id: str,
) -> None:
    """Set the latest interview report ID on the student's Career Digital Twin profile.

    Pending real implementation when the Career Digital Twin ships.
    The interview MUST NOT hard-depend on the real twin.

    Parameters
    ----------
    profile_id:
        UUID string of the student's Career Digital Twin profile row.
    report_id:
        UUID string of the ``interview_session`` (the report identifier the
        twin will store as a cross-reference).

    Returns
    -------
    None
        Always.  No side effects in this stub.
    """
    logger.info(
        "skill_evidence_service.set_interview_report_id called (no-op stub) — "
        "pending Career Digital Twin implementation.  "
        "profile=%s report=%s",
        profile_id,
        report_id,
    )
    # No DB write until the Career Digital Twin ships.
    return None
