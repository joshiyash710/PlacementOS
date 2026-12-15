"""FastAPI dependencies — authentication and other shared request-level concerns.

``get_current_user`` is the standard auth dependency used by every protected
route.  It returns the authenticated user's Supabase ``sub`` (UUID string) so
that service calls can pass it to ``rls_session(user_id)`` for RLS enforcement
(Constitution §11.1; spec §15).

Override pattern
----------------
Tests inject an arbitrary user id via ``app.dependency_overrides``::

    from api.deps import get_current_user

    app.dependency_overrides[get_current_user] = lambda: "test-user-uuid"

This is how every route's wrong-user 403 isolation test is wired
(Constitution §13; spec §15).

Verification strategy
---------------------
1. If env ``SUPABASE_JWT_SECRET`` is set → verify locally with PyJWT HS256,
   ``audience="authenticated"``, extract ``sub``.
2. Otherwise → fall back to calling GoTrue
   ``GET {SUPABASE_URL}/auth/v1/user`` with the bearer token and read ``id``.

Failure on any verification path → ``HTTPException(401)``.

Security invariants
-------------------
- Tokens are NEVER logged.
- The ``SUPABASE_JWT_SECRET`` value is NEVER logged or echoed.
- Bearer token is extracted only from the ``Authorization`` header; it is
  discarded after verification.
"""

from __future__ import annotations

import logging
import os
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, Header, HTTPException

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Public dependency
# ---------------------------------------------------------------------------


def get_current_user(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str:
    """Extract and verify the bearer JWT; return the user's ``sub`` (UUID str).

    Parameters
    ----------
    authorization:
        The ``Authorization`` header value injected by FastAPI's dependency
        system.  ``None`` when the header is absent.

    Returns
    -------
    str
        The Supabase user ``sub`` (UUID string).

    Raises
    ------
    HTTPException(401)
        When the header is absent, malformed, or the token fails verification.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header.")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Bearer token is empty.")

    return _verify_token(token)


# ---------------------------------------------------------------------------
# Internal verification helpers
# ---------------------------------------------------------------------------


def _verify_token(token: str) -> str:
    """Verify *token* and return the ``sub`` claim.

    Tries local HS256 verification first (if ``SUPABASE_JWT_SECRET`` is set),
    then falls back to the GoTrue user endpoint.  Token is never logged.
    """
    secret = os.environ.get("SUPABASE_JWT_SECRET", "").strip()
    if secret:
        return _verify_local(token, secret)
    return _verify_gotrue(token)


def _verify_local(token: str, secret: str) -> str:
    """Verify *token* locally using PyJWT HS256.

    ``audience="authenticated"`` matches the claim Supabase sets on all
    authenticated user JWTs.
    """
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
    except jwt.PyJWTError:
        # Do NOT log token or secret values here.
        raise HTTPException(status_code=401, detail="Token verification failed.")

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=401, detail="Token has no sub claim.")
    return str(sub)


def _verify_gotrue(token: str) -> str:
    """Verify *token* by calling the GoTrue user endpoint.

    Falls back to this path when ``SUPABASE_JWT_SECRET`` is not configured.
    Token is placed only in the ``Authorization`` header and never logged.
    """
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    if not supabase_url:
        # Cannot verify without at least one of the two config knobs.
        logger.error(
            "Neither SUPABASE_JWT_SECRET nor SUPABASE_URL is set; "
            "cannot verify JWT. Configure one of them in api/.env."
        )
        raise HTTPException(status_code=401, detail="Token verification failed.")

    url = f"{supabase_url.rstrip('/')}/auth/v1/user"
    try:
        resp = httpx.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=5.0)
        resp.raise_for_status()
        user_id = resp.json().get("id")
    except (httpx.HTTPError, Exception):
        # Do NOT log token values.
        raise HTTPException(status_code=401, detail="Token verification failed.")

    if not user_id:
        raise HTTPException(status_code=401, detail="Token verification failed.")
    return str(user_id)


# ---------------------------------------------------------------------------
# Convenience type alias for route signatures
# ---------------------------------------------------------------------------

CurrentUser = Annotated[str, Depends(get_current_user)]
