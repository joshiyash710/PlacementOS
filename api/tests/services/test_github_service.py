"""Unit tests for github_service (T-INT-1, spec §14, FR-A2/A6/A7/J2).

All tests are OFFLINE — no real network calls. GitHub HTTP is replaced with
``unittest.mock.patch`` on ``urllib.request.urlopen`` or on the internal
``_make_request`` helper, following the same fakes-and-patch pattern used in
``api/tests/ai/``.

Coverage targets
----------------
- Forks are excluded from the scan (FR-A2 / BG §3.2).
- Rate-limit (HTTP 403 w/ X-RateLimit-Remaining: 0, and HTTP 429) →
  ``GithubUnavailable`` with reason ``"rate_limited"`` and an actionable message.
- Token NOT present in the returned ``GithubScan`` object or in any exception
  message (FR-A7 / Constitution §11.2).
- Happy path → structured ``GithubScan`` with correct descriptions, language
  stats, truncated README, file list.
- Username / URL resolution (various input shapes).
- User-not-found (HTTP 404) → ``GithubUnavailable`` with reason ``"user_not_found"``.
- No public non-fork repos → ``GithubUnavailable`` with reason ``"no_public_repos"``.
- Network error → ``GithubUnavailable`` with reason ``"network_error"``.
- README truncation at README_MAX_BYTES.
- Contributor check: a repo where the student is NOT in the contributor list is
  skipped; a repo where they ARE is included.
"""

from __future__ import annotations

import json
import logging
import unittest
import urllib.error
from http.client import HTTPMessage
from io import BytesIO
from types import SimpleNamespace
from typing import Any
from unittest import mock

from api.services.github_service import (
    GithubScan,
    GithubUnavailable,
    README_MAX_BYTES,
    _resolve_username,
    scan_github,
)


# ---------------------------------------------------------------------------
# Helpers — fake HTTP responses
# ---------------------------------------------------------------------------


def _ok_response(body: Any) -> mock.MagicMock:
    """Return a mock context-manager that yields a 200 response with JSON body."""
    encoded = json.dumps(body).encode("utf-8")
    resp = mock.MagicMock()
    resp.read.return_value = encoded
    resp.__enter__ = lambda s: resp
    resp.__exit__ = mock.MagicMock(return_value=False)
    return resp


def _readme_response(body: str) -> mock.MagicMock:
    """Return a mock context-manager for a README endpoint (JSON envelope with base64 content).

    The GitHub readme endpoint returns a JSON object with a base64-encoded
    ``content`` field. The service uses _make_request which always json.loads,
    so we must return the JSON envelope shape here.
    """
    import base64 as _b64
    encoded_content = _b64.b64encode(body.encode("utf-8")).decode("ascii")
    return _ok_response({"content": encoded_content, "encoding": "base64", "name": "README.md"})


def _http_error(status: int, headers: dict[str, str] | None = None) -> urllib.error.HTTPError:
    """Construct a urllib.error.HTTPError with the given status and optional headers."""
    hdrs = HTTPMessage()
    for k, v in (headers or {}).items():
        hdrs[k] = v
    return urllib.error.HTTPError(
        url="https://api.github.com/fake",
        code=status,
        msg="error",
        hdrs=hdrs,  # type: ignore[arg-type]
        fp=BytesIO(b""),
    )


# ---------------------------------------------------------------------------
# Minimal fake repo dicts
# ---------------------------------------------------------------------------

FAKE_REPO_A = {
    "name": "my-rag-project",
    "full_name": "alice/my-rag-project",
    "description": "A RAG-based Q&A system using FAISS and LangChain.",
    "language": "Python",
    "fork": False,
    "stargazers_count": 42,
    "pushed_at": "2026-11-01T10:00:00Z",
}

FAKE_REPO_B = {
    "name": "some-fork",
    "full_name": "alice/some-fork",
    "description": "A fork of somebody else's work.",
    "language": "JavaScript",
    "fork": True,
    "stargazers_count": 0,
    "pushed_at": "2026-10-01T10:00:00Z",
}

