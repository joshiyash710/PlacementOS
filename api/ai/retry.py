"""Shared retry/backoff for transient provider errors (spec FR-J3).

Retry EXACTLY ONCE with backoff on HTTP 429/500/502/503 (the same transient
set the spike retried on); any other status is surfaced immediately as a typed
:class:`~api.ai.errors.ProviderError`. This is a single retry (two attempts
total), matching Constitution 9a's "retry once then surface an error" posture
for the transport layer, kept separate from the JSON-validation retry which
lives in the provider's ``complete_json``.
"""

from __future__ import annotations

import time
from typing import Callable, TypeVar

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503})

T = TypeVar("T")


def call_with_retry(
    fn: Callable[[], T],
    *,
    provider: str,
    get_status: Callable[[BaseException], int | None],
    is_timeout: Callable[[BaseException], bool],
    sleep: Callable[[float], None] | None = None,
    backoff_base_s: float = 0.6,
) -> T:
    """Invoke ``fn``; on a retryable status, retry once after a short backoff.

    ``get_status`` extracts an HTTP-ish status from a raised exception (or None).
    ``is_timeout`` reports whether the exception is a timeout. ``sleep`` is
    injectable so tests never actually wait.

    Returns ``fn()``'s value. Raises the original exception for a non-retryable
    error, or the second exception if the single retry also fails. Callers wrap
    the raised exception into a typed :class:`ProviderError` /
    :class:`ProviderTimeoutError`.
    """
    max_attempts = 2  # one try + one retry
    last: BaseException | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except BaseException as exc:  # noqa: BLE001 - re-raised below
            last = exc
            status = get_status(exc)
            retryable = status in RETRYABLE_STATUSES or is_timeout(exc)
            if retryable and attempt < max_attempts - 1:
                # Resolve time.sleep at call time (not as a bound default) so it
                # stays patchable by tests and callers can inject their own.
                (sleep or time.sleep)(backoff_base_s * (attempt + 1))
                continue
            raise
    assert last is not None  # unreachable; loop always raises or returns
    raise last
