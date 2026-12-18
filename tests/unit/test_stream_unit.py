"""The streamed downloads: the atomic ``.part`` write, the byte progress and ``client.download_to()``. No server needed."""
from __future__ import annotations

import gzip
import uuid
from types import SimpleNamespace

import httpx
import pytest

from trapper_client import TrapperClient, err
from trapper_client._stream import check_not_proxied, raise_for_download, save_stream

BODY = bytes(range(256)) * 400  # 102 400 bytes


class _Chunks(httpx.SyncByteStream):
    """A body that comes in pieces, as a real transport gives it (so the response is not read yet)."""

    def __init__(self, data: bytes, size: int = 10_000, fail_after: int | None = None):
        self.data, self.size, self.fail_after = data, size, fail_after

    def __iter__(self):
        for n, start in enumerate(range(0, len(self.data), self.size)):
            if self.fail_after is not None and n >= self.fail_after:
                raise httpx.ReadError("the connection was cut")
            yield self.data[start:start + self.size]


def _client(handler, version="v2") -> TrapperClient:
    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def _ok(data: bytes = BODY, **kwargs):
    headers = {"content-length": str(len(data)), **kwargs.pop("headers", {})}
    return httpx.Response(200, stream=_Chunks(data, **kwargs), headers=headers)


def _saved(client, tmp_path, name="out.bin", callback=None, url="https://trapper.test/f"):
    with client._client.stream("GET", url) as response:
        return save_stream(response, tmp_path / name, callback)


# ── save_stream ───────────────────────────────────────────────────────────────

def test_the_file_is_written_whole_and_no_part_is_left(tmp_path):
    client = _client(lambda request: _ok())

    target = _saved(client, tmp_path, "deep/dir/out.bin")

    assert target.read_bytes() == BODY and target.parent.name == "dir"
    assert [p.name for p in target.parent.iterdir()] == ["out.bin"]


def test_a_link_named_like_the_file_with_part_is_left_alone(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("do not touch")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "file.bin.part").symlink_to(outside)         # somebody left a link with that name
    client = _client(lambda request: _ok())

    target = _saved(client, tmp_path / "out", "file.bin")

    assert outside.read_text() == "do not touch"                       # the file it pointed to was not written
    assert target.read_bytes() == BODY and (target.parent / "file.bin.part").is_symlink()
    assert sorted(p.name for p in target.parent.iterdir()) == ["file.bin", "file.bin.part"]


@pytest.mark.parametrize("second_fails", [False, True])
def test_two_downloads_to_the_same_file_do_not_share_their_part_file(tmp_path, second_fails):
    other = bytes(reversed(range(256))) * 400
    bodies = [_ok(), _ok(other, fail_after=2 if second_fails else None)]
    client = _client(lambda request: bodies.pop(0))
    seen = []

    def meanwhile(event, data):
        if event == "advance" and not seen:          # the first one has its staging file open
            seen.append(True)
            if second_fails:
                with pytest.raises(httpx.ReadError):
                    _saved(client, tmp_path, "file.bin")
            else:
                _saved(client, tmp_path, "file.bin")
                assert (tmp_path / "file.bin").read_bytes() == other

    target = _saved(client, tmp_path, "file.bin", callback=meanwhile)

    assert seen and target.read_bytes() == BODY       # the one that finished last, whole
    assert [p.name for p in tmp_path.iterdir()] == ["file.bin"]


def test_a_part_file_that_is_there_is_neither_continued_nor_removed(tmp_path):
    (tmp_path / "file.bin.part").write_bytes(b"not mine")
    client = _client(lambda request: _ok())

    def callback(event, data):
        if event == "start":
            raise RuntimeError("the callback failed")

    with pytest.raises(RuntimeError):
        _saved(client, tmp_path, "file.bin", callback=callback)
    target = _saved(client, tmp_path, "file.bin")

    assert target.read_bytes() == BODY and (tmp_path / "file.bin.part").read_bytes() == b"not mine"


