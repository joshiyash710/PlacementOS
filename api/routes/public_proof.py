"""Public Proof Card route — T-API-13 (spec §11.11).

Endpoint
--------
GET /public/proof/{public_id}

Security contract
-----------------
* NO auth.  This endpoint is explicitly public (spec §11.11).
* PROJECTION ALLOWLIST — only FR-F3 fields are returned.  The model
  ``PublicCardResponse`` in ``api/models/proof_card`` structurally excludes
  user_id, email, coaching, full transcript, prompt_version, status_key,
  and any odds/probability field (Constitution Rule 4).
* 404 on missing or unpublished card — never 403 or 500 that leaks existence
  (spec §11.11, §15).
* ``X-Robots-Tag: noindex`` response header on every response from this router.
* Per-IP rate-limit: 60 requests / 60-second window, in-process stdlib only
  (no new dependency — single-instance free tier, spec §11.11).  429 when
  exceeded; ``X-RateLimit-Limit`` and ``Retry-After`` headers included.

Design notes
------------
The rate limiter uses a fixed-window (1-minute bucket) approach with a
``collections.defaultdict(deque)`` keyed by client IP.  It is in-process and
does not survive restarts — acceptable for the free-tier single-instance
deployment stated in the spec.  Any horizontal scale would require a Redis
limiter (future ADR).

Client IP is read from the direct TCP connection by default (``request.client.host``).
``X-Forwarded-For`` is only honoured when the ``TRUST_FORWARDED_FOR`` env var is
set to ``1``/``true``/``yes`` — an explicit opt-in that must only be enabled when a
trusted reverse proxy is confirmed.  This prevents XFF-spoofing from bypassing the
per-IP rate limiter (T-SEC-3 M-1).
"""

from __future__ import annotations

import ipaddress
import logging
import os
import time
from collections import defaultdict, deque
from typing import Deque

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from api.models.proof_card import PublicCardResponse
from api.services.db import rls_session, service_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["public"])

# ---------------------------------------------------------------------------
# T-SEC-3 M-1: Trusted-proxy flag for X-Forwarded-For handling.
# Default is OFF so a rotating XFF header cannot spoof per-IP rate-limit buckets.
# Set TRUST_FORWARDED_FOR=1 only when a trusted reverse proxy is confirmed.
# ---------------------------------------------------------------------------
_TRUST_FORWARDED_FOR: bool = os.environ.get(
    "TRUST_FORWARDED_FOR", ""
).lower() in ("1", "true", "yes")

# ---------------------------------------------------------------------------
# Rate limiter (stdlib only — no new dependency)
# ---------------------------------------------------------------------------

_RATE_LIMIT_MAX = 60       # requests per window
_RATE_WINDOW_SECS = 60     # window length in seconds

# Deque of timestamps (float epoch seconds) per IP address.
_rate_buckets: dict[str, Deque[float]] = defaultdict(deque)


