"""Grounding service: scan GitHub, build dossier, produce a grounded interview plan.

Spec references: §11.2, §14, §12.2, §12.3, FR-A2..A6, AC-1.

Paste-only scope (T-UPSTREAM-2)
---------------------------------
When no GitHub username is provided (or GitHub is unavailable), ``resume_text``
is the ONLY grounding source. In that case the dossier is built entirely from
``paste`` and the planner will produce role-fundamental or resume-grounded
questions only.  ``resume_text`` must be pre-extracted plain text — this module
imports NO PDF parser (``pdfplumber`` / ``pypdf`` must NOT appear here; PDF
extraction is the responsibility of a separate upstream service).

Public API
----------
    run_grounding(
        session_id: str,
        user_id: str,
        github: str | None,
        paste: str | None,
        role: str | None,
    ) -> PlanResult

Returned ``PlanResult`` fields:
    plan_id      (str | None)   — UUID of the persisted interview_plan row,
                                  None on plan_ungrounded.
    plan         (Plan | None)  — validated Plan object, None on failure.
    signal       (str)          — one of:
                                    "ok"             — plan persisted, ratio OK.
                                    "github_fallback"— GitHub failed, used paste only.
                                    "plan_ungrounded"— plan failed ratio after retry.
    github_message (str | None) — actionable message surfaced when GitHub failed.

Grounding verification (FR-A3)
-------------------------------
After run_plan() returns a Plan, this service:
1. Builds the set of all file paths that actually exist in the saved scan.
2. For every topic whose source.type != "role_fundamental", checks that
   source.path appears in the saved file paths.
3. Topics whose source.path does NOT appear are marked as not-verified; this
   LOWERS the numerator fed to candidate_specific_ratio before the ratio check.
4. If candidate_specific_ratio(adjusted) < 4/5, the plan is retried once.
5. On repeated failure, returns signal="plan_ungrounded".

This keeps Rules 1 and 3: AI sourced the plan, deterministic code verifies it.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from api.ai.tasks import Plan, candidate_specific_ratio, run_plan
from api.services.db import rls_session
from api.services.github_service import GithubScan, GithubUnavailable, scan_github

logger = logging.getLogger(__name__)

# Minimum fraction of non-role-fundamental questions that must be
# candidate-specific after source verification (FR-A3 / AF-4).
CANDIDATE_SPECIFIC_MIN = 4 / 5


# ---------------------------------------------------------------------------
# Result shape
# ---------------------------------------------------------------------------


@dataclass
class PlanResult:
    """Return value of run_grounding (see module docstring for field semantics)."""

    plan_id: str | None
    plan: Plan | None
    signal: str  # "ok" | "github_fallback" | "plan_ungrounded"
    github_message: str | None = None
    candidate_specific_ratio: float | None = None
    # None means no meaningful ratio could be computed (paste-only / no-plan /
    # no-scan paths where the denominator is zero).  Never a fabricated number.


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_scan_paths(scan: GithubScan) -> frozenset[str]:
    """Return every file path known in the saved GithubScan.

    Used by the in-code source verification step (FR-A3).  A topic's
    source.path must appear here (case-insensitive) for the question to count
    as candidate-specific.
    """
    paths: set[str] = set()
    for repo in scan.repos:
        for path in repo.file_list:
            paths.add(path.lower())
        # readme paths — the planner uses "README.md" or similar as source.path
        paths.add(f"{repo.name}/readme".lower())
        paths.add(f"{repo.full_name}/readme".lower())
        paths.add("readme.md")
        paths.add("readme")
        paths.add(repo.name.lower())
        paths.add(repo.full_name.lower())
    return frozenset(paths)


def _build_scan_paths_paste_only() -> frozenset[str]:
    """Scan paths when no GitHub scan was done — allow resume/paste paths."""
    # In paste-only mode the planner can only cite "resume" or role_fundamental.
    # We allow resume-type paths through; unverifiable paths in this mode are
    # already excluded by being non-repo.
    return frozenset({"resume", "paste", "resume.pdf", "resume.txt", "cv"})


def _build_dossier(
    scan: GithubScan | None,
    paste: str | None,
    github_unavailable_message: str | None,
) -> str:
    """Build the scan dossier string fed to run_plan.

    Includes the commit-ownership granularity note when a scan is present so
    the planner never overclaims ("student committed this file" is false;
    "contributed to the repo containing this file" is what the data supports).
    """
    sections: list[str] = []

    if github_unavailable_message:
        sections.append(
            f"[GitHub scan unavailable: {github_unavailable_message}]"
        )

    if scan is not None:
        sections.append(
            f"GitHub username: {scan.username}\n"
            f"Ownership granularity: {scan.commit_ownership_granularity}"
        )
        for repo in scan.repos:
            lang_summary = ", ".join(
                f"{lang}: {bytes_:,} bytes"
                for lang, bytes_ in sorted(
                    repo.language_stats.items(), key=lambda kv: -kv[1]
                )
            )
            file_excerpt = ", ".join(repo.file_list[:30])
            if len(repo.file_list) > 30:
                file_excerpt += f", ... ({len(repo.file_list)} total)"
            topics_line = (
                "Topics: " + ", ".join(repo.topics) if repo.topics else ""
            )
            readme_excerpt = (
                repo.readme[:500] + "..." if len(repo.readme) > 500 else repo.readme
            )
            sections.append(
                f"\nRepo: {repo.full_name} ({repo.stars} stars)\n"
                f"Description: {repo.description}\n"
                f"Languages: {lang_summary or 'unknown'}\n"
                f"{topics_line}\n"
                f"Files (sample): {file_excerpt}\n"
                f"README excerpt:\n{readme_excerpt}"
            )

    if paste:
        sections.append(f"\n[Pasted resume / project notes]\n{paste}")

    return "\n\n".join(s for s in sections if s.strip())


def _build_vocab_primer(scan: GithubScan | None) -> list[str]:
    """Extract CamelCase/identifier TERMS from the scan for the STT vocab primer.

    Returns a list[str] of short technical identifiers (not prose sentences).
    The STT service (T-SVC-3) uses these to bias Whisper toward domain terms.
    """
    terms: list[str] = []
    seen: set[str] = set()

    def _add(t: str) -> None:
        t = t.strip()
        if t and t.lower() not in seen and len(t) <= 40:
            seen.add(t.lower())
            terms.append(t)

    if scan is None:
        return terms

    for repo in scan.repos:
        _add(repo.name)
        # Languages
        for lang in repo.language_stats:
            _add(lang)
        # Topics (already short identifiers)
        for topic in repo.topics:
            _add(topic)
        # File paths: extract basename identifiers (strip extensions + slashes)
        for path in repo.file_list[:60]:
            parts = path.replace("/", " ").replace("\\", " ").replace(".", " ").split()
            for part in parts:
                # Only add plausible identifier-like tokens (no pure numbers)
                if len(part) >= 2 and not part.isdigit():
                    _add(part)

    return terms


def _verified_specific_count(plan: Plan, known_paths: frozenset[str]) -> tuple[int, int]:
    """Return (verified_specific, total_non_role) after source-path checking.

    For the ratio gate (FR-A3 / AF-4):
    - role_fundamental topics are excluded from both numerator and denominator.
    - For non-role topics, we count a question as verified-specific only if
      source.path is known in the saved scan.
    """
    total = 0
    specific = 0
    for topic in plan.topics:
        is_role = topic.source.type == "role_fundamental"
        path_known = topic.source.path.lower() in known_paths
        for _q in topic.questions:
            if is_role:
                continue  # excluded (AF-4)
            total += 1
            if path_known:
                specific += 1
    return specific, total


def _persist_scan(
    session_id: str,
    user_id: str,
    scan: GithubScan,
) -> None:
    """Persist a GithubScan as an interview_scan source record (§12.2).

    Uses rls_session so RLS enforces owner-only writes.
    """
    raw: dict[str, Any] = {
        "username": scan.username,
        "commit_ownership_granularity": scan.commit_ownership_granularity,
        "repos": [
            {
                "name": r.name,
                "full_name": r.full_name,
                "description": r.description,
                "language": r.language,
                "language_stats": r.language_stats,
                "readme": r.readme,
                "file_list": r.file_list,
                "topics": r.topics,
                "stars": r.stars,
                "pushed_at": r.pushed_at,
            }
            for r in scan.repos
        ],
    }
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO interview_scan (user_id, session_id, kind, raw_json)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, session_id, "github", json.dumps(raw)),
        )


def _persist_paste_scan(
    session_id: str,
    user_id: str,
    paste: str | None,
) -> None:
    """Persist a paste-only scan record (kind='paste') in interview_scan (§12.2)."""
    raw: dict[str, Any] = {"paste_text_length": len(paste) if paste else 0}
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO interview_scan (user_id, session_id, kind, raw_json)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, session_id, "paste", json.dumps(raw)),
        )


def _persist_plan(
    session_id: str,
    user_id: str,
    plan: Plan,
    ratio: float,
    prompt_version: str,
    provider: str,
) -> str:
    """Persist an interview_plan row (§12.3) and return its UUID."""
    plan_dict = plan.model_dump()
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO interview_plan
                (user_id, session_id, plan_json, candidate_specific_ratio,
                 prompt_version, provider)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                user_id,
                session_id,
                json.dumps(plan_dict),
                ratio,
                prompt_version,
                provider,
            ),
        )
        row = cur.fetchone()
    if row is None:
        raise RuntimeError("interview_plan INSERT did not return an id")
    return str(row[0])


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run_grounding(
    session_id: str,
    user_id: str,
    *,
    llm: Any,
    github: str | None = None,
    paste: str | None = None,
    role: str | None = None,
    github_token: str | None = None,
    prompt_version: str = "planner-v1",
    provider_name: str = "groq",
) -> PlanResult:
    """Scan GitHub (optional), build a dossier, and persist a grounded plan.

    Parameters
    ----------
    session_id:
        UUID of the existing interview_session row (must already exist in DB).
    user_id:
        Authenticated user's UUID.  Used to enforce RLS on every DB write.
    llm:
        An :class:`~api.ai.llm_interface.LLMProvider` instance.  Injected by
        the caller so the service is testable without a real key.
    github:
        GitHub username or profile URL.  When None (or when GitHub fails),
        falls back to paste-only (FR-A6).
    paste:
        Pre-extracted plain text from the student's resume or project notes.
        This module imports NO PDF parser — the caller supplies plain text.
    role:
        Optional target role string (e.g. ``"Backend Python Engineer"``).
    github_token:
        Optional GitHub PAT for the 5000/hr rate-limit tier.  Passed to
        ``scan_github``; never stored on the scan object or logged.
    prompt_version:
        Planner prompt version for provenance (§7.4).
    provider_name:
        Short name of the LLM provider used (stored in interview_plan).

    Returns
    -------
    PlanResult
        signal "ok"              — happy path; plan_id and plan are populated.
        signal "github_fallback" — GitHub failed, plan from paste only.
        signal "plan_ungrounded" — plan ratio failed after one retry; plan_id
                                   and plan are None.
    """
    scan: GithubScan | None = None
    github_message: str | None = None
    signal = "ok"

    # -- Step 1: scan GitHub (or fall back gracefully) -----------------------
    if github:
        try:
            scan = scan_github(github, token=github_token)
            _persist_scan(session_id, user_id, scan)
        except GithubUnavailable as exc:
            # FR-A6: fall back to paste-only; never a silent empty plan.
            logger.warning(
                "grounding_service: GitHub scan failed (reason=%s): %s",
                exc.reason,
                exc.actionable_message,
            )
            github_message = exc.actionable_message
            signal = "github_fallback"
            _persist_paste_scan(session_id, user_id, paste)
    else:
        _persist_paste_scan(session_id, user_id, paste)

    # -- Step 2: build dossier + vocab primer --------------------------------
    dossier = _build_dossier(scan, paste, github_message)
    _vocab_primer = _build_vocab_primer(scan)  # noqa: F841  (available for caller)

    known_paths = (
        _build_scan_paths(scan)
        if scan is not None
        else _build_scan_paths_paste_only()
    )

    # -- Step 3: run planner + in-code verification (up to 2 attempts) -------
    plan: Plan | None = None
    ratio = 0.0
    # Track whether ratio was computed from a real denominator (total > 0).
    # If total == 0 (e.g. all role_fundamental / paste-only with no non-role
    # questions), we cannot produce a meaningful ratio and must return None.
    ratio_denominator: int = 0

    for attempt in range(2):
        try:
            plan = run_plan(
                llm,
                scan_dossier=dossier,
                paste=paste,
                role=role,
                prompt_version=prompt_version,
            )
        except Exception:
            logger.exception(
                "grounding_service: run_plan attempt %d failed for session %s",
                attempt + 1,
                session_id,
            )
            plan = None
            break

        # In-code source verification: lower the numerator for unverifiable paths.
        specific, total = _verified_specific_count(plan, known_paths)
        ratio_denominator = total
        ratio = specific / total if total > 0 else 0.0

        # Gate unchanged from the services increment: a plan is acceptable only
        # when the verified candidate-specific ratio meets the threshold.  When
        # total == 0 (all questions role_fundamental), ratio is 0.0 and the plan
        # is rejected as plan_ungrounded — a fully generic plan is not grounded
        # in the student's evidence (FR-A4).  (Whether all-role plans should be
        # accepted is a deliberate FR-A4 decision, not a ratio-surfacing concern;
        # the reported ratio is still None/Unknown on that path, never fabricated.)
        if ratio >= CANDIDATE_SPECIFIC_MIN:
            break  # plan is acceptable

        if attempt == 0:
            logger.warning(
                "grounding_service: plan ratio %.2f < %.2f for session %s, retrying",
                ratio,
                CANDIDATE_SPECIFIC_MIN,
                session_id,
            )
        else:
            # Second attempt also failed ratio gate.
            logger.error(
                "grounding_service: plan_ungrounded after retry "
                "(ratio=%.2f) for session %s",
                ratio,
                session_id,
            )
            plan = None

    if plan is None:
        # Report the real sub-threshold ratio (or None if denominator was zero).
        # Never fabricate 0.0 when we don't actually know — None means Unknown.
        ungrounded_ratio: float | None = ratio if ratio_denominator > 0 else None
        return PlanResult(
            plan_id=None,
            plan=None,
            signal="plan_ungrounded",
            github_message=github_message,
            candidate_specific_ratio=ungrounded_ratio,
        )

    # -- Step 4: persist plan ------------------------------------------------
    plan_id = _persist_plan(
        session_id,
        user_id,
        plan,
        ratio,
        prompt_version,
        provider_name,
    )

    # Expose the real verified ratio.  If denominator was zero (all questions
    # were role_fundamental so no candidate-specific gate applies), set None
    # (Unknown) rather than fabricating a number.
    success_ratio: float | None = ratio if ratio_denominator > 0 else None
    return PlanResult(
        plan_id=plan_id,
        plan=plan,
        signal=signal,
        github_message=github_message,
        candidate_specific_ratio=success_ratio,
    )
