"""Unit tests for api/services/coach_service.py (T-SVC-6) — fully offline.

Zero real DB, zero network. ``rls_session`` is patched with a fake cursor
context manager; the LLM is the scripted ``FakeWorkflowLLM`` (mirrors
api/tests/ai/wf_fakes.py), so the real ``CoachingSheet`` schema is exercised.

Coverage targets (spec §11.9 / §12.9, FR-G1..G4, AC-14)
------------------------------------------------------
generate_coaching:
  * FR-G1: EXACTLY ONE batched coach call for N (question, answer) pairs —
    the call count is independent of len(qa_pairs).
  * Persistence: the sheet is INSERTed into ``coaching_sheet`` with
    introduction + coaching_json + prompt_version, owner-only via
    rls_session(user_id).
  * The owning user_id is bound into the write (never interpolated) and the
    session goes through rls_session with that exact user_id.
  * coaching_json is wrapped for jsonb (psycopg Json adapter).
  * No personal text is logged.
  * Returns the validated CoachingSheet.

get_coaching_sheet (the ONLY read accessor):
  * Reads owner-only via rls_session(user_id) and reconstructs the sheet.
  * Returns None when RLS yields zero rows (non-owner / absent).

Privacy invariant (FR-G3, Constitution §7.1):
  * The module exposes NO accessor that a public projection could consume:
    every public read/write requires the authenticated owner user_id and goes
    through rls_session. This is asserted by introspecting the public surface:
    there is no session-only / bulk / public accessor.
"""

from __future__ import annotations

import inspect
import unittest
from unittest.mock import MagicMock, patch

from psycopg.types.json import Json

from api.ai.schemas.coach import CoachingSheet
from api.ai.tasks import COACH_PROMPT_VERSION
from api.services import coach_service
from api.services.coach_service import generate_coaching, get_coaching_sheet
from api.tests.ai.wf_fakes import FakeWorkflowLLM

USER_A = "aaaaaaaa-0000-0000-0000-aaaaaaaaaaaa"
USER_B = "bbbbbbbb-0000-0000-0000-bbbbbbbbbbbb"
SESSION = "11111111-0000-0000-0000-111111111111"

COACH_DICT = {
    "introduction": "I'm a final-year student who built a RAG app.",
    "coaching": [
        {
            "question": "Why FAISS?",
            "model_answer_covers": ["index types", "recall/latency tradeoff"],
            "improvements": ["name the specific index you used"],
            "practice": "Explain IVF vs HNSW in two sentences.",
        },
        {
            "question": "How would you scale it?",
            "model_answer_covers": ["sharding"],
            "improvements": ["mention memory limits you hit"],
            "practice": "Sketch a sharded retrieval design.",
        },
    ],
}


def _fake_rls(returning_id="row-123", select_row=None):
    """Build a patchable rls_session replacement + the underlying cursor.

    The returned context manager records the user_id it was opened with so
    tests can assert owner-only access. INSERT ... RETURNING id -> returning_id;
    SELECT -> select_row (or None).
    """
    cursor = MagicMock()

    # fetchone returns the RETURNING id after an INSERT, and the select_row
    # after a SELECT. We key on whether the last executed statement is a SELECT.
    state = {"last_sql": ""}

    def _execute(sql, params=None):
        state["last_sql"] = sql
        state["last_params"] = params

    def _fetchone():
        if "SELECT" in state["last_sql"].upper() and "RETURNING" not in state["last_sql"].upper():
            return select_row
        return (returning_id,)

    cursor.execute.side_effect = _execute
    cursor.fetchone.side_effect = _fetchone

    opened_with = {}

    class _CM:
        def __init__(self, user_id):
            opened_with["user_id"] = user_id

        def __enter__(self):
            return cursor

        def __exit__(self, *exc):
            return False

    def _factory(user_id):
        return _CM(user_id)

    return _factory, cursor, opened_with


