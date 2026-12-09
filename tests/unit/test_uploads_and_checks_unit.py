"""GPX imports, resuming an upload, and a few checks made before the request."""
from __future__ import annotations

import asyncio
import os

import httpx
import pytest

from trapper_client import err
from trapper_client.components.http_uploader import HTTPUploaderError, HTTPUploader, _UploadState
from trapper_client.trapper_client import TrapperClient

BASE = "https://trapper.test"


def _client(handler=None, version="v1", **auth):
    client = TrapperClient(base_url=BASE, trapper_version=version, **(auth or {"user_name": "u", "user_password": "p"}))
    ok = lambda r: httpx.Response(200, json={"pagination": {"page": 1, "pages": 1}, "results": []})
    client._client = httpx.Client(transport=httpx.MockTransport(handler or ok))
    if version == "v2":
        client._detected_flavor = "ninja"
    return client


# ── GPX ───────────────────────────────────────────────────────────────────────

def test_a_gpx_file_is_sent_without_a_csv(tmp_path):
    (tmp_path / "a.gpx").write_text("<gpx/>")
    component = _client().locations
    sent = []
    component._import_post = lambda data, files: sent.append(sorted(files)) or httpx.Response(302, headers={"location": "/x"})
    assert component.import_locations(None, 1, "UTC", gpx_file=tmp_path / "a.gpx")
    assert sent == [["gpx_file"]]


@pytest.mark.parametrize("file, gpx", [("a.csv", "a.gpx"), (None, None)])
def test_exactly_one_of_csv_and_gpx(file, gpx):
    with pytest.raises(ValueError, match="gpx_file"):
        _client().locations.import_locations(file, 1, "UTC", gpx_file=gpx)


# ── HTTP uploader ─────────────────────────────────────────────────────────────

def _prepared(uploader, path, state_path):
    state = _UploadState(path=str(state_path))
    asyncio.run(uploader._load_or_create_metadata(state, path, "r", path.stat().st_size))
    return state


@pytest.mark.parametrize("change", ["size", "mtime"])
def test_a_changed_file_is_not_resumed(change, tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"x" * 10)
    uploader = HTTPUploader(_client())
    first = _prepared(uploader, path, tmp_path / "m").meta["file_hash"]
    stat = path.stat()
    path.write_bytes(b"y" * (50 if change == "size" else 10))
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + (0 if change == "size" else 1_000_000)))
    assert _prepared(uploader, path, tmp_path / "m").meta["file_hash"] != first


def test_progress_counts_each_byte_once(tmp_path, monkeypatch):
    async def no_wait(_seconds):
        return None

    monkeypatch.setattr("asyncio.sleep", no_wait)
    (tmp_path / "f").write_bytes(b"x" * 10)
    answers = [500, 500, 200]
    counted = []

    class Reading(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            await request.aread()
            return httpx.Response(answers.pop(0), json={"status": "ok"})

    async def run():
        uploader = HTTPUploader(_client(), progress_callback=lambda e, d: counted.append(d["bytes"]))
        async with httpx.AsyncClient(base_url=BASE + "/", transport=Reading()) as http:
            await uploader._upload_chunk(http, str(tmp_path / "f"), "r", 0, 0, 10, "h", [0])

    asyncio.run(run())
    assert sum(counted) == 10 and answers == []


@pytest.mark.parametrize("body, name", [
    ({"results": [{"sessionid": "s", "username": "bob"}]}, "bob"),
    ({"sessionid": "s", "username": "ann"}, "ann"),
])
def test_the_user_of_the_login_comes_with_the_session(body, name):
    got = []

    async def run():
        uploader = HTTPUploader(_client(), progress_callback=lambda e, d: got.append(d["username"]))
        async with httpx.AsyncClient(base_url=BASE + "/", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body))) as http:
            await uploader._login(http)

    asyncio.run(run())
    assert got == [name]


def test_upload_file_takes_a_str_and_has_a_timeout(tmp_path):
    pytest.importorskip("aiofiles")
    seen = []

    def handler(request):
        seen.append(request.extensions["timeout"])
        return httpx.Response(403)

    (tmp_path / "f").write_bytes(b"x")
    uploader = HTTPUploader(_client(), transport=httpx.MockTransport(handler))
    with pytest.raises(HTTPUploaderError):
        asyncio.run(uploader.upload_file(str(tmp_path / "f"), "r"))
    assert seen[0]["read"] and seen[0]["connect"]


def test_the_uploader_says_v2_has_another_one(tmp_path):
    (tmp_path / "f").write_bytes(b"x")
    with pytest.raises(err.UnsupportedVersionError, match="get_uploader"):
        asyncio.run(HTTPUploader(_client(version="v2")).upload_file(tmp_path / "f", "r"))


# ── checks before the request ─────────────────────────────────────────────────

@pytest.mark.parametrize("method", ["find_map", "find_append", "find_ondemand"])
def test_the_removed_routes_are_refused_by_find_too(method):
    with pytest.raises(err.UnsupportedVersionError):
        getattr(_client(version="v2").collections, method)(1)


def test_download_resources_chooses_the_deployment_itself(tmp_path):
    with pytest.raises(ValueError, match="deployment"):
        _client().deployments.download_resources(1, tmp_path, deployment=2)


@pytest.mark.parametrize("call", ["get", "find", "get_all"])
def test_a_route_with_a_placeholder_is_not_requested(call):
    asked = []
    component = _client(lambda r: asked.append(r) or httpx.Response(200, json={})).research_projects.collections
    with pytest.raises(ValueError, match="project_pk"):
        getattr(component, call)(*([1] if call == "find" else []))
    assert asked == []


def test_a_radius_that_is_not_a_number_is_refused():
    with pytest.raises(ValueError, match="radius"):
        _client().locations.in_area(center=(0, 0), radius=float("nan"))


def test_deployments_in_area_asks_nothing_until_iterated():
    asked = []
    client = _client(lambda r: asked.append(r) or httpx.Response(200, json={"pagination": {"page": 1, "pages": 1}, "results": []}))
    rows = client.deployments.in_area(bbox=(0, 0, 1, 1))
    assert asked == []
    assert list(rows) == [] and asked
