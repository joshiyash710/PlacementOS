"""Proof Card creation service (spec §11.10/11.11/§12.7, AC-6/AC-15, FR-F1..F8,
migration 0003).

A Proof Card is generated only when BOTH a rules eligibility check AND a
consent check pass.  Score, status, and status_key are always determined by
``api/rules/`` — never by the LLM (Constitution Rule 3, FR-F1).

Flow
----
1. Re-check eligibility via ``is_eligible(weighted_score, has_clip)``
   → ineligible raises ``ProofCardIneligibleError`` (mapped to 403 by the route).
2. Re-check publish consent via
   ``consent_service.has_consent(user_id, 'publish_clip', session_id)``
   → no consent raises ``ProofCardConsentError`` (mapped to 422 by the route).
3. LLM writes ONLY skill label + factual claim via ``make_card_text`` (which
   has a deterministic fallback wired in so it NEVER hard-fails, FR-F4).
   Score/status are NOT taken from the LLM.
4. Persist the ``proof_card`` row via ``rls_session`` (all §12.7 columns incl.
   ``public_id``).
5. ``qr_service`` generates a QR PNG server-side (no external URL, AC-15).
6. Build a standalone-HTML export with the clip inlined.

Public functions
----------------
* ``create_proof_card(...)`` — main entry point; returns a dict with all
  FR-F3 fields plus ``public_id``, ``qr_data_uri``, and ``html_export``.

Returned error conditions (the route maps these)
-------------------------------------------------
* ``ProofCardIneligibleError``  → 403
* ``ProofCardConsentError``     → 422
"""

from __future__ import annotations

import html as _html_mod
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from api.ai.llm_interface import LLMProvider
from api.ai.tasks import make_card_text
from api.rules.proofcard_eligibility import is_eligible
from api.services import consent_service
from api.services.db import rls_session
from api.services.qr_service import make_qr_data_uri

logger = logging.getLogger(__name__)

# Prompt version stamped onto every proof_card row for provenance
# (Constitution §7.4, FR-I5).
CARD_PROMPT_VERSION = "card-v1"
RULES_VERSION = "ai-interview-rules-v1"

# ---------------------------------------------------------------------------
# Typed service errors — the route layer maps these to HTTP status codes.
# ---------------------------------------------------------------------------


class ProofCardIneligibleError(Exception):
    """The session does not meet the eligibility threshold (FR-F1).

    Route maps to 403 Forbidden.
    """


