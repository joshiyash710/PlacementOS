"""ai_run no-personal-text lint (T-PRIV-2, FR-J7, spec §12.10/§19, Constitution §15).

The ``ai_run`` observability table and the ``AiRunRecord`` log contract must NEVER
carry a free-text / content column (no transcript, resume, answer, quote, prompt
body). This lint asserts that structurally from two independent sources of truth:

  1. The DB schema in db/migrations/0004_coaching_ai_run.sql — the ai_run column
     set must equal exactly the ten allowed columns.
  2. The AiRunRecord dataclass in api/ai/ai_runs.py — its fields must equal the
     six allowed log fields.

Any migration or code change that adds a content column makes this test FAIL,
which blocks the merge (AC-14, §19). CI wiring (a dedicated workflow) is deferred
to the devops increment — until then this test runs inside the normal suite and
is the enforcement point.

Mirror of api/tests conventions: stdlib unittest, no pytest, no real I/O.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

# Repo root: api/tests/lint/<file>  ->  parents[3]
_REPO_ROOT = Path(__file__).resolve().parents[3]
_MIGRATION = _REPO_ROOT / "db" / "migrations" / "0004_coaching_ai_run.sql"

# The exact ai_run column set (db schema). Adding ANYTHING here is a review event.
EXPECTED_AI_RUN_COLUMNS = frozenset(
    {
        "id",
        "user_id",
        "created_at",
        "session_id",
        "task",
        "model",
        "prompt_version",
        "tokens",
        "ms",
        "ok",
    }
)

# The six content-free fields of the AiRunRecord log contract.
EXPECTED_RECORD_FIELDS = frozenset(
    {"task", "model", "prompt_version", "tokens", "ms", "ok"}
)

# Substrings that would indicate a personal-text / content column snuck in.
# NOTE: "prompt" is intentionally NOT here — ``prompt_version`` is a legitimate
# allowed column; the allowlist-equality check is what guards against a
# ``prompt``-body column. Everything here is safe against the 10 allowed names.
FORBIDDEN_SUBSTRINGS = (
    "content",
    "transcript",
    "answer",
    "resume",
    "quote",
    "message",
    "body",
    "payload",
    "note",
    "input",
    "context",
    "question",
    "topic",
    "detail",
    "text",
    "data",
    "request",
)

# Column lines look like:  "    name  <known-type> ..."  — continuation lines
# (e.g. "check (...)") and comments are ignored by requiring a known SQL type.
# The type alternation must be broad: a column of an un-listed type (varchar,
# jsonb, bytea, …) would otherwise be SKIPPED and slip past the allowlist
# equality check unseen (F-2). Keep this list exhaustive for Postgres types.
_COLUMN_RE = re.compile(
    r"^\s*([a-z_]+)\s+("
    r"uuid|text|varchar|character\s+varying|char|citext|"
    r"jsonb|json|xml|bytea|"
    r"int|integer|int2|int4|int8|bigint|smallint|serial|bigserial|smallserial|"
    r"bool|boolean|"
    r"timestamptz|timestamp|date|time|timetz|interval|"
    r"numeric|decimal|real|float|float4|float8|double\s+precision|money"
    r")\b",
    re.IGNORECASE,
)


def _extract_ai_run_columns(sql: str) -> set[str]:
    """Return the column names declared in the ``create table ... ai_run`` body."""
    lowered = sql.lower()
    start = lowered.find("create table if not exists ai_run")
    if start == -1:
        start = lowered.find("create table ai_run")
    if start == -1:
        raise AssertionError("ai_run CREATE TABLE not found in migration 0004")

    # Body is between the first '(' after the table name and its matching ');'.
    open_paren = sql.index("(", start)
    depth = 0
    end = None
    for i in range(open_paren, len(sql)):
        if sql[i] == "(":
            depth += 1
        elif sql[i] == ")":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end is None:
        raise AssertionError("Unterminated ai_run CREATE TABLE body")

    body = sql[open_paren + 1 : end]
    columns: set[str] = set()
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        m = _COLUMN_RE.match(line)
        if m:
            columns.add(m.group(1).lower())
    return columns


class AiRunSchemaLint(unittest.TestCase):
    def test_migration_file_exists(self):
        self.assertTrue(
            _MIGRATION.is_file(), f"ai_run migration not found at {_MIGRATION}"
        )

    def test_ai_run_columns_exactly_allowlist(self):
        sql = _MIGRATION.read_text(encoding="utf-8")
        columns = _extract_ai_run_columns(sql)
        extra = columns - EXPECTED_AI_RUN_COLUMNS
        self.assertEqual(
            columns,
            set(EXPECTED_AI_RUN_COLUMNS),
            f"ai_run column set changed. Unexpected columns: {sorted(extra)}. "
            "ai_run MUST stay content-free (FR-J7, Constitution §15).",
        )

    def test_no_forbidden_content_column_in_schema(self):
        sql = _MIGRATION.read_text(encoding="utf-8")
        columns = _extract_ai_run_columns(sql)
        for col in columns:
            for bad in FORBIDDEN_SUBSTRINGS:
                self.assertNotIn(
                    bad,
                    col,
                    f"ai_run column {col!r} looks like a personal-text column "
                    f"(matches {bad!r}). Forbidden by FR-J7.",
                )


class LintCatchesAddedColumn(unittest.TestCase):
    """Proves the lint FAILS if a content column is ever added (AC-14, §19)."""

    _HOSTILE_DDL = """
    create table if not exists ai_run (
        id          uuid        primary key default gen_random_uuid(),
        user_id     uuid        references auth.users(id),
        created_at  timestamptz not null default now(),
        session_id  uuid        references interview_session(id),
        task        text        not null,
        model       text        not null,
        prompt_version  text,
        tokens      int,
        ms          int,
        ok          bool        not null default true,
        transcript  text                     -- !! personal text snuck in
    );
    """

    def test_added_content_column_breaks_allowlist(self):
        columns = _extract_ai_run_columns(self._HOSTILE_DDL)
        self.assertIn("transcript", columns, "extractor must see the new column")
        self.assertNotEqual(
            columns,
            set(EXPECTED_AI_RUN_COLUMNS),
            "A content column must break the allowlist equality check.",
        )

    def test_added_content_column_matches_forbidden_substring(self):
        columns = _extract_ai_run_columns(self._HOSTILE_DDL)
        offending = [
            col
            for col in columns
            for bad in FORBIDDEN_SUBSTRINGS
            if bad in col
        ]
        self.assertIn("transcript", offending)

    # F-2: a column of a type NOT in the old regex (jsonb/varchar) must still be
    # seen by the extractor, otherwise it would slip past the allowlist unseen.
    _HOSTILE_DDL_OTHER_TYPES = """
    create table if not exists ai_run (
        id          uuid        primary key default gen_random_uuid(),
        user_id     uuid        references auth.users(id),
        created_at  timestamptz not null default now(),
        session_id  uuid        references interview_session(id),
        task        text        not null,
        model       text        not null,
        prompt_version  text,
        tokens      int,
        ms          int,
        ok          bool        not null default true,
        answer_input    varchar(500),        -- varchar content column
        context_blob    jsonb                -- jsonb content column
    );
    """

    def test_varchar_and_jsonb_columns_are_seen_and_flagged(self):
        columns = _extract_ai_run_columns(self._HOSTILE_DDL_OTHER_TYPES)
        # Both non-standard-type columns must be captured by the extractor.
        self.assertIn("answer_input", columns)
        self.assertIn("context_blob", columns)
        # They must break the allowlist equality check.
        self.assertNotEqual(columns, set(EXPECTED_AI_RUN_COLUMNS))
        # And each must trip a forbidden substring (answer / input / context).
        for col in ("answer_input", "context_blob"):
            self.assertTrue(
                any(bad in col for bad in FORBIDDEN_SUBSTRINGS),
                f"{col!r} should match a forbidden substring",
            )


class AiRunRecordLint(unittest.TestCase):
    def test_record_fields_exactly_six(self):
        from dataclasses import fields

        from api.ai.ai_runs import AiRunRecord

        names = {f.name for f in fields(AiRunRecord)}
        self.assertEqual(
            names,
            set(EXPECTED_RECORD_FIELDS),
            "AiRunRecord fields changed — the log contract must stay content-free "
            "(six fields only; FR-J7).",
        )

    def test_record_has_no_forbidden_field(self):
        from dataclasses import fields

        from api.ai.ai_runs import AiRunRecord

        for f in fields(AiRunRecord):
            for bad in FORBIDDEN_SUBSTRINGS:
                self.assertNotIn(
                    bad,
                    f.name,
                    f"AiRunRecord field {f.name!r} matches forbidden {bad!r}.",
                )


if __name__ == "__main__":
    unittest.main()