@pytest.mark.parametrize("kind", ["file", "link"])
def test_a_staging_file_that_is_there_already_is_not_written_through_or_removed(tmp_path, monkeypatch, kind):
    fixed = uuid.UUID(int=1)
    monkeypatch.setattr("trapper_client._stream.uuid.uuid4", lambda: fixed)
    outside = tmp_path / "outside.txt"
    outside.write_text("do not touch")
    there = tmp_path / f".{fixed.hex}.part"
    there.symlink_to(outside) if kind == "link" else there.write_text("do not touch")
    client = _client(lambda request: _ok())

    with pytest.raises(FileExistsError):
        _saved(client, tmp_path, "file.bin")

    assert there.read_text() == "do not touch" and outside.read_text() == "do not touch"
    assert not (tmp_path / "file.bin").exists()


def test_a_file_whose_name_is_as_long_as_it_can_be_is_downloaded(tmp_path):
    client = _client(lambda request: _ok())

    target = _saved(client, tmp_path, "a" * 251 + ".bin")

    assert target.read_bytes() == BODY


def test_the_progress_counts_the_bytes_that_came_with_the_content_length_as_total(tmp_path):
    events = []
    client = _client(lambda request: _ok())

    _saved(client, tmp_path, callback=lambda event, data: events.append((event, dict(data))))

    names = [e for e, _ in events]
    assert names[0] == "start" and names[-1] == "finish" and set(names[1:-1]) == {"advance"} and len(names) > 3
    assert all(d["task"] == "download" and d["unit"] == "bytes" and d["total"] == len(BODY) for _, d in events)
    assert sum(d["n"] for e, d in events if e == "advance") == len(BODY)
    assert events[-1][1]["done"] == len(BODY) and events[-1][1]["ok"] is True


def test_a_compressed_answer_counts_the_wire_bytes_and_saves_the_decoded_file(tmp_path):
    packed = gzip.compress(BODY)
    events = []
    client = _client(lambda request: _ok(packed, headers={"content-encoding": "gzip"}))

    target = _saved(client, tmp_path, callback=lambda e, d: events.append((e, dict(d))))

    assert target.read_bytes() == BODY
    assert events[0][1]["total"] == len(packed) and events[-1][1]["done"] == len(packed)


def test_without_content_length_the_total_is_unknown_and_the_bytes_are_still_counted(tmp_path):
    events = []
    client = _client(lambda request: httpx.Response(200, stream=_Chunks(BODY)))

    _saved(client, tmp_path, callback=lambda e, d: events.append((e, dict(d))))

    assert events[0][1]["total"] is None and events[-1][1]["done"] == len(BODY)


def test_a_cut_connection_leaves_nothing_and_ends_the_progress_as_failed(tmp_path):
    events = []
    client = _client(lambda request: _ok(fail_after=3))

    with pytest.raises(httpx.ReadError):
        _saved(client, tmp_path, callback=lambda e, d: events.append((e, dict(d))))

    assert list(tmp_path.iterdir()) == []
    assert events[-1][0] == "finish" and events[-1][1]["ok"] is False and events[-1][1]["done"] == 30_000


def test_a_file_that_was_there_is_kept_when_the_new_download_fails(tmp_path):
    (tmp_path / "out.bin").write_bytes(b"old")
    client = _client(lambda request: _ok(fail_after=1))

    with pytest.raises(httpx.ReadError):
        _saved(client, tmp_path)

    assert (tmp_path / "out.bin").read_bytes() == b"old" and [p.name for p in tmp_path.iterdir()] == ["out.bin"]


def test_a_callback_that_raises_stops_the_download_and_leaves_nothing(tmp_path):
    def stop(event, data):
        if event == "advance":
            raise KeyboardInterrupt

    client = _client(lambda request: _ok())

    with pytest.raises(KeyboardInterrupt):
        _saved(client, tmp_path, callback=stop)

    assert list(tmp_path.iterdir()) == []


def test_an_answer_that_was_read_already_is_counted_by_its_chunks(tmp_path):
    events = []
    client = _client(lambda request: httpx.Response(200, content=BODY, headers={"content-length": str(len(BODY))}))

    _saved(client, tmp_path, callback=lambda e, d: events.append((e, dict(d))))

    assert events[-1][1]["done"] == len(BODY)


