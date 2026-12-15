"""Account-level export and deletion routes (T-API-15, T-API-16).

GET  /api/export   -- returns a ZIP of all the caller's data (FR-I4).
DELETE /api/account -- cascade-deletes every row/file/clip/card (FR-I4).

Auth: JWT required on both endpoints (CurrentUser dependency).

Privacy invariants
------------------
- Export ZIP contains ONLY the authenticated caller's data (WHERE user_id=%s
  bound param enforced by export_service; service_session bypass is scoped).
- No API keys, DB credentials, or secrets appear in the ZIP (export_service
  contract + test asserts).
- Deletion is scoped to the caller via deletion_service(user_id).
- Neither endpoint accepts a user_id parameter from the client -- the user is
  always taken from the verified JWT (Constitution 11.1, Rule 5).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter
from fastapi.responses import Response

from api.deps import CurrentUser
from api.models.account import DeletionResponse
from api.services.deletion_service import delete_account
from api.services.export_service import export_user_data

logger = logging.getLogger(__name__)

router = APIRouter(tags=["account"])


# --------------------------------------------------------------------------
# T-API-15 -- GET /api/export
# --------------------------------------------------------------------------


@router.get("/api/export", status_code=200)
def export_account_data(user_id: CurrentUser) -> Response:
    """Return a ZIP of all the caller's interview data (spec §11.13, T-API-15).

    The ZIP is built entirely from rows WHERE user_id = %s (bound param) on
    every section-12 table.  The service uses service_session() (RLS bypass)
    but every SELECT carries the caller's user_id as a bound parameter --
    there is no path to include another user's data.

    Status codes:
      200 -- ZIP returned as application/zip; filename export.zip.
      401 -- missing or invalid JWT.
    """
    zip_bytes = export_user_data(user_id)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=\"export.zip\""},
    )


# --------------------------------------------------------------------------
# T-API-16 -- DELETE /api/account
# --------------------------------------------------------------------------


@router.delete("/api/account", status_code=202)
def delete_account_route(user_id: CurrentUser) -> DeletionResponse:
    """Cascade-delete every row/file/recording/Proof Card for the caller
    (spec §11.13, T-API-16, FR-I4, AC-11).

    Delegates entirely to deletion_service.delete_account(user_id), which:
    - Deletes rows in FK-safe order (children before parents).
    - Every DELETE carries WHERE user_id = %s (bound param) for defence-in-
      depth even though service_session() bypasses RLS.
    - Attempts storage deletion via the _delete_storage_objects seam.

    Status codes:
      202 -- DeletionResponse{status, rows_deleted, storage_attempted, errors}.
      401 -- missing or invalid JWT.
    """
    result = delete_account(user_id)

    status = "deleted" if result.success else "partial"
    logger.info(
        "account.delete_account_route: user=%s status=%s tables=%d errors=%d",
        user_id,
        status,
        len(result.rows_deleted),
        len(result.errors),
    )

    return DeletionResponse(
        status=status,
        rows_deleted=result.rows_deleted,
        storage_attempted=result.storage_deletion_attempted,
        errors=result.errors,
    )
