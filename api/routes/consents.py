"""Consent routes — T-API-14.

Implements:
  POST /api/consents  — record a granular consent grant (append-only).
  GET  /api/consents  — list the caller's own consent grants (RLS-scoped).

Spec reference: §11.12, FR-I1, Constitution §11.3.

Auth and isolation
------------------
Every route depends on ``CurrentUser`` (from ``api.deps``).  GET uses
``rls_session(user_id)`` so Postgres RLS hides rows belonging to other users.
An explicit 403 guard would be redundant on GET because RLS already limits the
result set to the caller's own rows; nevertheless the route is tested with the
wrong-user pattern to confirm the isolation invariant (the wrong user receives
an empty list, not another user's grants).

For POST the service calls ``rls_session(user_id)`` internally — the INSERT row
gets the authenticated user's id; a different user's id can never be injected
because it comes from the verified JWT, not from the request body.

Append-only contract
--------------------
``consent_service.record_consent`` is INSERT-only.  Revocation is a new row
with ``granted=False``.  There is no UPDATE or DELETE path here (Constitution
§11.3, migration 0003).

Scope validation
----------------
``scope`` is a Pydantic enum (``ConsentScope``) so FastAPI rejects unknown
values with 422 before the route body executes.  The service also validates,
giving a double gate with no extra code needed here.

Error codes
-----------
401 — missing/invalid JWT (from ``CurrentUser`` dependency).
422 — invalid scope value (Pydantic enum validation).
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from api.deps import CurrentUser
from api.models.consent import (
    ConsentGrantResponse,
    ConsentListResponse,
    ConsentRequest,
    ConsentScope,
)
from api.services.consent_service import record_consent
from api.services.db import rls_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/consents", tags=["consents"])


# ---------------------------------------------------------------------------
# T-API-14a — POST /api/consents
# ---------------------------------------------------------------------------


@router.post("", status_code=201)
def create_consent(
    body: ConsentRequest,
    user_id: CurrentUser,
) -> JSONResponse:
    """Record a granular consent grant for the authenticated user (spec §11.12, T-API-14).

    The ``scope`` field must be one of the four valid consent dimensions; any
    other value is rejected by Pydantic with 422 before this function executes.
    This is an append-only INSERT — revocation is a new row with
    ``granted=False``, never an UPDATE (Constitution §11.3).

    After the INSERT via ``record_consent`` the route fetches the newly created
    row (by user_id + scope + latest created_at) and returns it.

    Status codes:
      201 — ConsentGrantResponse with the created row.
      401 — missing/invalid JWT.
      422 — invalid scope value.
    """
    # Delegate to the service (validates scope a second time internally).
    record_consent(
        user_id=user_id,
        scope=body.scope.value,
        granted=body.granted,
        session_id=body.session_id,
    )

    # Fetch the row just inserted — select the latest row for this user+scope
    # (there may be prior rows; we want the one we just inserted).
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT id, scope, granted, session_id, created_at
            FROM   consent_grant
            WHERE  user_id = %s
              AND  scope   = %s
            ORDER  BY created_at DESC
            LIMIT  1
            """,
            (user_id, body.scope.value),
        )
        row = cur.fetchone()

    # row will always exist here because we just inserted it.
    created = ConsentGrantResponse(
        id=str(row[0]),
        scope=ConsentScope(row[1]),
        granted=bool(row[2]),
        session_id=str(row[3]) if row[3] is not None else None,
        created_at=row[4],
    )

    return JSONResponse(status_code=201, content=created.model_dump(mode="json"))


# ---------------------------------------------------------------------------
# T-API-14b — GET /api/consents
# ---------------------------------------------------------------------------


@router.get("", status_code=200)
def list_consents(
    user_id: CurrentUser,
) -> JSONResponse:
    """List all consent grants belonging to the authenticated user (spec §11.12, T-API-14).

    Returns ONLY the caller's own grants.  RLS enforces this at the DB level
    (first gate); the ``user_id = %s`` predicate in the WHERE clause is the
    second gate (defense in depth, Constitution §13).

    A wrong user receives an empty list — they cannot infer whether another
    user has any grants because the response shape is identical (empty list vs
    populated list; RLS just hides the rows).

    Status codes:
      200 — ConsentListResponse{grants: [...]}.
      401 — missing/invalid JWT.
    """
    with rls_session(user_id) as cur:
        cur.execute(
            """
            SELECT id, scope, granted, session_id, created_at
            FROM   consent_grant
            WHERE  user_id = %s
            ORDER  BY created_at ASC
            """,
            (user_id,),
        )
        rows = cur.fetchall()

    grants = [
        ConsentGrantResponse(
            id=str(r[0]),
            scope=ConsentScope(r[1]),
            granted=bool(r[2]),
            session_id=str(r[3]) if r[3] is not None else None,
            created_at=r[4],
        )
        for r in rows
    ]

    response = ConsentListResponse(grants=grants)
    return JSONResponse(status_code=200, content=response.model_dump(mode="json"))
