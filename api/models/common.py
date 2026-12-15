"""Shared Pydantic models for the HTTP layer.

``ErrorBody`` and ``ErrorResponse`` are the canonical structured error envelope
used by every exception handler in ``api/main.py`` (Constitution §6).

Shape: ``{"error": {"code": "<snake_case>", "message": "<safe message>"}}``

Route-specific request/response models are **not** defined here — they ship
alongside their own route files.
"""

from __future__ import annotations

from pydantic import BaseModel


class ErrorBody(BaseModel):
    """The inner payload of an API error response."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Top-level structured error envelope returned by all error handlers.

    Example JSON::

        {
          "error": {
            "code": "session_not_found",
            "message": "Interview session not found."
          }
        }
    """

    error: ErrorBody
