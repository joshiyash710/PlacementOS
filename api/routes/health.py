"""Health check route — T-INT-2.

``GET /api/health`` returns 200 ``{"status": "ok"}`` immediately.

Design constraints:
- No auth required (pre-warm ping, FR-A8).
- No DB call — must answer fast even on a cold server so the setup screen
  can fire it at page load to warm the connection.
- Cheap enough for a liveness probe in any future deployment.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/api/health", tags=["infra"])
def health() -> JSONResponse:
    """Liveness probe — no auth, no DB, always fast."""
    return JSONResponse({"status": "ok"})
