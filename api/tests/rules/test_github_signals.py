"""
R1 rules — tests for api.rules.github_signals (IMPL §3 / BG §3.2 repo signals).
No AI import, no network, no file/DB I/O.
"""

import unittest

from api.rules.github_signals import (
    DEMONSTRATED_POINTS,
    DEMONSTRATED_STATUS,
    PYTHON_MIN_BYTES,
    RULES_VERSION,
    SKILLS,
    score_github_signals,
)


def _repo(**overrides) -> dict:
    """A minimal repo dict with sensible empties, overridable per test."""
    base = {
        "full_name": "octocat/project",
        "name": "project",
        "description": "",
        "readme": "",
        "language_stats": {},
        "file_list": [],
        "topics": [],
    }
    base.update(overrides)
    return base


def _skills(result: dict) -> dict:
    return result["skills"]


class TestEnvelope(unittest.TestCase):
    def test_empty_input_yields_no_skills(self):
        for repos in (None, [], [_repo()]):
            result = score_github_signals(repos)
            self.assertEqual(result["skills"], {})
            self.assertEqual(result["rules_version"], RULES_VERSION)

    def test_every_hit_is_demonstrated_0_8(self):
        result = score_github_signals([_repo(file_list=["Dockerfile"])])
        entry = _skills(result)["Docker"]
        self.assertEqual(entry["status"], DEMONSTRATED_STATUS)
        self.assertEqual(entry["points"], DEMONSTRATED_POINTS)
        self.assertEqual(DEMONSTRATED_STATUS, "Demonstrated")
        self.assertEqual(DEMONSTRATED_POINTS, 0.8)


class TestDocker(unittest.TestCase):
    def test_dockerfile_at_root(self):
        self.assertIn("Docker", _skills(score_github_signals([_repo(file_list=["Dockerfile"])])))

    def test_dockerfile_variant_suffix(self):
        self.assertIn(
            "Docker", _skills(score_github_signals([_repo(file_list=["Dockerfile.prod"])]))
        )

    def test_compose_file(self):
        self.assertIn(
            "Docker",
            _skills(score_github_signals([_repo(file_list=["deploy/docker-compose.yml"])])),
        )

    def test_no_docker(self):
        self.assertNotIn("Docker", _skills(score_github_signals([_repo(file_list=["main.py"])])))


class TestCI(unittest.TestCase):
    def test_github_workflow(self):
        self.assertIn(
            "CI/CD",
            _skills(score_github_signals([_repo(file_list=[".github/workflows/ci.yml"])])),
        )

    def test_gitlab_ci(self):
        self.assertIn(
            "CI/CD", _skills(score_github_signals([_repo(file_list=[".gitlab-ci.yml"])]))
        )

    def test_github_dir_without_workflow_is_not_ci(self):
        # A stray .github file that is not a workflow must not count.
        self.assertNotIn(
            "CI/CD",
            _skills(score_github_signals([_repo(file_list=[".github/ISSUE_TEMPLATE.md"])])),
        )


class TestTesting(unittest.TestCase):
    def test_pytest_style(self):
        self.assertIn(
            "Testing", _skills(score_github_signals([_repo(file_list=["tests/test_app.py"])]))
        )

    def test_js_spec_file(self):
        self.assertIn(
            "Testing", _skills(score_github_signals([_repo(file_list=["src/app.spec.ts"])]))
        )

    def test_bare_tests_folder_without_test_file_is_not_enough(self):
        # A tests/ dir that holds only fixtures must not earn the signal (Rule 1).
        self.assertNotIn(
            "Testing",
            _skills(score_github_signals([_repo(file_list=["tests/fixtures/data.json"])])),
        )


class TestPython(unittest.TestCase):
    def test_at_threshold_is_demonstrated(self):
        result = score_github_signals([_repo(language_stats={"Python": PYTHON_MIN_BYTES})])
        self.assertIn("Python", _skills(result))

    def test_just_below_threshold_is_not(self):
        result = score_github_signals([_repo(language_stats={"Python": PYTHON_MIN_BYTES - 1})])
        self.assertNotIn("Python", _skills(result))

    def test_language_lookup_is_case_insensitive(self):
        result = score_github_signals([_repo(language_stats={"python": PYTHON_MIN_BYTES})])
        self.assertIn("Python", _skills(result))