# ── the checks of the answer ──────────────────────────────────────────────────

def _response(status, headers=None, json=None):
    return httpx.Response(status, headers=headers or {}, json=json)


@pytest.mark.parametrize("status, error", [
    (502, err.TransientDownloadError), (503, err.TransientDownloadError), (504, err.TransientDownloadError),
    (404, err.NotFoundError), (401, err.UnauthorizedError), (403, err.ForbiddenError), (418, err.APIError),
])
def test_each_status_maps_to_its_error(status, error):
    with pytest.raises(error) as caught:
        raise_for_download(_response(status), "package")

    assert "package" in str(caught.value) and str(status) in str(caught.value)


def test_a_200_is_not_an_error_and_a_404_can_have_its_own_message():
    raise_for_download(_response(200), "package")
    with pytest.raises(err.NotFoundError, match="the link is no longer valid"):
        raise_for_download(_response(404), "package", not_found="the link is no longer valid")


def test_the_problem_of_a_refused_download_goes_with_the_error():
    problem = {"status": 403, "code": "forbidden", "title": "No", "detail": "not yours", "errors": []}

    with pytest.raises(err.ForbiddenError) as caught:
        raise_for_download(_response(403, json=problem), "package")

    assert caught.value.code == "forbidden" and caught.value.detail == "not yours"


def test_a_server_that_is_not_behind_its_proxy_is_refused():
    with pytest.raises(err.APIError, match="X-Accel-Redirect"):
        check_not_proxied(_response(200, {"x-accel-redirect": "/files/x", "content-length": "0"}), "package")
    check_not_proxied(_response(200, {"x-accel-redirect": "/files/x", "content-length": "5"}), "package")
    check_not_proxied(_response(200), "package")


# ── client.download_to() ──────────────────────────────────────────────────────

def test_download_to_saves_a_url_with_its_own_token_and_sends_nothing_else(tmp_path):
    seen = []

    def handler(request):
        seen.append(request)
        return _ok()

    client = _client(handler)

    path = client.download_to("https://trapper.test/files/pkg.zip?rt=TOKEN", tmp_path / "pkg.zip")

    assert path.read_bytes() == BODY
    assert "authorization" not in seen[0].headers and seen[0].url.params["rt"] == "TOKEN"


def test_download_to_takes_a_relative_url_and_a_directory(tmp_path):
    seen = []
    client = _client(lambda request: seen.append(str(request.url)) or _ok())

    path = client.download_to("/files/a b/pkg.zip", tmp_path)

    assert path == tmp_path / "pkg.zip" and seen == ["https://trapper.test/files/a%20b/pkg.zip"]
    (tmp_path / "new").mkdir()
    assert client.download_to("files/x.zip", f"{tmp_path}/made/").parent.name == "made"


def test_download_to_sends_the_credentials_only_when_asked_and_only_to_its_own_server(tmp_path):
    seen = []
    client = _client(lambda request: seen.append(request) or _ok())

    client.download_to("api/v2/files/1/", tmp_path / "a", authenticate=True)
    assert seen[0].headers["authorization"] == "Token SECRET"

    with pytest.raises(ValueError, match="never sent to another server"):
        client.download_to("https://elsewhere.test/f", tmp_path / "b", authenticate=True)
    with pytest.raises(ValueError):
        client.download_to("http://trapper.test/f", tmp_path / "c", authenticate=True)  # not even another scheme
    assert len(seen) == 1 and not (tmp_path / "b").exists()


def test_download_to_without_credentials_still_works_for_a_foreign_signed_url(tmp_path):
    client = _client(lambda request: _ok())

    assert client.download_to("https://bucket.test/f?X-Amz-Signature=abc", tmp_path / "f").exists()


def test_download_to_retries_a_busy_server_and_starts_the_progress_again(tmp_path):
    answers = [httpx.Response(503), _ok()]
    events = []
    client = _client(lambda request: answers.pop(0))

    path = client.download_to("files/x", tmp_path / "x", retry_min_wait=0, retry_max_wait=0,
                              progress_callback=lambda e, d: events.append(e))

    assert path.read_bytes() == BODY and not answers
    assert events.count("start") == 1  # the 503 came before any byte: nothing started


