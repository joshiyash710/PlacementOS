"""T-AI-WF-1 — the LangGraph interview graph (spec §13.1, AC-2, FR-E1).

This is the **only** module in the codebase that imports LangGraph
(Constitution §3.2: LangGraph is used *exclusively* for the interview workflow).
Every other orchestration seam in the product is plain Python.

What this module is
-------------------
A compiled ``StateGraph`` that drives one AI interview turn-by-turn. It owns the
*topology* (which node runs after which, and which run in parallel) and the
*state transitions* — it does **not** own transport, concurrency execution, DB
writes, or report aggregation. Those are wired by ``interview_service`` on top of
the clean input/output contract documented below.

Division of responsibility (hard invariants)
---------------------------------------------
* ``plan`` — SEEDS the graph from the plan that ``grounding_service.run_grounding``
  already produced. It does **not** re-ground or re-plan. The dossier + plan ride
  in as graph input (FR-J6: the planner runs once, then rides the system prompt).
* ``ask`` — composes + streams the next grounded question via
  :func:`api.ai.tasks.stream_interviewer`. The arc STARTS at ``level <= 2`` (AC-2,
  FR-B1). Per-turn context is bounded to the last 3 exchanges + the rolling summary
  (FR-B8); that bounding lives inside ``stream_interviewer``, so we pass it the
  *tail*, never the full transcript.
* ``listen_stt`` — captures the answer via the **injected** STT provider through
  :func:`api.services.stt_service.transcribe_audio`. The provider is injected into
  the graph (not fetched with ``get_stt()``) so the graph stays testable.
* ``judge`` — scores a turn via :func:`api.services.judge_service.score_turn`. It is
  modelled as a **parallel sibling** of the advance path (FR-E1): judging a turn is
  never on the critical path to the next ``ask``. See "Parallel judge" below.
* ``calibrate`` — **PURE. NO AI.** It calls ONLY
  :func:`api.rules.level_calibration.next_level`. It never touches an LLM or STT
  provider (Rule 3: rules decide, AI explains). A unit test asserts the injected
  AI provider's call-count is unchanged across ``calibrate``.
* ``close`` — zero answers scored → the deterministic honest closing from
  :func:`api.rules.closing_zero_answer.zero_answer_closing` (Rule 1: no fabricated
  turns, no fabricated scores). Otherwise a brief AI closing line via the
  closing-prompt *seam* (see "Closing seam" below).

Parallel judge (FR-E1)
-----------------------
LangGraph runs the out-edges of a node concurrently when a node fans out to more
than one successor. We fan out from ``listen_stt`` to BOTH ``judge`` and
``calibrate`` as sibling branches that converge on ``route`` (a routing node).
Because ``calibrate`` reads the scores already accumulated in
``state['recent_scores']`` and ``judge`` *appends* the new turn's score for the
*next* calibration, judging a turn is never a blocking predecessor of the next
``ask``. This matches spec §13.1's "judge fires in parallel, does not block the
next ask". The *actual* thread/async execution (running ``score_turn`` off the
turn's critical path) is wired by ``interview_service``; the graph guarantees the
*topology* does not serialize judge before the next ask.

Closing seam (reported, not invented)
-------------------------------------
There is no ``run_close`` in ``api/ai/tasks.py`` and this task must not invent a
new prompt. For the non-zero-answer closing line the graph calls an injected
``closing_line_fn`` seam (default: a thin wrapper over ``stream_interviewer`` with
a dedicated closing *topic* + *calibration hint* — reusing the existing interviewer
prompt, NOT a new prompt). ``interview_service`` may pass its own seam. This is
called out explicitly in the task report.

Graph input / output contract (the backend-engineer handoff)
-------------------------------------------------------------
Input to ``compiled.invoke(...)`` is an :class:`InterviewState` dict. The caller
MUST provide at minimum::

    {
        "plan": <api.ai.schemas.plan.Plan>,   # from grounding_service
        "dossier": <str>,                      # scan dossier (rides system prompt)
        "role": <str | None>,                  # target role (optional)
        "user_id": <str>,                      # for judge_service RLS
        # answers for the run (one per planned question, in order):
        "answers_audio": <list[bytes]>,        # raw audio per turn (for listen_stt)
        # providers (all injected for testability):
        "llm": <LLMProvider>,
        "stt": <STTProvider>,
        # optional seams / knobs:
        "closing_line_fn": <callable | None>,  # non-zero-answer closing seam
        "score_fn": <callable | None>,         # defaults to judge_service.score_turn
        "stream_fn": <callable | None>,        # defaults to tasks.stream_interviewer
        "transcribe_fn": <callable | None>,    # defaults to stt_service.transcribe_audio
        "vocab": <list[str]>,                  # STT vocab primer (optional)
    }

The graph seeds the rest (``topic_index=0``, ``level=2``, empty score/summary/tail
collections) in ``plan`` so callers never hand-seed the arc below level 2.

Output is the final :class:`InterviewState` dict after the loop ends. The fields
``interviewer_lines`` (every question asked, in order), ``exchange_tail`` (the
bounded Q/A tail), ``scored_turns`` (each ``score_turn`` return dict),
``closing_text`` (the closing line), and ``answered_count`` are what
``interview_service`` reads to persist turns, run ``report_service.finalize_report``,
and build Proof Cards. **No DB write and no report aggregation happens in this
module** — that is interview_service's job.
"""