FAKE_REPO_C = {
    "name": "portfolio-site",
    "full_name": "alice/portfolio-site",
    "description": "My personal portfolio website.",
    "language": "TypeScript",
    "fork": False,
    "stargazers_count": 5,
    "pushed_at": "2026-09-01T10:00:00Z",
}

FAKE_CONTRIBUTORS_ALICE = [{"login": "alice", "contributions": 50}]
FAKE_CONTRIBUTORS_OTHER = [{"login": "bob", "contributions": 20}]

FAKE_LANGUAGE_STATS = {"Python": 45000, "Shell": 1200}
FAKE_LANGUAGE_STATS_TS = {"TypeScript": 30000, "CSS": 5000}
FAKE_README_SHORT = "# My RAG Project\n\nThis project uses FAISS and LangChain."
FAKE_FILE_TREE = {
    "tree": [
        {"path": "src/rag.py", "type": "blob"},
        {"path": "src/index.py", "type": "blob"},
        {"path": "README.md", "type": "blob"},
        {"path": "tests/", "type": "tree"},  # should be excluded (not a blob)
    ]
}
FAKE_TOPICS = {"names": ["rag", "faiss", "langchain"]}
FAKE_TOPICS_SITE = {"names": ["portfolio"]}


# ---------------------------------------------------------------------------
# Tests: username / URL resolution
# ---------------------------------------------------------------------------


class TestResolveUsername(unittest.TestCase):
    def test_plain_username(self):
        self.assertEqual(_resolve_username("alice"), "alice")

    def test_profile_url_https(self):
        self.assertEqual(_resolve_username("https://github.com/alice"), "alice")

    def test_repo_url_https(self):
        self.assertEqual(_resolve_username("https://github.com/alice/my-rag-project"), "alice")

    def test_repo_url_no_protocol(self):
        self.assertEqual(_resolve_username("github.com/alice/repo"), "alice")

    def test_trailing_slash_stripped(self):
        # "alice/" splits to ["alice", ""] — parts[0] is "alice".
        self.assertEqual(_resolve_username("alice/"), "alice")

    def test_empty_raises_github_unavailable(self):
        with self.assertRaises(GithubUnavailable) as ctx:
            scan_github("", token="fake-token")
        self.assertEqual(ctx.exception.reason, "unexpected_error")


# ---------------------------------------------------------------------------
# Tests: fork exclusion
# ---------------------------------------------------------------------------


class TestForkExclusion(unittest.TestCase):
    """FR-A2: forks are NEVER included in the scan."""

    def test_fork_repos_excluded(self):
        """REPO_B is a fork and must be absent from the scan even if contributor."""
        # Only two repos returned: a non-fork (A) and a fork (B).
        # We mock enough endpoints for a single successful scan of repo A.
        urlopen_calls: list[str] = []

        def fake_urlopen(req, timeout=None):
            url: str = req.full_url
            urlopen_calls.append(url)

            if "/users/alice/repos" in url:
                return _ok_response([FAKE_REPO_A, FAKE_REPO_B])
            if "alice/my-rag-project/contributors" in url:
                return _ok_response(FAKE_CONTRIBUTORS_ALICE)
            if "alice/my-rag-project/languages" in url:
                return _ok_response(FAKE_LANGUAGE_STATS)
            if "alice/my-rag-project/readme" in url:
                return _readme_response(FAKE_README_SHORT)
            if "alice/my-rag-project/git/trees" in url:
                return _ok_response(FAKE_FILE_TREE)
            if "alice/my-rag-project/topics" in url:
                return _ok_response(FAKE_TOPICS)
            # Fork repo endpoints should NEVER be called.
            if "alice/some-fork" in url:
                self.fail(f"Fork repo endpoint was called: {url}")
            return _ok_response([])

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            scan = scan_github("alice", token="fake-token")

        self.assertEqual(len(scan.repos), 1)
        self.assertEqual(scan.repos[0].name, "my-rag-project")
        # Verify fork was not fetched at all.
        for called_url in urlopen_calls:
            self.assertNotIn("some-fork", called_url, f"Fork endpoint was fetched: {called_url}")


