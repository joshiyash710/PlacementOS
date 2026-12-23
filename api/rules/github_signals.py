"""
GitHub repo-signal rules (Release 1 — "know where you stand", BG §3.2 / IMPL §3).

Pure deterministic logic — no I/O, no network, no AI imports, no side effects.
Constitution Rule 3: rules decide, AI explains. Rule 1: no false "Demonstrated".
Rule 2: every signal carries the source it was read from.

What this is
------------
A scanned GitHub repo can earn a skill the status **Demonstrated (0.8 points)** —
"a clear signal in the student's own repo" (IMPL §3 points table). It can NEVER
earn **Verified**: that requires the student to explain the work out loud in the
interview (IMPL §3, spec FR-C/§10.2). So this rule only ever emits Demonstrated;
the interview pipeline (`api/rules/skill_status.py`) is the only place Verified
is produced.

The eight signals (IMPL §3, verbatim bar on the left)
-----------------------------------------------------
    Docker    = a build file            → Dockerfile / compose file present
    CI/CD     = a workflow that builds   → .github/workflows, GitLab/Circle/… CI
    Testing   = real assertions          → a test-named source file present
    Python    = >= 200 own lines         → enough Python bytes in the repo
    RAG       = embeddings + vector store + retrieval → a vector-store library
    LangGraph = installed + graph run    → "langgraph" referenced
    SQL       = migrations/schema/queries→ a .sql file or a SQL dialect language
    React     = installed + components    → a .jsx/.tsx component, or react + JS/TS

Honesty about granularity (Rule 1 — no false Demonstrated)
----------------------------------------------------------
The scan this rule consumes (`api/services/github_service.GithubScan`) is
already fork-free and repo-level contributor-attributed — it only contains
non-fork repos the student appears in as a contributor. It does NOT carry
per-file commit authorship (too many API calls — see that module's docstring).
So "only count files the student's own account committed to" (IMPL §3) is
honoured at the **repo** level by the service, not re-verified per file here.

This rule can only read file *names*, language *byte* counts, topics and the
README — never file contents. So "real assertions" / "retrieval used in code"
are detected by conservative, named conventions (a test-named file, a known
vector-store library), documented per detector. These are deliberately
cautious to avoid a false Demonstrated; the interview is what turns a repo
signal into a Verified claim, and the thresholds here are tunable after real
students (IMPL §11 / BG §11.3). A `fork` flag on an input repo is skipped
defensively even though the service already filters forks.
"""

from __future__ import annotations

import re

RULES_VERSION = "r1-rules-v1"

# IMPL §3 points table: a clear repo signal = Demonstrated = 0.8.
DEMONSTRATED_STATUS = "Demonstrated"
DEMONSTRATED_POINTS = 0.8

# Python signal. The GitHub Languages API reports *bytes* per language, not
# lines, so the ">= 200 own lines" bar (IMPL §3) is approximated at ~40 bytes
# per line of Python. Deliberately a round, tunable estimate (IMPL §11).
PYTHON_BYTES_PER_LINE = 40
PYTHON_MIN_LINES = 200
PYTHON_MIN_BYTES = PYTHON_MIN_LINES * PYTHON_BYTES_PER_LINE  # 8000

# Canonical skill labels, in deterministic detection order.
SKILLS = ("Docker", "CI/CD", "Testing", "Python", "RAG", "LangGraph", "SQL", "React")

# --- signal vocabularies --------------------------------------------------