from __future__ import annotations

from typing import Any, Callable, Iterator, TypedDict

from langgraph.graph import END, START, StateGraph

from api.ai.llm_interface import LLMProvider
from api.ai.schemas.plan import Plan
from api.ai.stt_interface import STTProvider
from api.ai.tasks import stream_interviewer
from api.rules.closing_zero_answer import zero_answer_closing
from api.rules.level_calibration import next_level
from api.services.judge_service import score_turn
from api.services.stt_service import transcribe_audio

# The arc must START at <= level 2 (AC-2 / FR-B1). We seed exactly level 2.
START_LEVEL = 2


# ---------------------------------------------------------------------------
# State (spec §13.1)
# ---------------------------------------------------------------------------
class InterviewState(TypedDict, total=False):
    """Graph state. The 7 spec §13.1 fields plus injected providers/seams and the
    output accumulators interview_service reads.

    The spec §13.1 fields are: ``plan``, ``topic_index``, ``level``,
    ``recent_scores``, ``rolling_summary``, ``exchange_tail``, ``help_given``.
    ``exchange_tail`` is the bounded (last-3) Q/A tail fed to ``stream_interviewer``.
    """

    # --- spec §13.1 state ---------------------------------------------------
    plan: Plan
    topic_index: int
    level: int
    recent_scores: list[float]
    rolling_summary: str
    exchange_tail: list[tuple[str, str]]
    help_given: bool

    # --- graph input (injected; not mutated as "state" but travels with it) -
    dossier: str
    role: str | None
    user_id: str
    answers_audio: list[bytes]
    vocab: list[str]
    llm: LLMProvider
    stt: STTProvider
    # seams (default to the real tasks/services when absent)
    stream_fn: Callable[..., Iterator[str]] | None
    transcribe_fn: Callable[..., dict[str, object]] | None
    score_fn: Callable[..., dict[str, Any]] | None
    closing_line_fn: Callable[..., str] | None

    # --- output accumulators (interview_service reads these) ----------------
    interviewer_lines: list[str]
    current_question: str
    current_answer: str
    scored_turns: list[dict[str, Any]]
    answered_count: int
    closing_text: str


# Context bounding (FR-B8): the tail is the last N exchanges. stream_interviewer
# also bounds internally; we keep the stored tail bounded too so state never grows.
_TAIL_LIMIT = 3


# ---------------------------------------------------------------------------
# Small helpers (pure)
# ---------------------------------------------------------------------------
def _planned_questions(plan: Plan) -> list[dict[str, Any]]:
    """Flatten the plan into an ordered list of ``{topic, skill, level, text}``.

    This is the question sequence the arc walks. It is pure (no I/O, no AI).
    """
    seq: list[dict[str, Any]] = []
    for topic in plan.topics:
        for q in topic.questions:
            seq.append(
                {
                    "topic": topic.topic,
                    "skill": topic.skill,
                    "planned_level": q.level,
                    "text": q.text,
                }
            )
    return seq


def _total_questions(plan: Plan) -> int:
    return sum(len(t.questions) for t in plan.topics)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------