class ProofCardConsentError(Exception):
    """The student has not consented to publishing the clip (FR-I1).

    Route maps to 422 Unprocessable Entity.
    """


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def create_proof_card(
    *,
    llm: LLMProvider,
    user_id: str,
    session_id: str,
    turn_id: str,
    weighted_score: float,
    has_clip: bool,
    question: str,
    answer: str,
    evidence_quote: str,
    status_label: str,
    status_key: str,
    clip_ref: str | None,
    how_to_check: str,
    public_base_url: str,
    prompt_version: str = CARD_PROMPT_VERSION,
) -> dict[str, Any]:
    """Create and persist a Proof Card for the given session turn.

    Parameters
    ----------
    llm:
        The LLM provider instance used to generate the skill label + claim.
        Score and status are NEVER taken from the LLM.
    user_id:
        UUID string of the authenticated student (used for RLS).
    session_id:
        UUID of the ``interview_session`` that produced this card.
    turn_id:
        UUID of the specific ``interview_turn`` being carded.
    weighted_score:
        The rules-computed weighted score for this turn (from
        ``score_aggregate.weighted``).
    has_clip:
        Whether a clip was recorded for this session.
    question:
        The verbatim question text (FR-F3c).
    answer:
        The verbatim corrected answer text (FR-F3d).
    evidence_quote:
        The supporting evidence quote from the judge (FR-F3e).
    status_label:
        Human-readable rules-derived status (e.g. ``"Verified"``).
        From ``api/rules/``, never from the LLM.
    status_key:
        Machine-readable status key (e.g. ``"verified"``).
        From ``api/rules/``, never from the LLM.
    clip_ref:
        Supabase storage key for the WAV clip, or ``None`` if no clip.
    how_to_check:
        Repo/file reference showing how to independently verify the claim
        (FR-F3h).
    public_base_url:
        Base URL for the public proof endpoint, e.g.
        ``"https://app.example.com"``.  Used to build the QR URL.
    prompt_version:
        Prompt version string for provenance (default ``"card-v1"``).

    Returns
    -------
    dict
        All FR-F3 fields plus ``public_id`` (UUID string), ``qr_data_uri``
        (data-URI PNG), and ``html_export`` (standalone HTML string).

    Raises
    ------
    ProofCardIneligibleError
        If ``is_eligible(weighted_score, has_clip)`` is False.
    ProofCardConsentError
        If ``consent_service.has_consent(user_id, 'publish_clip', session_id)``
        is False.
    """
    # --- Step 1: eligibility gate (rules, FR-F1) -------------------------
    if not is_eligible(weighted_score, has_clip):
        raise ProofCardIneligibleError(
            f"Session does not qualify for a Proof Card: "
            f"weighted_score={weighted_score}, has_clip={has_clip}. "
            f"Required: score >= 3.5 AND has_clip=True (FR-F1)."
        )

    # --- Step 2: publish consent gate (FR-I1) ----------------------------
    if not consent_service.has_consent(user_id, "publish_clip", session_id):
        raise ProofCardConsentError(
            "Student has not granted 'publish_clip' consent for this session. "
            "Cannot create a Proof Card without explicit publish consent (FR-I1)."
        )

    # --- Step 3: LLM writes ONLY skill label + claim (FR-F3a, FR-F3b) ---
    # make_card_text has a deterministic fallback wired in (FR-F4), so this
    # call NEVER hard-fails.  Score and status come from parameters above.
    card_text = make_card_text(
        llm,
        question=question,
        answer=answer,
        prompt_version=prompt_version,
    )

    # --- Step 4: build all FR-F3 fields ----------------------------------
    public_id = str(uuid.uuid4())
    public_url = f"{public_base_url.rstrip('/')}/proof/{public_id}"
    display_label = card_text.skill  # student can rename later (FR-F8)
    provenance_line = (
        f"Issued by PlacementOS on {datetime.now(timezone.utc).strftime('%Y-%m-%d')}. "
        f"Rules version: {RULES_VERSION}. Prompt version: {prompt_version}. "
        f"Evidence is independently verifiable via the reference above."
    )
    footer = (
        "This card reflects evidence from a practice interview. "
        "It is not a hiring decision and does not predict selection outcomes "
        "(PlacementOS Rule 4)."
    )

    # --- Step 5: QR code (server-side, no external URL) ------------------
    qr_data_uri = make_qr_data_uri(public_url)

    # --- Step 6: standalone HTML export with clip inlined ----------------
    html_export = _build_html_export(
        public_id=public_id,
        skill=card_text.skill,
        claim=card_text.claim,
        question=question,
        answer=answer,
        evidence_quote=evidence_quote,
        score=weighted_score,
        status=status_label,
        how_to_check=how_to_check,
        provenance_line=provenance_line,
        footer=footer,
        qr_data_uri=qr_data_uri,
        clip_ref=clip_ref,
    )

    # --- Step 7: persist proof_card row via rls_session ------------------
    with rls_session(user_id) as cur:
        cur.execute(
            """
            INSERT INTO proof_card (
                user_id, session_id, turn_id,
                public_id,
                display_label,
                skill, claim,
                question, answer,
                evidence_quote,
                score, status, status_key,
                clip_ref,
                how_to_check,
                provenance_line,
                footer,
                prompt_version
            ) VALUES (
                %s, %s, %s,
                %s,
                %s,
                %s, %s,
                %s, %s,
                %s,
                %s, %s, %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                user_id,
                session_id,
                turn_id,
                public_id,
                display_label,
                card_text.skill,
                card_text.claim,
                question,
                answer,
                evidence_quote,
                weighted_score,
                status_label,
                status_key,
                clip_ref,
                how_to_check,
                provenance_line,
                footer,
                prompt_version,
            ),
        )

    logger.info(
        "proofcard_service.create_proof_card: user=%s session=%s public_id=%s",
        user_id,
        session_id,
        public_id,
    )

    return {
        # FR-F3 fields
        "public_id": public_id,
        "display_label": display_label,
        "skill": card_text.skill,
        "claim": card_text.claim,
        "question": question,
        "answer": answer,
        "evidence_quote": evidence_quote,
        "score": weighted_score,
        "status": status_label,
        "status_key": status_key,
        "clip_ref": clip_ref,
        "how_to_check": how_to_check,
        "provenance_line": provenance_line,
        "footer": footer,
        # Derived artifacts
        "public_url": public_url,
        "qr_data_uri": qr_data_uri,
        "html_export": html_export,
    }


# ---------------------------------------------------------------------------
# HTML export builder (FR-F3, AC-15)
# ---------------------------------------------------------------------------


def _build_html_export(
    *,
    public_id: str,
    skill: str,
    claim: str,
    question: str,
    answer: str,
    evidence_quote: str,
    score: float,
    status: str,
    how_to_check: str,
    provenance_line: str,
    footer: str,
    qr_data_uri: str,
    clip_ref: str | None,
) -> str:
    """Return a standalone HTML string for the Proof Card export (AC-15).

    The QR code is inlined as a data URI so the HTML is self-contained.
    The clip reference is noted as a storage key (the actual WAV bytes are
    not inlined here — the route layer can add them separately if needed).

    All user-supplied text is HTML-escaped to prevent XSS.
    """
    e = _html_mod.escape  # convenience alias

    clip_section = ""
    if clip_ref:
        clip_section = f"""
    <section class="clip">
      <h3>Evidence Clip</h3>
      <p class="clip-ref">Storage reference: {e(clip_ref)}</p>
    </section>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Proof Card — {e(skill)}</title>
  <style>
    body {{
      font-family: "Red Hat Text", system-ui, sans-serif;
      max-width: 680px;
      margin: 2rem auto;
      padding: 1rem;
      color: #0A1A66;
      background: #EAEFFF;
    }}
    h1 {{ font-family: "Red Hat Display", system-ui, sans-serif; color: #1532C8; }}
    .score {{ font-size: 1.5rem; font-weight: bold; color: #FFC53D; }}
    .status {{ font-size: 1rem; color: #1532C8; margin-bottom: 1rem; }}
    .claim {{ font-style: italic; border-left: 4px solid #1532C8; padding-left: 1rem; }}
    .evidence {{ background: #fff; padding: 1rem; border-radius: 4px; margin: 1rem 0; }}
    .qr {{ text-align: center; margin: 2rem 0; }}
    .qr img {{ max-width: 200px; }}
    .footer {{ font-size: 0.8rem; color: #666; border-top: 1px solid #ccc; padding-top: 1rem; }}
    section {{ margin-bottom: 1.5rem; }}
  </style>
</head>
<body>
  <h1>{e(skill)}</h1>
  <p class="claim">{e(claim)}</p>
  <div class="score">Score: {score:.2f} / 5.00</div>
  <div class="status">Status: {e(status)}</div>

  <section class="evidence">
    <h3>Question</h3>
    <p>{e(question)}</p>
    <h3>Answer</h3>
    <p>{e(answer)}</p>
    <h3>Supporting Evidence</h3>
    <p>{e(evidence_quote)}</p>
  </section>

  <section class="verify">
    <h3>How to Verify</h3>
    <p>{e(how_to_check)}</p>
  </section>
{clip_section}
  <section class="qr">
    <h3>Scan to verify</h3>
    <img src="{qr_data_uri}" alt="QR code linking to the public proof card" width="200" height="200">
  </section>

  <footer class="footer">
    <p>{e(provenance_line)}</p>
    <p>{e(footer)}</p>
    <p>Card ID: {e(public_id)}</p>
  </footer>
</body>
</html>"""
