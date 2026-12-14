"""Unit tests for api/services/interview_service.py — offline.

All DB interactions are mocked (rls_session patched).
The LangGraph graph is patched via compile_interview_graph.
No real network, no real DB, no real LLM/STT.

Coverage targets (T-SVC-8 acceptance criteria)
----------------------------------------------
Cap enforcement:
  - Cap at 0 remaining (used_today==4) → CapReached raised, no INSERT emitted.
  - Cap decrements correctly: used=0 → remaining=3 after create (1 consumed).
  - used=3 → remaining=0 after create (last slot consumed).
  - used=0, cap=4 → session INSERT is emitted (create_session happy path).

run_interview:
  - interview_turn rows get real UUIDs (not the graph's synthetic "turn-{idx}").
  - finalize_report is invoked exactly once per run_interview call.
  - Correct number of turn rows inserted (2 per question: interviewer + student).
  - Graph is invoked with the correct state keys.
  - answer_score synthetic-to-real remap UPDATE is emitted for each scored turn.

resume_session:
  - Within window (started_at < 10 min ago) → returns {topic_index, last_question,
    exchange_tail} from resume_state.
  - After 10-min window → SessionExpired raised, session marked incomplete.
  - Session not found → SessionNotFound raised.
  - started_at is None → SessionExpired raised (never started).
  - resume_state is None (column missing) → empty state dict returned gracefully.

end_session:
  - finalize_report invoked on end.
  - Status set to 'incomplete' before finalize_report.

Isolation:
  - Every rls_session call uses the correct user_id (wrong user gets 0 rows via RLS;
    this test asserts our service never passes the wrong user_id to rls_session).
"""

from __future__ import annotations

import json
import unittest
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import MagicMock, call, patch

# ---------------------------------------------------------------------------
# Fake providers (no network)
# ---------------------------------------------------------------------------


class _FakeLLM:
    name = "fake-llm"


class _FakeSTT:
    name = "fake-stt"


# ---------------------------------------------------------------------------
# Fake cursor / rls_session context manager
# ---------------------------------------------------------------------------


class _FakeCursor:
    """Records executed SQL statements and their params."""

    def __init__(self, fetchone_result=None, fetchall_result=None):
        self.executed: list[tuple[str, Any]] = []
        self._fetchone_result = fetchone_result
        self._fetchall_result = fetchall_result or []

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        return self._fetchone_result

    def fetchall(self):
        return self._fetchall_result


@contextmanager
def _rls_ctx(cursor):
    yield cursor


def _make_rls_ctx(cursor):
    """Return a mock context manager that yields cursor."""
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=cursor)
    ctx.__exit__ = MagicMock(return_value=False)
    return ctx


# ---------------------------------------------------------------------------
# Fake graph state (returned by compile_interview_graph().invoke())
# ---------------------------------------------------------------------------


def _make_fake_graph_state(
    n_questions: int = 2,
    answered_count: int = 2,
    closing_text: str = "Thank you for your time.",
) -> dict[str, Any]:
    """Build a fake final InterviewState dict for use with the mocked graph."""
    questions = [f"Question {i + 1}?" for i in range(n_questions)]
    # exchange_tail is bounded to last 3; simulate full tail when n<=3.
    exchange_tail = [(questions[i], f"Answer {i + 1}") for i in range(n_questions)]

    scored_turns = []
    for i in range(n_questions):
        scored_turns.append(
            {
                "turn_id": f"turn-{i}",  # synthetic graph ID
                "user_id": "user-test",
                "technical": 3,
                "depth": 3,
                "problem_solving": 3,
                "practical": 3,
                "weighted": 3.0,
                "composite": 3.0,
                "is_unknown": False,
            }
        )

    # Build a minimal Plan-like object with .topics
    class _FakeTopic:
        def __init__(self, topic, skill, questions_):
            self.topic = topic
            self.skill = skill
            self.questions = questions_

    class _FakeQ:
        def __init__(self, level, text):
            self.level = level
            self.text = text

    topics = [
        _FakeTopic(
            f"Topic {i + 1}",
            f"Skill{i + 1}",
            [_FakeQ(2, questions[i])],
        )
        for i in range(n_questions)
    ]

    class _FakePlan:
        pass

    plan = _FakePlan()
    plan.topics = topics

    return {
        "plan": plan,
        "interviewer_lines": questions,
        "exchange_tail": exchange_tail,
        "scored_turns": scored_turns,
        "answered_count": answered_count,
        "closing_text": closing_text,
    }


