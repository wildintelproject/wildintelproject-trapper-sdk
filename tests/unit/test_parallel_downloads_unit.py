"""``download_many(max_workers=...)`` downloads several files at once (#258)."""
from __future__ import annotations

import threading
from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client import Resource, TrapperClient, err
from trapper_client.components.collections import CollectionsComponent
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.resources import ResourcesComponent
from tests.unit.test_web_session_expiry_unit import Server


def res(pk, name=None):
    return Resource(pk=pk, name=name if name is not None else f"img{pk}", mime="image/jpeg")


@pytest.fixture
def comp():
    c = ResourcesComponent(MagicMock())
    c.lock = threading.Lock()
    c.active = c.peak = 0
    c.threads = set()
    c.fail = {}
    c.gate = None

    def download(pk, file, kind="original", **kw):
        with c.lock:
            c.active += 1
            c.peak = max(c.peak, c.active)
            c.threads.add(threading.current_thread())
        try:
            if c.gate:
                c.gate(pk)
            if pk in c.fail:
                raise c.fail[pk]
            file.write_text(str(pk))
            return file
        finally:
            with c.lock:
                c.active -= 1

    c.download = download
    return c


def test_files_are_downloaded_at_the_same_time(comp, tmp_path):
    barrier = threading.Barrier(3, timeout=5)  # only passes if three downloads are running together
    comp.gate = lambda pk: barrier.wait()
    report = comp.download_many([res(i) for i in range(1, 7)], tmp_path, max_workers=3)
    assert report.ok and len(report.downloaded) == 6 and comp.peak == 3


def test_the_default_is_one_after_another(comp, tmp_path):
    comp.download_many([res(i) for i in range(1, 5)], tmp_path)
    assert comp.peak == 1 and comp.threads == {threading.current_thread()}


def test_same_names_do_not_collide_and_existing_files_are_skipped(comp, tmp_path):
    (tmp_path / "keep.jpg").write_text("old")
    report = comp.download_many([res(1, "same"), res(2, "same"), res(3, "SAME"), res(4, "keep")], tmp_path, max_workers=4)
    assert sorted(p.name for p in report.downloaded) == ["SAME-3.jpg", "same-2.jpg", "same.jpg"]
    assert [p.name for p in report.skipped] == ["keep.jpg"] and (tmp_path / "keep.jpg").read_text() == "old"


def test_the_callback_is_called_from_the_calling_thread(comp, tmp_path):
    seen = []
    comp.download_many([res(i) for i in range(1, 6)], tmp_path, max_workers=3, total=5,
                       progress_callback=lambda e, d: seen.append((e, d.get("index"), threading.current_thread())))
    assert {t for _, _, t in seen} == {threading.current_thread()}  # the standard events too
    assert sorted(i for e, i, _ in seen if e in ("downloaded", "skipped", "failed")) == [1, 2, 3, 4, 5]


def test_failures_are_reported_and_the_rest_goes_on(comp, tmp_path):
    comp.fail = {2: err.NotFoundError("gone")}
    events = []
    report = comp.download_many([res(i) for i in (1, 2, 3, 4)], tmp_path, max_workers=2,
                                progress_callback=lambda e, d: events.append(e))
    assert report.failed == {2: "gone"} and len(report.downloaded) == 3 and events.count("failed") == 1


def test_on_error_raise_stops_and_does_not_start_the_rest(comp, tmp_path):
    comp.fail = {1: err.NotFoundError("gone")}
    started = []
    inner = comp.download

    def slow(pk, file, **kw):
        started.append(pk)
        return inner(pk, file, **kw)

    comp.download = slow
    with pytest.raises(err.NotFoundError):
        comp.download_many([res(i) for i in range(1, 200)], tmp_path, max_workers=2, on_error="raise")
    assert len(started) < 20


def test_a_lazy_iterator_is_read_only_a_little_ahead(comp, tmp_path):
    release = threading.Event()
    comp.gate = lambda pk: release.wait(5)
    read = []

    def source():
        for i in range(1, 101):
            read.append(i)
            yield res(i)

    thread = threading.Thread(target=lambda: comp.download_many(source(), tmp_path, max_workers=2))
    thread.start()
    for _ in range(100):  # let it fill the window and block
        if len(read) >= 4:
            break
        threading.Event().wait(0.02)
    threading.Event().wait(0.2)
    assert len(read) <= 5  # 2 * workers in flight, plus the one being looked at
    release.set()
    thread.join(10)
    assert len(read) == 100


@pytest.mark.parametrize("workers", [0, -1, True, 2.5, None])
def test_wrong_max_workers_is_refused_before_any_request(comp, tmp_path, workers):
    with pytest.raises(ValueError, match="max_workers"):
        comp.download_many([res(1)], tmp_path, max_workers=workers)
    assert not comp.client.session_login.called


@pytest.mark.parametrize("component", [DeploymentsComponent, CollectionsComponent])
def test_the_folder_downloads_pass_max_workers_on(component, monkeypatch, tmp_path):
    client = MagicMock()
    client.resources = ResourcesComponent(client)
    comp = component(client)
    comp.find = MagicMock(return_value=MagicMock(name="x", deployment_id="d"))
    seen = {}
    monkeypatch.setattr(ResourcesComponent, "download_many", lambda self, r, d, **kw: seen.update(kw))
    monkeypatch.setattr(ResourcesComponent, "where", lambda self, **kw: iter(()))
    monkeypatch.setattr(ResourcesComponent, "where_by_collection", lambda self, *a, **kw: iter(()))
    monkeypatch.setattr(ResourcesComponent, "get", lambda self, **kw: MagicMock())
    monkeypatch.setattr(ResourcesComponent, "get_by_collection", lambda self, *a, **kw: MagicMock())
    comp.download_resources(1, tmp_path, max_workers=5)
    assert seen["max_workers"] == 5


def test_threads_that_fail_with_an_expired_session_log_in_once(tmp_path):
    server = Server(404)
    barrier = threading.Barrier(6, timeout=5)

    def every_thread_is_refused_first(request):
        response = server(request)
        if response.status_code == 404:
            barrier.wait()  # none retries until all six were refused with the old session
        return response

    client = TrapperClient(base_url="http://x", user_name="u", user_password="p", trapper_version="v1")
    client._web_client = httpx.Client(transport=httpx.MockTransport(every_thread_is_refused_first))
    client.session_login()
    server.live = "gone"  # the session expired: every thread gets 404 until one logs in again
    resources = ResourcesComponent(client)
    resources._ensure_supported = lambda: None

    report = resources.download_many([res(i) for i in range(1, 13)], tmp_path, max_workers=6)

    assert report.ok and len(report.downloaded) == 12
    assert server.logins == 2  # the first one, and one renewal, not one per thread


def test_a_refused_login_is_not_repeated_for_every_file(tmp_path):
    server = Server(404)
    refused = []

    def rate_limited(request):
        if request.method == "POST" and request.url.path == "/account/login/" and server.live == "gone":
            refused.append(1)
            return httpx.Response(429)
        return server(request)

    client = TrapperClient(base_url="http://x", user_name="u", user_password="p", trapper_version="v1")
    client._web_client = httpx.Client(transport=httpx.MockTransport(rate_limited))
    client.session_login()
    server.live = "gone"
    resources = ResourcesComponent(client)
    resources._ensure_supported = lambda: None

    report = resources.download_many([res(i) for i in range(1, 13)], tmp_path, max_workers=4)

    assert len(report.failed) == 12 and all("login failed" in m for m in report.failed.values())
    assert len(refused) == 1  # the server was asked once, not twelve times
