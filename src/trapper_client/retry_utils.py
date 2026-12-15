# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Shared tenacity retry helper for chunked CSV imports.

Failures before the request is sent (the connection cannot be made, or none
is free) are what an import retries by default: sending it again cannot do the
work twice. A read timeout or a reset connection may have reached the server
(these imports have no idempotency key), so it is retried only with
``retry_ambiguous=True`` (see :func:`retrying_for_chunk_upload`). A 4xx/5xx
HTTP response is a different kind of failure (a validation error, a missing
project, ...); retrying can't fix that, and it never triggers this retry
since the import methods return the raw response instead of raising for it.
"""
from __future__ import annotations

import httpx

from trapper_client import err
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential


#: Errors raised before the request reached the server: sending it again cannot do the work twice.
_NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


def retrying_for_chunk_upload(attempts: int, min_wait: float, max_wait: float, ambiguous: bool = False) -> Retrying:
    """Build a tenacity ``Retrying`` instance for one chunk/file upload attempt.

    Retries only on network-level errors, never on HTTP status codes, since those come back as plain
    ``httpx.Response`` objects here, not exceptions. By default only those that happen **before the request is
    sent** (the connection cannot be made, or none is free): after a read timeout or a reset connection the server
    may have processed the chunk, and these imports carry no idempotency key, so a second ``POST`` could import it
    twice (or fail on what the first one wrote).

    Args:
        attempts: Maximum number of attempts (the first try plus retries).
        min_wait: Minimum exponential backoff delay in seconds.
        max_wait: Maximum exponential backoff delay in seconds.
        ambiguous: Also retry when the outcome is unknown (read timeout, connection reset after sending, ...).

    Returns:
        A ``Retrying`` instance, callable as ``retrying(fn, *args, **kwargs)``.
    """
    return Retrying(
        reraise=True,
        stop=stop_after_attempt(max(1, attempts)),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        retry=retry_if_exception_type(httpx.TransportError if ambiguous else _NOT_SENT),
    )


def retrying_for_download(attempts: int, min_wait: float, max_wait: float) -> Retrying:
    """Build a tenacity ``Retrying`` instance for one file download.

    Retries on network-level transport errors and on ``502``/``503``/``504`` answers
    (:class:`~trapper_client.err.TransientDownloadError`): a proxy or a server that is busy. A ``404``, a
    permission error or any other answer is not retried, since another attempt cannot fix it.

    Returns:
        The configured ``Retrying``; it re-raises the last error when the attempts are over.
    """
    return Retrying(
        reraise=True,
        stop=stop_after_attempt(max(1, attempts)),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        retry=retry_if_exception_type((httpx.TransportError, err.TransientDownloadError)),
    )