# ---------------------------------------------------------------------------
# Helper: build a multi-call rls_session mock
# ---------------------------------------------------------------------------
#
# Many service functions open multiple rls_session contexts in sequence.
# We use a list of cursors and a factory that pops them in order.


def _make_sequential_rls(cursors: list[_FakeCursor]):
    """Return a side_effect function that returns successive mock contexts."""
    idx = [0]

    def _factory(user_id: str):
        i = idx[0]
        cur = cursors[i] if i < len(cursors) else cursors[-1]
        idx[0] += 1
        return _make_rls_ctx(cur)

    return _factory


# ---------------------------------------------------------------------------
# Tests: create_session — cap enforcement
# ---------------------------------------------------------------------------


class TestCreateSessionCapEnforcement(unittest.TestCase):

    def _run_create(
        self,
        used_today_count: int,
        target_role=None,
        github=None,
        repo_url=None,
        user_id="user-cap-test",
    ):
        """Call create_session with mocked DB returning used_today_count rows."""
        from api.services.interview_service import create_session

        # _count_today_sessions uses fetchone(); _insert_session uses execute()
        count_cursor = _FakeCursor(fetchone_result=(used_today_count,))
        insert_cursor = _FakeCursor()

        rls_factory = _make_sequential_rls([count_cursor, insert_cursor])
        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            return create_session(
                user_id,
                target_role=target_role,
                github=github,
                repo_url=repo_url,
            )

    def test_cap_reached_raises_cap_reached(self):
        """used_today == INTERVIEW_DAILY_CAP (4) → CapReached raised."""
        from api.services.interview_service import CapReached

        with self.assertRaises(CapReached):
            self._run_create(4)

    def test_cap_above_limit_raises_cap_reached(self):
        """used_today > cap (5 > 4) → CapReached raised."""
        from api.services.interview_service import CapReached

        with self.assertRaises(CapReached):
            self._run_create(5)

    def test_cap_reached_no_insert_emitted(self):
        """When cap is reached, no INSERT into interview_session is executed."""
        from api.services.interview_service import CapReached

        insert_cursor = _FakeCursor()

        count_cursor = _FakeCursor(fetchone_result=(4,))
        rls_factory = _make_sequential_rls([count_cursor, insert_cursor])
        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            from api.services.interview_service import create_session

            try:
                create_session("user-no-insert")
            except Exception:
                pass

        # No INSERT should have been emitted on the insert_cursor.
        insert_sqls = [s for s, _ in insert_cursor.executed if "INSERT" in s.upper()]
        self.assertEqual(insert_sqls, [], "No INSERT should be emitted on cap reached")

    def test_remaining_decrements_on_success(self):
        """used=0 → after create, remaining = INTERVIEW_DAILY_CAP - 1 = 3."""
        result = self._run_create(0)
        self.assertEqual(result["remaining"], 3)

    def test_remaining_zero_on_last_slot(self):
        """used=3 → after create, remaining = 0 (last slot consumed)."""
        result = self._run_create(3)
        self.assertEqual(result["remaining"], 0)

    def test_session_id_returned_as_valid_uuid(self):
        """create_session returns a UUID-shaped session_id string."""
        result = self._run_create(0)
        self.assertIn("session_id", result)
        # Validate UUID format (should not raise).
        parsed = uuid.UUID(result["session_id"])
        self.assertIsNotNone(parsed)

    def test_session_id_in_insert_params(self):
        """The session_id from the INSERT matches the returned session_id."""
        from api.services.interview_service import create_session

        count_cursor = _FakeCursor(fetchone_result=(0,))
        insert_cursor = _FakeCursor()
        rls_factory = _make_sequential_rls([count_cursor, insert_cursor])

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            result = create_session("user-id-check")

        # Find the INSERT statement params.
        insert_rows = [
            params
            for sql, params in insert_cursor.executed
            if "INSERT INTO interview_session" in sql
        ]
        self.assertEqual(len(insert_rows), 1)
        # First param of INSERT is the UUID.
        self.assertEqual(str(insert_rows[0][0]), result["session_id"])

    def test_insert_uses_grounding_status(self):
        """INSERT uses status='grounding' as the initial status."""
        from api.services.interview_service import create_session

        count_cursor = _FakeCursor(fetchone_result=(0,))
        insert_cursor = _FakeCursor()
        rls_factory = _make_sequential_rls([count_cursor, insert_cursor])

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            create_session("user-status-check")

        insert_rows = [
            params
            for sql, params in insert_cursor.executed
            if "INSERT INTO interview_session" in sql
        ]
        self.assertEqual(len(insert_rows), 1)
        # params: (session_id, user_id, status, target_role, github, repo_url)
        self.assertEqual(insert_rows[0][2], "grounding")


