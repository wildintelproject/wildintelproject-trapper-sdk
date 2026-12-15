"""``client.status()``: what it says of a server that works, refuses, lacks a route or is down. No server needed."""
from __future__ import annotations

import httpx
import pytest

from trapper_client import FeatureStatus, ServerStatus, TrapperClient
from trapper_client.status import AVAILABLE, FORBIDDEN, LIST_FEATURES, UNAVAILABLE, UNKNOWN

PAGE = {"pagination": {"page": 1, "pages": 1, "page_size": 1, "count": 0}, "results": []}


def _client(handler, version):
    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def _v2(overrides=None, down=False):
    """A v2 server: everything answers, except the paths in ``overrides`` ({path: status})."""
    overrides = overrides or {}
    seen = []

    def handler(request):
        if down:
            raise httpx.ConnectError("refused", request=request)
        seen.append(request.url.path)
        path = request.url.path
        if path in overrides:
            return httpx.Response(overrides[path], json={"detail": "x"})
        if path == "/api/v2/cs/version/":
            return httpx.Response(200, json={"version": "2.0.0a4"})
        if path == "/api/v2/probe/auth/":
            return httpx.Response(200, json={})
        if path == "/api/v2/collections/upload-auth/":
            return httpx.Response(200, json={"username": "ana"})
        return httpx.Response(200, json=PAGE)

    client = _client(handler, "v2")
    client.seen = seen
    return client


def _v1(overrides=None):
    overrides = overrides or {}

    def handler(request):
        if request.url.path in overrides:
            return httpx.Response(overrides[request.url.path], json={"detail": "x"})
        if request.url.path == "/api/cs/version/":
            return httpx.Response(200, json={"version": "v1.7.4"})
        return httpx.Response(200, json=PAGE)

    return _client(handler, "v1")


def test_a_server_that_works():
    status = _v2().status()

    assert isinstance(status, ServerStatus) and status.ok and status.reachable
    assert (status.version, status.flavor, status.authenticated, status.user) == ("v2", "ninja", True, "ana")
    assert status.release == "2.0.0a4"
    assert set(status.features) == {*LIST_FEATURES, "uploads", "citizen_science"}
    assert all(f.state == AVAILABLE and isinstance(f, FeatureStatus) for f in status.features.values())
    assert status.available("tasks", "ai_runs") and bool(status.features["tasks"])


def test_it_asks_for_one_row_of_each_list_and_writes_nothing():
    client = _v2()
    client.status(["locations", "tasks"])

    assert "/api/v2/locations/" in client.seen and "/api/v2/tasks/" in client.seen
    assert "/api/v2/deployments/" not in client.seen


def test_credentials_that_are_refused():
    everything = {f"/api/v2/{p}/": 401 for p in (
        "locations", "tasks", "collections/upload-auth")}
    client = _v2({**everything, "/api/v2/probe/auth/": 401})

    status = client.status(["locations", "tasks", "uploads"])

    assert status.authenticated is False and not status.ok and status.reachable
    assert {n: f.state for n, f in status.features.items()} == {
        "locations": FORBIDDEN, "tasks": FORBIDDEN, "uploads": FORBIDDEN}
    assert status.user is None


def test_a_route_that_is_missing_is_unavailable_and_a_server_error_is_unknown():
    client = _v2({"/api/v2/ai-runs/": 404, "/api/v2/tasks/": 500})

    status = client.status(["ai_runs", "tasks", "locations"])

    assert status.features["ai_runs"].state == UNAVAILABLE and status.features["ai_runs"].status == 404
    assert status.features["tasks"].state == UNKNOWN and status.features["tasks"].detail == "HTTP 500"
    assert status.available("locations") and not status.available("ai_runs", "locations")


def test_a_bare_probe_that_answers_400_still_means_the_route_is_there():
    assert _v2({"/api/v2/user-classifications/": 400}).status(["user_classifications"]).available("user_classifications")