# ---------------------------------------------------------------------------
# Tests: rate-limit and 429 → GithubUnavailable
# ---------------------------------------------------------------------------


class TestRateLimit(unittest.TestCase):
    """Rate-limit (403 w/ X-RateLimit-Remaining: 0 and 429) → GithubUnavailable."""

    def test_403_rate_limit_header_raises(self):
        """HTTP 403 with X-RateLimit-Remaining: 0 raises with reason 'rate_limited'."""
        err = _http_error(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1735000000"})
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        exc = ctx.exception
        self.assertEqual(exc.reason, "rate_limited")
        self.assertIn("rate limit", exc.actionable_message.lower())
        # Reset timestamp hint should appear.
        self.assertIn("1735000000", exc.actionable_message)

    def test_429_raises(self):
        """HTTP 429 raises GithubUnavailable with reason 'rate_limited'."""
        err = _http_error(429)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        exc = ctx.exception
        self.assertEqual(exc.reason, "rate_limited")
        self.assertIn("rate limit", exc.actionable_message.lower())

    def test_actionable_message_suggests_token_or_paste(self):
        """The actionable message must suggest adding a token or pasting notes."""
        err = _http_error(403, {"X-RateLimit-Remaining": "0"})
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        msg = ctx.exception.actionable_message.lower()
        # At least one of these remediation suggestions must be present.
        has_token_hint = "github_token" in msg or "token" in msg
        has_paste_hint = "paste" in msg
        self.assertTrue(
            has_token_hint or has_paste_hint,
            f"Actionable message missing remediation hint: {ctx.exception.actionable_message!r}",
        )


# ---------------------------------------------------------------------------
# Tests: token NOT present in returned object or in exception messages
# ---------------------------------------------------------------------------


class TestTokenSecurity(unittest.TestCase):
    """FR-A7, Constitution §11.2: token NEVER in the returned scan or errors."""

    _FAKE_TOKEN = "ghp_supersecrettoken1234567890abcdef"

    def _full_scan_urlopen(self, req, timeout=None):
        """Side-effect that returns a successful single-repo scan."""
        url: str = req.full_url
        if "/users/alice/repos" in url:
            return _ok_response([FAKE_REPO_A])
        if "alice/my-rag-project/contributors" in url:
            return _ok_response(FAKE_CONTRIBUTORS_ALICE)
        if "alice/my-rag-project/languages" in url:
            return _ok_response(FAKE_LANGUAGE_STATS)
        if "alice/my-rag-project/readme" in url:
            return _readme_response(FAKE_README_SHORT)
        if "alice/my-rag-project/git/trees" in url:
            return _ok_response(FAKE_FILE_TREE)
        if "alice/my-rag-project/topics" in url:
            return _ok_response(FAKE_TOPICS)
        return _ok_response([])

    def test_token_not_in_returned_scan_object(self):
        """The token must not appear anywhere in the serialised GithubScan."""
        with mock.patch("urllib.request.urlopen", side_effect=self._full_scan_urlopen):
            scan = scan_github("alice", token=self._FAKE_TOKEN)

        # Serialise the entire scan to a string and check for the token.
        import dataclasses
        scan_str = repr(dataclasses.asdict(scan))
        self.assertNotIn(
            self._FAKE_TOKEN,
            scan_str,
            "Token leaked into the GithubScan repr/dict.",
        )

    def test_token_not_in_rate_limit_exception(self):
        """Token must NOT appear in GithubUnavailable message on rate-limit."""
        err = _http_error(403, {"X-RateLimit-Remaining": "0"})
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=self._FAKE_TOKEN)

        exc = ctx.exception
        self.assertNotIn(self._FAKE_TOKEN, exc.actionable_message)
        self.assertNotIn(self._FAKE_TOKEN, str(exc))

    def test_token_not_in_network_error_exception(self):
        """Token must NOT appear in GithubUnavailable message on network error."""
        import urllib.error
        with mock.patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("connection refused"),
        ):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=self._FAKE_TOKEN)

        exc = ctx.exception
        self.assertNotIn(self._FAKE_TOKEN, exc.actionable_message)
        self.assertNotIn(self._FAKE_TOKEN, str(exc))

    def test_token_not_logged(self):
        """The token must not appear in any log record emitted during the scan."""
        log_records: list[str] = []

        class CapturingHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                log_records.append(self.format(record))

        handler = CapturingHandler()
        svc_logger = logging.getLogger("api.services.github_service")
        svc_logger.addHandler(handler)
        old_level = svc_logger.level
        svc_logger.setLevel(logging.DEBUG)
        try:
            with mock.patch("urllib.request.urlopen", side_effect=self._full_scan_urlopen):
                scan_github("alice", token=self._FAKE_TOKEN)
        finally:
            svc_logger.removeHandler(handler)
            svc_logger.setLevel(old_level)

        combined = "\n".join(log_records)
        self.assertNotIn(
            self._FAKE_TOKEN,
            combined,
            "Token appeared in log records during a successful scan.",
        )