class TestRag(unittest.TestCase):
    def test_vector_library_in_readme(self):
        self.assertIn(
            "RAG",
            _skills(score_github_signals([_repo(readme="Built with FAISS for retrieval")])),
        )

    def test_vector_library_in_file_path(self):
        self.assertIn(
            "RAG", _skills(score_github_signals([_repo(file_list=["chromadb_store.py"])]))
        )

    def test_rag_word_needs_embeddings_or_retrieval(self):
        # "rag" alone is not enough; needs embeddings/retrieval named too.
        self.assertNotIn("RAG", _skills(score_github_signals([_repo(readme="my rag project")])))
        self.assertIn(
            "RAG",
            _skills(
                score_github_signals([_repo(readme="a RAG app using embeddings over docs")])
            ),
        )

    def test_substring_does_not_false_match(self):
        # "storage" / "drag" must not trip the \brag\b word match.
        self.assertNotIn(
            "RAG",
            _skills(score_github_signals([_repo(readme="object storage and drag-and-drop UI")])),
        )


class TestLangGraph(unittest.TestCase):
    def test_langgraph_in_readme(self):
        self.assertIn(
            "LangGraph",
            _skills(score_github_signals([_repo(readme="Agent built on LangGraph")])),
        )

    def test_absent(self):
        self.assertNotIn(
            "LangGraph", _skills(score_github_signals([_repo(readme="plain langchain chain")]))
        )


class TestSql(unittest.TestCase):
    def test_sql_file(self):
        self.assertIn(
            "SQL", _skills(score_github_signals([_repo(file_list=["db/migrations/0001.sql"])]))
        )

    def test_sql_dialect_language(self):
        self.assertIn(
            "SQL", _skills(score_github_signals([_repo(language_stats={"PLpgSQL": 1200})]))
        )


class TestReact(unittest.TestCase):
    def test_tsx_component(self):
        self.assertIn(
            "React", _skills(score_github_signals([_repo(file_list=["src/App.tsx"])]))
        )

    def test_react_keyword_needs_js_or_ts(self):
        # "react" prose without a JS/TS language must not count on its own.
        self.assertNotIn(
            "React", _skills(score_github_signals([_repo(readme="I love react")]))
        )
        self.assertIn(
            "React",
            _skills(
                score_github_signals(
                    [_repo(readme="react frontend", language_stats={"JavaScript": 500})]
                )
            ),
        )


class TestProvenanceAndDedup(unittest.TestCase):
    def test_evidence_names_the_repo_and_detail(self):
        result = score_github_signals(
            [_repo(full_name="octocat/api", file_list=["Dockerfile"])]
        )
        evidence = _skills(result)["Docker"]["evidence"]
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["repo"], "octocat/api")
        self.assertEqual(evidence[0]["detail"], "Dockerfile")

    def test_same_skill_across_repos_collects_one_evidence_each(self):
        result = score_github_signals(
            [
                _repo(full_name="octocat/a", file_list=["Dockerfile"]),
                _repo(full_name="octocat/b", file_list=["Dockerfile"]),
            ]
        )
        evidence = _skills(result)["Docker"]["evidence"]
        self.assertEqual([e["repo"] for e in evidence], ["octocat/a", "octocat/b"])

    def test_multiple_signals_in_one_repo(self):
        result = score_github_signals(
            [
                _repo(
                    file_list=["Dockerfile", ".github/workflows/ci.yml", "src/App.tsx"],
                    language_stats={"Python": PYTHON_MIN_BYTES},
                )
            ]
        )
        self.assertEqual(
            set(_skills(result)), {"Docker", "CI/CD", "React", "Python"}
        )


class TestInvariants(unittest.TestCase):
    def test_never_emits_verified(self):
        # Verified is interview-only (IMPL §3); a repo signal can only be Demonstrated.
        result = score_github_signals(
            [
                _repo(
                    file_list=["Dockerfile", "tests/test_x.py", "schema.sql", "src/App.jsx"],
                    language_stats={"Python": PYTHON_MIN_BYTES, "JavaScript": 900},
                    readme="RAG with pinecone embeddings and langgraph",
                )
            ]
        )
        statuses = {entry["status"] for entry in _skills(result).values()}
        self.assertEqual(statuses, {DEMONSTRATED_STATUS})
        self.assertNotIn("Verified", statuses)

    def test_forks_are_skipped(self):
        result = score_github_signals([_repo(fork=True, file_list=["Dockerfile"])])
        self.assertEqual(_skills(result), {})

    def test_only_detected_skills_appear(self):
        result = score_github_signals([_repo(file_list=["Dockerfile"])])
        self.assertEqual(list(_skills(result)), ["Docker"])
        self.assertLessEqual(set(_skills(result)), set(SKILLS))

    def test_missing_keys_do_not_crash(self):
        # A sparse repo dict (only full_name) must score cleanly as no signals.
        result = score_github_signals([{"full_name": "octocat/bare"}])
        self.assertEqual(_skills(result), {})


if __name__ == "__main__":
    unittest.main()