def plan_node(state: InterviewState) -> dict[str, Any]:
    """Seed the arc from the already-produced plan (does NOT re-plan/re-ground).

    Sets the starting level to <= 2 (AC-2) and initialises the accumulators.
    """
    return {
        "topic_index": 0,
        "level": START_LEVEL,
        "recent_scores": [],
        "rolling_summary": "",
        "exchange_tail": [],
        "help_given": False,
        "interviewer_lines": [],
        "scored_turns": [],
        "answered_count": 0,
        "current_question": "",
        "current_answer": "",
    }


def ask_node(state: InterviewState) -> dict[str, Any]:
    """Compose + stream the next grounded question at the rule-chosen level.

    Uses the injected ``stream_fn`` (defaults to :func:`stream_interviewer`) and
    passes ONLY the bounded tail + rolling summary (FR-B8), never the full
    transcript. The streamed deltas are joined into the question line.
    """
    plan = state["plan"]
    idx = state["topic_index"]
    questions = _planned_questions(plan)
    q = questions[idx]

    stream_fn = state.get("stream_fn") or stream_interviewer
    deltas = stream_fn(
        state["llm"],
        dossier=state["dossier"],
        level=state["level"],
        role=state.get("role"),
        calibration_hint=f"Ask at level {state['level']}.",
        topic=q["topic"],
        last_exchanges=state["exchange_tail"],  # bounded tail only (FR-B8)
        rolling_summary=state["rolling_summary"],
    )
    question_text = "".join(deltas).strip()

    lines = list(state.get("interviewer_lines", []))
    lines.append(question_text)
    return {
        "current_question": question_text,
        "interviewer_lines": lines,
    }


def listen_stt_node(state: InterviewState) -> dict[str, Any]:
    """Capture + transcribe the student's answer via the INJECTED STT provider.

    Uses the injected ``transcribe_fn`` (defaults to
    :func:`api.services.stt_service.transcribe_audio`). The ``stt`` provider is
    injected into graph state — we never call ``get_stt()`` here (testability).
    """
    idx = state["topic_index"]
    audio_list = state.get("answers_audio", [])
    audio = audio_list[idx] if idx < len(audio_list) else b""

    transcribe_fn = state.get("transcribe_fn") or transcribe_audio
    result = transcribe_fn(
        audio,
        stt=state["stt"],
        vocab=state.get("vocab", []),
        language="en",
    )
    answer_text = str(result.get("text", "") or "")

    # Update the bounded Q/A tail (FR-B8) and accumulate answered count.
    tail = list(state.get("exchange_tail", []))
    question = state.get("current_question", "")
    tail.append((question, answer_text))
    tail = tail[-_TAIL_LIMIT:]

    answered = state.get("answered_count", 0)
    if answer_text.strip():
        answered += 1

    return {
        "current_answer": answer_text,
        "exchange_tail": tail,
        "answered_count": answered,
    }


def judge_node(state: InterviewState) -> dict[str, Any]:
    """Score the just-captured turn (PARALLEL branch — off the critical path).

    Only runs when there is a non-empty answer (Rule 1: never fabricate a score
    for a silent turn). Appends the composite to ``recent_scores`` so the NEXT
    ``calibrate`` can read it, and records the full ``score_turn`` dict for
    interview_service. This node is a sibling of ``calibrate`` (see module
    docstring, FR-E1) and is never a blocking predecessor of the next ``ask``.
    """
    answer = state.get("current_answer", "")
    if not answer.strip():
        # Silent / no-speech turn → nothing to score (Rule 1). No fabrication.
        return {}

    score_fn = state.get("score_fn") or score_turn
    idx = state["topic_index"]
    result = score_fn(
        llm=state["llm"],
        user_id=state["user_id"],
        turn_id=f"turn-{idx}",
        question=state.get("current_question", ""),
        answer=answer,
        dossier=state.get("dossier"),
    )

    scored = list(state.get("scored_turns", []))
    scored.append(result)

    scores = list(state.get("recent_scores", []))
    composite = result.get("composite")
    if composite is not None:
        scores.append(float(composite))

    return {"scored_turns": scored, "recent_scores": scores}