# ---------------------------------------------------------------------------
# Tests: isolation — rls_session always called with the right user_id
# ---------------------------------------------------------------------------


class TestCreateSessionIsolation(unittest.TestCase):

    def test_rls_session_always_called_with_correct_user_id(self):
        """Every rls_session call in create_session uses the passed user_id."""
        from api.services.interview_service import create_session

        expected_uid = "user-isolation-999"
        observed_uids: list[str] = []

        count_cursor = _FakeCursor(fetchone_result=(0,))
        insert_cursor = _FakeCursor()
        cursors = [count_cursor, insert_cursor]
        idx = [0]

        def capturing_factory(uid):
            observed_uids.append(uid)
            cur = cursors[idx[0]] if idx[0] < len(cursors) else cursors[-1]
            idx[0] += 1
            return _make_rls_ctx(cur)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=capturing_factory,
        ):
            create_session(expected_uid)

        for uid in observed_uids:
            self.assertEqual(uid, expected_uid,
                             f"rls_session called with wrong user_id: {uid!r}")


# ---------------------------------------------------------------------------
# Tests: run_interview — turn UUIDs are real, not synthetic
# ---------------------------------------------------------------------------


class TestRunInterviewTurnUUIDs(unittest.TestCase):
    """interview_turn rows get real UUIDs, not the graph's synthetic turn-{idx}."""

    def _run(self, n_questions=2, user_id="user-run-1", session_id=None):
        from api.services.interview_service import run_interview

        session_id = session_id or str(uuid.uuid4())

        fake_state = _make_fake_graph_state(n_questions=n_questions)

        # Build a fake compiled graph.
        fake_graph = MagicMock()
        fake_graph.invoke.return_value = fake_state

        fake_llm = _FakeLLM()
        fake_stt = _FakeSTT()

        # We need many cursors: 1 set_live + (n_questions * 2 turns) + n scored remap +
        # 1 write_resume_state (may fail) + set_scoring + finalize_report (mocked).
        # Use a generous pool of dummy cursors.
        cursors = [_FakeCursor() for _ in range(50)]

        all_executed: list[tuple[str, Any]] = []
        idx = [0]

        def capturing_factory(uid):
            cur = cursors[idx[0]] if idx[0] < len(cursors) else _FakeCursor()
            idx[0] += 1
            # Capture all executed SQL.
            original_execute = cur.execute

            def _capture_execute(sql, params=None):
                all_executed.append((sql.strip(), params))
                return original_execute(sql, params)

            cur.execute = _capture_execute
            return _make_rls_ctx(cur)

        with patch(
            "api.services.interview_service.compile_interview_graph",
            return_value=fake_graph,
        ), patch(
            "api.services.interview_service.rls_session",
            side_effect=capturing_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ) as mock_finalize:
            result = run_interview(
                session_id,
                user_id,
                plan=fake_state["plan"],
                dossier="test dossier",
                answers_audio=[b"audio"] * n_questions,
                llm=fake_llm,
                stt=fake_stt,
            )

        return result, all_executed, mock_finalize

    def test_turn_ids_are_valid_uuids(self):
        """Every turn_id in the result is a valid UUID (not 'turn-{idx}')."""
        result, _, _ = self._run(n_questions=2)
        for tid in result["turn_ids"]:
            parsed = uuid.UUID(tid)
            self.assertIsNotNone(parsed)

    def test_turn_ids_not_synthetic(self):
        """No turn_id looks like the graph's synthetic 'turn-N' pattern."""
        result, _, _ = self._run(n_questions=3)
        for tid in result["turn_ids"]:
            self.assertFalse(
                tid.startswith("turn-"),
                f"turn_id looks synthetic: {tid!r}",
            )

    def test_turn_ids_count_matches_questions(self):
        """One student turn_id per planned question."""
        result, _, _ = self._run(n_questions=3)
        self.assertEqual(len(result["turn_ids"]), 3)

    def test_insert_turns_emitted(self):
        """interview_turn INSERTs are emitted (2 per question: interviewer + student)."""
        _, all_executed, _ = self._run(n_questions=2)
        turn_inserts = [
            sql for sql, _ in all_executed
            if "INSERT INTO interview_turn" in sql
        ]
        # 2 questions * 2 turns each = 4 turn rows
        self.assertEqual(len(turn_inserts), 4)

    def test_scored_turn_remap_update_emitted(self):
        """UPDATE answer_score is emitted for each scored turn to remap synthetic IDs."""
        _, all_executed, _ = self._run(n_questions=2)
        remap_updates = [
            sql for sql, _ in all_executed
            if "UPDATE answer_score" in sql
        ]
        self.assertEqual(len(remap_updates), 2)

    def test_finalize_report_called_once(self):
        """finalize_report is called exactly once per run_interview call."""
        _, _, mock_finalize = self._run()
        mock_finalize.assert_called_once()

    def test_answered_count_in_result(self):
        """answered_count is propagated from the graph's final state."""
        result, _, _ = self._run(n_questions=2, user_id="user-count")
        self.assertEqual(result["answered_count"], 2)

    def test_closing_text_in_result(self):
        """closing_text is propagated from the graph's final state."""
        result, _, _ = self._run()
        self.assertEqual(result["closing_text"], "Thank you for your time.")


