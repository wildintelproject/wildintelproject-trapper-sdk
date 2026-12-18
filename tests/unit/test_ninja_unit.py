"""
The new Trapper API (refactor-api-ninja, /api/v2/...): detection, versioned routes, order and slashes (issue #129).

No server needed: httpx.MockTransport stands for one.
"""
from __future__ import annotations

import warnings
from unittest.mock import MagicMock

import httpx
import pytest

from tests.base_component_tests import paginated_response
from trapper_client import err
from trapper_client.components.base import TrapperComponent, versioned
from trapper_client.api_client_base import TRAPPER_VERSIONS
from trapper_client.trapper_client import TrapperClient


def _server(ninja: bool, release: str = "2.0.0a4", calls: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request)
        path = request.url.path
        if path == "/api/cs/version/":
            return httpx.Response(200, json={"version": release})
        if path == "/api/v2/probe/auth/":
            return httpx.Response(200) if ninja else httpx.Response(404, text="<html>Not found</html>")
        if path.startswith("/api/v2/") and not path.endswith("/"):
            return httpx.Response(301, headers={"location": path + "/"})
        return httpx.Response(200, json={"pagination": {"page": 1, "pages": 1, "count": 0}, "results": []})
    return handler


def _client(handler, **kw):
    client = TrapperClient(base_url="http://trapper.test", access_token="t", **kw)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


class TestDetection:

    def test_auto_finds_the_new_api(self):
        client = _client(_server(ninja=True))
        assert client.server_version == "v2" and client.api_flavor == "ninja"

    def test_auto_refuses_a_v2_that_does_not_serve_the_new_api_and_says_which_version(self):
        client = _client(_server(ninja=False, release="2.0.0a4"))
        assert client.server_version == "v2"
        with pytest.raises(err.UnsupportedVersionError, match=r"Version 2\.0\.0a4 of this server is not supported") as info:
            client.api_flavor
        assert "HTTP 404" in str(info.value) and "never released" not in str(info.value)

    @pytest.mark.parametrize("release", [None, "", "   ", "\n", 2.0, True, ["2.0.0a4"]])
    def test_the_refusal_does_not_invent_a_version_when_the_server_reports_none(self, release):
        client = _client(_server(ninja=False, release=release))
        assert client.server_version == "v2"
        with pytest.raises(err.UnsupportedVersionError, match="whose version could not be read") as info:
            client.api_flavor
        assert "\n" not in str(info.value)

    def test_the_version_of_the_refusal_is_stripped(self):
        client = _client(_server(ninja=False, release="  2.0.0a4\n"))
        with pytest.raises(err.UnsupportedVersionError, match=r"^Version 2\.0\.0a4 of this server is not"):
            client.api_flavor

    @pytest.mark.parametrize("status", [403, 301, 404])
    def test_any_answer_but_200_or_401_to_the_probe_is_the_refusal(self, status):
        def handler(request):
            if "probe" in request.url.path:
                return httpx.Response(status)
            return httpx.Response(200, json={"version": "2.0.0a4"})
        with pytest.raises(err.UnsupportedVersionError, match=f"HTTP {status}"):
            _client(handler).api_flavor

    def test_a_failing_version_route_is_not_remembered(self):
        failing = [True]

        def handler(request):
            if request.url.path in ("/api/cs/version/", "/api/v2/cs/version/"):
                return httpx.Response(500) if failing[0] else httpx.Response(200, json={"version": "2.0.0a4"})
            if "probe" in request.url.path:
                return httpx.Response(404)
            return httpx.Response(200, json={})
        client = _client(handler)
        assert client.server_release is None
        failing[0] = False
        assert client.server_release == "2.0.0a4"

    def test_a_missing_version_route_is_remembered(self):
        calls: list = []

        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(404, text="<html>Not found</html>")
        client = _client(handler)
        assert client.server_release is None and client.server_release is None
        assert calls == ["/api/cs/version/", "/api/v2/cs/version/"]

    def test_the_refusal_makes_no_request_to_read_the_version_again(self):
        calls: list = []

        def handler(request):
            calls.append(request.url.path)
            if request.url.path.endswith("cs/version/"):
                return httpx.Response(500)
            return httpx.Response(404) if "probe" in request.url.path else httpx.Response(200, json={})
        client = _client(handler)
        assert client.server_version == "v2"
        before = len(calls)
        with pytest.raises(err.UnsupportedVersionError, match="whose version could not be read"):
            client.api_flavor
        assert [p for p in calls[before:] if p.endswith("cs/version/")] == []

    def test_a_release_with_several_lines_is_not_taken(self):
        client = _client(_server(ninja=False, release="2.0.0a4\nWARNING: x"))
        with pytest.raises(err.UnsupportedVersionError, match="whose version could not be read"):
            client.api_flavor

    def test_drf_is_not_a_version_any_more(self):
        assert "drf" not in TRAPPER_VERSIONS

    def test_v1_does_not_probe(self):
        calls: list = []
        client = _client(_server(ninja=False, release="v1.7.4", calls=calls))
        assert client.api_flavor == "legacy"
        assert all(c.url.path != "/api/v2/probe/auth/" for c in calls)

    def test_ninja_is_forced_without_requests(self):
        calls: list = []
        client = _client(_server(ninja=False, calls=calls), trapper_version="ninja")
        assert client.server_version == "v2" and client.api_flavor == "ninja" and calls == []

    def test_v2_is_the_new_api_and_v1_the_old_one(self):
        calls: list = []
        assert _client(_server(ninja=True, calls=calls), trapper_version="v2").api_flavor == "ninja"
        assert _client(_server(ninja=True, calls=calls), trapper_version="v1").api_flavor == "legacy"
        assert calls == []


