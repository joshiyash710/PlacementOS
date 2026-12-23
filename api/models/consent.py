"""Pydantic request/response models for the consent endpoints.

Covers T-API-14 (POST /api/consents, GET /api/consents).

Scope enum matches the CHECK constraint in migration 0003 and the
``VALID_SCOPES`` frozenset in ``api/services/consent_service.py``.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Scope enum — single source of truth for the HTTP layer
# ---------------------------------------------------------------------------


class ConsentScope(str, Enum):
    """Granular consent scopes (FR-I1, migrations 0003 + 0009).

    Five values, one per dimension of consent.  The first four are the
    interview scopes (session-scoped); ``github_scan`` is the GitHub Check
    scope and is **profile-scoped** — recorded with ``session_id = NULL``
    because it exists before and independently of any interview session
    (GitHub Check spec §15 / FR-1, C-2).  Using an Enum here means FastAPI
    validates the value at request parse time and returns 422 automatically
    if an unknown string is submitted — no manual check needed in the route.
    """

    mic = "mic"
    save_recording = "save_recording"
    keep_clip = "keep_clip"
    publish_clip = "publish_clip"
    github_scan = "github_scan"


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------


class ConsentRequest(BaseModel):
    """Body for POST /api/consents (spec §11.12).

    Fields
    ------
    scope:
        One of the granular consent dimensions (``ConsentScope``).  Invalid
        values → 422 from FastAPI's Pydantic validation layer before the route
        body runs.
    granted:
        ``True`` = student grants consent; ``False`` = student revokes.
        A revocation is a new append-only row (Constitution §11.3).
    session_id:
        Optional UUID string of the ``interview_session`` this consent row is
        linked to.  Omit (or pass ``null``) when recording consent before the
        session exists (e.g. the setup screen).
    """

    scope: ConsentScope
    granted: bool
    session_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class ConsentGrantResponse(BaseModel):
    """A single consent grant row returned to the client.

    Fields match the ``consent_grant`` table columns (spec §12.8) minus
    any internal implementation details.  The ``user_id`` is omitted — the
    caller already knows their own ID and including it would be redundant.
    """

    id: str
    scope: ConsentScope
    granted: bool
    session_id: Optional[str] = None
    created_at: datetime


class ConsentListResponse(BaseModel):
    """Response envelope for GET /api/consents.

    Returns only the caller's own grants (RLS-enforced at the DB layer;
    confirmed by the wrong-user 403 test).
    """

    grants: list[ConsentGrantResponse]
