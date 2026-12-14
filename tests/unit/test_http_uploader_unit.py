"""HTTPUploader against a fake v1 uploader (``httpx.MockTransport``): one upload, several at once, inside a loop."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from blake3 import blake3

from trapper_client.api_client_base import APIClientBase
from trapper_client.components import http_uploader
from trapper_client.components.http_uploader import HTTPUploader


class FakeUploader:
    """Login, init, chunks and complete; ``complete`` checks the hash of what arrived."""

    def __init__(self, hold: str | None = None):
        #: The ``init`` of this path is not answered until ``release`` is set.
        self.hold = hold
        self.held = asyncio.Event()
        self.release = asyncio.Event()
        self.files: dict[str, dict[int, bytes]] = {}
        self.completed: dict[str, bytes] = {}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0)  # let another upload run in between
        path = request.url.path
        if path.endswith("auth/login"):
            return httpx.Response(200, json={"sessionid": "s"})
        if path.endswith("upload/init"):
            remote = json.loads(request.content)["path"]
            self.files[remote] = {}
            if remote == self.hold:
                self.held.set()
                await asyncio.wait_for(self.release.wait(), 5)
            return httpx.Response(200, json={"status": "ok"})
        if "/chunk/" in path:
            self.files[request.url.params["path"]][int(request.url.params["offset"])] = await request.aread()
            return httpx.Response(200, json={"status": "ok"})
        body = json.loads(request.content)
        data = b"".join(self.files[body["path"]][k] for k in sorted(self.files[body["path"]]))
        if blake3(data).hexdigest() != body["file_hash"]:
            return httpx.Response(400, json={"detail": "hash mismatch"})
        self.completed[body["path"]] = data
        return httpx.Response(200, json={"status": "ok"})


@pytest.fixture(autouse=True)
def small_chunks(monkeypatch):
    monkeypatch.setattr(http_uploader, "CHUNK_SIZE", 4)


def _uploader(server):
    client = APIClientBase(user_name="u", user_password="p", base_url="http://trapper.test", trapper_version="v1")
    return HTTPUploader(client=client, transport=httpx.MockTransport(server))


def _file(tmp_path, name: str, content: bytes):
    path = tmp_path / name
    path.write_bytes(content)
    return path


def test_upload_sends_the_whole_file_and_removes_the_resume_state(tmp_path):
    server = FakeUploader()
    _uploader(server).upload(_file(tmp_path, "a.zip", b"0123456789"), "x/a.zip")
    assert server.completed == {"x/a.zip": b"0123456789"}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.zip"]


def test_one_instance_uploads_two_files_at_once(tmp_path):
    server = FakeUploader(hold="x/a.zip")
    uploader = _uploader(server)
    a, b = _file(tmp_path, "a.zip", b"aaaaaaaaaa"), _file(tmp_path, "b.zip", b"bbbbbbbbbbbbbbbbbb")

    async def b_runs_while_a_is_half_way():
        first = asyncio.create_task(uploader.upload_file(a, "x/a.zip"))
        await asyncio.wait_for(server.held.wait(), 5)
        await uploader.upload_file(b, "x/b.zip")
        server.release.set()
        await first

    asyncio.run(b_runs_while_a_is_half_way())
    assert server.completed == {"x/a.zip": a.read_bytes(), "x/b.zip": b.read_bytes()}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.zip", "b.zip"]


def test_upload_works_where_an_event_loop_is_already_running(tmp_path):
    server = FakeUploader()
    path = _file(tmp_path, "a.zip", b"0123456789")

    async def in_a_notebook():
        _uploader(server).upload(path, "x/a.zip")

    asyncio.run(in_a_notebook())
    assert server.completed == {"x/a.zip": b"0123456789"}


def test_the_standard_events_count_the_bytes_of_the_file(tmp_path):
    server, events = FakeUploader(), []
    uploader = _uploader(server)
    uploader.progress_callback = lambda event, data: events.append((event, dict(data)))

    uploader.upload(_file(tmp_path, "a.zip", b"0123456789"), "x/a.zip")
    standard = [(e, d) for e, d in events if e in ("start", "advance", "finish")]

    assert standard[0] == ("start", {"task": "upload", "total": 10, "unit": "bytes", "done": 0})
    assert sum(d["n"] for e, d in standard if e == "advance") == 10
    assert standard[-1][0] == "finish" and standard[-1][1]["ok"] is True and standard[-1][1]["done"] == 10
    assert [e for e, _ in standard].count("start") == [e for e, _ in standard].count("finish") == 1


def test_a_failed_upload_still_finishes_with_ok_false(tmp_path):
    class Refuses(FakeUploader):
        async def __call__(self, request):
            if "/chunk/" in request.url.path:
                return httpx.Response(400, json={"detail": "no"})
            return await super().__call__(request)

    events = []
    uploader = _uploader(Refuses())
    uploader.progress_callback = lambda event, data: events.append((event, dict(data)))

    with pytest.raises(Exception):
        uploader.upload(_file(tmp_path, "a.zip", b"0123456789"), "x/a.zip")

    assert events[-1][0] == "finish" and events[-1][1]["ok"] is False
