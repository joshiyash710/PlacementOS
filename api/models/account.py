"""Pydantic response models for account-level export and deletion.

Covers T-API-15 (GET /api/export) and T-API-16 (DELETE /api/account).

No secrets, keys, or personal text appear in any response field.
"""

from __future__ import annotations

from pydantic import BaseModel


class DeletionResponse(BaseModel):
    """202 completion-signal body for DELETE /api/account (T-API-16, FR-I4).

    Fields
    ------
    status:
        ``"deleted"`` when all DB rows and storage objects were cleaned up.
        ``"partial"`` when DB rows succeeded but storage deletion was not yet
        wired (T-PRIV-1 outstanding) or recorded a non-fatal error.
    rows_deleted:
        Per-table count of rows removed.  Structural metadata only --
        no personal text in this dict.
    storage_attempted:
        ``True`` if the storage-deletion seam was invoked for the user prefix;
        ``False`` if the seam was not wired yet (T-PRIV-1 outstanding).
    errors:
        Non-fatal error strings from the cascade (e.g. partial storage
        failure while all DB rows succeeded).  Empty list = full success.
    """

    status: str
    rows_deleted: dict[str, int]
    storage_attempted: bool
    errors: list[str]
