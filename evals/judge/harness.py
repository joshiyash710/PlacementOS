"""Judge agreement eval harness (T-EVAL-3, spec §20 / AC-4).

Provider-injectable: the caller passes any :class:`~api.ai.llm_interface.LLMProvider`
so unit tests drive a scripted fake (zero network) and the gated live step drives
the real judge LLM. This module adds NO scoring maths of its own — the weighted
composite comes from :func:`api.rules.score_aggregate.weighted` (Rule 3: rules
decide), the agreement threshold is a pure comparison, and the human reference
scores come from the gold set on disk (never fabricated here).

Gate (AC-4): the weighted AI-judge score is within :data:`WITHIN` point of the
human reference on >= :data:`PASS_RATIO` of the scored gold pairs, and there must
be at least :data:`MIN_GOLD_ROWS` scored rows for the result to be meaningful.

Null-part handling (review.md P3): a part the judge left unscoreable (``score=None``
because it carried no supporting quote, Rule 1) contributes 0 to the weighted
composite — the eval must not crash on it and must not silently drop it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from api.ai.llm_interface import LLMProvider
from api.ai.schemas.judge import JudgeResult
from api.ai.tasks import run_judge
from api.rules.score_aggregate import weighted

# AC-4 bars.
WITHIN = 1.0  # within 1 point of the human score
PASS_RATIO = 0.80  # on >= 80% of scored pairs
MIN_GOLD_ROWS = 30  # need >= 30 scored pairs to be meaningful (spec §20)

_GOLD_FILE = Path(__file__).resolve().parent / "scored_answers.jsonl"


def judge_composite(result: JudgeResult) -> float:
    """Deterministic weighted composite of the four judge parts (0..5).

    Unscoreable parts (``score is None``, Rule 1) count as 0. The weighting
    itself is owned by ``api/rules/score_aggregate.weighted`` — this helper only
    maps parts → that function's four positional args.
    """
    return weighted(
        technical=result.technical.score or 0,
        depth=result.depth.score or 0,
        problem_solving=result.problem_solving.score or 0,
        practical=result.practical.score or 0,
    )


@dataclass(frozen=True)
class GoldRow:
    """One scored gold pair (a row whose human_score is a real number)."""

    question: str
    answer: str
    human_score: float
    source: str = ""


def load_gold_rows(gold_file: Path | None = None) -> list[GoldRow]:
    """Load the SCORED gold rows from ``scored_answers.jsonl``.

    Skips ``//`` comment lines, blank lines, ``_template`` rows, and any row
    whose ``human_score`` is null/absent (owner has not scored it yet). Only
    rows with a real numeric human_score become :class:`GoldRow` instances.
    """
    path = gold_file or _GOLD_FILE
    rows: list[GoldRow] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        obj = json.loads(line)
        if obj.get("_template"):
            continue
        human = obj.get("human_score")
        if human is None:
            continue  # not yet scored by a human — excluded (never faked)
        rows.append(
            GoldRow(
                question=obj["question"],
                answer=obj["answer"],
                human_score=float(human),
                source=str(obj.get("source", "")),
            )
        )
    return rows


@dataclass
class PairResult:
    """Per-pair judge-vs-human outcome."""

    question: str
    human_score: float
    judge_score: float
    delta: float
    within: bool


@dataclass
class JudgeEvalReport:
    """Aggregate judge-agreement report (AC-4)."""

    results: list[PairResult] = field(default_factory=list)
    n_scored: int = 0
    n_within: int = 0
    insufficient_gold_data: bool = False

    @property
    def ratio(self) -> float:
        if self.n_scored == 0:
            return 0.0
        return self.n_within / self.n_scored

    @property
    def passed(self) -> bool:
        """Clears AC-4: enough scored rows AND >= PASS_RATIO within 1 point.

        Never passes on an insufficient/placeholder set — the insufficient-data
        guard forces a non-pass so the owner must populate real human scores.
        """
        if self.insufficient_gold_data:
            return False
        return self.n_scored >= MIN_GOLD_ROWS and self.ratio >= PASS_RATIO


def run_judge_eval(
    llm: LLMProvider,
    *,
    gold_file: Path | None = None,
    dossier: str | None = None,
    min_gold_rows: int = MIN_GOLD_ROWS,
) -> JudgeEvalReport:
    """Run the judge-agreement eval against ``llm`` over the gold set.

    For each scored gold row: run :func:`run_judge`, compute the weighted
    composite, compare to the human score, and aggregate. If there are fewer
    than ``min_gold_rows`` scored rows, the report is flagged
    ``insufficient_gold_data`` (and cannot pass) — the harness refuses to
    report a meaningful verdict on a placeholder-only gold set.
    """
    rows = load_gold_rows(gold_file)
    report = JudgeEvalReport()

    for row in rows:
        result = run_judge(
            llm, question=row.question, answer=row.answer, dossier=dossier
        )
        judge_score = judge_composite(result)
        delta = abs(judge_score - row.human_score)
        within = delta <= WITHIN
        report.results.append(
            PairResult(
                question=row.question,
                human_score=row.human_score,
                judge_score=judge_score,
                delta=delta,
                within=within,
            )
        )
        report.n_scored += 1
        if within:
            report.n_within += 1

    if report.n_scored < min_gold_rows:
        report.insufficient_gold_data = True

    return report
