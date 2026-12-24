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
import threading
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, Header, HTTPException
from jwt import PyJWKClient

logger = logging.getLogger(__name__)

# Asymmetric algorithms used by Supabase's new JWT signing keys (P-256 ECC =
# ES256; RSA = RS256). Tokens signed this way are verified against the project's
# JWKS public keys, not the legacy HS256 shared secret.
_ASYMMETRIC_ALGS = frozenset({"ES256", "ES384", "ES512", "RS256", "RS384", "RS512", "EDDSA"})

# One PyJWKClient per JWKS URL (it caches fetched keys internally).
_jwks_lock = threading.Lock()
_jwks_clients: dict[str, PyJWKClient] = {}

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

    Routes by the token's ``alg`` header, so BOTH Supabase key systems work:
    - asymmetric (ES256/RS256 — new signing keys) → verify against the project
      JWKS public keys (the legacy shared secret cannot verify these);
    - HS256 (legacy shared secret) → verify locally when ``SUPABASE_JWT_SECRET``
      is set, else fall back to the GoTrue user endpoint.

    Token is never logged.
    """
    try:
        alg = str(jwt.get_unverified_header(token).get("alg", "")).upper()
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Token verification failed.")

    if alg in _ASYMMETRIC_ALGS:
        return _verify_jwks(token)

    secret = os.environ.get("SUPABASE_JWT_SECRET", "").strip()
    if secret:
        return _verify_local(token, secret)
    return _verify_gotrue(token)


def _jwks_client() -> PyJWKClient:
    """Return a cached ``PyJWKClient`` for the project's JWKS endpoint."""
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    if not supabase_url:
        raise HTTPException(status_code=401, detail="Token verification failed.")
    url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    with _jwks_lock:
        client = _jwks_clients.get(url)
        if client is None:
            client = PyJWKClient(url)
            _jwks_clients[url] = client
        return client


def _verify_jwks(token: str) -> str:
    """Verify an asymmetric (ES256/RS256) token against the project JWKS.

    The public keys are safe to fetch; the token is never logged. Used for
    Supabase's new JWT signing keys (P-256 ECC by default).
    """
    if not os.environ.get("SUPABASE_URL", "").strip():
        logger.error("SUPABASE_URL is not set; cannot verify an asymmetric JWT via JWKS.")
        raise HTTPException(status_code=401, detail="Token verification failed.")
    try:
        signing_key = _jwks_client().get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=list(_ASYMMETRIC_ALGS),
            audience="authenticated",
        )
    except (jwt.PyJWTError, Exception):  # noqa: BLE001 — never leak token/key details
        raise HTTPException(status_code=401, detail="Token verification failed.")

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=401, detail="Token has no sub claim.")
    return str(sub)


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
    # Supabase's gateway requires an apikey header in addition to the bearer
    # token; without it the request is rejected before GoTrue sees the token.
    headers = {"Authorization": f"Bearer {token}"}
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if anon_key:
        headers["apikey"] = anon_key
    try:
        resp = httpx.get(url, headers=headers, timeout=5.0)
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
