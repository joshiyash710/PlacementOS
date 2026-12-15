"""Pydantic request/response models for the Proof Card routes.

Covers T-API-11 (POST /api/proof-card/publish),
        T-API-12 (PUT /api/proof-card, DELETE /api/proof-card/publish),
        T-API-13 (GET /public/proof/{public_id}).

Security invariants
-------------------
* ``PublicCardResponse`` is an EXPLICIT ALLOWLIST model — it names every field
  that the public route may return.  Fields NOT listed here are structurally
  absent from the serialised JSON.  This prevents ``user_id``, ``email``,
  coaching fields, full transcript, and any probability / odds field from ever
  leaking out of the public endpoint (spec §11.11, Constitution Rule 4).

* No field named ``hiring_probability``, ``selection_probability``,
  ``hiring_odds``, or any variant may be added to ``PublicCardResponse``.
  Constitution Rule 4 is absolute.

FR-F3 public projection allowlist (§11.11)
-------------------------------------------
The spec lists the following as permitted public fields:
  a) skill label (display_label / skill)
  b) factual claim (claim, ≤~28 words)
  c) question (verbatim, FR-F3c)
  d) answer (verbatim corrected, FR-F3d)
  e) evidence quote (FR-F3e)
  f) score + status (rules-derived, FR-F3f)
  g) clip URL (audio ref, FR-F3g) — optional
  h) how-to-check line (FR-F3h)
  i) provenance line (FR-F3i)
  j) footer (FR-F3j)
  k) public_id (opaque UUID, used in URL)

Explicitly EXCLUDED from the public projection (never add these):
  - user_id
  - email
  - session_id
  - turn_id
  - coaching fields
  - full transcript beyond the chosen answer
  - prompt_version (internal provenance; not needed by the public viewer)
  - status_key (machine key, not needed by the public viewer)
  - html_export / qr_data_uri (download artifacts; returned only on create)
  - any hiring_probability / odds field
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Shared sub-models
# ---------------------------------------------------------------------------


class _ScoreStatus(BaseModel):
    """Score + status pair (always rules-derived, never LLM)."""

    score: float
    status: str  # e.g. "Verified"


# ---------------------------------------------------------------------------
# T-API-11 — POST /api/proof-card/publish request / response
# ---------------------------------------------------------------------------


class CreateCardRequest(BaseModel):
    """Body for POST /api/proof-card/publish (spec §11.10).

    Fields
    ------
    session_id:
        UUID of the ``interview_session`` that produced this card.
    turn_id:
        UUID of the specific ``interview_turn`` being carded.
    display_label:
        Optional student-chosen override for the AI-generated skill label.
        When omitted the AI-generated label is used.
    publish_consent:
        Must be ``True`` — the client affirms the student has consented at the
        UI level.  The server ALSO re-checks the ``consent_grant`` table (FR-I1)
        and will reject with 422 even if this is ``True`` when the DB record
        is missing.  Setting this to ``False`` returns 422 immediately.
    """

    session_id: str
    turn_id: str
    display_label: Optional[str] = None
    publish_consent: bool


class CardResponse(BaseModel):
    """Response for POST /api/proof-card/publish (spec §11.10, 201).

    Fields
    ------
    card_id:
        The opaque ``public_id`` UUID string that forms the public URL path.
    public_url:
        The full public URL for this card, e.g.
        ``https://app.example.com/proof/<card_id>``.
    qr_png_ref:
        A ``data:image/png;base64,...`` URI for the QR code (server-generated,
        no external QR API — AC-15).
    status:
        Human-readable rules-derived status label, e.g. ``"Verified"``.
    score:
        Rules-derived weighted score (float, 0–5).
    """

    card_id: str
    public_url: str
    qr_png_ref: str
    status: str
    score: float


# ---------------------------------------------------------------------------
# T-API-12 — PUT /api/proof-card request / response
# ---------------------------------------------------------------------------


class EditCardLabelRequest(BaseModel):
    """Body for PUT /api/proof-card (spec §11.10 — edit display label, FR-F8).

    Fields
    ------
    card_id:
        The public_id of the card to update.
    display_label:
        The new student-chosen display label (must be non-empty).
    """

    card_id: str
    display_label: str


class EditCardLabelResponse(BaseModel):
    """Confirmation response for PUT /api/proof-card."""

    card_id: str
    display_label: str


# ---------------------------------------------------------------------------
# T-API-13 — GET /public/proof/{public_id} response  (PUBLIC ALLOWLIST)
# ---------------------------------------------------------------------------


class PublicCardResponse(BaseModel):
    """Public Proof Card projection — FR-F3 fields ONLY (spec §11.11).

    THIS MODEL IS AN EXPLICIT ALLOWLIST.  Every field here has been individually
    reviewed and approved for public exposure.  Do not add fields without
    re-reading spec §11.11 and Constitution Rule 4.

    Structurally excluded (never present in this model):
      - user_id, email, session_id, turn_id  (identity / linkage)
      - coaching fields                        (FR-G3: private only)
      - full transcript                        (beyond the single chosen answer)
      - prompt_version, status_key             (internal provenance keys)
      - html_export, qr_data_uri               (download-only artifacts)
      - hiring_probability / odds              (Constitution Rule 4 — absolute)
    """

    # FR-F3a — skill label (student may have renamed it via PUT)
    display_label: str
    # FR-F3b — factual claim (≤~28 words, LLM + fallback, never from AI for score)
    claim: str
    # FR-F3c — verbatim question text
    question: str
    # FR-F3d — verbatim corrected answer text
    answer: str
    # FR-F3e — supporting evidence quote from judge
    evidence_quote: str
    # FR-F3f — rules-derived score + status
    score: float
    status: str
    # FR-F3g — optional clip URL (may be None when no clip was kept)
    clip_ref: Optional[str] = None
    # FR-F3h — how to independently verify the claim
    how_to_check: str
    # FR-F3i — provenance line (issued-by, rules version)
    provenance_line: str
    # FR-F3j — no-hiring-odds footer (Rule 4 explicit text)
    footer: str
    # opaque card id (used by the frontend to build the URL it already has)
    public_id: str
