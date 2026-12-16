# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""What every streamed download shares: the checks of the answer and the atomic write with a byte count.

The components that download a file (a resource, a media file, a data package, the frames of a classification) open the
stream themselves, because each one decides how it authenticates and what its errors say. What is the same for all of
them is here: a file is written to ``<file>.part`` and moved into place only when it is whole, a failed or interrupted
download leaves nothing behind, and ``progress_callback`` is told how many bytes came (``unit="bytes"``, the
``Content-Length`` as ``total`` when the server sends one).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Mapping

import httpx

from trapper_client import err
from trapper_client.progress import Progress

__all__ = ["check_not_proxied", "is_own_server", "raise_for_download", "resolve_url", "save_stream"]

ProgressCallback = Callable[[str, Mapping[str, Any]], None]


def resolve_url(base_url: str, url: str) -> str:
    """The absolute URL of ``url``: one that is absolute stays as it is, a relative one is joined to ``base_url``.

    It is a concatenation, not ``urljoin``, so a server mounted under a prefix (``https://host/trapper``) keeps it for
    a route written with a leading slash (``/api/v2/files/1/``), like every other URL the SDK builds.
    """
    if "://" in url:
        return url
    return f"{base_url.rstrip('/')}/{url.lstrip('/')}"


def is_own_server(base_url: str, url: str) -> bool:
    """Whether ``url`` has the scheme, host and port of ``base_url``: the only URLs that may get the credentials.

    The default port counts (``https://host:443`` is ``https://host``), and the host is compared without case.
    """
    ours, theirs = httpx.URL(base_url), httpx.URL(url)
    return (ours.scheme, ours.host, ours.port) == (theirs.scheme, theirs.host, theirs.port)


def check_not_proxied(response: httpx.Response, what: str) -> None:
    """Refuse the answer of a server that is not behind the proxy that serves Trapper's files.

    Trapper hands the file to its proxy with ``X-Accel-Redirect``; without that proxy the answer is a ``200`` with an
    empty body, which would be saved as an empty file.

    Raises:
        err.APIError: The answer is empty and carries ``X-Accel-Redirect``.
    """
    if response.headers.get("x-accel-redirect") and response.headers.get("content-length") == "0":
        raise err.APIError(
            f"{what}: the server answered 200 with no body and an X-Accel-Redirect header: it is not behind the proxy "
            "that serves Trapper's files, so the file cannot be downloaded"
        )


def raise_for_download(response: httpx.Response, what: str, not_found: str | None = None) -> None:
    """Raise the error that matches a download answer that is not ``200``; do nothing for a ``200``.

    ``502``/``503``/``504`` are a :class:`~trapper_client.err.TransientDownloadError` (a busy server or proxy: the
    caller retries it); a ``404`` is a :class:`~trapper_client.err.NotFoundError`, with ``not_found`` as its message if
    it is given; the rest map as the rest of the SDK does. ``what`` names the download in the message and must not
    carry a token.
    """
    status = response.status_code
    if status == 200:
        return
    if status in (502, 503, 504):
        raise err.TransientDownloadError(f"{what}: the server answered {status}")
    message = not_found if status == 404 and not_found else f"{what}: the server answered {status}"
    raise err.HTTP_ERRORS_MAP.get(status, err.APIError)(message, **err.problem_fields(response))


def _content_length(response: httpx.Response) -> int | None:
    value = response.headers.get("content-length")
    return int(value) if isinstance(value, str) and value.isascii() and value.isdigit() else None


def save_stream(response: httpx.Response, target: Path, progress_callback: ProgressCallback | None = None) -> Path:
    """Write a streamed answer to ``target``, through ``<target>.part``.

    The file appears under its name only when it is whole. If anything fails (the connection, the disk, a callback that
    raises) the ``.part`` file is removed and the error goes on. The folder of ``target`` is created.

    A ``.part`` that is there (a leftover of a cut run, or somebody's link) is removed before the file is created with
    ``"x"``, so it is never written through. Two downloads to the **same** ``target`` at the same time are not supported:
    they share the ``.part`` name, and one can remove the file that the other has open (the batch downloads give each
    resource its own name, so they never do it).

    With ``progress_callback`` it sends the standard events (see :mod:`trapper_client.progress`): ``start``, one
    ``advance`` per chunk and ``finish`` (``ok=False`` if it failed), as ``task="download"`` and ``unit="bytes"``.
    ``total`` is the ``Content-Length`` (``None`` if the server does not send it). The bytes counted are those that came
    over the wire, so with a compressed answer they match ``total`` and not the size of the saved file.

    Returns:
        ``target``.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    progress = Progress(progress_callback, "download", total=_content_length(response), unit="bytes")
    created = False
    try:
        progress.start()
        counted = 0
        on_the_wire: bool | None = None  # does the response count what came over the wire? decided at the first chunk
        # A ``.part`` that is there is a leftover (or somebody's link): it is removed, not written through, and the file
        # is created with "x", which does not follow a link that is put in its place in the meantime.
        part.unlink(missing_ok=True)
        with part.open("xb") as handle:
            created = True   # only now it is a file of this call: if "x" failed, it is somebody else's
            for chunk in response.iter_bytes():
                handle.write(chunk)
                came = getattr(response, "num_bytes_downloaded", None)
                if on_the_wire is None:  # a response that was read already (or a double) counts nothing: the chunks do
                    on_the_wire = isinstance(came, int) and came > 0
                if on_the_wire:
                    step, counted = came - counted, came  # before decoding, so it matches the Content-Length
                else:
                    step = len(chunk)
                if step > 0:
                    progress.advance(step)
        part.replace(target)
    except BaseException:
        if created:  # a staging file that this call did not create (another download of the same file) is not its to remove
            part.unlink(missing_ok=True)
        progress.finish(ok=False)
        raise
    progress.finish(ok=True)
    return target