class GenerateCoachingBatching(unittest.TestCase):
    """FR-G1: one batched coach call regardless of pair count."""

    def test_single_batched_call_for_two_pairs(self):
        llm = FakeWorkflowLLM(json_results=[COACH_DICT])
        factory, cursor, _ = _fake_rls()
        qa = [("Why FAISS?", "I used FAISS"), ("Scale it?", "add shards")]

        with patch.object(coach_service, "rls_session", factory):
            sheet = generate_coaching(
                SESSION, USER_A, llm=llm, qa_pairs=qa, dossier="RAG project"
            )

        self.assertIsInstance(sheet, CoachingSheet)
        # EXACTLY ONE LLM call for N pairs (FR-G1).
        self.assertEqual(len(llm.complete_json_calls), 1)
        self.assertEqual(llm.complete_json_calls[0]["task"], "coach")

    def test_call_count_independent_of_pair_count(self):
        """Five pairs still yields exactly one coach call."""
        llm = FakeWorkflowLLM(json_results=[COACH_DICT])
        factory, _, _ = _fake_rls()
        qa = [(f"Q{i}", f"A{i}") for i in range(5)]

        with patch.object(coach_service, "rls_session", factory):
            generate_coaching(
                SESSION, USER_A, llm=llm, qa_pairs=qa, dossier="d"
            )

        self.assertEqual(len(llm.complete_json_calls), 1)

    def test_returns_validated_sheet(self):
        llm = FakeWorkflowLLM(json_results=[COACH_DICT])
        factory, _, _ = _fake_rls()
        with patch.object(coach_service, "rls_session", factory):
            sheet = generate_coaching(
                SESSION, USER_A, llm=llm, qa_pairs=[("Q", "A")], dossier="d"
            )
        self.assertEqual(sheet.introduction, COACH_DICT["introduction"])
        self.assertEqual(len(sheet.coaching), 2)


class GenerateCoachingPersistence(unittest.TestCase):
    """The sheet is persisted to coaching_sheet, owner-only (spec §12.9)."""

    def _run(self, user_id=USER_A):
        llm = FakeWorkflowLLM(json_results=[COACH_DICT])
        factory, cursor, opened_with = _fake_rls()
        with patch.object(coach_service, "rls_session", factory):
            generate_coaching(
                SESSION, user_id, llm=llm, qa_pairs=[("Q", "A")], dossier="d"
            )
        return cursor, opened_with

    def test_opens_rls_session_as_owner(self):
        cursor, opened_with = self._run(USER_A)
        # Owner-only: rls_session opened with the exact owning user_id.
        self.assertEqual(opened_with["user_id"], USER_A)

    def test_inserts_into_coaching_sheet(self):
        cursor, _ = self._run()
        sqls = [c.args[0] for c in cursor.execute.call_args_list]
        self.assertTrue(
            any("INSERT INTO coaching_sheet" in s for s in sqls),
            f"expected an INSERT INTO coaching_sheet; got {sqls}",
        )

    def test_insert_binds_user_id_and_session_and_prompt_version(self):
        cursor, _ = self._run()
        insert_call = next(
            c for c in cursor.execute.call_args_list
            if "INSERT INTO coaching_sheet" in c.args[0]
        )
        params = insert_call.args[1]
        # (user_id, session_id, introduction, coaching_json, prompt_version)
        self.assertEqual(params[0], USER_A)
        self.assertEqual(params[1], SESSION)
        self.assertEqual(params[2], COACH_DICT["introduction"])
        self.assertIsInstance(params[3], Json)  # coaching_json wrapped for jsonb
        self.assertEqual(params[4], COACH_PROMPT_VERSION)

    def test_coaching_json_payload_is_the_per_question_list(self):
        cursor, _ = self._run()
        insert_call = next(
            c for c in cursor.execute.call_args_list
            if "INSERT INTO coaching_sheet" in c.args[0]
        )
        wrapped = insert_call.args[1][3]
        # Json wraps the list of per-question dicts.
        self.assertEqual(len(wrapped.obj), 2)
        self.assertEqual(wrapped.obj[0]["question"], "Why FAISS?")

    def test_no_personal_text_logged(self):
        llm = FakeWorkflowLLM(json_results=[COACH_DICT])
        factory, _, _ = _fake_rls()
        with patch.object(coach_service, "rls_session", factory):
            with self.assertLogs("api.services.coach_service", level="INFO") as cm:
                generate_coaching(
                    SESSION, USER_A, llm=llm,
                    qa_pairs=[("Why FAISS?", "I used FAISS")], dossier="secret bg"
                )
        joined = " ".join(cm.output)
        # No answer / introduction / dossier text in logs (Constitution §15/§18).
        self.assertNotIn("I used FAISS", joined)
        self.assertNotIn(COACH_DICT["introduction"], joined)
        self.assertNotIn("secret bg", joined)


