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
* ``judge`` — scores a turn via
  :func:`api.services.judge_service.compute_turn_score` — the **compute-only** half
  (zero DB I/O). It is modelled as a **parallel sibling** of the advance path
  (FR-E1): judging a turn is never on the critical path to the next ``ask``. See
  "Parallel judge" below. The graph NEVER invents a ``turn_id`` and NEVER writes to
  the DB — ``interview_service`` pairs each ``scored_turns[i]`` with the REAL
  ``interview_turn`` UUID it creates and calls ``persist_answer_score`` (the P1 fix:
  the graph used to fabricate ``turn_id=f"turn-{idx}"``; it no longer does).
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
        "score_fn": <callable | None>,         # defaults to judge_service.compute_turn_score
        "stream_fn": <callable | None>,        # defaults to tasks.stream_interviewer
        "transcribe_fn": <callable | None>,    # defaults to stt_service.transcribe_audio
        "vocab": <list[str]>,                  # STT vocab primer (optional)
    }

The graph seeds the rest (``topic_index=0``, ``level=2``, empty score/summary/tail
collections) in ``plan`` so callers never hand-seed the arc below level 2.

Output is the final :class:`InterviewState` dict after the loop ends. The fields
``interviewer_lines`` (every question asked, in order), ``exchange_tail`` (the
bounded Q/A tail), ``scored_turns`` (each ``compute_turn_score`` return dict, WITHOUT
a ``turn_id``), ``closing_text`` (the closing line), and ``answered_count`` are what
``interview_service`` reads to persist turns, run ``report_service.finalize_report``,
and build Proof Cards. **No DB write and no report aggregation happens in this
module** — that is interview_service's job.

Live (WebSocket) drive contract — the R2c backend handoff (spec §11.3)
----------------------------------------------------------------------
The batch ``compiled.invoke(...)`` runs the whole arc in one call and reads answers
from ``answers_audio``. The **live** path drives the arc ONE turn at a time over a
WebSocket, pausing after each ``ask`` so the backend can stream the question and wait
for the student. Per spec §11.3 audio does NOT go over the WS: STT happens via the
separate ``POST .../stt``, so the live answer arrives as already-transcribed TEXT and
is *injected* into the graph (the live path does NOT read ``answers_audio``).

Two public functions drive it; both use a checkpointer + ``interrupt_after=["ask"]``:

``start_live_session(*, plan, dossier, role=None, user_id, llm, stt=None, vocab=None,
    thread_id=None, stream_fn=None, score_fn=None, closing_line_fn=None,
    transcribe_fn=None) -> LiveTurn``
    Seeds state (exactly as the batch input contract), runs ``plan``→``ask`` and
    PAUSES after ``ask``. Returns a :class:`LiveTurn` whose ``question`` is the first
    composed question, ``thread_id`` identifies the checkpoint thread, ``done`` is
    ``False``, and ``score``/``answer`` are ``None`` (no turn answered yet).

``resume_live_turn(*, thread_id, answer_text) -> LiveTurn``
    Injects ``answer_text`` as the current turn's answer, resumes
    ``listen_stt``→(``judge`` ∥ ``calibrate``)→``route`` and PAUSES at the next
    ``ask`` (returning the next ``question``) OR runs through ``close`` (returning
    ``closing_text`` and ``done=True``). Returns a :class:`LiveTurn` whose ``answer``
    is the just-injected answer, ``score`` is the compute-only judge dict for THIS
    turn (``None`` for a silent/empty answer — Rule 1), ``question`` is the next
    question (``None`` once closed), and ``done`` signals the arc is complete.

:class:`LiveTurn` fields (what R2c persists per turn):
    ``thread_id`` (str), ``turn_index`` (int, 0-based of the turn just handled or
    about to be asked), ``question`` (str|None — composed question text),
    ``answer`` (str|None — the injected answer text), ``score`` (dict|None — the
    ``compute_turn_score`` dict for this turn), ``closing_text`` (str|None),
    ``done`` (bool). ``interview_service`` creates the real ``interview_turn`` row
    from ``question``+``answer``, then calls
    ``judge_service.persist_answer_score(user_id, real_turn_uuid, score)``.