# ---------------------------------------------------------------------------
# Tests: run_interview — isolation
# ---------------------------------------------------------------------------


class TestRunInterviewIsolation(unittest.TestCase):

    def test_rls_session_always_called_with_correct_user_id(self):
        """Every rls_session call in run_interview uses the passed user_id."""
        from api.services.interview_service import run_interview

        expected_uid = "user-run-isolation"
        observed_uids: list[str] = []
        fake_state = _make_fake_graph_state(n_questions=1)
        fake_graph = MagicMock()
        fake_graph.invoke.return_value = fake_state

        def capturing_factory(uid):
            observed_uids.append(uid)
            return _make_rls_ctx(_FakeCursor())

        with patch(
            "api.services.interview_service.compile_interview_graph",
            return_value=fake_graph,
        ), patch(
            "api.services.interview_service.rls_session",
            side_effect=capturing_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ):
            run_interview(
                str(uuid.uuid4()),
                expected_uid,
                plan=fake_state["plan"],
                dossier="d",
                answers_audio=[b"a"],
                llm=_FakeLLM(),
                stt=_FakeSTT(),
            )

        for uid in observed_uids:
            self.assertEqual(uid, expected_uid,
                             f"rls_session called with wrong user_id: {uid!r}")


# ---------------------------------------------------------------------------
# Tests: resume_session
# ---------------------------------------------------------------------------