class GetCoachingSheetOwnerOnly(unittest.TestCase):
    """get_coaching_sheet is the ONLY read accessor and is owner-only."""

    def test_reads_as_owner_and_reconstructs(self):
        factory, cursor, opened_with = _fake_rls(
            select_row=(COACH_DICT["introduction"], COACH_DICT["coaching"])
        )
        with patch.object(coach_service, "rls_session", factory):
            sheet = get_coaching_sheet(SESSION, USER_A)
        self.assertEqual(opened_with["user_id"], USER_A)
        self.assertIsInstance(sheet, CoachingSheet)
        self.assertEqual(sheet.introduction, COACH_DICT["introduction"])
        self.assertEqual(len(sheet.coaching), 2)

    def test_returns_none_when_rls_yields_zero_rows(self):
        # Non-owner / absent: SELECT returns no row -> None (FR-G3).
        factory, _, opened_with = _fake_rls(select_row=None)
        with patch.object(coach_service, "rls_session", factory):
            sheet = get_coaching_sheet(SESSION, USER_B)
        self.assertEqual(opened_with["user_id"], USER_B)
        self.assertIsNone(sheet)

    def test_select_filters_by_session(self):
        factory, cursor, _ = _fake_rls(
            select_row=(COACH_DICT["introduction"], COACH_DICT["coaching"])
        )
        with patch.object(coach_service, "rls_session", factory):
            get_coaching_sheet(SESSION, USER_A)
        select_call = next(
            c for c in cursor.execute.call_args_list
            if "SELECT" in c.args[0].upper()
        )
        self.assertIn("coaching_sheet", select_call.args[0])
        self.assertEqual(select_call.args[1], (SESSION,))


class PrivacyInvariant(unittest.TestCase):
    """FR-G3: no public-projection accessor exists.

    The stored coaching sheet must be reachable ONLY via the owner read path.
    We assert the module's public surface: every public function requires the
    authenticated owner ``user_id``. There is no session-only accessor, no bulk
    / list accessor, nothing a public (recruiter-facing) projection could call
    to read another user's coaching.
    """

    def test_public_functions_require_user_id(self):
        public = {
            name: obj
            for name, obj in vars(coach_service).items()
            if callable(obj)
            and not name.startswith("_")
            and getattr(obj, "__module__", "") == coach_service.__name__
        }
        # Exactly the two documented accessors.
        self.assertEqual(
            set(public),
            {"generate_coaching", "get_coaching_sheet"},
            f"unexpected public surface: {sorted(public)}",
        )
        for name, fn in public.items():
            params = inspect.signature(fn).parameters
            self.assertIn(
                "user_id", params,
                f"{name} must require an authenticated user_id (owner-only, FR-G3)",
            )

    def test_no_bulk_or_public_accessor_names(self):
        names = [n for n in vars(coach_service) if not n.startswith("_")]
        for banned in ("list_", "all_", "public", "share", "by_session_public"):
            self.assertFalse(
                any(banned in n.lower() for n in names),
                f"found a name suggesting a public/bulk accessor: {banned}",
            )

    def test_read_goes_through_rls_session(self):
        """Even the read accessor opens rls_session (owner-only), never a raw
        or service_session path."""
        factory, _, opened_with = _fake_rls(
            select_row=(COACH_DICT["introduction"], COACH_DICT["coaching"])
        )
        with patch.object(coach_service, "rls_session", factory) as _:
            get_coaching_sheet(SESSION, USER_A)
        self.assertEqual(opened_with["user_id"], USER_A)


if __name__ == "__main__":
    unittest.main()
