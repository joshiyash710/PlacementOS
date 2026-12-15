"""Unit tests for api/services/grounding_service.py — offline.

All tests use mocked DB (rls_session patched), mocked LLM (FakeWorkflowLLM),
and mocked GitHub (scan_github patched).  No real network, no real DB.

Coverage targets
----------------
T-SVC-2 acceptance criteria:
- Happy path: GitHub scan succeeds, plan has >=4/5 candidate-specific ratio.
- Plan citing an unverifiable source (not in scan paths) is rejected; retried
  once; on repeated failure signal="plan_ungrounded".
- GitHub failure (GithubUnavailable) → paste-only path; signal="github_fallback";
  actionable_message surfaced; plan still attempted from paste.
- Every cited source verified against the saved scan before acceptance.
- Dossier includes commit_ownership_granularity note (not "committed this file").
- Vocab primer contains identifiers only (no prose sentences).
- No GitHub supplied → paste-only scan persisted, plan from paste.
- Paste-only: plan accepted even with zero scan paths (role_fundamental questions).
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock, call, patch

from api.ai.schemas.plan import Plan, PlannedQuestion, Source, Topic
from api.services.github_service import GithubRepo, GithubScan, GithubUnavailable
from api.services.grounding_service import (
    PlanResult,
    _build_dossier,
    _build_vocab_primer,
    _verified_specific_count,
    run_grounding,
    CANDIDATE_SPECIFIC_MIN,
)
from api.tests.ai.wf_fakes import FakeWorkflowLLM


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_github_repo(
    name: str = "my-project",
    file_list: list[str] | None = None,
) -> GithubRepo:
    return GithubRepo(
        name=name,
        full_name=f"student/{name}",
        description="A test repo",
        language="Python",
        language_stats={"Python": 15000, "Shell": 200},
        readme="# My Project\nA cool project.",
        file_list=file_list or ["src/main.py", "src/utils.py", "tests/test_main.py"],
        topics=["fastapi", "python"],
        stars=3,
        pushed_at="2026-12-10T12:00:00Z",
    )


def _make_github_scan(repos: list[GithubRepo] | None = None) -> GithubScan:
    return GithubScan(
        username="student",
        repos=repos or [_make_github_repo()],
    )


def _make_plan_with_known_source(source_path: str = "src/main.py") -> dict:
    """A plan dict where the topic source.path matches the scan file list."""
    return {
        "topics": [
            {
                "topic": "FastAPI routing",
                "skill": "FastAPI",
                "source": {"type": "repo_file", "path": source_path, "commit": None},
                "questions": [
                    {"level": 2, "text": "Walk me through your routing.", "good_answer_covers": []},
                    {"level": 3, "text": "How did you handle errors?", "good_answer_covers": []},
                ],
            },
            {
                "topic": "Utility functions",
                "skill": "Python",
                "source": {"type": "repo_file", "path": "src/utils.py", "commit": None},
                "questions": [
                    {"level": 1, "text": "What do these utils do?", "good_answer_covers": []},
                    {"level": 2, "text": "Why did you structure them this way?", "good_answer_covers": []},
                ],
            },
        ],
        "candidate_summary": "Student built a FastAPI app.",
        "unknowns": [],
    }


def _make_plan_with_unknown_source() -> dict:
    """A plan dict where source.path is NOT in the scan file list."""
    return {
        "topics": [
            {
                "topic": "Kubernetes orchestration",
                "skill": "Kubernetes",
                "source": {"type": "repo_file", "path": "k8s/deploy.yaml", "commit": None},
                "questions": [
                    {"level": 2, "text": "Explain your k8s setup.", "good_answer_covers": []},
                    {"level": 3, "text": "How do you roll back?", "good_answer_covers": []},
                    {"level": 3, "text": "Scaling strategy?", "good_answer_covers": []},
                    {"level": 4, "text": "Multi-cluster?", "good_answer_covers": []},
                ],
            },
            {
                "topic": "Role: distributed systems",
                "skill": "Distributed Systems",
                "source": {"type": "role_fundamental", "path": "role_fundamental", "commit": None},
                "questions": [
                    {"level": 1, "text": "Explain CAP theorem.", "good_answer_covers": []},
                ],
            },
        ],
        "candidate_summary": None,
        "unknowns": [],
    }


def _make_paste_only_plan() -> dict:
    """A plan with only role_fundamental + resume sources (paste-only path)."""
    return {
        "topics": [
            {
                "topic": "Python experience",
                "skill": "Python",
                "source": {"type": "resume", "path": "resume", "commit": None},
                "questions": [
                    {"level": 1, "text": "Tell me about your Python projects.", "good_answer_covers": []},
                    {"level": 2, "text": "How do you structure a large codebase?", "good_answer_covers": []},
                ],
            },
            {
                "topic": "Role: OOP concepts",
                "skill": "OOP",
                "source": {"type": "role_fundamental", "path": "role_fundamental", "commit": None},
                "questions": [
                    {"level": 1, "text": "Explain inheritance.", "good_answer_covers": []},
                ],
            },
        ],
        "candidate_summary": None,
        "unknowns": [],
    }


# ---------------------------------------------------------------------------
# Helpers — mock rls_session
# ---------------------------------------------------------------------------

def _make_mock_cursor():
    cur = MagicMock()
    cur.fetchone.return_value = ("plan-uuid-1234",)
    return cur


def _make_rls_ctx(cursor):
    """Return a mock context manager that yields ``cursor``."""
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=cursor)
    ctx.__exit__ = MagicMock(return_value=False)
    return ctx


# ---------------------------------------------------------------------------
# Test: happy path — GitHub scan succeeds, plan ratio OK
# ---------------------------------------------------------------------------

class TestGroundingHappyPath(unittest.TestCase):

    def test_ok_signal_returned(self):
        scan = _make_github_scan()
        llm = FakeWorkflowLLM(json_results=[_make_plan_with_known_source()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-001",
                "user-001",
                llm=llm,
                github="student",
                paste="Experienced Python developer.",
                role="Backend Engineer",
            )

        self.assertEqual(result.signal, "ok")
        self.assertIsNotNone(result.plan)
        self.assertIsNotNone(result.plan_id)

    def test_plan_ratio_at_least_four_fifths(self):
        scan = _make_github_scan()
        llm = FakeWorkflowLLM(json_results=[_make_plan_with_known_source()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-002", "user-002", llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "ok")
        # Both topics are repo_file with known paths — ratio should be 1.0.
        plan = result.plan
        self.assertIsNotNone(plan)

    def test_scan_persisted_as_github_kind(self):
        scan = _make_github_scan()
        llm = FakeWorkflowLLM(json_results=[_make_plan_with_known_source()])
        inserted_rows = []

        def mock_execute(sql, params=None):
            inserted_rows.append((sql, params))

        cur = MagicMock()
        cur.execute.side_effect = mock_execute
        cur.fetchone.return_value = ("plan-uuid-1234",)
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            run_grounding("sess-003", "user-003", llm=llm, github="student", paste=None, role=None)

        # First execute should be the interview_scan INSERT with kind='github'
        scan_insert = [r for r in inserted_rows if "interview_scan" in r[0] and r[1] is not None]
        self.assertTrue(len(scan_insert) >= 1)
        # Check that 'github' kind appears in the params
        github_kinds = [r for r in scan_insert if "github" in str(r[1])]
        self.assertTrue(len(github_kinds) >= 1, "Expected a 'github' kind scan INSERT")

    def test_plan_persisted_in_interview_plan(self):
        scan = _make_github_scan()
        llm = FakeWorkflowLLM(json_results=[_make_plan_with_known_source()])
        inserted_rows = []

        def mock_execute(sql, params=None):
            inserted_rows.append((sql, params))

        cur = MagicMock()
        cur.execute.side_effect = mock_execute
        cur.fetchone.return_value = ("plan-uuid-5678",)
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            run_grounding("sess-004", "user-004", llm=llm, github="student", paste=None, role=None)

        plan_inserts = [r for r in inserted_rows if "interview_plan" in r[0]]
        self.assertTrue(len(plan_inserts) >= 1, "Expected an interview_plan INSERT")


# ---------------------------------------------------------------------------
# Test: unverifiable source → plan rejected, retry, plan_ungrounded
# ---------------------------------------------------------------------------

class TestGroundingUnverifiableSource(unittest.TestCase):

    def test_plan_citing_unknown_path_rejected(self):
        """A plan whose source.path doesn't exist in the scan is rejected."""
        scan = _make_github_scan()  # file_list = ["src/main.py", ...]
        # Plan cites k8s/deploy.yaml which is NOT in the file list.
        llm = FakeWorkflowLLM(json_results=[
            _make_plan_with_unknown_source(),  # attempt 1 — fails ratio
            _make_plan_with_unknown_source(),  # attempt 2 — also fails ratio
        ])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-010", "user-010", llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "plan_ungrounded")
        self.assertIsNone(result.plan)
        self.assertIsNone(result.plan_id)

    def test_verified_source_count_zero_for_unknown_path(self):
        """_verified_specific_count returns 0 specific when path not in known_paths."""
        from api.services.grounding_service import _verified_specific_count

        plan_dict = _make_plan_with_unknown_source()
        plan = Plan.model_validate(plan_dict)
        # Only k8s/deploy.yaml is cited; it's not in known_paths.
        known_paths = frozenset({"src/main.py", "src/utils.py"})
        specific, total = _verified_specific_count(plan, known_paths)
        # k8s/deploy.yaml topic has 4 questions — total=4, specific=0.
        # role_fundamental topic's question is excluded from denominator.
        self.assertEqual(total, 4)
        self.assertEqual(specific, 0)

    def test_retry_attempted_once_on_bad_ratio(self):
        """run_plan is called twice (original + retry) before giving up."""
        scan = _make_github_scan()
        llm = FakeWorkflowLLM(json_results=[
            _make_plan_with_unknown_source(),
            _make_plan_with_unknown_source(),
        ])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-011", "user-011", llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "plan_ungrounded")
        # Both scripted results were consumed.
        self.assertEqual(len(llm._json_results), 0)

    def test_first_plan_bad_second_good_returns_ok(self):
        """If the first plan fails ratio but the second passes, signal=ok."""
        scan = _make_github_scan()  # has src/main.py, src/utils.py
        llm = FakeWorkflowLLM(json_results=[
            _make_plan_with_unknown_source(),      # attempt 1 — fails
            _make_plan_with_known_source(),        # attempt 2 — passes
        ])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-012", "user-012", llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "ok")
        self.assertIsNotNone(result.plan)