class TestResumeSessionWithinWindow(unittest.TestCase):
    """resume_session within the 10-minute window returns restored state."""

    def _make_session_row(
        self,
        session_id: str,
        user_id: str,
        started_at: datetime,
        resume_state: dict | None = None,
    ) -> _FakeCursor:
        """Build a cursor whose fetchone returns a valid session row."""
        resume_json = json.dumps(resume_state) if resume_state else None
        cursor = _FakeCursor(
            fetchone_result=(
                session_id,
                user_id,
                "live",
                started_at,
                None,
                resume_json,
            )
        )
        return cursor

    def test_within_window_returns_state(self):
        """started_at = 5 min ago → within window, returns resume_state."""
        from api.services.interview_service import resume_session

        now = datetime.now(timezone.utc)
        started_at = now - timedelta(minutes=5)
        session_id = str(uuid.uuid4())
        user_id = "user-resume-1"

        resume_state = {
            "topic_index": 2,
            "last_question": "What is a Kubernetes pod?",
            "exchange_tail": [["Q1", "A1"], ["Q2", "A2"]],
            "updated_at": started_at.isoformat(),
        }

        cursor = self._make_session_row(session_id, user_id, started_at, resume_state)

        def rls_factory(uid):
            return _make_rls_ctx(cursor)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            result = resume_session(session_id, user_id)

        self.assertEqual(result["topic_index"], 2)
        self.assertEqual(result["last_question"], "What is a Kubernetes pod?")
        self.assertEqual(result["exchange_tail"], [["Q1", "A1"], ["Q2", "A2"]])

    def test_within_window_exact_boundary(self):
        """started_at = exactly 9 min 59 s ago → still within window."""
        from api.services.interview_service import resume_session

        now = datetime.now(timezone.utc)
        started_at = now - timedelta(minutes=9, seconds=59)
        session_id = str(uuid.uuid4())
        user_id = "user-resume-boundary"

        resume_state = {"topic_index": 1, "last_question": "Q?", "exchange_tail": []}
        cursor = self._make_session_row(session_id, user_id, started_at, resume_state)

        def rls_factory(uid):
            return _make_rls_ctx(cursor)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            result = resume_session(session_id, user_id)

        self.assertEqual(result["topic_index"], 1)

    def test_resume_state_none_returns_empty(self):
        """resume_state = None (column missing / never written) → empty dict."""
        from api.services.interview_service import resume_session

        now = datetime.now(timezone.utc)
        started_at = now - timedelta(minutes=1)
        session_id = str(uuid.uuid4())
        user_id = "user-resume-empty"

        # resume_state is None
        cursor = self._make_session_row(session_id, user_id, started_at, None)

        def rls_factory(uid):
            return _make_rls_ctx(cursor)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            result = resume_session(session_id, user_id)

        self.assertEqual(result["topic_index"], 0)
        self.assertEqual(result["last_question"], "")
        self.assertEqual(result["exchange_tail"], [])


