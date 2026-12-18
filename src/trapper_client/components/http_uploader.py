# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Resumable chunked file uploader of Trapper v1 (the custom ``uploader/`` protocol)."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import aiofiles
import attr
import httpx
import logging
from blake3 import blake3
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from trapper_client import err
from trapper_client.api_client_base import APIClientBase, VerifyingAsyncClient, ssl_verify
from trapper_client.components._run_sync import run_sync
from trapper_client.components.base import is_ninja
from trapper_client.progress import Progress

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024 * 1024   # 64 MB
READ_CHUNK_SIZE = 4 * 1024 * 1024  # 4 MB


def _may_pass(error: BaseException) -> bool:
    """Whether another attempt may work: a network error or a server error, not a refusal (4xx)."""
    if isinstance(error, HTTPUploaderError):
        return error.status is not None and error.status >= 500
    return isinstance(error, httpx.TransportError)


class HTTPUploaderError(err.UploaderError):
    """Base exception for HTTP uploader errors.

    Attributes:
        status: The HTTP status of a refused request; ``None`` for the other errors.
    """

    def __init__(self, message: str = "", status: int | None = None) -> None:
        """Create the error.

        Args:
            message: The text of the error.
            status: HTTP status of the answer, when the server refused a request.
        """
        super().__init__(message, status=status)


def _check(response: httpx.Response, what: str) -> None:
    """Raise :class:`HTTPUploaderError` unless the server accepted the request."""
    if not response.is_success:
        raise HTTPUploaderError(
            f"{what}: the server answered {response.status_code}: {response.text[:300]}", status=response.status_code
        )


@attr.s
class _UploadState:
    """The resume state of one upload: each call has its own, so one uploader can send several files at once."""

    path: str = attr.ib()
    meta: Dict[str, Any] = attr.ib(factory=dict)
    lock: asyncio.Lock = attr.ib(factory=asyncio.Lock)