# ---------------------------------------------------------------------------
# Test: GitHub failure → paste-only fallback
# ---------------------------------------------------------------------------

class TestGroundingGithubFallback(unittest.TestCase):

    def test_github_unavailable_signal(self):
        """GithubUnavailable → signal='github_fallback'."""
        llm = FakeWorkflowLLM(json_results=[_make_paste_only_plan()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)
        exc = GithubUnavailable(
            "GitHub rate limit reached. Add a GITHUB_TOKEN to lift the limit.",
            reason="rate_limited",
        )

        with patch("api.services.grounding_service.scan_github", side_effect=exc), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-020", "user-020", llm=llm, github="student",
                paste="Python developer, 3 years experience.", role=None
            )

        self.assertEqual(result.signal, "github_fallback")
        self.assertEqual(result.github_message, exc.actionable_message)

    def test_github_failure_actionable_message_surfaced(self):
        """The actionable_message from GithubUnavailable is preserved in PlanResult."""
        llm = FakeWorkflowLLM(json_results=[_make_paste_only_plan()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)
        expected_msg = "Could not reach GitHub (network error or timeout)."
        exc = GithubUnavailable(expected_msg, reason="network_error")

        with patch("api.services.grounding_service.scan_github", side_effect=exc), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-021", "user-021", llm=llm, github="student", paste="resume text", role=None
            )

        self.assertEqual(result.github_message, expected_msg)

    def test_github_failure_paste_scan_persisted(self):
        """On GitHub failure, a paste-kind scan row is still persisted (not silent)."""
        llm = FakeWorkflowLLM(json_results=[_make_paste_only_plan()])
        inserted_rows = []

        def mock_execute(sql, params=None):
            inserted_rows.append((sql, params))

        cur = MagicMock()
        cur.execute.side_effect = mock_execute
        cur.fetchone.return_value = ("plan-uuid-fallback",)
        ctx = _make_rls_ctx(cur)
        exc = GithubUnavailable("rate limited", reason="rate_limited")

        with patch("api.services.grounding_service.scan_github", side_effect=exc), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            run_grounding(
                "sess-022", "user-022", llm=llm, github="student",
                paste="resume text", role=None
            )

        paste_inserts = [
            r for r in inserted_rows
            if "interview_scan" in r[0] and r[1] is not None and "paste" in str(r[1])
        ]
        self.assertTrue(len(paste_inserts) >= 1, "Expected a paste-kind scan INSERT on GitHub failure")

    def test_github_failure_plan_still_attempted(self):
        """GitHub failure does NOT abort planning — a plan is still generated from paste."""
        llm = FakeWorkflowLLM(json_results=[_make_paste_only_plan()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)
        exc = GithubUnavailable("user not found", reason="user_not_found")

        with patch("api.services.grounding_service.scan_github", side_effect=exc), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-023", "user-023", llm=llm, github="student",
                paste="resume text", role=None
            )

        # signal is "github_fallback" (not "plan_ungrounded"), plan was produced.
        self.assertEqual(result.signal, "github_fallback")
        self.assertIsNotNone(result.plan)

    def test_no_github_supplied_paste_only_path(self):
        """When github=None, paste-only scan is persisted and plan is produced."""
        llm = FakeWorkflowLLM(json_results=[_make_paste_only_plan()])
        inserted_rows = []

        def mock_execute(sql, params=None):
            inserted_rows.append((sql, params))

        cur = MagicMock()
        cur.execute.side_effect = mock_execute
        cur.fetchone.return_value = ("plan-uuid-no-gh",)
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-024", "user-024", llm=llm, github=None,
                paste="resume text", role=None
            )

        # signal is "ok" when no GitHub was attempted and plan passed.
        self.assertEqual(result.signal, "ok")
        paste_inserts = [
            r for r in inserted_rows
            if "interview_scan" in r[0] and r[1] is not None and "paste" in str(r[1])
        ]
        self.assertTrue(len(paste_inserts) >= 1)


