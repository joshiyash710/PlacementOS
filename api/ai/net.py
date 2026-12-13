"""IPv4-preference for outbound AI/STT calls.

The spike proved (spike/server/server.py) that on a broken-IPv6 network,
connecting to the AAAA address of a dual-stack host (api.groq.com,
generativelanguage.googleapis.com) HANGS ~21s before falling back to IPv4.
Windows returns IPv6 first in ``getaddrinfo`` order, so ~half of all calls ate
a 21s stall. Filtering ``getaddrinfo`` to AF_INET makes every call fast and
consistent, and falls back to all results for IPv6-only hosts (spec FR-J2).

Opt out with ``PLACEMENTOS_ALLOW_IPV6=1`` (same spirit as the spike's
``SPIKE_ALLOW_IPV6``) — e.g. on a network with working IPv6 and no IPv4.

This monkeypatch is process-wide and idempotent; providers call
``prefer_ipv4()`` at import/construction so the preference is active before the
first outbound socket is opened.
"""

from __future__ import annotations

import os
import socket

ALLOW_IPV6_ENV = "PLACEMENTOS_ALLOW_IPV6"

# Sentinel so we never wrap an already-wrapped getaddrinfo (idempotent).
_PATCH_ATTR = "_placementos_ipv4_first"


def _ipv4_first_factory(original):
    def _ipv4_first(*args, **kwargs):
        res = original(*args, **kwargs)
        v4 = [r for r in res if r[0] == socket.AF_INET]
        # Fall back to the full result set for IPv6-only hosts.
        return v4 or res

    setattr(_ipv4_first, _PATCH_ATTR, True)
    return _ipv4_first


def prefer_ipv4() -> bool:
    """Install the IPv4-first ``getaddrinfo`` filter unless opted out.

    Returns True if the preference is now active, False if opted out via env.
    Idempotent: safe to call from every provider constructor.
    """
    if os.environ.get(ALLOW_IPV6_ENV):
        return False
    current = socket.getaddrinfo
    if not getattr(current, _PATCH_ATTR, False):
        socket.getaddrinfo = _ipv4_first_factory(current)
    return True


def filter_ipv4(results):
    """Pure helper used by the patched ``getaddrinfo`` and by tests.

    Keeps only AF_INET (IPv4) entries, falling back to the full list when there
    are no IPv4 results (IPv6-only host). Does not touch global socket state.
    """
    v4 = [r for r in results if r[0] == socket.AF_INET]
    return v4 or results