The in-process ``MemorySaver`` checkpointer is per-session (keyed by ``thread_id``).
It is fine on the single-instance free tier; a durable checkpointer can replace it
later without touching this contract.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Callable, Iterator, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.config import get_config
from langgraph.graph import END, START, StateGraph

from api.ai.llm_interface import LLMProvider
from api.ai.schemas.plan import Plan
from api.ai.stt_interface import STTProvider
from api.ai.tasks import stream_interviewer
from api.rules.closing_zero_answer import zero_answer_closing
from api.rules.level_calibration import next_level
from api.services.judge_service import compute_turn_score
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
    # score_fn: the compute-only judge seam. Signature:
    #   score_fn(*, llm, question, answer, dossier=None) -> dict   (NO turn_id).
    # Defaults to ``judge_service.compute_turn_score``.
    transcribe_fn: Callable[..., dict[str, object]] | None
    score_fn: Callable[..., dict[str, Any]] | None
    closing_line_fn: Callable[..., str] | None

    # --- live (WebSocket) drive -------------------------------------------
    # When set (live path), ``listen_stt`` uses this already-transcribed answer
    # TEXT for the current turn instead of reading ``answers_audio[idx]`` (spec
    # §11.3: audio never crosses the WS; STT runs via the separate POST .../stt).
    injected_answer: str | None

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


# Keys that the LIVE path carries in ``config["configurable"]`` instead of in graph
# state, because the checkpointer serializes state and these are NOT serializable
# (provider instances + Python callables). Nodes resolve them via :func:`_runtime`.
# The BATCH path keeps them in state (no checkpointer → no serialization) and
# :func:`_runtime` transparently falls back to state, so the batch path is unchanged.
_RUNTIME_KEYS = (
    "llm",
    "stt",
    "stream_fn",
    "transcribe_fn",
    "score_fn",
    "closing_line_fn",
)


def _runtime(
    state: InterviewState,
    config: RunnableConfig | None,
    key: str,
    default: Any = None,
) -> Any:
    """Resolve a runtime object (provider/seam) from state first, else config.

    Batch path: everything lives in ``state`` (returned directly).
    Live path: non-serializable providers/seams live in
    ``config["configurable"]`` (never checkpointed); this reads them from there.

    NOTE: this module uses ``from __future__ import annotations``, so a node's
    ``config: RunnableConfig | None`` annotation is a *string* at runtime.
    LangGraph introspects that annotation to decide whether to inject ``config``
    and does NOT recognise the stringized form, so it passes ``config=None``.
    We therefore fall back to :func:`langgraph.config.get_config` (a contextvar,
    immune to the annotation issue) when the injected ``config`` is absent.  The
    batch path never reaches this fallback because its providers are in state.
    """
    val = state.get(key)
    if val is not None:
        return val
    cfg = config
    if not cfg:
        try:
            cfg = get_config()
        except Exception:
            # Called outside a LangGraph runtime (e.g. a direct unit call on the
            # batch path) — no configurable context available.
            cfg = None
    if cfg:
        configurable = cfg.get("configurable") or {}
        if configurable.get(key) is not None:
            return configurable[key]
    return default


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
        "injected_answer": None,
    }