class _Things(TrapperComponent):
    endpoint = versioned("old/api/things", ninja="api/v2/things/")
    schema = dict
    known_filters = {"v1": frozenset({"name"}), "v2": frozenset({"name"}), "ninja": frozenset({"name", "deployment"})}


def _mock(flavor):
    client = MagicMock()
    client.server_version = "v2"
    client.api_flavor = flavor
    client.get.return_value = paginated_response([])
    client.get_all.return_value = paginated_response([])
    return client


class TestVersionedRoutes:

    def test_by_flavor(self):
        assert _Things(_mock("ninja")).endpoint == "api/v2/things/"
        assert _Things(_mock("legacy")).endpoint == "old/api/things"

    def test_class_and_mock_client_get_the_old_one(self):
        assert _Things.endpoint == "old/api/things"
        assert _Things(MagicMock()).endpoint == "old/api/things"

    def test_the_lists_of_the_sdk_have_a_ninja_route(self):
        client = TrapperClient(base_url="http://x", access_token="t", trapper_version="ninja")
        routes = {name: getattr(client, name).endpoint for name in (
            "locations", "deployments", "resources", "collections", "research_projects", "classification_projects",
            "classificators", "classification_results", "classifications_map", "user_classifications",
            "ai_classifications", "sequences", "species", "users")}
        assert all(route.startswith("api/v2/") for route in routes.values()), routes


class TestOrderAndParameters:

    @pytest.mark.parametrize("call", ["get", "get_all"])
    def test_sort_by_id_on_the_new_api(self, call):
        client = _mock("ninja")
        getattr(_Things(client), call)()
        method = client.get if call == "get" else client.get_all
        assert method.call_args[1]["query"]["sort_by"] == "id"

    def test_where_sorts_by_id(self):
        assert _Things(_mock("ninja")).where().query["sort_by"] == "id"

    def test_the_callers_order_is_kept(self):
        client = _mock("ninja")
        _Things(client).get(sort_by="name", reverse=True)
        assert client.get.call_args[1]["query"]["sort_by"] == "name"

    def test_no_sort_by_on_the_old_api(self):
        client = _mock("legacy")
        _Things(client).get()
        assert "sort_by" not in client.get.call_args[1]["query"]

    def test_ninja_filters_and_paging_parameters(self):
        client = _mock("ninja")
        with warnings.catch_warnings():
            warnings.simplefilter("error", err.UnknownFilterWarning)
            _Things(client).get(deployment=3, sort_by="name", reverse=True, all_filtered=False)
        with pytest.warns(err.UnknownFilterWarning):
            _Things(client).get(status=True)


def test_the_new_routes_get_their_trailing_slash():
    calls: list = []
    client = _client(_server(ninja=True, calls=calls), trapper_version="ninja")
    client.get_one("api/v2/locations/1")
    assert calls[-1].url.path == "/api/v2/locations/1/"


@pytest.mark.parametrize("name", ["classification_results", "resources", "species"])
def test_lists_without_a_stable_order_read_pages_of_500_on_the_old_api_only(name):
    from trapper_client.components.classifications import ClassificationsComponent
    from trapper_client.components.resources import ResourcesComponent
    from trapper_client.components.species import SpeciesComponent

    cls = {"classification_results": ClassificationsComponent, "resources": ResourcesComponent,
           "species": SpeciesComponent}[name]
    assert cls(_mock("legacy")).where(page_size=10)._page_size == 500
    assert cls(_mock("legacy")).where().unique_by == "pk"
    ninja = cls(_mock("ninja")).where(page_size=10)
    assert ninja._page_size == 10 and ninja.unique_by is None and ninja.query["sort_by"] == "id"


def test_a_v1_upload_without_the_extra_says_how_to_install_it(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_aiofiles(name, *args, **kwargs):
        if name == "aiofiles":
            raise ModuleNotFoundError("No module named 'aiofiles'", name="aiofiles")
        return real_import(name, *args, **kwargs)

    import sys
    monkeypatch.delitem(sys.modules, "trapper_client.components.http_uploader", raising=False)
    monkeypatch.setattr(builtins, "__import__", no_aiofiles)
    client = TrapperClient(base_url="http://x", access_token="t", trapper_version="v1")
    with pytest.raises(ImportError, match=r"'upload' extra \(aiofiles is missing\)"):
        client.get_uploader()