class TestResumeSessionExpired(unittest.TestCase):
    """resume_session after the 10-minute window → SessionExpired."""

    def _make_session_row(
        self,
        session_id: str,
        user_id: str,
        started_at: datetime,
    ) -> _FakeCursor:
        cursor = _FakeCursor(
            fetchone_result=(session_id, user_id, "live", started_at, None, None)
        )
        return cursor

    def test_after_window_raises_session_expired(self):
        """started_at = 11 min ago → SessionExpired raised."""
        from api.services.interview_service import SessionExpired, resume_session

        now = datetime.now(timezone.utc)
        started_at = now - timedelta(minutes=11)
        session_id = str(uuid.uuid4())
        user_id = "user-expired-1"

        read_cursor = self._make_session_row(session_id, user_id, started_at)
        # Second cursor for the incomplete-status UPDATE.
        update_cursor = _FakeCursor()
        rls_factory = _make_sequential_rls([read_cursor, update_cursor])

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            with self.assertRaises(SessionExpired):
                resume_session(session_id, user_id)

    def test_after_window_session_marked_incomplete(self):
        """When expired, an UPDATE to status='incomplete' is emitted."""
        from api.services.interview_service import SessionExpired, resume_session

        now = datetime.now(timezone.utc)
        started_at = now - timedelta(minutes=11)
        session_id = str(uuid.uuid4())
        user_id = "user-expired-2"

        read_cursor = self._make_session_row(session_id, user_id, started_at)
        update_cursor = _FakeCursor()
        rls_factory = _make_sequential_rls([read_cursor, update_cursor])

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            try:
                resume_session(session_id, user_id)
            except Exception:
                pass

        # The UPDATE should reference 'incomplete'.
        incomplete_updates = [
            params
            for sql, params in update_cursor.executed
            if "UPDATE interview_session" in sql and params and "incomplete" in str(params)
        ]
        self.assertGreater(
            len(incomplete_updates), 0,
            "Expected an UPDATE to 'incomplete' after window expiry",
        )

    def test_started_at_none_raises_session_expired(self):
        """started_at = None → session was never started → SessionExpired."""
        from api.services.interview_service import SessionExpired, resume_session

        session_id = str(uuid.uuid4())
        user_id = "user-never-started"

        # started_at is None (index 3 in the row tuple)
        read_cursor = _FakeCursor(
            fetchone_result=(session_id, user_id, "grounding", None, None, None)
        )
        update_cursor = _FakeCursor()
        rls_factory = _make_sequential_rls([read_cursor, update_cursor])

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            with self.assertRaises(SessionExpired):
                resume_session(session_id, user_id)


class TestResumeSessionNotFound(unittest.TestCase):

    def test_session_not_found_raises(self):
        """When fetchone returns None, SessionNotFound is raised."""
        from api.services.interview_service import SessionNotFound, resume_session

        session_id = str(uuid.uuid4())
        user_id = "user-notfound"

        # fetchone returns None → session not found
        cursor = _FakeCursor(fetchone_result=None)

        def rls_factory(uid):
            return _make_rls_ctx(cursor)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ):
            with self.assertRaises(SessionNotFound):
                resume_session(session_id, user_id)


# ---------------------------------------------------------------------------
# Tests: end_session — finalize_report invoked
# ---------------------------------------------------------------------------


class TestEndSession(unittest.TestCase):

    def test_finalize_report_invoked_on_end(self):
        """end_session calls finalize_report exactly once."""
        from api.services.interview_service import end_session

        session_id = str(uuid.uuid4())
        user_id = "user-end-1"

        update_cursor = _FakeCursor()

        def rls_factory(uid):
            return _make_rls_ctx(update_cursor)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ) as mock_finalize:
            end_session(session_id, user_id)

        mock_finalize.assert_called_once()

    def test_end_session_emits_status_update(self):
        """end_session emits an UPDATE to interview_session."""
        from api.services.interview_service import end_session

        session_id = str(uuid.uuid4())
        user_id = "user-end-2"

        all_executed: list[tuple[str, Any]] = []
        idx = [0]
        cursors = [_FakeCursor() for _ in range(5)]

        def capturing_factory(uid):
            cur = cursors[idx[0]] if idx[0] < len(cursors) else _FakeCursor()
            idx[0] += 1
            original_execute = cur.execute

            def _cap(sql, params=None):
                all_executed.append((sql.strip(), params))
                return original_execute(sql, params)

            cur.execute = _cap
            return _make_rls_ctx(cur)

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=capturing_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ):
            end_session(session_id, user_id)

        update_sqls = [
            sql for sql, _ in all_executed
            if "UPDATE interview_session" in sql
        ]
        self.assertGreater(len(update_sqls), 0, "Expected at least one UPDATE to interview_session")

    def test_end_session_isolation(self):
        """rls_session is called with the correct user_id in end_session."""
        from api.services.interview_service import end_session

        expected_uid = "user-end-iso"
        observed_uids: list[str] = []

        def capturing_factory(uid):
            observed_uids.append(uid)
            return _make_rls_ctx(_FakeCursor())

        with patch(
            "api.services.interview_service.rls_session",
            side_effect=capturing_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ):
            end_session(str(uuid.uuid4()), expected_uid)

        for uid in observed_uids:
            self.assertEqual(uid, expected_uid,
                             f"rls_session called with wrong user_id: {uid!r}")


