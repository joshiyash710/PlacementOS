"""FastAPI application factory for PlacementOS.

Usage (uvicorn)::

    uvicorn api.main:app --reload --port 8000

Usage (programmatic)::

    from api.main import create_app
    app = create_app()

Design constraints
------------------
- Importing this module must NOT require a live DB or network.  All service
  imports that might read env-vars at import time are deferred to the exception
  handler callbacks (which only run at request time).
- Exception handlers map service-layer signal exceptions to HTTP status codes
  plus the structured error envelope ``{"error": {"code", "message"}}``
  (Constitution §6, §18).
- CORS origins are read from env ``WEB_ORIGIN``; default ``http://localhost:3000``.
- Secrets (DB URL, JWT secret, provider keys) are NEVER logged (Constitution §11.2).
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.models.common import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Exception → HTTP mapping helpers
# ---------------------------------------------------------------------------


def _error_response(status: int, code: str, message: str) -> JSONResponse:
    """Build the canonical error envelope as a JSONResponse."""
    body = ErrorResponse(error=ErrorBody(code=code, message=message))
    return JSONResponse(status_code=status, content=body.model_dump())


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns a fully-configured ``FastAPI`` instance with:
    - CORS middleware (origins from ``WEB_ORIGIN`` env var).
    - Structured exception handlers for all known service-layer signals.
    - Health router mounted at ``/api/health``.

    Future routers are included below the clearly-marked placeholder comment.
    """
    app = FastAPI(
        title="PlacementOS API",
        description="AI Career Intelligence & Placement OS — backend API.",
        version="0.1.0",
    )

    # ------------------------------------------------------------------
    # CORS
    # ------------------------------------------------------------------
    web_origin = os.environ.get("WEB_ORIGIN", "http://localhost:3000").strip()
    allowed_origins = [origin.strip() for origin in web_origin.split(",") if origin.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # Exception handlers  (service-layer signal → HTTP + error envelope)
    # ------------------------------------------------------------------
    # A single handler on Exception covers all service-layer signal types
    # via isinstance checks in priority order, then falls through to a
    # catch-all 500.  Imports are lazy so loading api.main at module level
    # never triggers a DB connection or network call.
    #
    # FastAPI (Starlette) allows only ONE handler registered per exception
    # type.  Registering multiple handlers for Exception would silently
    # keep only the last one; we therefore consolidate all mapping here.

    @app.exception_handler(Exception)
    async def _service_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Lazy imports — no DB/network touch at module-load time.
        from api.ai.errors import NoSpeechError  # noqa: PLC0415
        from api.services.db import DBConfigError  # noqa: PLC0415
        from api.services.github_service import GithubUnavailable  # noqa: PLC0415
        from api.services.interview_service import (  # noqa: PLC0415
            CapReached,
            SessionExpired,
            SessionNotFound,
        )
        from api.services.proofcard_service import (  # noqa: PLC0415
            ProofCardConsentError,
            ProofCardIneligibleError,
        )

        if isinstance(exc, DBConfigError):
            # Never echo the DATABASE_URL value (Constitution §11.2).
            logger.error("DBConfigError: DATABASE_URL is misconfigured.")
            return _error_response(
                503,
                "db_unavailable",
                "Database is unavailable. Please try again later.",
            )

        if isinstance(exc, GithubUnavailable):
            message = (
                exc.actionable_message
                if exc.actionable_message
                else "GitHub data could not be fetched. Try again or paste your project notes."
            )
            return _error_response(502, "github_unavailable", message)

        if isinstance(exc, CapReached):
            return _error_response(
                409,
                "cap_reached",
                "Daily interview limit reached. Remaining interviews reset at midnight.",
            )

        if isinstance(exc, SessionExpired):
            return _error_response(
                410,
                "session_expired",
                "Interview session has expired and can no longer be resumed.",
            )

        if isinstance(exc, SessionNotFound):
            return _error_response(
                404,
                "session_not_found",
                "Interview session not found.",
            )

        if isinstance(exc, ProofCardIneligibleError):
            return _error_response(
                403,
                "proof_card_ineligible",
                "This answer does not meet the Proof Card eligibility threshold.",
            )

        if isinstance(exc, ProofCardConsentError):
            return _error_response(
                422,
                "proof_card_consent_required",
                "Publish consent is required before a Proof Card can be created.",
            )

        if isinstance(exc, NoSpeechError):
            return _error_response(
                422,
                "no_speech_detected",
                "No speech detected in the audio. Please speak clearly and try again.",
            )

        # Catch-all: do NOT leak internals or stack traces in the response.
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return _error_response(
            500,
            "internal_error",
            "An unexpected error occurred. Please try again.",
        )

    # ------------------------------------------------------------------
    # Routers
    # ------------------------------------------------------------------
    from api.routes.health import router as health_router  # noqa: PLC0415
    from api.routes.interviews import router as interviews_router  # noqa: PLC0415
    from api.routes.ws_live import router as ws_live_router  # noqa: PLC0415

    app.include_router(health_router)
    app.include_router(interviews_router)
    app.include_router(ws_live_router)

    # TODO: include future route modules here as they ship.
    # from api.routes.proof_card    import router as proof_card_router
    # from api.routes.public_proof  import router as public_proof_router
    # from api.routes.consents      import router as consents_router
    # from api.routes.account       import router as account_router
    # app.include_router(proof_card_router)
    # app.include_router(public_proof_router)
    # app.include_router(consents_router)
    # app.include_router(account_router)

    return app


# ---------------------------------------------------------------------------
# Module-level app instance for uvicorn / ASGI servers
# ---------------------------------------------------------------------------

app = create_app()
