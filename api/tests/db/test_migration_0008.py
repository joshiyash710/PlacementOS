"""T-GC-DB-1 — structural guards for migration 0008 (GitHub Check tables).

Offline checks on the migration SQL text: the three tables, their RLS +
append-only intent, the UNIQUE/FK/CHECK constraints, and the GRANTs that
0006 taught us RLS needs. The live apply + cross-user RLS isolation test
run in CI at CHECKPOINT-1 (T-GC-IT-1) against a real Supabase project.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

_MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "db"
    / "migrations"
    / "0008_skill_evidence_github_scan.sql"
)


def _sql() -> str:
    return _MIGRATION.read_text(encoding="utf-8")


def _up() -> str:
    # Everything before the commented DOWN section.
    return _sql().split("---- DOWN", 1)[0]


class TestFilePresent(unittest.TestCase):
    def test_migration_exists(self):
        self.assertTrue(_MIGRATION.is_file(), f"missing: {_MIGRATION}")


class TestTablesAndColumns(unittest.TestCase):
    def test_three_tables_created(self):
        up = _up()
        for t in ("github_scan", "github_scan_attempt", "skill_evidence"):
            self.assertRegex(up, rf"create table if not exists {t}\b", f"missing table {t}")

    def test_standard_mandatory_columns_on_each(self):
        up = _up()
        # Each table body must carry id / user_id / created_at (Constitution §7.1).
        for t in ("github_scan", "github_scan_attempt", "skill_evidence"):
            body = up.split(f"create table if not exists {t}", 1)[1].split(");", 1)[0]
            self.assertIn("id", body)
            self.assertIn("user_id", body)
            self.assertIn("created_at", body)
            self.assertIn("references auth.users(id) on delete cascade", body)

    def test_github_scan_columns(self):
        body = _up().split("create table if not exists github_scan", 1)[1].split(");", 1)[0]
        for col in ("github_username", "raw_json", "scanned_repo_count", "fetched_at"):
            self.assertIn(col, body)

    def test_attempt_outcome_check(self):
        body = (
            _up()
            .split("create table if not exists github_scan_attempt", 1)[1]
            .split(");", 1)[0]
        )
        self.assertIn("outcome", body)
        for v in ("'ok'", "'github_unavailable'", "'consent_required'"):
            self.assertIn(v, body)

    def test_skill_evidence_columns_constraints(self):
        body = (
            _up().split("create table if not exists skill_evidence", 1)[1].split(");", 1)[0]
        )
        for col in ("skill", "source", "status", "points", "evidence_json",
                    "scan_id", "rules_version", "prompt_version", "source_date"):
            self.assertIn(col, body)
        # source CHECK, scan_id FK set-null, and the upsert-latest UNIQUE.
        self.assertRegex(body, r"source\s+text\s+not null\s+check\s*\(source in")
        self.assertIn("references github_scan(id) on delete set null", body)
        self.assertRegex(body, r"unique\s*\(user_id, skill, source\)")


class TestRlsAndAppendOnly(unittest.TestCase):
    def test_rls_enabled_on_all_three(self):
        up = _up()
        for t in ("github_scan", "github_scan_attempt", "skill_evidence"):
            self.assertIn(f"alter table {t} enable row level security", up)

    def test_append_only_tables_have_no_update_or_delete_policy(self):
        up = _up()
        # github_scan: delete allowed (FR-11) but NEVER update.
        self.assertNotRegex(up, r"policy github_scan_update")
        # github_scan_attempt: neither update nor delete policy.
        self.assertNotRegex(up, r"policy github_scan_attempt_update")
        self.assertNotRegex(up, r"policy github_scan_attempt_delete")

    def test_every_policy_is_owner_scoped(self):
        up = _up()
        # No policy may be defined without an auth.uid() owner predicate nearby.
        policies = re.findall(r"create policy \w+\s+on \w+.*?;", up, re.DOTALL)
        self.assertGreaterEqual(len(policies), 9)  # 3+2+4 policies across the tables
        for p in policies:
            self.assertIn("auth.uid()", p, f"policy missing owner scope: {p[:60]}")

    def test_skill_evidence_full_crud_policies(self):
        up = _up()
        for verb in ("select", "insert", "update", "delete"):
            self.assertIn(f"policy skill_evidence_{verb}", up)


class TestGrants(unittest.TestCase):
    def test_grants_match_policy_intent(self):
        up = _up()
        self.assertIn("grant select, insert, update, delete on skill_evidence to authenticated", up)
        self.assertIn("grant select, insert, delete on github_scan to authenticated", up)
        self.assertIn("grant select, insert on github_scan_attempt to authenticated", up)


class TestReversibleDown(unittest.TestCase):
    def test_down_section_present_and_drops_all_three(self):
        sql = _sql()
        self.assertIn("---- DOWN", sql)
        down = sql.split("---- DOWN", 1)[1]
        for t in ("skill_evidence", "github_scan_attempt", "github_scan"):
            self.assertIn(f"drop table if exists {t}", down)
        # skill_evidence (child, FKs github_scan) must be dropped before github_scan.
        self.assertLess(
            down.index("drop table if exists skill_evidence"),
            down.index("drop table if exists github_scan;"),
            "skill_evidence must be dropped before its FK parent github_scan",
        )


if __name__ == "__main__":
    unittest.main()