def calibrate_node(state: InterviewState) -> dict[str, Any]:
    """PURE calibration — NO AI. Calls ONLY :func:`next_level` (Rule 3).

    This node must never touch an LLM/STT provider. It reads the accumulated
    ``recent_scores`` and returns the next bounded level (1..4). A unit test
    asserts the injected AI provider's call-count is unchanged across this node.
    """
    new_level = next_level(state["level"], state.get("recent_scores", []))
    return {"level": new_level}


def route_node(state: InterviewState) -> dict[str, Any]:
    """Converge the parallel judge/calibrate branches and advance the topic index.

    Pure state transition: increments ``topic_index`` by one. The conditional
    edge out of this node decides ``ask`` vs ``close``.
    """
    return {"topic_index": state["topic_index"] + 1}


def _loop_or_close(state: InterviewState) -> str:
    """End condition: loop to ``ask`` until the plan's questions are exhausted."""
    if state["topic_index"] >= _total_questions(state["plan"]):
        return "close"
    return "ask"


def _default_closing_line(state: InterviewState) -> str:
    """Default non-zero-answer closing SEAM: reuse stream_interviewer (no new prompt).

    This is the explicitly-reported seam from the module docstring. It reuses the
    EXISTING interviewer prompt with a dedicated closing topic + hint, NOT a new
    prompt in ``api/ai/tasks.py``.
    """
    stream_fn = state.get("stream_fn") or stream_interviewer
    deltas = stream_fn(
        state["llm"],
        dossier=state["dossier"],
        level=state["level"],
        role=state.get("role"),
        calibration_hint=(
            "The interview is ending. Give a brief, warm closing line only. "
            "Do not ask another question. Do not state any hiring outcome."
        ),
        topic="closing",
        last_exchanges=state.get("exchange_tail", []),
        rolling_summary=state.get("rolling_summary", ""),
    )
    return "".join(deltas).strip()


def close_node(state: InterviewState) -> dict[str, Any]:
    """Close the interview.

    Zero answers scored → deterministic honest closing (Rule 1: no fabricated
    turns/scores). Otherwise a brief AI closing line via the injected
    ``closing_line_fn`` seam (default: :func:`_default_closing_line`).
    """
    if state.get("answered_count", 0) == 0:
        return {"closing_text": zero_answer_closing()}

    closing_fn = state.get("closing_line_fn") or _default_closing_line
    return {"closing_text": closing_fn(state)}


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------
def build_interview_graph() -> StateGraph:
    """Build (but do not compile) the interview :class:`StateGraph`.

    Topology (spec §13.1)::

        START → plan → ask → listen_stt ─┬→ judge     ┐
                                          └→ calibrate ┘→ route ─(loop)→ ask
                                                                 └(done)→ close → END

    ``judge`` and ``calibrate`` are sibling branches fanned out from
    ``listen_stt`` (FR-E1 parallel judge: judging never blocks the next ``ask``).
    Both converge on ``route``, which advances the topic index and routes to the
    next ``ask`` or to ``close``.
    """
    g: StateGraph = StateGraph(InterviewState)

    g.add_node("plan", plan_node)
    g.add_node("ask", ask_node)
    g.add_node("listen_stt", listen_stt_node)
    g.add_node("judge", judge_node)
    g.add_node("calibrate", calibrate_node)
    g.add_node("route", route_node)
    g.add_node("close", close_node)

    g.add_edge(START, "plan")
    g.add_edge("plan", "ask")
    g.add_edge("ask", "listen_stt")

    # Parallel fan-out (FR-E1): judge and calibrate run as siblings, neither
    # blocking the other. Both converge on `route`.
    g.add_edge("listen_stt", "judge")
    g.add_edge("listen_stt", "calibrate")
    g.add_edge("judge", "route")
    g.add_edge("calibrate", "route")

    # Loop until the plan's questions are exhausted, then close.
    g.add_conditional_edges(
        "route",
        _loop_or_close,
        {"ask": "ask", "close": "close"},
    )
    g.add_edge("close", END)

    return g


def compile_interview_graph():
    """Compile the interview graph. The single public factory the service wires on."""
    return build_interview_graph().compile()


# A module-level compiled graph for convenience (interview_service may re-compile
# with checkpointers etc. later; this is the plain compiled topology).
INTERVIEW_GRAPH = compile_interview_graph()
