"""Read-only GitHub grounding client (spec §14, FR-A2/A6/A7/J2).

Public surface
--------------
    scan_github(username_or_url, *, token=None) -> GithubScan

Raises
------
    GithubUnavailable — on rate-limit, network error, or no public non-fork repos.
                        Always carries an ``actionable_message`` the caller can
                        surface verbatim (spec FR-A6, E-8). Token is NEVER
                        present in the message, the exception, or the returned
                        object.

Failure-signal shape
--------------------
    This service uses **exceptions** (not a flag field on the return type) so
    the caller (grounding_service, T-SVC-2) can wrap exactly one try/except and
    either persist the scan or fall back to paste-only without inspecting a flag.
    The exception carries a stable ``reason`` code the route layer maps to a
    502/503 response body.

Commit-ownership granularity
-----------------------------
    Per-file attribution (fetching the full contributor list for every file) would
    require O(files) extra API calls per repo — too expensive against the 60-
    req/hr unauthenticated limit and even the 5000-req/hr authenticated limit for
    repos with hundreds of files. This implementation performs a **repo-level**
    ownership check: it fetches the list of contributors for each repo and verifies
    that the target username appears as a contributor. If the user is a contributor
    to the repo, all files in the ``file_list`` are included in the scan; if not,
    the repo is skipped entirely (it may have been a collab repo they barely
    touched). This is documented honestly here and in ``GithubRepo.file_list``.
    Per-file attribution is a follow-on (spec NG-11, spike future-work #1).

    The grounding_service must surface this granularity to the planner so the
    planner never overclaims ("student committed this file") — it should claim
    "student contributed to the repo that contains this file".

IPv4 preference
---------------
    ``prefer_ipv4()`` from ``api.ai.net`` is called at module import so the
    process-wide patch is active before the first GitHub socket is opened
    (spec FR-J2). The function is idempotent so double-calling is safe.

Token security
--------------
    - The token is accepted only via the ``token`` argument or via
      ``os.environ["GITHUB_TOKEN"]``.
    - It is placed directly in the ``Authorization`` header string; it is NEVER
      stored on the returned ``GithubScan``, never logged, and never interpolated
      into error messages.
    - The header value is built right before the request and discarded after.

Rate-limit / retry strategy
----------------------------
    HTTP 403 with ``X-RateLimit-Remaining: 0`` → ``GithubUnavailable`` (reason
    ``"rate_limited"``). HTTP 429 → same. Network/timeout → reason
    ``"network_error"``. No retries beyond the single urllib retry that happens
    naturally on a fresh socket; retrying a 429/403 would only worsen the rate
    limit situation so the service surfaces the error immediately and lets the
    grounding_service fall back to paste-only.

Data caps
---------
    README truncated to README_MAX_BYTES (8 kB) to stay within the planner's
    ~50k-token/interview budget and the ~2.5k-token/exchange context cap
    (spec §18 / FR-B8). The raw scan is stored in ``interview_scan.raw_json``
    (spec §12.2) so the full content is not fetched again for the same session.

External API used
-----------------
    GitHub REST API v3 (public, documented at https://docs.github.com/en/rest).
    No scraping; all data is from the official REST endpoints. The token scope
    needed for private repos is ``repo`` read-only; for public repos no scope is
    needed (unauthenticated). This service only reads public repos. See ADR-0003
    for the decision to prefer GitHub App auth when private repos are added.

Terms compliance
-----------------
    GitHub's Acceptable Use Policies permit automated reads of public data for
    non-commercial tooling. Rate limits are respected. The token is optional and
    is used only to lift the per-hour cap — no write scope is requested or used.
    Forks are explicitly skipped per spec FR-A2/BG §3.2.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from api.ai.net import prefer_ipv4

# Apply IPv4 preference at import time — idempotent, process-wide.
prefer_ipv4()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

GITHUB_API_BASE = "https://api.github.com"
GITHUB_API_VERSION_HEADER = ("X-GitHub-Api-Version", "2022-11-28")

# How many non-fork repos to scan in depth (spec §14, spike learning).
TOP_N_REPOS = 5

# README truncation cap: 8 kB keeps the planner context sane.
README_MAX_BYTES = 8_192

# Timeout for each individual GitHub REST call (seconds).
REQUEST_TIMEOUT_S = 10.0


# ---------------------------------------------------------------------------
# Typed result structures (match the api/ai/schemas Pydantic style)
# ---------------------------------------------------------------------------


@dataclass
class GithubRepo:
    """One scanned non-fork repository that the student contributed to.

    Commit-ownership note: ``file_list`` contains all files discovered in the
    repo's default branch. Inclusion in this list means the student is a
    **repo-level contributor** (appears in the contributors endpoint), NOT that
    they personally committed every listed file. The grounding_service must
    reflect this in the planner dossier (use "contributed to the repo
    containing this file", not "personally committed this file").
    """

    name: str
    full_name: str
    description: str
    language: str | None
    language_stats: dict[str, int]        # lang → bytes, from Languages API
    readme: str                            # truncated to README_MAX_BYTES
    file_list: list[str]                  # top-level + depth-1 paths in repo
    topics: list[str]                     # repo topics (GitHub topics API)
    stars: int
    pushed_at: str                        # ISO 8601 timestamp


@dataclass
class GithubScan:
    """The structured scan result returned by ``scan_github``.

    ``username`` is the resolved GitHub login (lowercased).
    ``repos`` contains up to TOP_N_REPOS non-fork repos the student contributed to.
    ``commit_ownership_granularity`` is a stable string the grounding_service
    can include in the planner dossier to prevent overclaiming.
    """

    username: str
    repos: list[GithubRepo]
    commit_ownership_granularity: str = (
        "repo-level: student appears in the contributors list for each included "
        "repo; per-file attribution was not fetched (too many API calls). "
        "Planner must claim 'contributed to the repo' not 'committed this file'."
    )


# ---------------------------------------------------------------------------
# Typed exception
# ---------------------------------------------------------------------------


class GithubUnavailable(Exception):
    """GitHub data could not be fetched.

    Callers (grounding_service, T-SVC-2) catch this and fall back to
    paste-only, never a silent empty plan (spec FR-A6, E-8).

    Attributes
    ----------
    reason : str
        Stable machine-readable code. One of:
          ``"rate_limited"``   — 403 (rate limit) or 429 from GitHub.
          ``"no_public_repos"``— user exists but has no public non-fork repos.
          ``"user_not_found"`` — 404 on the user endpoint.
          ``"network_error"``  — socket/timeout/DNS failure.
          ``"unexpected_error"``— any other HTTP 4xx/5xx.
    actionable_message : str
        Human-readable, surfaceable to the student. No token content.
    """

    def __init__(
        self,
        actionable_message: str,
        *,
        reason: str,
    ) -> None:
        super().__init__(actionable_message)
        self.reason = reason
        self.actionable_message = actionable_message


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _make_request(
    url: str,
    *,
    token: str | None,
    accept: str = "application/vnd.github+json",
) -> Any:
    """Fetch ``url`` and return the parsed JSON body.

    Raises
    ------
    GithubUnavailable
        On 403 (rate-limit), 429, 404 (user not found), network errors,
        and unexpected HTTP errors. The token is NEVER included in the
        exception message.
    """
    req = urllib.request.Request(url)
    req.add_header("Accept", accept)
    req.add_header(*GITHUB_API_VERSION_HEADER)
    req.add_header("User-Agent", "PlacementOS-grounding/1.0")
    if token:
        # Token placed directly in header; not logged or stored anywhere else.
        req.add_header("Authorization", f"Bearer {token}")

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        status = exc.code
        if status == 404:
            raise GithubUnavailable(
                "GitHub user not found. Check the username or URL and try again.",
                reason="user_not_found",
            ) from exc
        if status == 403:
            # Check if this is a rate-limit 403 (GitHub uses 403 for rate limits
            # when unauthenticated, not 429). The response headers carry
            # X-RateLimit-Remaining: 0.
            remaining = exc.headers.get("X-RateLimit-Remaining", "1")
            if remaining == "0":
                reset_ts = exc.headers.get("X-RateLimit-Reset", "")
                hint = (
                    f" Rate limit resets at Unix timestamp {reset_ts}."
                    if reset_ts
                    else ""
                )
                raise GithubUnavailable(
                    f"GitHub rate limit reached (60 requests/hour for "
                    f"unauthenticated calls).{hint} Add a GITHUB_TOKEN to lift "
                    f"the limit to 5000/hour, or paste your project notes instead.",
                    reason="rate_limited",
                ) from exc
            # Non-rate-limit 403 (permissions, etc.)
            raise GithubUnavailable(
                "GitHub returned a 403 error. The repository may be private or "
                "access may be restricted. Try pasting your project notes instead.",
                reason="unexpected_error",
            ) from exc
        if status == 429:
            raise GithubUnavailable(
                "GitHub rate limit reached (HTTP 429). Add a GITHUB_TOKEN to "
                "lift the limit to 5000/hour, or paste your project notes instead.",
                reason="rate_limited",
            ) from exc
        raise GithubUnavailable(
            f"GitHub returned an unexpected HTTP {status} error. "
            "Try again or paste your project notes instead.",
            reason="unexpected_error",
        ) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise GithubUnavailable(
            "Could not reach GitHub (network error or timeout). "
            "Check your connection, or paste your project notes instead.",
            reason="network_error",
        ) from exc


def _fetch_readme(full_name: str, *, token: str | None) -> str:
    """Fetch and truncate the default-branch README for ``full_name``.

    Uses the standard JSON envelope endpoint (no raw accept header) which
    returns a base64-encoded ``content`` field. This avoids having to handle
    a plain-text response body in ``_make_request`` which always calls
    ``json.loads``.

    Returns an empty string if no README exists (not an error).
    """
    import base64
    url = f"{GITHUB_API_BASE}/repos/{full_name}/readme"
    try:
        data = _make_request(url, token=token)
        # Standard JSON response: { "content": "<base64>", "encoding": "base64", ... }
        if not isinstance(data, dict):
            return ""
        content_b64 = data.get("content", "")
        # GitHub includes newlines in the base64 string — strip them first.
        raw = base64.b64decode(content_b64.replace("\n", "")).decode("utf-8", errors="replace")
    except GithubUnavailable as exc:
        if exc.reason == "user_not_found":
            # 404 on the readme endpoint just means no README.
            return ""
        # Other errors (rate-limit, network) on a README fetch: log and return
        # empty rather than hard-failing the whole scan.
        logger.warning(
            "README fetch failed for %s: %s (reason=%s)",
            full_name,
            exc.actionable_message,
            exc.reason,
        )
        return ""
    # Truncate to cap and add an ellipsis so the planner knows it was cut.
    if len(raw.encode("utf-8")) > README_MAX_BYTES:
        raw = raw.encode("utf-8")[:README_MAX_BYTES].decode("utf-8", errors="ignore")
        raw = raw + "\n… [README truncated]"
    return raw


def _fetch_language_stats(full_name: str, *, token: str | None) -> dict[str, int]:
    """Fetch language breakdown (lang → bytes) for ``full_name``."""
    url = f"{GITHUB_API_BASE}/repos/{full_name}/languages"
    try:
        result = _make_request(url, token=token)
        if isinstance(result, dict):
            return result
        return {}
    except GithubUnavailable as exc:
        logger.warning(
            "Language stats fetch failed for %s: %s",
            full_name,
            exc.actionable_message,
        )
        return {}


def _fetch_file_list(full_name: str, *, token: str | None) -> list[str]:
    """Fetch the top-level + one level of directory paths from the default branch.

    Uses the git trees API with ``recursive=1`` then truncates to a sensible
    list of paths (blobs only, excluding .git internals). Returns at most
    FILE_LIST_MAX paths to stay within context budget.
    """
    FILE_LIST_MAX = 200
    url = f"{GITHUB_API_BASE}/repos/{full_name}/git/trees/HEAD?recursive=1"
    try:
        data = _make_request(url, token=token)
    except GithubUnavailable as exc:
        logger.warning(
            "File list fetch failed for %s: %s",
            full_name,
            exc.actionable_message,
        )
        return []

    if not isinstance(data, dict):
        return []
    tree = data.get("tree", [])
    paths = [
        item["path"]
        for item in tree
        if isinstance(item, dict)
        and item.get("type") == "blob"
        and not item.get("path", "").startswith(".git")
    ]
    return paths[:FILE_LIST_MAX]


def _fetch_topics(full_name: str, *, token: str | None) -> list[str]:
    """Fetch the GitHub Topics list for ``full_name``."""
    url = f"{GITHUB_API_BASE}/repos/{full_name}/topics"
    try:
        data = _make_request(
            url,
            token=token,
            accept="application/vnd.github+json",
        )
        if isinstance(data, dict):
            return data.get("names", [])
        return []
    except GithubUnavailable as exc:
        logger.warning(
            "Topics fetch failed for %s: %s",
            full_name,
            exc.actionable_message,
        )
        return []


def _is_contributor(full_name: str, username: str, *, token: str | None) -> bool:
    """Return True if ``username`` appears in the contributors list for ``full_name``.

    This is the repo-level ownership check (see module docstring for the
    granularity trade-off). Paginates through up to 2 pages (200 entries) which
    covers the vast majority of real-world repos.

    Returns False on any error (conservative: skip the repo rather than include
    a repo the student may not have meaningfully contributed to).
    """
    per_page = 100
    for page in (1, 2):
        url = (
            f"{GITHUB_API_BASE}/repos/{full_name}/contributors"
            f"?per_page={per_page}&page={page}&anon=false"
        )
        try:
            data = _make_request(url, token=token)
        except GithubUnavailable as exc:
            if exc.reason == "user_not_found":
                # 404 on contributors means empty repo — not a contributor.
                return False
            logger.warning(
                "Contributors check failed for %s: %s",
                full_name,
                exc.actionable_message,
            )
            return False

        if not isinstance(data, list):
            return False
        for contributor in data:
            if isinstance(contributor, dict):
                login = contributor.get("login", "")
                if login.lower() == username.lower():
                    return True
        if len(data) < per_page:
            # Last page reached — user not found.
            break
    return False


def _resolve_username(username_or_url: str) -> str:
    """Extract a GitHub login from a username, profile URL, or repo URL.

    Accepts:
      - ``"torvalds"``
      - ``"https://github.com/torvalds"``
      - ``"https://github.com/torvalds/linux"``
      - ``"github.com/torvalds"``

    Returns the extracted login (original case; GitHub usernames are
    case-insensitive but we preserve the input case for display).
    Raises ValueError for strings that cannot be parsed.
    """
    s = username_or_url.strip()
    # Strip protocol prefix.
    for prefix in ("https://", "http://"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
            break
    # Strip github.com prefix.
    if s.lower().startswith("github.com/"):
        s = s[len("github.com/"):]
    # Now s is "username" or "username/repo" or "username/repo/...".
    parts = s.split("/")
    username = parts[0].strip()
    if not username:
        raise ValueError(f"Could not extract a GitHub username from: {username_or_url!r}")
    return username


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def scan_github(
    username_or_url: str,
    *,
    token: str | None = None,
) -> GithubScan:
    """Scan the student's GitHub profile and return a structured grounding scan.

    Parameters
    ----------
    username_or_url:
        A GitHub username (``"torvalds"``) or a GitHub profile/repo URL
        (``"https://github.com/torvalds"`` or
        ``"https://github.com/torvalds/linux"``).
    token:
        Optional server-side GitHub personal-access token. When ``None``,
        the function falls back to ``os.environ.get("GITHUB_TOKEN")``.
        The token is NEVER stored on the returned object, logged, or included
        in any error message.

    Returns
    -------
    GithubScan
        Up to TOP_N_REPOS (5) non-fork repos the student contributed to,
        each with description, language stats, truncated README, and file list.

    Raises
    ------
    GithubUnavailable
        On rate-limit, network error, user not found, or no public non-fork
        repos the student contributed to. Always carries an ``actionable_message``
        the route layer can surface directly to the student. The grounding_service
        must catch this and fall back to paste-only (spec FR-A6, E-8).

    Notes
    -----
    - Forks are skipped (spec FR-A2 / BG §3.2).
    - Only public repos are accessed (this service never requests private scopes).
    - IPv4 preference is active (spec FR-J2) via the module-level ``prefer_ipv4()``
      call; ``api.ai.net.prefer_ipv4`` is idempotent.
    - Token security: the token arg takes precedence over the env var; the
      resolved token value is not stored on ``GithubScan`` and not logged.
    """
    # Resolve the token: arg > env. Never log or propagate the value.
    _token: str | None = token or os.environ.get("GITHUB_TOKEN") or None

    # Resolve username from whatever the student typed.
    try:
        username = _resolve_username(username_or_url)
    except ValueError as exc:
        raise GithubUnavailable(
            f"Could not understand the GitHub URL or username: {username_or_url!r}. "
            "Please enter a plain username (e.g. 'torvalds') or a full GitHub URL.",
            reason="unexpected_error",
        ) from exc

    # Fetch public repos list, sorted by recently pushed (GitHub default for
    # ?type=owner&sort=pushed). We over-fetch (up to 3*TOP_N) to have enough
    # non-fork candidates after filtering.
    over_fetch = TOP_N_REPOS * 3
    repos_url = (
        f"{GITHUB_API_BASE}/users/{username}/repos"
        f"?type=owner&sort=pushed&per_page={over_fetch}"
    )
    raw_repos: list[dict[str, Any]] = _make_request(repos_url, token=_token)

    if not isinstance(raw_repos, list):
        raise GithubUnavailable(
            "Unexpected response from GitHub while fetching repositories. "
            "Try again or paste your project notes instead.",
            reason="unexpected_error",
        )

    # Filter: non-fork only (spec FR-A2 / BG §3.2).
    candidate_repos = [r for r in raw_repos if not r.get("fork", True)]

    if not candidate_repos:
        raise GithubUnavailable(
            f"No public non-fork repositories found for GitHub user '{username}'. "
            "Either there are no public repos, all repos are forks, or the username "
            "is incorrect. You can paste your project notes instead.",
            reason="no_public_repos",
        )

    # For each candidate, check contributor membership and fetch enrichment data.
    # Stop once we have TOP_N_REPOS confirmed contributor repos.
    scanned_repos: list[GithubRepo] = []

    for raw in candidate_repos:
        if len(scanned_repos) >= TOP_N_REPOS:
            break

        full_name: str = raw.get("full_name", "")
        if not full_name:
            continue

        # Repo-level ownership check (see module docstring for granularity note).
        if not _is_contributor(full_name, username, token=_token):
            logger.debug(
                "Skipping %s — %s is not in the contributors list.",
                full_name,
                username,
            )
            continue

        # Fetch enrichment data. Each helper degrades gracefully on failure.
        lang_stats = _fetch_language_stats(full_name, token=_token)
        readme = _fetch_readme(full_name, token=_token)
        file_list = _fetch_file_list(full_name, token=_token)
        topics = _fetch_topics(full_name, token=_token)

        scanned_repos.append(
            GithubRepo(
                name=raw.get("name", ""),
                full_name=full_name,
                description=raw.get("description") or "",
                language=raw.get("language"),
                language_stats=lang_stats,
                readme=readme,
                file_list=file_list,
                topics=topics,
                stars=raw.get("stargazers_count", 0),
                pushed_at=raw.get("pushed_at", ""),
            )
        )

    if not scanned_repos:
        raise GithubUnavailable(
            f"GitHub user '{username}' has public non-fork repositories, but "
            f"none of them list '{username}' as a contributor. This can happen "
            "if all repos were created by an org and the student is an outside "
            "collaborator without commit history. Try pasting your project notes instead.",
            reason="no_public_repos",
        )

    return GithubScan(username=username, repos=scanned_repos)