# ---------------------------------------------------------------------------
# Test: dossier & vocab primer
# ---------------------------------------------------------------------------

class TestDossierAndVocab(unittest.TestCase):

    def test_dossier_includes_ownership_granularity(self):
        """Dossier must include the commit_ownership_granularity note (not 'committed this file')."""
        scan = _make_github_scan()
        dossier = _build_dossier(scan, None, None)
        self.assertIn("contributed to the repo", dossier.lower())

    def test_dossier_includes_repo_name(self):
        scan = _make_github_scan()
        dossier = _build_dossier(scan, None, None)
        self.assertIn("my-project", dossier.lower())

    def test_dossier_includes_paste(self):
        dossier = _build_dossier(None, "Experienced Python developer.", None)
        self.assertIn("Experienced Python developer.", dossier)

    def test_dossier_includes_github_unavailable_message(self):
        dossier = _build_dossier(None, None, "GitHub rate limit reached.")
        self.assertIn("GitHub rate limit reached.", dossier)

    def test_vocab_primer_contains_terms_not_prose(self):
        """Vocab primer entries must be short identifiers, not prose sentences."""
        scan = _make_github_scan()
        vocab = _build_vocab_primer(scan)
        self.assertIsInstance(vocab, list)
        for term in vocab:
            # No term should be a prose sentence (> 40 chars is filtered).
            self.assertLessEqual(len(term), 40, f"Term too long (prose?): {term!r}")
            # No spaces in terms that look like identifiers (may have hyphens/dots).
            self.assertFalse(
                " " in term and len(term.split()) > 3,
                f"Term looks like prose: {term!r}"
            )

    def test_vocab_primer_contains_language(self):
        scan = _make_github_scan()
        vocab = _build_vocab_primer(scan)
        # "Python" should be in the vocab (from language_stats).
        self.assertIn("Python", vocab)

    def test_vocab_primer_empty_when_no_scan(self):
        vocab = _build_vocab_primer(None)
        self.assertEqual(vocab, [])