# ---------------------------------------------------------------------------
# Tests: happy path
# ---------------------------------------------------------------------------


class TestHappyPath(unittest.TestCase):
    """Happy-path scan: descriptions, language stats, README, file list all present."""

    def _urlopen_two_repos(self, req, timeout=None):
        url: str = req.full_url
        if "/users/alice/repos" in url:
            return _ok_response([FAKE_REPO_A, FAKE_REPO_C])

        # Repo A (my-rag-project) enrichment.
        if "alice/my-rag-project/contributors" in url:
            return _ok_response(FAKE_CONTRIBUTORS_ALICE)
        if "alice/my-rag-project/languages" in url:
            return _ok_response(FAKE_LANGUAGE_STATS)
        if "alice/my-rag-project/readme" in url:
            return _readme_response(FAKE_README_SHORT)
        if "alice/my-rag-project/git/trees" in url:
            return _ok_response(FAKE_FILE_TREE)
        if "alice/my-rag-project/topics" in url:
            return _ok_response(FAKE_TOPICS)

        # Repo C (portfolio-site) enrichment.
        if "alice/portfolio-site/contributors" in url:
            return _ok_response(FAKE_CONTRIBUTORS_ALICE)
        if "alice/portfolio-site/languages" in url:
            return _ok_response(FAKE_LANGUAGE_STATS_TS)
        if "alice/portfolio-site/readme" in url:
            return _readme_response("# Portfolio Site\n\nMy personal site.")
        if "alice/portfolio-site/git/trees" in url:
            return _ok_response({"tree": [{"path": "index.html", "type": "blob"}]})
        if "alice/portfolio-site/topics" in url:
            return _ok_response(FAKE_TOPICS_SITE)

        return _ok_response([])

    def test_happy_path_returns_github_scan(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        self.assertIsInstance(scan, GithubScan)
        self.assertEqual(scan.username, "alice")
        self.assertEqual(len(scan.repos), 2)

    def test_happy_path_first_repo_description(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        repo_a = scan.repos[0]
        self.assertEqual(repo_a.name, "my-rag-project")
        self.assertEqual(repo_a.description, FAKE_REPO_A["description"])

    def test_happy_path_language_stats_present(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        repo_a = scan.repos[0]
        self.assertEqual(repo_a.language_stats, FAKE_LANGUAGE_STATS)
        self.assertEqual(repo_a.language, "Python")

    def test_happy_path_readme_present(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        repo_a = scan.repos[0]
        self.assertIn("RAG Project", repo_a.readme)
        self.assertIn("FAISS", repo_a.readme)

    def test_happy_path_file_list_contains_blobs_only(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        repo_a = scan.repos[0]
        # Tree entries include one "tree" type (tests/) that must be excluded.
        self.assertIn("src/rag.py", repo_a.file_list)
        self.assertIn("src/index.py", repo_a.file_list)
        self.assertIn("README.md", repo_a.file_list)
        self.assertNotIn("tests/", repo_a.file_list)

    def test_happy_path_topics_present(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        repo_a = scan.repos[0]
        self.assertEqual(repo_a.topics, ["rag", "faiss", "langchain"])

    def test_happy_path_stars_and_pushed_at(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        repo_a = scan.repos[0]
        self.assertEqual(repo_a.stars, 42)
        self.assertEqual(repo_a.pushed_at, "2026-11-01T10:00:00Z")

    def test_commit_ownership_granularity_field_present(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._urlopen_two_repos):
            scan = scan_github("alice", token="fake-token")

        self.assertTrue(scan.commit_ownership_granularity)
        # Must say "repo-level" so the grounding_service knows the limitation.
        self.assertIn("repo-level", scan.commit_ownership_granularity)


# ---------------------------------------------------------------------------
# Tests: README truncation
# ---------------------------------------------------------------------------


class TestReadmeTruncation(unittest.TestCase):
    def test_readme_truncated_at_max_bytes(self):
        """README larger than README_MAX_BYTES must be truncated with an ellipsis."""
        big_readme = "A" * (README_MAX_BYTES + 500)

        def urlopen(req, timeout=None):
            url: str = req.full_url
            if "/users/alice/repos" in url:
                return _ok_response([FAKE_REPO_A])
            if "alice/my-rag-project/contributors" in url:
                return _ok_response(FAKE_CONTRIBUTORS_ALICE)
            if "alice/my-rag-project/languages" in url:
                return _ok_response(FAKE_LANGUAGE_STATS)
            if "alice/my-rag-project/readme" in url:
                return _readme_response(big_readme)
            if "alice/my-rag-project/git/trees" in url:
                return _ok_response(FAKE_FILE_TREE)
            if "alice/my-rag-project/topics" in url:
                return _ok_response(FAKE_TOPICS)
            return _ok_response([])

        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            scan = scan_github("alice", token="fake-token")

        readme = scan.repos[0].readme
        # Must be shorter than the original.
        self.assertLess(len(readme.encode("utf-8")), len(big_readme.encode("utf-8")))
        # Must contain the truncation indicator.
        self.assertIn("truncated", readme.lower())


# ---------------------------------------------------------------------------
# Tests: contributor check — repo not contributed to is skipped
# ---------------------------------------------------------------------------


class TestContributorCheck(unittest.TestCase):
    def test_repo_not_contributed_to_is_skipped(self):
        """A repo where the student is NOT a contributor must be excluded."""

        def urlopen(req, timeout=None):
            url: str = req.full_url
            if "/users/alice/repos" in url:
                return _ok_response([FAKE_REPO_A, FAKE_REPO_C])
            # Repo A: alice is NOT in the contributors list.
            if "alice/my-rag-project/contributors" in url:
                return _ok_response(FAKE_CONTRIBUTORS_OTHER)  # only "bob"
            # Repo C: alice IS in the contributors list.
            if "alice/portfolio-site/contributors" in url:
                return _ok_response(FAKE_CONTRIBUTORS_ALICE)
            if "alice/portfolio-site/languages" in url:
                return _ok_response(FAKE_LANGUAGE_STATS_TS)
            if "alice/portfolio-site/readme" in url:
                return _readme_response("# Portfolio")
            if "alice/portfolio-site/git/trees" in url:
                return _ok_response({"tree": [{"path": "index.html", "type": "blob"}]})
            if "alice/portfolio-site/topics" in url:
                return _ok_response(FAKE_TOPICS_SITE)
            return _ok_response([])

        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            scan = scan_github("alice", token="fake-token")

        # Only portfolio-site (C) should be included; my-rag-project (A) is excluded.
        self.assertEqual(len(scan.repos), 1)
        self.assertEqual(scan.repos[0].name, "portfolio-site")

    def test_no_contributed_repos_raises(self):
        """If the student is not a contributor to ANY non-fork repo, raise GithubUnavailable."""

        def urlopen(req, timeout=None):
            url: str = req.full_url
            if "/users/alice/repos" in url:
                return _ok_response([FAKE_REPO_A])
            if "alice/my-rag-project/contributors" in url:
                return _ok_response(FAKE_CONTRIBUTORS_OTHER)  # only "bob"
            return _ok_response([])

        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token="fake-token")

        self.assertEqual(ctx.exception.reason, "no_public_repos")


# ---------------------------------------------------------------------------
# Tests: other error conditions
# ---------------------------------------------------------------------------


class TestErrorConditions(unittest.TestCase):
    def test_user_not_found_404(self):
        """HTTP 404 on the users endpoint raises GithubUnavailable(reason='user_not_found')."""
        err = _http_error(404)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("doesnotexist", token=None)

        self.assertEqual(ctx.exception.reason, "user_not_found")
        self.assertIn("not found", ctx.exception.actionable_message.lower())

    def test_network_error_raises(self):
        """URLError (DNS/socket failure) → GithubUnavailable(reason='network_error')."""
        import urllib.error
        with mock.patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("name or service not known"),
        ):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        self.assertEqual(ctx.exception.reason, "network_error")
        self.assertIn("network", ctx.exception.actionable_message.lower())

    def test_no_public_repos_raises(self):
        """An empty repos list raises GithubUnavailable(reason='no_public_repos')."""
        with mock.patch("urllib.request.urlopen", return_value=_ok_response([])):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        self.assertEqual(ctx.exception.reason, "no_public_repos")

    def test_all_fork_repos_raises(self):
        """If all repos are forks, raises GithubUnavailable(reason='no_public_repos')."""
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_ok_response([FAKE_REPO_B]),
        ):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        self.assertEqual(ctx.exception.reason, "no_public_repos")

    def test_non_rate_limit_403_raises_unexpected(self):
        """HTTP 403 without the rate-limit header → 'unexpected_error' (not 'rate_limited')."""
        # No X-RateLimit-Remaining header → remaining defaults to "1" (not "0").
        err = _http_error(403)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(GithubUnavailable) as ctx:
                scan_github("alice", token=None)

        self.assertEqual(ctx.exception.reason, "unexpected_error")

    def test_github_unavailable_has_actionable_message(self):
        """Every GithubUnavailable must have a non-empty actionable_message."""
        import urllib.error
        for exc_to_raise in [
            _http_error(403, {"X-RateLimit-Remaining": "0"}),
            _http_error(429),
            _http_error(404),
            urllib.error.URLError("timeout"),
        ]:
            with self.subTest(exc=exc_to_raise):
                with mock.patch("urllib.request.urlopen", side_effect=exc_to_raise):
                    try:
                        scan_github("alice", token=None)
                    except GithubUnavailable as caught:
                        self.assertTrue(
                            caught.actionable_message,
                            "GithubUnavailable.actionable_message must not be empty.",
                        )

    def test_top_n_repos_capped(self):
        """The scan includes at most TOP_N_REPOS (5) repos."""
        from api.services.github_service import TOP_N_REPOS

        # Create 10 non-fork repos.
        many_repos = [
            {
                "name": f"repo-{i}",
                "full_name": f"alice/repo-{i}",
                "description": f"Repo {i}",
                "language": "Python",
                "fork": False,
                "stargazers_count": i,
                "pushed_at": f"2026-{i:02d}-01T00:00:00Z" if i <= 12 else "2026-01-01T00:00:00Z",
            }
            for i in range(1, 11)
        ]

        def urlopen(req, timeout=None):
            url: str = req.full_url
            if "/users/alice/repos" in url:
                return _ok_response(many_repos)
            if "/contributors" in url:
                return _ok_response(FAKE_CONTRIBUTORS_ALICE)
            if "/languages" in url:
                return _ok_response(FAKE_LANGUAGE_STATS)
            if "/readme" in url:
                return _readme_response("# Readme")
            if "/git/trees" in url:
                return _ok_response({"tree": [{"path": "main.py", "type": "blob"}]})
            if "/topics" in url:
                return _ok_response({"names": []})
            return _ok_response([])

        with mock.patch("urllib.request.urlopen", side_effect=urlopen):
            scan = scan_github("alice", token="fake-token")

        self.assertLessEqual(len(scan.repos), TOP_N_REPOS)


if __name__ == "__main__":
    unittest.main()