def test_a_cut_download_is_retried_and_its_bar_is_closed_before_the_next_starts(tmp_path):
    answers = [_ok(fail_after=2), _ok()]
    events = []
    client = _client(lambda request: answers.pop(0))

    client.download_to("files/x", tmp_path / "x", retry_min_wait=0, retry_max_wait=0,
                       progress_callback=lambda e, d: events.append((e, d.get("ok"))))

    names = [e for e, _ in events]
    assert names.count("start") == 2 and names.count("finish") == 2
    assert [ok for e, ok in events if e == "finish"] == [False, True]
    assert names.index("finish") < len(names) - names[::-1].index("start") - 1  # closed before the second start


def test_download_to_does_not_retry_a_404_and_keeps_the_token_out_of_the_message(tmp_path):
    calls = []
    client = _client(lambda request: calls.append(1) or httpx.Response(404))

    with pytest.raises(err.NotFoundError) as caught:
        client.download_to("https://trapper.test/files/x?rt=TOKEN", tmp_path / "x")

    assert len(calls) == 1 and "TOKEN" not in str(caught.value) and "files/x" in str(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_download_to_gives_up_after_its_attempts(tmp_path):
    calls = []
    client = _client(lambda request: calls.append(1) or httpx.Response(503))

    with pytest.raises(err.TransientDownloadError):
        client.download_to("files/x", tmp_path / "x", retry_attempts=2, retry_min_wait=0, retry_max_wait=0)

    assert len(calls) == 2


# ── the components pass the progress on ───────────────────────────────────────

def test_a_resource_download_reports_its_bytes(tmp_path):
    events = []
    client = _client(lambda request: _ok(headers={"content-type": "image/jpeg"}))

    path = client.resources.download(29, tmp_path, progress_callback=lambda e, d: events.append((e, dict(d))))

    assert path.read_bytes() == BODY and path.name.startswith("29-original")
    assert events[0][1]["total"] == len(BODY) and events[-1][1]["done"] == len(BODY)


def test_a_package_download_reports_its_bytes(tmp_path):
    events = []
    client = _client(lambda request: _ok())

    path = client.classification_package.download_package(
        "https://trapper.test/accounts/data-package/11/?rt=abc", tmp_path / "p.zip",
        progress_callback=lambda e, d: events.append((e, dict(d))))

    assert path.read_bytes() == BODY and events[-1][1]["done"] == len(BODY)


def test_a_media_download_reports_its_bytes_and_a_cut_one_leaves_nothing(tmp_path):
    events = []
    client = _client(lambda request: _ok())

    path = client.classification_media.download_media_file(
        "https://trapper.test/media/x.jpg?rt=abc", tmp_path / "x.jpg",
        progress_callback=lambda e, d: events.append((e, dict(d))))
    assert path.read_bytes() == BODY and events[-1][1]["done"] == len(BODY)

    cut = _client(lambda request: _ok(fail_after=2))
    with pytest.raises(httpx.ReadError):
        cut.classification_media.download_media_file("https://trapper.test/media/y.jpg", tmp_path / "y.jpg",
                                                        retry_attempts=1)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.jpg"]


def _frames(url="/media_classification/frames/7/"):
    return SimpleNamespace(pk=7, frames_url=url)


def test_the_frames_are_streamed_with_the_credentials_and_report_their_bytes(tmp_path):
    seen, events = [], []
    client = _client(lambda request: seen.append(request) or _ok())

    path = client.classification_results.download_frames(_frames(), tmp_path / "f" / "7.frames",
                                                  progress_callback=lambda e, d: events.append((e, dict(d))))

    assert path.read_bytes() == BODY and seen[0].headers["authorization"] == "Token SECRET"
    assert str(seen[0].url) == "https://trapper.test/media_classification/frames/7/"
    assert events[-1][1]["done"] == len(BODY)


def test_frames_that_fail_leave_no_part_file_and_a_missing_one_is_not_found(tmp_path):
    cut = _client(lambda request: _ok(fail_after=2))
    with pytest.raises(httpx.ReadError):
        cut.classification_results.download_frames(_frames(), tmp_path / "7.frames")
    assert list(tmp_path.iterdir()) == []

    missing = _client(lambda request: httpx.Response(404, json={"status": 404, "code": "not_found"}))
    with pytest.raises(err.NotFoundError):
        missing.classification_results.download_frames(_frames(), tmp_path / "7.frames")
    assert list(tmp_path.iterdir()) == []


# ── the origin of the credentials, and a server under a path prefix ───────────

def _prefixed(handler, base_url="https://trapper.test/trapper") -> TrapperClient:
    client = TrapperClient(base_url=base_url, access_token="SECRET", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def test_frames_of_another_server_are_fetched_without_the_credentials(tmp_path):
    seen = []
    client = _client(lambda request: seen.append(request) or _ok())

    client.classification_results.download_frames(_frames("https://evil.test/steal/frames/"), tmp_path / "a")
    client.classification_results.download_frames(_frames("http://trapper.test/frames/"), tmp_path / "b")  # not clear

    assert [str(r.url) for r in seen] == ["https://evil.test/steal/frames/", "http://trapper.test/frames/"]
    assert all("authorization" not in r.headers for r in seen)


def test_frames_of_its_own_server_keep_the_credentials_with_the_default_port(tmp_path):
    seen = []
    client = _client(lambda request: seen.append(request) or _ok())

    client.classification_results.download_frames(_frames("https://TRAPPER.test:443/frames/7/"), tmp_path / "a")

    assert seen[0].headers["authorization"] == "Token SECRET"


def test_download_to_accepts_its_own_server_written_with_the_default_port_or_another_case(tmp_path):
    seen = []
    client = _client(lambda request: seen.append(request) or _ok())

    client.download_to("https://trapper.test:443/api/v2/x/", tmp_path / "a", authenticate=True)
    client.download_to("https://TRAPPER.test/api/v2/x/", tmp_path / "b", authenticate=True)
    with pytest.raises(ValueError):
        client.download_to("https://trapper.test:8443/api/v2/x/", tmp_path / "c", authenticate=True)

    assert len(seen) == 2 and all(r.headers["authorization"] == "Token SECRET" for r in seen)


@pytest.mark.parametrize("route", ["/api/v2/files/1/", "api/v2/files/1/", "//api/v2/files/1/"])
def test_a_relative_url_keeps_the_path_prefix_of_the_server(tmp_path, route):
    seen = []
    client = _prefixed(lambda request: seen.append(str(request.url)) or _ok())

    client.download_to(route, tmp_path / "a", authenticate=True)

    assert seen == ["https://trapper.test/trapper/api/v2/files/1/"]


def test_the_package_and_the_media_downloads_keep_the_path_prefix(tmp_path):
    seen = []
    client = _prefixed(lambda request: seen.append(str(request.url)) or _ok())

    client.classification_package.download_package("/files/p/pkg.zip", tmp_path)
    client.classification_media.download_media_file("/media/x.jpg", tmp_path / "x.jpg")

    assert seen == ["https://trapper.test/trapper/files/p/pkg.zip", "https://trapper.test/trapper/media/x.jpg"]


def test_frames_keep_the_path_prefix_and_the_credentials(tmp_path):
    seen = []
    client = _prefixed(lambda request: seen.append(request) or _ok())

    client.classification_results.download_frames(_frames("/media_classification/frames/7/"), tmp_path / "a")

    assert str(seen[0].url) == "https://trapper.test/trapper/media_classification/frames/7/"
    assert seen[0].headers["authorization"] == "Token SECRET"


def test_download_to_names_the_file_after_the_url_and_cleans_the_name(tmp_path):
    client = _client(lambda request: _ok())

    assert client.download_to("files/a:b*c.zip", tmp_path).name == "a_b_c.zip"
    assert client.download_to("https://elsewhere.test/", tmp_path).name == "download"