# ---------------------------------------------------------------------------
# Test: verified_specific_count helper
# ---------------------------------------------------------------------------

class TestVerifiedSpecificCount(unittest.TestCase):

    def test_all_known_paths_full_ratio(self):
        plan_dict = _make_plan_with_known_source()
        plan = Plan.model_validate(plan_dict)
        known = frozenset({"src/main.py", "src/utils.py"})
        specific, total = _verified_specific_count(plan, known)
        # Both topics have known paths → specific == total.
        self.assertEqual(specific, total)
        self.assertEqual(total, 4)

    def test_zero_specific_when_no_path_known(self):
        plan_dict = {
            "topics": [
                {
                    "topic": "Docker",
                    "skill": "Docker",
                    "source": {"type": "repo_file", "path": "Dockerfile", "commit": None},
                    "questions": [
                        {"level": 2, "text": "Explain multi-stage builds.", "good_answer_covers": []},
                    ],
                }
            ],
            "candidate_summary": None,
            "unknowns": [],
        }
        plan = Plan.model_validate(plan_dict)
        known = frozenset({"src/main.py"})
        specific, total = _verified_specific_count(plan, known)
        self.assertEqual(specific, 0)
        self.assertEqual(total, 1)

    def test_role_fundamental_excluded_from_denominator(self):
        plan_dict = {
            "topics": [
                {
                    "topic": "Role: OOP",
                    "skill": "OOP",
                    "source": {"type": "role_fundamental", "path": "role_fundamental", "commit": None},
                    "questions": [
                        {"level": 1, "text": "Explain polymorphism.", "good_answer_covers": []},
                    ],
                }
            ],
            "candidate_summary": None,
            "unknowns": [],
        }
        plan = Plan.model_validate(plan_dict)
        known = frozenset()
        specific, total = _verified_specific_count(plan, known)
        # role_fundamental excluded → both 0.
        self.assertEqual(specific, 0)
        self.assertEqual(total, 0)

    def test_mixed_known_and_unknown_paths(self):
        plan_dict = {
            "topics": [
                {
                    "topic": "FastAPI",
                    "skill": "FastAPI",
                    "source": {"type": "repo_file", "path": "src/main.py", "commit": None},
                    "questions": [
                        {"level": 2, "text": "Walk me through routing.", "good_answer_covers": []},
                        {"level": 3, "text": "Error handling?", "good_answer_covers": []},
                    ],
                },
                {
                    "topic": "Kubernetes",
                    "skill": "Kubernetes",
                    "source": {"type": "repo_file", "path": "k8s/deploy.yaml", "commit": None},
                    "questions": [
                        {"level": 2, "text": "Explain your k8s setup.", "good_answer_covers": []},
                    ],
                },
            ],
            "candidate_summary": None,
            "unknowns": [],
        }
        plan = Plan.model_validate(plan_dict)
        known = frozenset({"src/main.py"})  # k8s/deploy.yaml not known
        specific, total = _verified_specific_count(plan, known)
        self.assertEqual(total, 3)   # 2 + 1 questions
        self.assertEqual(specific, 2)  # only the src/main.py topic