def _check_rate_limit(ip: str) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds).

    Prunes stale timestamps outside the current window, then checks if the
    new request is within the limit.  Thread-safe enough for a single-process
    ASGI deployment (the GIL protects deque ops in CPython).

    Parameters
    ----------
    ip:
        Client IP string (from X-Forwarded-For or direct connection).

    Returns
    -------
    (allowed, retry_after)
        ``allowed=True`` if the request is within quota.
        ``retry_after`` is seconds until the oldest timestamp expires (only
        meaningful when ``allowed=False``).
    """
    now = time.monotonic()
    bucket = _rate_buckets[ip]

    # Prune timestamps older than the window.
    while bucket and now - bucket[0] > _RATE_WINDOW_SECS:
        bucket.popleft()

    if len(bucket) >= _RATE_LIMIT_MAX:
        oldest = bucket[0]
        retry_after = max(1, int(_RATE_WINDOW_SECS - (now - oldest)) + 1)
        return False, retry_after

    bucket.append(now)
    return True, 0


def _get_client_ip(request: Request) -> str:
    """Extract the verified client IP for rate-limiting (T-SEC-3 M-1).

    Default: use ``request.client.host`` (the direct TCP peer). ``X-Forwarded-For``
    is only honoured when ``_TRUST_FORWARDED_FOR`` is explicitly enabled via the
    ``TRUST_FORWARDED_FOR`` env var — otherwise any client can forge that header to
    get a fresh rate-limit bucket. When trust IS enabled the first XFF entry is
    validated with ``ipaddress.ip_address``; an invalid or empty value silently
    falls back to ``request.client.host`` (never raises, never 500).
    """
    # Authoritative direct-connection IP is always the fallback.
    direct_ip = request.client.host if request.client else "unknown"

    if not _TRUST_FORWARDED_FOR:
        # Trust mode OFF (default): ignore XFF — cannot be forged to bypass limiter.
        return direct_ip

    # Trust mode ON: honour the first XFF entry but validate it.
    xff = request.headers.get("X-Forwarded-For", "").strip()
    if xff:
        first = xff.split(",")[0].strip()
        try:
            ipaddress.ip_address(first)
            return first
        except ValueError:
            # Malformed XFF entry — fall back silently, never 500.
            logger.debug(
                "public_proof._get_client_ip: malformed XFF entry %r — "
                "falling back to direct IP",
                first,
            )
    return direct_ip


# ---------------------------------------------------------------------------
# T-API-13 — GET /public/proof/{public_id}
# ---------------------------------------------------------------------------


@router.get("/public/proof/{public_id}", status_code=200)
def get_public_proof(
    public_id: str,
    request: Request,
) -> JSONResponse:
    """Return the public Proof Card for *public_id* (spec §11.11, T-API-13).

    Security invariants enforced here
    ----------------------------------
    1. No auth check — this endpoint is public by design.
    2. Rate-limited per IP (60 req / 60s).  429 with ``Retry-After`` when hit.
    3. Only published cards (``published_at IS NOT NULL``) are returned.
       Missing or unpublished → 404 (never 403/500 that leaks existence).
    4. The DB query uses the service-role session (bypasses RLS) because there
       is no authenticated user to set JWT claims for.  The query is
       restricted to the ``published_at IS NOT NULL`` predicate and the
       explicit allowlist projection below — no sensitive columns are fetched.
    5. The response is serialised through ``PublicCardResponse``, which is an
       explicit Pydantic allowlist model.  Sensitive fields are structurally
       absent from the serialised JSON.
    6. ``X-Robots-Tag: noindex`` is set on EVERY response (200, 404, 429).

    Status codes
    ------------
    200 — card found and published; PublicCardResponse body.
    404 — not found or not published (existence leak avoidance).
    429 — rate limit exceeded; ``Retry-After`` header present.
    """
    _noindex_headers = {"X-Robots-Tag": "noindex"}

    # --- Rate limit gate ------------------------------------------------
    client_ip = _get_client_ip(request)
    allowed, retry_after = _check_rate_limit(client_ip)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": "rate_limited",
                    "message": "Too many requests. Please wait before trying again.",
                }
            },
            headers={
                **_noindex_headers,
                "X-RateLimit-Limit": str(_RATE_LIMIT_MAX),
                "Retry-After": str(retry_after),
            },
        )

    # --- DB fetch (FR-F3 allowlist columns only) -------------------------
    # service_session bypasses RLS because there is no authenticated user.
    # The query explicitly names only the allowed columns — no SELECT *.
    # Only published cards are surfaced (published_at IS NOT NULL).
    try:
        with service_session() as cur:
            cur.execute(
                """
                SELECT
                    public_id,
                    display_label,
                    claim,
                    question,
                    answer,
                    evidence_quote,
                    score,
                    status,
                    clip_ref,
                    how_to_check,
                    provenance_line,
                    footer
                FROM   proof_card
                WHERE  public_id    = %s
                  AND  published_at IS NOT NULL
                """,
                (public_id,),
            )
            row = cur.fetchone()
    except Exception:
        logger.exception(
            "public_proof.get_public_proof: DB error for public_id=%s", public_id
        )
        # On DB error we return 404 (never 500 that leaks existence).
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": "not_found",
                    "message": "Proof Card not found.",
                }
            },
            headers=_noindex_headers,
        )

    if row is None:
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": "not_found",
                    "message": "Proof Card not found.",
                }
            },
            headers=_noindex_headers,
        )

    # Unpack in the exact column order above — explicit, never SELECT *.
    (
        db_public_id,
        display_label,
        claim,
        question,
        answer,
        evidence_quote,
        score,
        status,
        clip_ref,
        how_to_check,
        provenance_line,
        footer,
    ) = row

    # Build response through the allowlist model.
    card = PublicCardResponse(
        public_id=str(db_public_id),
        display_label=display_label or "",
        claim=claim or "",
        question=question or "",
        answer=answer or "",
        evidence_quote=evidence_quote or "",
        score=float(score) if score is not None else 0.0,
        status=status or "",
        clip_ref=clip_ref,
        how_to_check=how_to_check or "",
        provenance_line=provenance_line or "",
        footer=footer or "",
    )

    # Serialise through Pydantic — structurally forbidden fields cannot appear.
    response_dict = card.model_dump()

    # Paranoia check: assert forbidden fields are absent (Constitution Rule 4).
    _FORBIDDEN_FIELDS = {
        "user_id", "email", "session_id", "turn_id",
        "coaching", "coaching_json",
        "transcript",
        "hiring_probability", "selection_probability", "hiring_odds",
        "prompt_version", "status_key",
    }
    leaked = _FORBIDDEN_FIELDS & set(response_dict.keys())
    if leaked:  # pragma: no cover — structural model prevents this
        logger.error(
            "public_proof: FORBIDDEN FIELDS in response: %s — dropping them",
            leaked,
        )
        for f in leaked:
            response_dict.pop(f, None)

    return JSONResponse(
        status_code=200,
        content=response_dict,
        headers=_noindex_headers,
    )