_DOCKER_COMPOSE = {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
_CI_BASENAMES = {
    ".gitlab-ci.yml",
    ".travis.yml",
    "azure-pipelines.yml",
    "jenkinsfile",
    "appveyor.yml",
    "cloudbuild.yaml",
    "bitbucket-pipelines.yml",
}
# A test-named source file. Conservative on purpose: a bare ``tests/`` folder
# (which may hold only fixtures) is not enough — the file itself must be named
# as a test by the language's convention.
_TEST_FILE = re.compile(
    r"^(test_.+\.py|.+_test\.py|.+_test\.go|.+\.test\.[jt]sx?|.+\.spec\.[jt]sx?|conftest\.py)$"
)
_VECTOR_LIBS = (
    "chromadb",
    "chroma",
    "pinecone",
    "faiss",
    "weaviate",
    "qdrant",
    "pgvector",
    "milvus",
    "lancedb",
)
_SQL_LANGS = {"sql", "plpgsql", "tsql", "plsql"}
_JS_LANGS = {"javascript", "typescript"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def score_github_signals(repos: list[dict] | None) -> dict:
    """Return the Demonstrated skill signals detected across a student's repos.

    Parameters
    ----------
    repos:
        The scanned repos — one dict per repo, as produced by
        ``dataclasses.asdict(github_service.GithubRepo)``. Each may carry:
        ``full_name`` / ``name`` (for provenance), ``file_list`` (repo-relative
        paths), ``language_stats`` (language → bytes), ``topics`` (list[str]),
        ``description`` and ``readme`` (text). Missing keys are treated as
        empty. A truthy ``fork`` key makes the repo skipped.

    Returns
    -------
    dict with keys:
        skills : dict[str, dict]
            Only the skills that were detected. Each value is
            ``{"status": "Demonstrated", "points": 0.8, "evidence": [...]}``
            where each evidence item is ``{"repo": <full_name>, "detail": <what
            matched>}`` (Rule 2 — every signal names its source). A skill
            detected in several repos lists one evidence item per repo.
        rules_version : str
    """
    skills: dict[str, dict] = {}

    for repo in repos or []:
        if repo.get("fork"):
            continue  # defensive — the service already drops forks (BG §3.2)
        source = repo.get("full_name") or repo.get("name") or "(unknown repo)"
        ctx = _repo_context(repo)

        for skill in SKILLS:
            detail = _DETECTORS[skill](ctx)
            if detail is None:
                continue
            entry = skills.setdefault(
                skill,
                {
                    "status": DEMONSTRATED_STATUS,
                    "points": DEMONSTRATED_POINTS,
                    "evidence": [],
                },
            )
            entry["evidence"].append({"repo": source, "detail": detail})

    return {"skills": skills, "rules_version": RULES_VERSION}


# ---------------------------------------------------------------------------
# Per-repo context
# ---------------------------------------------------------------------------


def _repo_context(repo: dict) -> dict:
    """Pre-compute the lowercased views every detector reads from one repo."""
    file_list = repo.get("file_list") or []
    lower_paths = [str(p).lower() for p in file_list]
    basenames = [p.rsplit("/", 1)[-1] for p in lower_paths]
    langs = repo.get("language_stats") or {}
    topics = repo.get("topics") or []
    text = " ".join(
        [
            str(repo.get("description") or ""),
            str(repo.get("readme") or ""),
            " ".join(str(t) for t in topics),
        ]
    ).lower()
    # A single haystack for keyword signals: prose plus the file paths.
    haystack = text + " " + " ".join(lower_paths)
    return {
        "lower_paths": lower_paths,
        "basenames": basenames,
        "langs": langs,
        "text": text,
        "haystack": haystack,
    }


def _lang_bytes(langs: dict, name: str) -> int:
    """Case-insensitive byte count for a language (0 if absent/non-numeric)."""
    target = name.lower()
    for lang, size in langs.items():
        if str(lang).lower() == target and isinstance(size, (int, float)):
            return int(size)
    return 0


# ---------------------------------------------------------------------------
# Detectors — each returns the concrete evidence string, or None
# ---------------------------------------------------------------------------


def _detect_docker(ctx: dict) -> str | None:
    for b in ctx["basenames"]:
        if b == "dockerfile" or b.startswith("dockerfile."):
            return "Dockerfile"
        if b in _DOCKER_COMPOSE:
            return b
    return None


def _detect_ci(ctx: dict) -> str | None:
    for p in ctx["lower_paths"]:
        if p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml")):
            return p
        if p.startswith(".circleci/") and p.endswith((".yml", ".yaml")):
            return p
    for b in ctx["basenames"]:
        if b in _CI_BASENAMES:
            return b
    return None


def _detect_testing(ctx: dict) -> str | None:
    for b in ctx["basenames"]:
        if _TEST_FILE.match(b):
            return b
    return None


def _detect_python(ctx: dict) -> str | None:
    size = _lang_bytes(ctx["langs"], "Python")
    if size >= PYTHON_MIN_BYTES:
        return f"~{size} bytes of Python (≈{size // PYTHON_BYTES_PER_LINE} lines)"
    return None


def _detect_rag(ctx: dict) -> str | None:
    hay = ctx["haystack"]
    for lib in _VECTOR_LIBS:
        if lib in hay:
            return lib
    # No named vector store: only accept an explicit RAG claim that also names
    # embeddings or retrieval, so prose like "rag" alone is not enough.
    if re.search(r"\brag\b", hay) and ("embedding" in hay or "retriev" in hay):
        return "rag (embeddings + retrieval)"
    return None


def _detect_langgraph(ctx: dict) -> str | None:
    return "langgraph" if "langgraph" in ctx["haystack"] else None


def _detect_sql(ctx: dict) -> str | None:
    for b in ctx["basenames"]:
        if b.endswith(".sql"):
            return b
    for lang in ctx["langs"]:
        if str(lang).lower() in _SQL_LANGS:
            return str(lang)
    return None


def _detect_react(ctx: dict) -> str | None:
    for b in ctx["basenames"]:
        if b.endswith((".jsx", ".tsx")):
            return b
    has_js = any(str(lang).lower() in _JS_LANGS for lang in ctx["langs"])
    if "react" in ctx["text"] and has_js:
        return "react (+ JS/TS)"
    return None


_DETECTORS = {
    "Docker": _detect_docker,
    "CI/CD": _detect_ci,
    "Testing": _detect_testing,
    "Python": _detect_python,
    "RAG": _detect_rag,
    "LangGraph": _detect_langgraph,
    "SQL": _detect_sql,
    "React": _detect_react,
}