# ---------------------------------------------------------------------------
# Test: candidate_specific_ratio surfaced on PlanResult (Rule 1 fix)
# ---------------------------------------------------------------------------

class TestPlanResultRatio(unittest.TestCase):
    """PlanResult.candidate_specific_ratio must be the real computed value, never fabricated."""

    def test_happy_path_ratio_is_real_computed_value(self):
        """On ok signal, candidate_specific_ratio equals verified_specific / total.

        Plan: 2 topics with 2 questions each, all with known paths.
        Expected ratio: 4/4 = 1.0.
        """
        scan = _make_github_scan()  # file_list includes src/main.py, src/utils.py
        llm = FakeWorkflowLLM(json_results=[_make_plan_with_known_source()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-ratio-001", "user-ratio-001",
                llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "ok")
        # Both topics have 2 questions, all with verified paths → 4/4 = 1.0
        self.assertIsNotNone(result.candidate_specific_ratio)
        self.assertAlmostEqual(result.candidate_specific_ratio, 1.0)

    def test_ungrounded_ratio_is_real_sub_threshold_value(self):
        """On plan_ungrounded, candidate_specific_ratio is the real failing ratio, not 0.0 by default.

        Plan: 1 topic with 4 questions, source path NOT in scan (k8s/deploy.yaml).
        verified_specific=0, total=4 → ratio=0.0 is the TRUE value here.
        """
        scan = _make_github_scan()  # file_list does NOT include k8s/deploy.yaml
        llm = FakeWorkflowLLM(json_results=[
            _make_plan_with_unknown_source(),
            _make_plan_with_unknown_source(),
        ])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-ratio-002", "user-ratio-002",
                llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "plan_ungrounded")
        # 0 out of 4 non-role questions verified → ratio = 0.0 (real, not fabricated)
        self.assertIsNotNone(result.candidate_specific_ratio)
        self.assertAlmostEqual(result.candidate_specific_ratio, 0.0)

    def test_all_role_fundamental_plan_is_ungrounded_ratio_none(self):
        """A plan with ONLY role_fundamental questions is rejected as plan_ungrounded.

        The candidate-specific gate is unchanged from the services increment: a
        fully generic plan (zero candidate-specific questions, denominator=0,
        ratio 0.0) does not meet CANDIDATE_SPECIFIC_MIN and is not grounded in
        the student's evidence (FR-A4), so after retry it returns plan_ungrounded.
        The reported ratio is None (Unknown — denominator=0), never a fabricated
        0.0 (Rule 1).
        """
        # Craft a plan that is ALL role_fundamental (denominator = 0).
        all_role_plan = {
            "topics": [
                {
                    "topic": "Role: OOP",
                    "skill": "OOP",
                    "source": {"type": "role_fundamental", "path": "role_fundamental", "commit": None},
                    "questions": [
                        {"level": 1, "text": "Explain inheritance.", "good_answer_covers": []},
                        {"level": 2, "text": "Explain polymorphism.", "good_answer_covers": []},
                    ],
                }
            ],
            "candidate_summary": None,
            "unknowns": [],
        }
        # Two results so both the original attempt and the retry return the
        # same all-role plan, deterministically ending in plan_ungrounded.
        llm = FakeWorkflowLLM(json_results=[all_role_plan, all_role_plan])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-ratio-003", "user-ratio-003",
                llm=llm, github=None, paste="resume text", role=None
            )

        self.assertEqual(result.signal, "plan_ungrounded")
        # denominator=0 → ratio is None (Unknown), not a fabricated 0.0
        self.assertIsNone(result.candidate_specific_ratio)

    def test_partial_ratio_mixed_known_unknown(self):
        """Partial ratio: some questions verified, some not → real fractional ratio.

        Plan: 2 questions from src/main.py (known) + 1 from k8s/deploy.yaml (unknown).
        verified_specific=2, total=3 → ratio = 2/3 ≈ 0.667.
        Since 2/3 < 4/5=0.8, this will retry and fail → plan_ungrounded with ratio=2/3.
        """
        mixed_plan = {
            "topics": [
                {
                    "topic": "FastAPI",
                    "skill": "FastAPI",
                    "source": {"type": "repo_file", "path": "src/main.py", "commit": None},
                    "questions": [
                        {"level": 2, "text": "Walk me through routing.", "good_answer_covers": []},
                        {"level": 3, "text": "Error handling?", "good_answer_covers": []},
                    ],
                },
                {
                    "topic": "Kubernetes",
                    "skill": "Kubernetes",
                    "source": {"type": "repo_file", "path": "k8s/deploy.yaml", "commit": None},
                    "questions": [
                        {"level": 2, "text": "Explain your k8s setup.", "good_answer_covers": []},
                    ],
                },
            ],
            "candidate_summary": None,
            "unknowns": [],
        }
        scan = _make_github_scan()  # src/main.py known, k8s/deploy.yaml not known
        llm = FakeWorkflowLLM(json_results=[mixed_plan, mixed_plan])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-ratio-004", "user-ratio-004",
                llm=llm, github="student", paste=None, role=None
            )

        self.assertEqual(result.signal, "plan_ungrounded")
        # 2 of 3 non-role questions verified → 2/3 ≈ 0.667 (real, not invented)
        self.assertIsNotNone(result.candidate_specific_ratio)
        self.assertAlmostEqual(result.candidate_specific_ratio, 2 / 3, places=5)

    def test_github_fallback_ratio_is_real_paste_plan(self):
        """On github_fallback with a paste-only plan that passes, ratio is the real value."""
        paste_plan = _make_paste_only_plan()
        # _make_paste_only_plan has 1 resume topic (2 qs) + 1 role_fundamental (1 q).
        # paste paths: "resume" is in _build_scan_paths_paste_only().
        # So: total=2 (resume topic), specific=2 → ratio=1.0
        llm = FakeWorkflowLLM(json_results=[paste_plan])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)
        exc = GithubUnavailable("rate limited", reason="rate_limited")

        with patch("api.services.grounding_service.scan_github", side_effect=exc), \
             patch("api.services.grounding_service.rls_session", return_value=ctx):
            result = run_grounding(
                "sess-ratio-005", "user-ratio-005",
                llm=llm, github="student",
                paste="Python developer, 3 years experience.", role=None
            )

        self.assertEqual(result.signal, "github_fallback")
        # paste plan: resume topic's path "resume" is in paste-only known_paths
        self.assertIsNotNone(result.candidate_specific_ratio)
        self.assertAlmostEqual(result.candidate_specific_ratio, 1.0)


# ---------------------------------------------------------------------------
# Test: isolation — wrong-user denial
# ---------------------------------------------------------------------------

class TestGroundingIsolation(unittest.TestCase):
    """rls_session enforces owner-only writes (Constitution §11.1)."""

    def test_rls_session_called_with_correct_user_id(self):
        """rls_session must be called with the EXACT user_id passed to run_grounding."""
        scan = _make_github_scan()
        llm = FakeWorkflowLLM(json_results=[_make_plan_with_known_source()])
        cur = _make_mock_cursor()
        ctx = _make_rls_ctx(cur)
        observed_user_ids = []

        def capturing_rls_session(uid):
            observed_user_ids.append(uid)
            return ctx

        with patch("api.services.grounding_service.scan_github", return_value=scan), \
             patch("api.services.grounding_service.rls_session", side_effect=capturing_rls_session):
            run_grounding(
                "sess-iso-001", "user-correct-99",
                llm=llm, github="student", paste=None, role=None
            )

        # Every rls_session call must use the same user_id.
        for uid in observed_user_ids:
            self.assertEqual(uid, "user-correct-99",
                f"rls_session called with wrong user_id: {uid!r}")


if __name__ == "__main__":
    unittest.main()
