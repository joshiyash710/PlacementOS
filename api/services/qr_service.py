"""QR code generation service — server-side, no external QR API (AC-15, FR-F7).

Generates a QR code PNG for a given URL using ``segno``, a spec-compliant
pure-Python QR encoder.  No outbound HTTP call; all encoding is in-process.

The old hand-rolled QR encoder (stdlib ``struct``/``zlib`` only) has been
replaced because a hand-rolled encoder risks producing unscannable QR codes.
``segno`` is the owner-approved replacement (see task scope decision).

Public API (unchanged from v1 — proofcard_service.py needs no edits)
----------------------------------------------------------------------
1. ``make_qr_png(url, *, scale)``      — returns raw PNG ``bytes``.
2. ``make_qr_data_uri(url, *, scale)`` — returns ``data:image/png;base64,...``.

Design rule — no external QR API
---------------------------------
Constitution §11.2 and the task spec (T-SVC-7) both prohibit calling an
external QR code service.  This implementation is entirely in-process.
``make_qr_data_uri`` must NOT contain an ``http://`` or ``https://`` prefix
in the returned string; it embeds the PNG as a base-64 data URI suitable for
use directly in an ``<img src=...>`` tag (AC-15).
"""

from __future__ import annotations

import io

import segno  # type: ignore[import-untyped]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def make_qr_png(url: str, *, scale: int = 10) -> bytes:
    """Return a PNG-encoded QR code for *url* as raw bytes.

    Parameters
    ----------
    url:
        The URL to encode.  ``segno`` auto-selects the QR version that fits
        the content, so there is no hard byte-length cap.
    scale:
        Side length in pixels for each QR module (default 10).

    Returns
    -------
    bytes
        Raw PNG image bytes starting with the standard PNG magic bytes
        ``\\x89PNG\\r\\n\\x1a\\n``.
    """
    qr = segno.make(url, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale)
    return buf.getvalue()


def make_qr_data_uri(url: str, *, scale: int = 10) -> str:
    """Return a data URI (``data:image/png;base64,...``) for the QR code.

    The data URI can be used as the ``src`` of an ``<img>`` tag in a
    self-contained HTML export with no external resource fetches (AC-15).

    Parameters
    ----------
    url:
        The URL to encode.
    scale:
        Pixels per module; default 10.

    Returns
    -------
    str
        A ``data:image/png;base64,...`` string.  Never an external URL.
    """
    qr = segno.make(url, error="m")
    # segno's png_data_uri returns "data:image/png;base64,<b64>" directly.
    return qr.png_data_uri(scale=scale)


# ---------------------------------------------------------------------------
# Backward-compatibility alias
# ---------------------------------------------------------------------------
# The old hand-rolled implementation exposed QRCapacityError.
# proofcard_service.py does NOT import it (confirmed by grep), so this is a
# no-op alias kept only in case any other import site references it.

class QRCapacityError(ValueError):
    """Obsolete — segno auto-sizes the QR version; this error is never raised.

    Kept as a no-op alias for backward compatibility with any code that may
    have imported it.  ``make_qr_png`` and ``make_qr_data_uri`` no longer
    raise this error.
    """