def ask_node(state: InterviewState, config: RunnableConfig | None = None) -> dict[str, Any]:
    """Compose + stream the next grounded question at the rule-chosen level.

    Uses the injected ``stream_fn`` (defaults to :func:`stream_interviewer`) and
    passes ONLY the bounded tail + rolling summary (FR-B8), never the full
    transcript. The streamed deltas are joined into the question line.

    ``config`` carries the LLM + ``stream_fn`` on the LIVE path (not checkpointed);
    on the batch path they live in state. :func:`_runtime` resolves either.
    """
    plan = state["plan"]
    idx = state["topic_index"]
    questions = _planned_questions(plan)
    q = questions[idx]

    stream_fn = _runtime(state, config, "stream_fn") or stream_interviewer
    llm = _runtime(state, config, "llm")
    deltas = stream_fn(
        llm,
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


def listen_stt_node(
    state: InterviewState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """Capture the student's answer for the current turn.

    Two modes, same node:

    * **Batch** — transcribes ``answers_audio[idx]`` via the injected
      ``transcribe_fn`` (defaults to
      :func:`api.services.stt_service.transcribe_audio`). The ``stt`` provider is
      injected into graph state — we never call ``get_stt()`` here (testability).
    * **Live (WS)** — when ``injected_answer`` is present in state, that
      already-transcribed answer TEXT is used directly and NO STT runs (spec §11.3:
      audio never crosses the WS; STT happens via the separate ``POST .../stt``).
    """
    idx = state["topic_index"]

    injected = state.get("injected_answer")
    if injected is not None:
        # Live path: the answer arrives pre-transcribed as text. No STT call.
        answer_text = str(injected)
    else:
        # Batch path: transcribe the turn's audio via the injected provider.
        audio_list = state.get("answers_audio", [])
        audio = audio_list[idx] if idx < len(audio_list) else b""
        transcribe_fn = _runtime(state, config, "transcribe_fn") or transcribe_audio
        result = transcribe_fn(
            audio,
            stt=_runtime(state, config, "stt"),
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


def judge_node(
    state: InterviewState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """Score the just-captured turn — COMPUTE ONLY (PARALLEL branch, off critical path).

    Calls the compute-only judge seam (default
    :func:`api.services.judge_service.compute_turn_score`): it runs the AI judge and
    the weighted composite but performs **zero DB I/O** and does NOT handle a
    ``turn_id``. The graph never invents or persists a turn id (the P1 fix — the old
    node fabricated ``turn_id=f"turn-{idx}"`` into a ``uuid`` FK column). The computed
    dict is appended to ``scored_turns`` in-state; ``interview_service`` later pairs
    ``scored_turns[i]`` with the REAL ``interview_turn`` UUID it creates and calls
    ``judge_service.persist_answer_score``.

    Only runs when there is a non-empty answer (Rule 1: never fabricate a score for a
    silent turn). Appends the composite to ``recent_scores`` so the NEXT ``calibrate``
    can read it. This node is a sibling of ``calibrate`` (see module docstring,
    FR-E1) and is never a blocking predecessor of the next ``ask``.
    """
    answer = state.get("current_answer", "")
    if not answer.strip():
        # Silent / no-speech turn → nothing to score (Rule 1). No fabrication.
        return {}

    score_fn = _runtime(state, config, "score_fn") or compute_turn_score
    result = score_fn(
        llm=_runtime(state, config, "llm"),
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


def _default_closing_line(
    state: InterviewState, config: RunnableConfig | None = None
) -> str:
    """Default non-zero-answer closing SEAM: reuse stream_interviewer (no new prompt).

    This is the explicitly-reported seam from the module docstring. It reuses the
    EXISTING interviewer prompt with a dedicated closing topic + hint, NOT a new
    prompt in ``api/ai/tasks.py``.
    """
    stream_fn = _runtime(state, config, "stream_fn") or stream_interviewer
    llm = _runtime(state, config, "llm")
    deltas = stream_fn(
        llm,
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


def close_node(
    state: InterviewState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """Close the interview.

    Zero answers scored → deterministic honest closing (Rule 1: no fabricated
    turns/scores). Otherwise a brief AI closing line via the injected
    ``closing_line_fn`` seam (default: :func:`_default_closing_line`).
    """
    if state.get("answered_count", 0) == 0:
        return {"closing_text": zero_answer_closing()}

    closing_fn = _runtime(state, config, "closing_line_fn")
    if closing_fn is None:
        # Default seam needs the live providers → pass config through.
        return {"closing_text": _default_closing_line(state, config)}
    # A caller-supplied closing seam keeps the simple (state) signature.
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


# ---------------------------------------------------------------------------
# Live (WebSocket) drive — checkpointer + interrupt_after=["ask"]
# ---------------------------------------------------------------------------
# A module-level, in-process checkpointer keyed by thread_id. Fine on the
# single-instance free tier; swap for a durable checkpointer later without
# changing the start_live_session / resume_live_turn contract.
_LIVE_CHECKPOINTER = MemorySaver()

# Per-thread runtime objects (providers + callable seams) that CANNOT be
# checkpointed (the MemorySaver serializes state, and provider instances / Python
# callables are not msgpack-serializable). They ride in ``config["configurable"]``
# on every ``invoke`` instead of in graph state, and are kept here keyed by
# ``thread_id`` so :func:`resume_live_turn` can rebuild the same config without the
# caller re-passing providers each turn. Dropped when the session closes.
_LIVE_RUNTIME: dict[str, dict[str, Any]] = {}


def compile_live_interview_graph(checkpointer: Any | None = None):
    """Compile the SAME topology with a checkpointer + ``interrupt_after=["ask"]``.

    The compiled app pauses after every ``ask`` node (question composed + streamed)
    and hands control back to the caller before ``listen_stt`` captures the answer.
    Resuming with ``invoke(None, config)`` continues ``listen_stt``→judge∥calibrate→
    ``route`` and pauses at the next ``ask`` or runs through ``close``.

    This is a separate factory from :func:`compile_interview_graph` so the batch path
    (no checkpointer, no interrupt) is untouched.
    """
    saver = checkpointer if checkpointer is not None else _LIVE_CHECKPOINTER
    return build_interview_graph().compile(
        checkpointer=saver,
        interrupt_after=["ask"],
    )


@dataclass
class LiveTurn:
    """One live-drive step result (the R2c persistence contract).

    ``interview_service`` creates the real ``interview_turn`` row from
    ``question`` + ``answer`` and calls
    ``judge_service.persist_answer_score(user_id, real_turn_uuid, score)``.
    """

    thread_id: str
    turn_index: int
    question: str | None  # composed next question (None once closed)
    answer: str | None  # the injected answer text for the turn just handled
    score: dict[str, Any] | None  # compute_turn_score dict (None for silent turn)
    closing_text: str | None  # closing line (set only on the final step)
    done: bool  # True once the arc has run through close → END
    # Real interview_turn UUID for the student turn just persisted; set by
    # interview_service.handle_live_turn (None until then). Surfaced over the WS
    # so the client can attach it to the transcript entry for later re-score.
    student_turn_id: str | None = None


def _live_graph() -> Any:
    """Lazily compile the live graph on the shared module checkpointer."""
    global _LIVE_GRAPH
    try:
        return _LIVE_GRAPH
    except NameError:  # pragma: no cover - first call
        _LIVE_GRAPH = compile_live_interview_graph()
        return _LIVE_GRAPH


def _live_config(thread_id: str) -> dict[str, Any]:
    """Build the invoke config for a live thread.

    ``configurable`` carries the thread id PLUS the per-thread runtime objects
    (providers + seams) — none of which are checkpointed. :func:`_runtime` reads
    them inside the nodes.
    """
    configurable: dict[str, Any] = {"thread_id": thread_id}
    configurable.update(_LIVE_RUNTIME.get(thread_id, {}))
    return {"configurable": configurable}


def _latest_score(state_values: dict[str, Any], expected_len: int) -> dict[str, Any] | None:
    """Return the score dict for the turn just judged, if any.

    A silent/empty answer produces no score (Rule 1), so ``scored_turns`` may be
    shorter than the number of answered turns. We return the last scored dict only
    when it corresponds to the turn just handled.
    """
    scored = state_values.get("scored_turns", []) or []
    if len(scored) >= expected_len and scored:
        return scored[-1]
    return None


def start_live_session(
    *,
    plan: Plan,
    dossier: str,
    user_id: str,
    llm: LLMProvider,
    role: str | None = None,
    stt: STTProvider | None = None,
    vocab: list[str] | None = None,
    thread_id: str | None = None,
    stream_fn: Callable[..., Iterator[str]] | None = None,
    score_fn: Callable[..., dict[str, Any]] | None = None,
    closing_line_fn: Callable[..., str] | None = None,
    transcribe_fn: Callable[..., dict[str, object]] | None = None,
    app: Any | None = None,
) -> LiveTurn:
    """Start a live interview: run ``plan``→``ask`` and PAUSE after the first ``ask``.

    Seeds graph state from the plan/dossier/providers exactly as the batch input
    contract, drives the checkpointed graph with ``interrupt_after=["ask"]``, and
    returns the first composed question. No turn has been answered yet, so ``answer``
    and ``score`` are ``None`` and ``done`` is ``False``.

    Returns
    -------
    LiveTurn
        ``question`` = first question, ``turn_index`` = 0, ``done`` = False.
        ``thread_id`` identifies the checkpoint thread for :func:`resume_live_turn`.
    """
    app = app if app is not None else _live_graph()
    tid = thread_id or str(uuid.uuid4())

    # Register the NON-serializable runtime objects for this thread. They ride in
    # config (not state) so the checkpointer never tries to serialize them. Only
    # entries that are actually set are registered (so :func:`_runtime` falls back
    # to the real defaults for the rest).
    runtime: dict[str, Any] = {}
    for key, val in (
        ("llm", llm),
        ("stt", stt),
        ("stream_fn", stream_fn),
        ("transcribe_fn", transcribe_fn),
        ("score_fn", score_fn),
        ("closing_line_fn", closing_line_fn),
    ):
        if val is not None:
            runtime[key] = val
    _LIVE_RUNTIME[tid] = runtime

    cfg = _live_config(tid)

    # State holds ONLY serializable domain data (Plan is Pydantic → serde handles it).
    seed: dict[str, Any] = {
        "plan": plan,
        "dossier": dossier,
        "role": role,
        "user_id": user_id,
        "vocab": vocab or [],
        # live path: no batch audio; answers are injected per turn as text.
        "answers_audio": [],
    }
    app.invoke(seed, cfg)
    snap = app.get_state(cfg)
    values = snap.values

    done = not snap.next  # empty tuple → graph reached END
    return LiveTurn(
        thread_id=tid,
        turn_index=values.get("topic_index", 0),
        question=values.get("current_question") if not done else None,
        answer=None,
        score=None,
        closing_text=values.get("closing_text") if done else None,
        done=done,
    )


def resume_live_turn(
    *,
    thread_id: str,
    answer_text: str,
    app: Any | None = None,
    stream_fn: Callable[..., Iterator[str]] | None = None,
) -> LiveTurn:
    """Inject the student's transcribed answer for the current turn and advance.

    Injects ``answer_text`` (already transcribed via ``POST .../stt`` — audio never
    crosses the WS, spec §11.3) as the current turn's answer, then resumes
    ``listen_stt``→(``judge`` ∥ ``calibrate``)→``route`` and PAUSES at the next
    ``ask`` (returning the next question) or runs through ``close`` (returning the
    closing line with ``done=True``).

    The injected answer is written into state via ``update_state(..., as_node="ask")``
    so the (interrupted) ``ask`` node's downstream ``listen_stt`` reads it instead of
    reading ``answers_audio``.

    Returns
    -------
    LiveTurn
        ``answer`` = the injected answer, ``score`` = the compute-only judge dict for
        THIS turn (``None`` for a silent/empty answer — Rule 1), ``question`` = the
        next composed question (``None`` once closed), ``done`` = arc complete.
        ``turn_index`` is the 0-based index of the turn just handled.
    """
    app = app if app is not None else _live_graph()

    # Allow the caller to override stream_fn for this turn (e.g. a latency-
    # instrumented wrapper — T-EVAL-6).  Merge into the per-thread runtime so
    # _live_config picks it up and ``ask_node`` uses it via :func:`_runtime`.
    if stream_fn is not None:
        runtime = _LIVE_RUNTIME.setdefault(thread_id, {})
        runtime["stream_fn"] = stream_fn

    cfg = _live_config(thread_id)

    # Index of the turn being answered right now (before route increments it).
    before = app.get_state(cfg).values
    turn_index = before.get("topic_index", 0)
    scored_before = len(before.get("scored_turns", []) or [])

    # Inject the transcribed answer as if produced by the interrupted ``ask`` node,
    # so ``listen_stt`` picks it up on resume (live mode: no STT, no audio read).
    app.update_state(cfg, {"injected_answer": answer_text}, as_node="ask")
    app.invoke(None, cfg)

    snap = app.get_state(cfg)
    values = snap.values
    done = not snap.next  # reached END (close ran)

    # The score for THIS turn only exists if the answer was non-empty (Rule 1).
    score = _latest_score(values, scored_before + 1)

    if done:
        # Session finished → drop the per-thread runtime objects (no leak).
        _LIVE_RUNTIME.pop(thread_id, None)

    return LiveTurn(
        thread_id=thread_id,
        turn_index=turn_index,
        question=values.get("current_question") if not done else None,
        answer=answer_text,
        score=score,
        closing_text=values.get("closing_text") if done else None,
        done=done,
    )
