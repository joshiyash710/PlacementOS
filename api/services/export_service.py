"""Full data export service (spec 11.13 / AC-11 / FR-I4).

Produces a ZIP of every interview row for the requesting user (all section-12
tables). Personal text NEVER in logs/errors. service_session() bypasses RLS;
every SELECT must carry WHERE user_id = %s (bound param -- never interpolated).
Privacy: no keys in ZIP; no personal text in log lines; in-memory ZIP only.
"""

from __future__ import annotations
import io
import json
import logging
import zipfile
from typing import Any
from api.services.db import service_session

logger = logging.getLogger(__name__)

_TABLES: list[tuple[str, list[str]]] = [
    ("interview_session", [
        "id","user_id","created_at","status","target_role","github",
        "repo_url","started_at","ended_at","rules_version",
        "prompt_version","full_audio_deleted_at",
    ]),
    ("interview_scan", [
        "id","user_id","created_at","session_id","kind","raw_json","fetched_at",
    ]),
    ("interview_plan", [
        "id","user_id","created_at","session_id","plan_json",
        "candidate_specific_ratio","prompt_version","provider",
    ]),
    ("interview_turn", [
        "id","user_id","created_at","session_id","turn_index","role","topic",
        "skill","level","source_type","source_path","source_commit",
        "text","help_given","audio_ref",
    ]),
    ("interview_turn_version", [
        "id","user_id","created_at","turn_id","version","text",
    ]),
    ("answer_score", [
        "id","user_id","created_at","turn_id","technical","depth",
        "problem_solving","practical","weighted","quote_technical",
        "quote_depth","quote_problem_solving","quote_practical",
        "verdict","note","prompt_version","rules_version","is_unknown",
    ]),
    ("proof_card", [
        "id","user_id","created_at","session_id","turn_id","public_id",
        "display_label","skill","claim","question","answer","evidence_quote",
        "score","status","status_key","clip_ref","how_to_check",
        "provenance_line","footer","published_at","prompt_version",
    ]),
    ("consent_grant", [
        "id","user_id","created_at","scope","granted","session_id",
    ]),
    ("coaching_sheet", [
        "id","user_id","created_at","session_id","introduction",
        "coaching_json","prompt_version",
    ]),
    ("ai_run", [
        "id","user_id","created_at","session_id","task","model",
        "prompt_version","tokens","ms","ok",
    ]),
]

def _select_table(cur: Any, table: str, columns: list[str], user_id: str) -> list[dict[str, Any]]:
    """SELECT columns FROM table WHERE user_id = %s.

    user_id is ALWAYS passed as a bound parameter -- never interpolated.
    Returns rows as a list of dicts. This WHERE clause is the only defence
    against leaking another user's data when RLS is bypassed.
    """
    col_list = ", ".join(columns)
    sql = f"SELECT {col_list} FROM {table} WHERE user_id = %s"
    cur.execute(sql, (user_id,))
    rows = cur.fetchall()
    return [dict(zip(columns, row)) for row in rows]


def _serialise(obj: Any) -> Any:
    """Make DB values JSON-serialisable (datetime, Decimal, UUID -> str)."""
    import datetime, decimal, uuid
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    if isinstance(obj, decimal.Decimal):
        return float(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _serialise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialise(v) for v in obj]
    return str(obj)


def _rows_to_jsonl(rows: list[dict[str, Any]]) -> str:
    """Serialise rows as JSONL (one JSON object per line)."""
    return "\n".join(json.dumps(_serialise(r), ensure_ascii=False) for r in rows)


def export_user_data(user_id: str) -> bytes:
    """Return a ZIP of every section-12 table row for user_id.

    Every query is scoped to user_id via WHERE user_id = %s (bound param).
    The ZIP is assembled in memory; no temp files on disk.
    Log lines contain only table names and row counts -- never personal text.
    No API/DB keys in the ZIP.
    """
    with service_session() as cur:
        table_data: dict[str, list[dict[str, Any]]] = {}
        for table_name, columns in _TABLES:
            rows = _select_table(cur, table_name, columns, user_id)
            table_data[table_name] = rows
            logger.info("export_service: table=%s rows=%d", table_name, len(rows))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for table_name, rows in table_data.items():
            zf.writestr(f"{table_name}.jsonl", _rows_to_jsonl(rows))
        zf.writestr("README.txt", _build_readme(table_data))
    return buf.getvalue()


def _build_readme(table_data: dict[str, list[dict[str, Any]]]) -> str:
    """Build README for export ZIP (structural metadata only, no personal text)."""
    body = [
        "PlacementOS Data Export",
        "=======================",
        "",
        "Your interview data from PlacementOS. Each .jsonl file is one table.",
        "One JSON object per line; each object is one database row.",
        "",
        "Tables:",
        "",
    ]
    for name, rows in table_data.items():
        body.append(f"  {name}.jsonl  ({len(rows)} row(s))")
    body += ["", "No API keys or secrets are included in this archive."]
    return "\n".join(body)
