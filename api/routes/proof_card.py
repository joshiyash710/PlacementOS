"""Proof Card authenticated routes — T-API-11, T-API-12 (spec §11.10).

Endpoints
---------
POST   /api/proof-card/publish  — create + publish a Proof Card (T-API-11)
PUT    /api/proof-card           — edit the display label (T-API-12)
DELETE /api/proof-card/publish  — unpublish + remove clip (T-API-12)

Auth
----
All three endpoints require a valid JWT (``CurrentUser`` dependency).  Every
route performs a two-gate ownership check:
  1. ``rls_session(user_id)`` — Postgres RLS hides rows that belong to other
     users (first gate).
  2. An explicit ``is None`` → 403 check at the route boundary (second gate,
     defense in depth, spec §15).

Error codes (produced here or delegated to global handlers in api/main.py)
---------------------------------------------------------------------------
  403  — wrong-user (card belongs to another user) or ineligible
  422  — no publish_consent flag / ProofCardConsentError
  507  — storage_full (Supabase storage full — card/clip failed to save;
         report and transcript are unaffected, spec §16 / E-13)

The global exception handler in ``api/main.py`` additionally maps:
  ProofCardIneligibleError → 403 proof_card_ineligible
  ProofCardConsentError    → 422 proof_card_consent_required
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from api.deps import CurrentUser
from api.models.proof_card import (
    CardResponse,
    CreateCardRequest,
    EditCardLabelRequest,
    EditCardLabelResponse,
)
from api.rules.proofcard_eligibility import ELIGIBILITY_THRESHOLD
from api.services.db import rls_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/proof-card", tags=["proof-card"])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _403() -> HTTPException:
    """Standard 403 for wrong-user access."""
    return HTTPException(
        status_code=403,
        detail={"error": {"code": "forbidden", "message": "Access denied."}},
    )


def _get_card_row(card_id: str, user_id: str) -> dict:
    """Load a proof_card row via RLS; raise 403 if not found.

    Uses rls_session so Postgres RLS hides rows from other users (first gate).
    If RLS returns None the row either does not exist or belongs to another
    user — we return 403 in both cases to avoid leaking existence (spec §15).
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT
                id,
                user_id,
                public_id,
                display_label,
                skill,
                claim,
                question,
                answer,
                evidence_quote,
                score,
                status,
                status_key,
                clip_ref,
                how_to_check,
                provenance_line,
                footer,
                published_at,
                prompt_version,
                session_id
            FROM   proof_card
            WHERE  public_id = %s
              AND  user_id   = %s
            """,
            (card_id, user_id),
        )
        row = cur.fetchone()

    if row is None:
        raise _403()

    return {
        "id": str(row[0]),
        "user_id": str(row[1]),
        "public_id": str(row[2]),
        "display_label": row[3],
        "skill": row[4],
        "claim": row[5],
        "question": row[6],
        "answer": row[7],
        "evidence_quote": row[8],
        "score": float(row[9]) if row[9] is not None else 0.0,
        "status": row[10],
        "status_key": row[11],
        "clip_ref": row[12],
        "how_to_check": row[13],
        "provenance_line": row[14],
        "footer": row[15],
        "published_at": row[16],
        "prompt_version": row[17],
        "session_id": str(row[18]),
    }


# ---------------------------------------------------------------------------
# T-API-11 — POST /api/proof-card/publish
# ---------------------------------------------------------------------------


@router.post("/publish", status_code=201)
def publish_proof_card(
    body: CreateCardRequest,
    user_id: CurrentUser,
) -> JSONResponse:
    """Create and publish a Proof Card (spec §11.10, T-API-11).

    Flow
    ----
    1. Validate that ``publish_consent=True`` in the request body (422 if not).
    2. Load the LLM provider from env.
    3. Delegate to ``proofcard_service.create_proof_card`` which:
       a. Re-checks eligibility via ``is_eligible`` rule (403 if not met).
       b. Re-checks ``consent_grant`` DB row for ``publish_clip`` scope (422 if
          missing — Rule 5; server never trusts the client's flag alone).
       c. Calls LLM for skill label + claim ONLY (score/status from rules).
       d. Persists the ``proof_card`` row.
       e. Generates a QR code (server-side, no external URL — AC-15).
    4. Apply the optional ``display_label`` override if the student supplied one.
    5. Return 201 ``CardResponse``.

    Status codes
    ------------
    201 — card created and published.
    422 — ``publish_consent`` flag is False in the request body.
    403 — wrong-user; or eligibility rule not met (ProofCardIneligibleError).
    422 — publish consent DB record missing (ProofCardConsentError).
    507 — storage full (Supabase storage failure).
    """
    # Gate 0: client-side consent flag must be True (fast fail before any DB
    # touch; the server ALSO re-checks the DB inside the service).
    if not body.publish_consent:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "consent_required",
                    "message": (
                        "publish_consent must be True. "
                        "Obtain explicit student consent before publishing."
                    ),
                }
            },
        )

    # Lazy import — keeps module-load free of network/DB touches.
    from api.services.proofcard_service import (  # noqa: PLC0415
        ProofCardConsentError,
        ProofCardIneligibleError,
        create_proof_card,
    )

    # Fetch the turn's data (score, transcript) via RLS to build the card.
    # We also verify the session belongs to this user at the same time.
    turn_data = _load_turn_data(body.session_id, body.turn_id, user_id)

    # Build LLM provider (config-driven, Constitution §3.3).
    try:
        from api.ai.providers.groq_provider import GroqLLMProvider as GroqProvider  # noqa: PLC0415
        llm = GroqProvider()
    except Exception:
        llm = None  # type: ignore[assignment]

    public_base_url = os.environ.get("PUBLIC_BASE_URL", "https://app.placementos.com").strip()

    try:
        result = create_proof_card(
            llm=llm,
            user_id=user_id,
            session_id=body.session_id,
            turn_id=body.turn_id,
            weighted_score=turn_data["weighted_score"],
            has_clip=turn_data["has_clip"],
            question=turn_data["question"],
            answer=turn_data["answer"],
            evidence_quote=turn_data["evidence_quote"],
            status_label=turn_data["status_label"],
            status_key=turn_data["status_key"],
            clip_ref=turn_data["clip_ref"],
            how_to_check=turn_data["how_to_check"],
            public_base_url=public_base_url,
        )
    except ProofCardIneligibleError:
        # Re-raise so the global handler returns 403 proof_card_ineligible.
        raise
    except ProofCardConsentError:
        # Re-raise so the global handler returns 422 proof_card_consent_required.
        raise
    except OSError as exc:
        # Treat storage / filesystem errors as 507 Storage Full (E-13).
        logger.error(
            "proof_card.publish: storage error user=%s session=%s: %s",
            user_id,
            body.session_id,
            exc,
        )
        return JSONResponse(
            status_code=507,
            content={
                "error": {
                    "code": "storage_full",
                    "message": (
                        "Couldn't save your Proof Card right now. "
                        "Your report and transcript are unaffected."
                    ),
                }
            },
        )

    # Apply optional display_label override.
    final_label = body.display_label or result["display_label"]
    if body.display_label and body.display_label != result["display_label"]:
        try:
            with rls_session(user_id) as cur:
                cur.execute(
                    """
                    UPDATE proof_card
                       SET display_label = %s
                     WHERE public_id = %s
                       AND user_id   = %s
                    """,
                    (body.display_label, result["public_id"], user_id),
                )
        except Exception:
            # Non-fatal — the card already exists; label override failing
            # should not break the whole publish flow.
            logger.warning(
                "proof_card.publish: display_label override failed for public_id=%s",
                result["public_id"],
            )

    response = CardResponse(
        card_id=result["public_id"],
        public_url=result["public_url"],
        qr_png_ref=result["qr_data_uri"],
        status=result["status"],
        score=float(result["score"]),
    )
    return JSONResponse(status_code=201, content=response.model_dump())


# ---------------------------------------------------------------------------
# T-API-12 — PUT /api/proof-card  (edit display label)
# ---------------------------------------------------------------------------


@router.put("", status_code=200)
def edit_card_label(
    body: EditCardLabelRequest,
    user_id: CurrentUser,
) -> JSONResponse:
    """Edit the display label of a published Proof Card (spec §11.10, FR-F8, T-API-12).

    Status codes
    ------------
    200 — label updated, EditCardLabelResponse returned.
    403 — wrong-user (card belongs to another user, or not found).
    422 — display_label is empty.
    """
    if not body.display_label.strip():
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_label",
                    "message": "display_label must not be empty.",
                }
            },
        )

    # Ownership check (RLS first gate + row existence).
    _get_card_row(body.card_id, user_id)

    with rls_session(user_id) as cur:
        cur.execute(
            """
            UPDATE proof_card
               SET display_label = %s
             WHERE public_id = %s
               AND user_id   = %s
            """,
            (body.display_label, body.card_id, user_id),
        )

    response = EditCardLabelResponse(
        card_id=body.card_id,
        display_label=body.display_label,
    )
    return JSONResponse(status_code=200, content=response.model_dump())


# ---------------------------------------------------------------------------
# T-API-12 — DELETE /api/proof-card/publish  (unpublish + remove clip)
# ---------------------------------------------------------------------------


@router.delete("/publish", status_code=200)
def unpublish_proof_card(
    card_id: str,
    user_id: CurrentUser,
) -> JSONResponse:
    """Unpublish a Proof Card and remove the clip (spec §11.10, FR-P5, T-API-12).

    Sets ``published_at = NULL`` so ``GET /public/proof/{id}`` returns 404.
    Clears ``clip_ref`` (the clip storage key) so the clip is no longer
    accessible via the public projection.

    Note: actual deletion of the clip bytes from Supabase storage requires
    calling the storage API separately (not done here — the clip ref is
    nulled out in the row so the public endpoint can no longer surface it;
    a background retention job handles the actual byte deletion).

    Status codes
    ------------
    200 — unpublished successfully.
    403 — wrong-user.
    """
    # Ownership check.
    _get_card_row(card_id, user_id)

    with rls_session(user_id) as cur:
        cur.execute(
            """
            UPDATE proof_card
               SET published_at = NULL,
                   clip_ref     = NULL
             WHERE public_id = %s
               AND user_id   = %s
            """,
            (card_id, user_id),
        )

    return JSONResponse(
        status_code=200,
        content={"card_id": card_id, "status": "unpublished"},
    )


# ---------------------------------------------------------------------------
# Internal data-loading helper
# ---------------------------------------------------------------------------


def _load_turn_data(session_id: str, turn_id: str, user_id: str) -> dict:
    """Load all turn + score data needed to create a Proof Card.

    Verifies that the session and turn both belong to ``user_id`` via RLS
    (first gate) and raises 403 if either is not found (second gate).

    Returns a dict with keys: weighted_score, has_clip, question, answer,
    evidence_quote, status_label, status_key, clip_ref, how_to_check.
    """
    # Verify the session belongs to this user.
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT id, status
            FROM   interview_session
            WHERE  id      = %s
              AND  user_id = %s
            """,
            (session_id, user_id),
        )
        sess_row = cur.fetchone()

    if sess_row is None:
        raise _403()

    # Load the student turn text + audio_ref.
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT t.text, t.audio_ref,
                   q.text AS question_text
            FROM   interview_turn t
            LEFT JOIN interview_turn q ON (
                q.session_id = t.session_id
                AND q.user_id = t.user_id
                AND q.role = 'interviewer'
                AND q.turn_index = t.turn_index - 1
            )
            WHERE  t.id         = %s
              AND  t.session_id = %s
              AND  t.user_id    = %s
              AND  t.role       = 'student'
            """,
            (turn_id, session_id, user_id),
        )
        turn_row = cur.fetchone()

    if turn_row is None:
        raise _403()

    answer_text = turn_row[0] or ""
    clip_ref: Optional[str] = turn_row[1]
    question_text = turn_row[2] or ""

    # Load the answer_score for this turn.
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT
                weighted,
                COALESCE(quote_technical, quote_depth,
                         quote_problem_solving, quote_practical, '') AS evidence_quote,
                verdict
            FROM   answer_score
            WHERE  turn_id = %s
              AND  user_id = %s
            """,
            (turn_id, user_id),
        )
        score_row = cur.fetchone()

    if score_row is None:
        raise HTTPException(
            status_code=422,
            detail={
                "error": {
                    "code": "turn_not_scored",
                    "message": (
                        "This turn has not been scored yet. "
                        "Wait for scoring to complete before publishing."
                    ),
                }
            },
        )

    weighted_score = float(score_row[0]) if score_row[0] is not None else 0.0
    evidence_quote = score_row[1] or ""

    # Compute status via rules (FR-F1 — never from LLM).
    # Use score_aggregate.weighted already stored; derive status from it.
    # ELIGIBILITY_THRESHOLD is imported from api/rules/proofcard_eligibility.py
    # (single source of truth; the 3.5 literal does not appear here).
    #
    # TODO(rules-engineer): move the status-band mapping (Verified/Developing/Emerging)
    # into a dedicated rules module (e.g. api/rules/proof_card_status.py) with its
    # own TDD cycle (Constitution §13).  The route currently inlines the bands because
    # they don't yet exist in api/rules/.

    # Simple status derivation for the card label.
    if weighted_score >= ELIGIBILITY_THRESHOLD:
        status_label = "Verified"
        status_key = "verified"
    elif weighted_score >= 2.5:
        status_label = "Developing"
        status_key = "developing"
    else:
        status_label = "Emerging"
        status_key = "emerging"

    # how_to_check: derive from session's grounding scan (source path).
    how_to_check = _derive_how_to_check(session_id, user_id)

    return {
        "weighted_score": weighted_score,
        "has_clip": clip_ref is not None,
        "question": question_text,
        "answer": answer_text,
        "evidence_quote": evidence_quote,
        "status_label": status_label,
        "status_key": status_key,
        "clip_ref": clip_ref,
        "how_to_check": how_to_check,
    }


def _derive_how_to_check(session_id: str, user_id: str) -> str:
    """Return a 'how to check' string from the session's interview scan."""
    try:
        with rls_session(user_id) as cur:
            cur.execute(
                """
                SELECT raw_json
                FROM   interview_scan
                WHERE  session_id = %s
                  AND  user_id    = %s
                ORDER  BY fetched_at DESC
                LIMIT  1
                """,
                (session_id, user_id),
            )
            row = cur.fetchone()
        if row and row[0]:
            scan = row[0]
            if isinstance(scan, dict):
                github = scan.get("github_username") or scan.get("github")
                if github:
                    return f"See GitHub profile: https://github.com/{github}"
    except Exception:
        pass
    return "See the linked grounding evidence above."