# ---------------------------------------------------------------------------
# Tests: no langgraph import in interview_service
# ---------------------------------------------------------------------------


class TestNoLangGraphImport(unittest.TestCase):

    def test_langgraph_not_imported_in_interview_service(self):
        """interview_service must not contain an actual 'import langgraph' statement
        (Constitution §3.2).  Docstring/comment references are allowed."""
        import inspect
        import api.services.interview_service as svc_module

        source = inspect.getsource(svc_module)
        # Only flag lines where the stripped line starts with 'import langgraph'
        # or 'from langgraph' — i.e., actual Python import statements.
        import_lines = [
            line.strip()
            for line in source.splitlines()
            if (
                line.strip().startswith("import langgraph")
                or line.strip().startswith("from langgraph")
            )
        ]
        self.assertEqual(
            import_lines,
            [],
            f"Found langgraph import statement in interview_service: {import_lines}",
        )


# ---------------------------------------------------------------------------
# Tests: graph state input keys
# ---------------------------------------------------------------------------


class TestRunInterviewGraphInputKeys(unittest.TestCase):
    """run_interview passes the correct keys to graph.invoke."""

    def test_required_state_keys_passed_to_graph(self):
        """plan, dossier, user_id, answers_audio, llm, stt are all in graph input."""
        from api.services.interview_service import run_interview

        fake_state = _make_fake_graph_state(n_questions=1)
        fake_graph = MagicMock()
        fake_graph.invoke.return_value = fake_state

        def rls_factory(uid):
            return _make_rls_ctx(_FakeCursor())

        with patch(
            "api.services.interview_service.compile_interview_graph",
            return_value=fake_graph,
        ), patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ):
            run_interview(
                str(uuid.uuid4()),
                "user-state-keys",
                plan=fake_state["plan"],
                dossier="my dossier",
                answers_audio=[b"audio"],
                llm=_FakeLLM(),
                stt=_FakeSTT(),
                role="Backend Engineer",
                vocab=["Python", "FastAPI"],
            )

        called_state = fake_graph.invoke.call_args[0][0]
        self.assertIn("plan", called_state)
        self.assertIn("dossier", called_state)
        self.assertIn("user_id", called_state)
        self.assertIn("answers_audio", called_state)
        self.assertIn("llm", called_state)
        self.assertIn("stt", called_state)
        self.assertIn("role", called_state)
        self.assertIn("vocab", called_state)

    def test_dossier_value_passed_correctly(self):
        """The dossier string passed to run_interview reaches graph.invoke."""
        from api.services.interview_service import run_interview

        fake_state = _make_fake_graph_state(n_questions=1)
        fake_graph = MagicMock()
        fake_graph.invoke.return_value = fake_state
        my_dossier = "unique dossier for key test"

        def rls_factory(uid):
            return _make_rls_ctx(_FakeCursor())

        with patch(
            "api.services.interview_service.compile_interview_graph",
            return_value=fake_graph,
        ), patch(
            "api.services.interview_service.rls_session",
            side_effect=rls_factory,
        ), patch(
            "api.services.interview_service.finalize_report",
        ):
            run_interview(
                str(uuid.uuid4()),
                "user-dossier",
                plan=fake_state["plan"],
                dossier=my_dossier,
                answers_audio=[b"a"],
                llm=_FakeLLM(),
                stt=_FakeSTT(),
            )

        called_state = fake_graph.invoke.call_args[0][0]
        self.assertEqual(called_state["dossier"], my_dossier)


if __name__ == "__main__":
    unittest.main()