@attr.s
class HTTPUploader:
    """Resumable chunked file uploader for the Trapper upload API.

    - Uploads files in 64 MB chunks using async I/O.
    - BLAKE3 hashes verify both per-chunk and full-file integrity.
    - Progress is persisted in a sidecar ``.uploadmeta.json`` file so an
      interrupted upload can skip already-delivered chunks.
    - An optional ``progress_callback(event, data)`` receives real-time events.

    Usage::

        uploader = HTTPUploader(client=trapper_client)
        uploader.upload(Path("/data/video.mp4"), "storage/project1/video.mp4")
    """

    client: APIClientBase = attr.ib()
    #: Of each operation (not of the whole upload): a silent connection fails and the chunk is tried again. Generous,
    #: as the server hashes the whole file before it answers the end of the upload.
    timeout: httpx.Timeout = attr.ib(factory=lambda: httpx.Timeout(600.0, connect=30.0), kw_only=True)
    max_parallel: int = attr.ib(default=4)
    progress_callback: Optional[Callable[[str, Dict[str, Any]], None]] = attr.ib(default=None)
    #: For tests: the transport of the HTTP client.
    transport: Optional[httpx.AsyncBaseTransport] = attr.ib(default=None, repr=False)

    # ── authentication ────────────────────────────────────────────────────────

    async def _login(self, http: httpx.AsyncClient) -> None:
        """Authenticate and store the session cookie in the shared httpx client."""
        if not self.client.user_name or not self.client.user_password:
            raise HTTPUploaderError("The uploader logs in with user_name and user_password: an access_token is not enough")
        response = await http.post(
            "uploader/auth/login",
            json={"username": self.client.user_name, "password": self.client.user_password},
        )
        _check(response, "login")
        data = response.json()
        # The login answers {"sessionid": …} — or, wrapped like the rest of Trapper's API, {"results": [{"sessionid": …}]}.
        answer = data if isinstance(data, dict) else {}
        results = answer.get("results")
        if not answer.get("sessionid") and isinstance(results, list) and results and isinstance(results[0], dict):
            answer = results[0]
        session_id = answer.get("sessionid")
        if not session_id:
            raise HTTPUploaderError(f"The uploader's login was accepted but its answer has no sessionid: {str(data)[:200]}")
        http.cookies.set("sessionid", session_id)
        if self.progress_callback:
            self.progress_callback("login", {"username": answer.get("username")})

    # ── hashing ───────────────────────────────────────────────────────────────

    async def _compute_hashes(self, path: str) -> tuple[str, List[str]]:
        """Compute full-file and per-chunk BLAKE3 hashes."""
        full_hasher = blake3()
        chunk_hashes = []
        total_size = os.path.getsize(path)
        total_chunks = (total_size + CHUNK_SIZE - 1) // CHUNK_SIZE

        async with aiofiles.open(path, "rb") as f:
            for i in range(total_chunks):
                remaining = CHUNK_SIZE
                chunk_hasher = blake3()
                while remaining > 0:
                    buf = await f.read(min(READ_CHUNK_SIZE, remaining))
                    if not buf:
                        break
                    remaining -= len(buf)
                    full_hasher.update(buf)
                    chunk_hasher.update(buf)
                    if self.progress_callback:
                        self.progress_callback("hash_progress", {"bytes": len(buf)})
                chunk_hashes.append(chunk_hasher.hexdigest())

        return full_hasher.hexdigest(), chunk_hashes

    # ── metadata (resume state) ───────────────────────────────────────────────

    async def _write_metadata(self, state: _UploadState, updater: Callable[[Dict[str, Any]], None]) -> None:
        """Apply ``updater`` to the state and atomically flush it to disk."""
        async with state.lock:
            updater(state.meta)
            tmp = state.path + ".tmp"
            async with aiofiles.open(tmp, "w") as f:
                await f.write(json.dumps(state.meta, indent=2))
            os.replace(tmp, state.path)

    async def _create_metadata(
        self, state: _UploadState, file_path: Path, remote_path: str, file_hash: str, chunk_hashes: List[str]
    ) -> None:
        def _init(meta: Dict[str, Any]) -> None:
            meta.clear()
            meta.update({
                "file": str(file_path),
                "remote": remote_path,
                # the chunks marked done are on this server only
                "server": self._server(),
                "file_hash": file_hash,
                "size": file_path.stat().st_size,
                "mtime_ns": file_path.stat().st_mtime_ns,
                "chunk_size": CHUNK_SIZE,
                "total_chunks": len(chunk_hashes),
                "chunk_hashes": chunk_hashes,
                "completed": {},
            })
        await self._write_metadata(state, _init)

    def _server(self) -> str | None:
        """The server the state is for: its ``base_url`` without a trailing slash."""
        base = getattr(self.client, "base_url", None)
        return base.rstrip("/") if isinstance(base, str) else None

    def _metadata_is_valid(self, state: _UploadState, file_path: Path, remote_path: str, size: int) -> bool:
        """Return True when the persisted metadata matches the current file and target path."""
        if state.meta.get("file") != str(file_path):
            return False
        if state.meta.get("remote") != remote_path:
            return False
        # chunks sent to another server are not on this one (a state without a server is built again)
        if state.meta.get("server") != self._server():
            return False
        # the same name may hold other content: the hashes and the chunks sent would be those of the old file
        if state.meta.get("size") != size or state.meta.get("mtime_ns") != file_path.stat().st_mtime_ns:
            return False
        if state.meta.get("chunk_size") != CHUNK_SIZE:
            return False
        expected_chunks = (size + CHUNK_SIZE - 1) // CHUNK_SIZE
        if state.meta.get("total_chunks") != expected_chunks:
            return False
        # what the upload reads afterwards: an incomplete file is built again
        hashes = state.meta.get("chunk_hashes")
        return (
            isinstance(state.meta.get("file_hash"), str)
            and isinstance(hashes, list)
            and len(hashes) == expected_chunks
            and isinstance(state.meta.get("completed"), dict)
        )

    async def _load_or_create_metadata(
        self, state: _UploadState, file_path: Path, remote_path: str, size: int
    ) -> tuple[str, List[str]]:
        if os.path.exists(state.path):
            async with state.lock:
                async with aiofiles.open(state.path, "r") as f:
                    text = await f.read()
            try:
                state.meta = json.loads(text)
            except ValueError:  # empty or cut short
                state.meta = {}
            if isinstance(state.meta, dict) and self._metadata_is_valid(state, file_path, remote_path, size):
                return state.meta["file_hash"], state.meta["chunk_hashes"]
            os.remove(state.path)
            state.meta = {}

        file_hash, chunk_hashes = await self._compute_hashes(str(file_path))
        await self._create_metadata(state, file_path, remote_path, file_hash, chunk_hashes)
        return file_hash, chunk_hashes

    # ── server communication ──────────────────────────────────────────────────

    async def _init_upload(
        self, http: httpx.AsyncClient, path: str, size: int, file_hash: str
    ) -> Dict[str, Any]:
        response = await http.post(
            "uploader/upload/init",
            json={"path": path, "size": size, "file_hash": file_hash},
        )
        _check(response, "start of the upload")
        return response.json()

    @retry(
        retry=retry_if_exception(_may_pass),
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(min=0.5, max=8),
    )
    async def _upload_chunk(
        self,
        http: httpx.AsyncClient,
        file_path: str,
        remote_path: str,
        index: int,
        offset: int,
        size: int,
        chunk_hash: str,
        reported: List[int] | None = None,
        progress: Progress | None = None,
    ) -> Dict[str, Any]:
        said = [0] if reported is None else reported  # bytes already counted, over every attempt

        async def _body():
            async with aiofiles.open(file_path, "rb") as f:
                await f.seek(offset)
                remaining = size
                sent = 0
                while remaining > 0:
                    buf = await f.read(min(READ_CHUNK_SIZE, remaining))
                    if not buf:
                        break
                    remaining -= len(buf)
                    yield buf
                    sent += len(buf)
                    if self.progress_callback and sent > said[0]:  # another attempt sends the same bytes
                        self.progress_callback("chunk_progress", {"chunk": index, "bytes": sent - said[0]})
                        if progress:
                            progress.advance(sent - said[0], chunk=index)
                        said[0] = sent

        response = await http.put(
            f"uploader/upload/chunk/{index}",
            params={"path": remote_path, "offset": offset, "size": size, "hash": chunk_hash},
            content=_body(),
        )
        _check(response, "chunk")
        result = response.json()
        if result.get("status") != "ok":
            raise HTTPUploaderError(f"Server rejected chunk {index}: {result}")
        return result

    async def _upload_chunks(
        self,
        state: _UploadState,
        http: httpx.AsyncClient,
        file_path: Path,
        remote_path: str,
        size: int,
        completed: set[int],
        progress: Progress | None = None,
    ) -> None:
        total_chunks = state.meta["total_chunks"]
        pending = [i for i in range(total_chunks) if i not in completed]
        sem = asyncio.Semaphore(self.max_parallel)

        async def _worker(i: int) -> None:
            async with sem:
                offset = i * CHUNK_SIZE
                chunk_size = min(CHUNK_SIZE, size - offset)
                chunk_hash = state.meta["chunk_hashes"][i]
                await self._upload_chunk(http, str(file_path), remote_path, i, offset, chunk_size, chunk_hash, [0], progress)
                await self._write_metadata(state, lambda m: m["completed"].update({str(i): chunk_hash}))

        await asyncio.gather(*(_worker(i) for i in pending))

    async def _finalize_upload(
        self, state: _UploadState, http: httpx.AsyncClient, remote_path: str, size: int, file_hash: str
    ) -> None:
        response = await http.post(
            "uploader/upload/complete",
            json={
                "path": remote_path,
                "size": size,
                "file_hash": file_hash,
                "chunk_hashes": state.meta["chunk_hashes"],
            },
        )
        _check(response, "end of the upload")
        if self.progress_callback:
            self.progress_callback("upload_complete", {"path": remote_path})
        try:
            os.remove(state.path)
        except FileNotFoundError:
            pass

    # ── public API ────────────────────────────────────────────────────────────

    async def upload_file(self, file_path: Path, remote_path: str) -> None:
        """Upload ``file_path`` to ``remote_path`` resuming from prior progress if available.

        Note: each call opens a fresh server session via login + init. If the
        previous session was interrupted *after* init but chunks are still
        present on the server, ``_init_upload`` is skipped and those chunks are
        reused. If the server session expired between calls, missing chunks will
        fail on the server and must be re-uploaded.

        Raises:
            HTTPUploaderError: ``file_path`` does not exist, or the server refuses a request (``status`` then has
                the HTTP status), or the server cannot be reached after the retries.
        """
        try:
            await self._upload(file_path, remote_path)
        except httpx.HTTPError as exc:  # what is left after the retries
            raise HTTPUploaderError(f"The upload of {file_path} failed: {type(exc).__name__}: {exc}") from exc

    async def _upload(self, file_path: Path, remote_path: str) -> None:
        """:meth:`upload_file`, with the errors of ``httpx`` as they come."""
        if is_ninja(self.client):
            raise err.UnsupportedVersionError(
                "HTTPUploader is the uploader of Trapper v1; on v2 use client.get_uploader(), which gives a TusUploader"
            )
        file_path = Path(file_path)
        if not file_path.exists():
            raise HTTPUploaderError(f"File not found: {file_path}")

        size = os.path.getsize(file_path)
        state = _UploadState(path=str(file_path) + ".uploadmeta.json")

        base_url = self.client.base_url.rstrip("/") + "/"
        async with VerifyingAsyncClient(
            base_url=base_url,
            timeout=self.timeout,
            verify=ssl_verify(self.client.verify_ssl),
            transport=self.transport,
        ) as http:
            await self._login(http)
            file_hash, _ = await self._load_or_create_metadata(state, file_path, remote_path, size)
            completed = set(map(int, state.meta["completed"].keys()))

            if not completed:
                await self._init_upload(http, remote_path, size, file_hash)

            already = sum(min(CHUNK_SIZE, size - i * CHUNK_SIZE) for i in completed)  # sent by a run before
            progress = Progress(self.progress_callback, "upload", size, "bytes", done=already)
            progress.start()
            ok = False
            try:
                await self._upload_chunks(state, http, file_path, remote_path, size, completed, progress)
                await self._finalize_upload(state, http, remote_path, size, file_hash)
                ok = True
            finally:
                progress.finish(ok=ok, path=remote_path)

    def upload(self, file_path: Path, remote_path: str) -> None:
        """Synchronous wrapper around :meth:`upload_file`.

        It also works where an event loop is already running (Jupyter): the upload then runs in another thread,
        where ``progress_callback`` is called too, and the running loop is blocked until it ends.
        """
        run_sync(lambda: self.upload_file(file_path, remote_path))