def test_the_features_of_v2_are_unavailable_on_v1_without_asking():
    seen = []
    client = _v1()
    original = client._send_request
    client._send_request = lambda endpoint, *a, **k: (seen.append(endpoint), original(endpoint, *a, **k))[1]

    status = client.status(["tasks", "ai_runs", "ai_providers", "locations"])

    assert [status.features[n].state for n in ("tasks", "ai_runs", "ai_providers")] == [UNAVAILABLE] * 3
    assert "v2" in status.features["tasks"].detail
    assert not any("tasks" in e or "ai-runs" in e or "ai-providers" in e for e in seen)
    assert status.version == "v1" and status.flavor == "legacy" and status.available("locations")


def test_v1_tells_the_credentials_from_a_private_list_and_does_not_probe_uploads():
    ok = _v1().status(["locations", "uploads", "citizen_science"])
    assert ok.authenticated is True and ok.features["uploads"].state == UNKNOWN
    assert ok.features["citizen_science"].state == AVAILABLE

    refused = _v1({"/storage/api/locations": 401, "/geomap/api/locations": 401}).status(["locations", "deployments"])
    assert refused.authenticated is False and not refused.ok


def test_a_server_that_is_down_is_a_report_not_an_exception():
    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version="auto")
    client._client = httpx.Client(transport=httpx.MockTransport(
        lambda request: (_ for _ in ()).throw(httpx.ConnectError("refused", request=request))))

    status = client.status(["locations", "tasks"])

    assert not status.reachable and not status.ok and status.version is None
    assert {f.state for f in status.features.values()} == {UNKNOWN}
    assert any("did not answer" in n for n in status.notes)


def test_every_probe_failing_on_a_known_version_says_the_server_may_be_down():
    status = _v2(down=True).status(["locations", "tasks"])

    assert not status.reachable and status.version == "v2"
    assert any("may be down" in n for n in status.notes)


def test_an_unknown_feature_name_is_refused():
    with pytest.raises(ValueError, match="no such feature: nope"):
        _v2().status(["locations", "nope"])


def test_the_report_prints_and_becomes_plain_data():
    status = _v2({"/api/v2/ai-runs/": 404}).status(["ai_runs", "locations"])

    text = str(status)
    assert "https://trapper.test: reachable" in text and "ai_runs" in text and "unavailable" in text
    data = status.to_dict()
    assert data["features"]["ai_runs"] == {"state": UNAVAILABLE, "status": 404, "detail": "HTTP 404"}
    assert data["version"] == "v2" and data["notes"] == []


def test_a_server_of_the_unsupported_2_0_0a2_version_is_a_report_not_an_exception():
    """The release says v2 but the new API's probe is missing: ``api_flavor`` raises, ``status()`` must not."""
    def handler(request):
        path = request.url.path
        if path == "/api/cs/version/":
            return httpx.Response(200, json={"version": "v2.0.0a2"})
        if path == "/api/v2/probe/auth/":
            return httpx.Response(404, json={"detail": "x"})
        return httpx.Response(200, json=PAGE)

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version="auto")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))

    status = client.status(["locations", "tasks"])

    assert status.version == "v2" and status.flavor is None and status.reachable
    assert {f.state for f in status.features.values()} == {UNKNOWN}
    assert all("not known" in f.detail for f in status.features.values())
    assert any("version could not be told" in n for n in status.notes)


def test_asking_only_for_what_is_not_probed_does_not_say_the_server_is_down():
    status = _v1().status(["uploads"])

    assert status.reachable and status.version == "v1"
    assert status.features["uploads"].state == UNKNOWN
    assert not any("may be down" in n for n in status.notes)


def test_a_server_that_answers_nothing_to_what_was_asked_is_still_reported_down_next_to_skipped_features():
    # tasks is not in v1 (not asked); locations is asked and fails
    def handler(request):
        if request.url.path == "/api/cs/version/":
            return httpx.Response(200, json={"version": "v1.7.4"})
        raise httpx.ConnectError("refused", request=request)

    client = _client(handler, "v1")
    status = client.status(["tasks", "locations"])

    assert status.features["tasks"].state == UNAVAILABLE
    assert not status.reachable and any("may be down" in n for n in status.notes)
