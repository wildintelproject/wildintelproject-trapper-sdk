"""``clear_cache`` on the lists of Trapper v1, which cuts the rows to a count it keeps for an hour (#369)."""

from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client import TrapperClient
from trapper_client.api_client_base import APIClientBase


def _answer(pks=(1,), page=1, pages=1):
    body = {"pagination": {"page": page, "pages": pages, "page_size": 2, "count": len(pks)},
            "results": [{"pk": pk} for pk in pks]}
    return httpx.Response(200, json=body, request=httpx.Request("GET", "https://example.com/"))


@pytest.fixture
def client():
    client = APIClientBase(access_token="t", base_url="https://example.com", trapper_version="v1")
    client._client.request = MagicMock(return_value=_answer())
    return client


def _params(client):
    return [dict(call.kwargs.get("params") or {}) for call in client._client.request.call_args_list]


@pytest.mark.parametrize("read", ["get", "get_all", "export", "export_all"])
def test_every_read_of_a_v1_list_asks_for_a_fresh_count(client, tmp_path, read):
    kwargs = {"file": tmp_path / "out.csv"} if read.startswith("export") else {}
    getattr(client, read)("geomap/api/locations", query={"research_project": 1}, **kwargs)
    assert _params(client) == [{"research_project": 1, "clear_cache": 1}]


def test_every_page_of_an_export_of_all_asks_for_a_fresh_count(client, tmp_path):
    client._client.request.side_effect = [_answer((1, 2), 1, 2), _answer((3,), 2, 2)]
    client.export_all("geomap/api/locations", file=tmp_path / "out.csv")
    assert [p["clear_cache"] for p in _params(client)] == [1, 1]


def test_a_list_without_parameters_asks_for_a_fresh_count(client):
    client.get("geomap/api/locations")
    assert _params(client) == [{"clear_cache": 1}]


def test_the_query_of_the_caller_is_not_changed(client):
    query = {"research_project": 1}
    client.get("geomap/api/locations", query=query)
    assert query == {"research_project": 1}


def test_clear_cache_given_by_the_caller_is_kept(client):
    client.get("geomap/api/locations", query={"clear_cache": ""})
    assert _params(client) == [{"clear_cache": ""}]


@pytest.mark.parametrize("endpoint", [
    "api/v2/locations/",
    "/api/v2/locations/",
    "https://example.com/api/v2/locations/",
    "media_classification/api/package/1/",
])
def test_the_new_api_and_the_data_packages_are_left_alone(client, endpoint):
    client.get(endpoint)
    assert "clear_cache" not in _params(client)[0]


def test_where_and_count_of_a_component_ask_for_a_fresh_count():
    client = TrapperClient(base_url="https://example.com", access_token="t", trapper_version="v1")
    client._client.request = MagicMock(return_value=_answer((1, 2)))
    list(client.locations.where(research_project=1))
    client.locations.where(research_project=1).count()
    assert [p["clear_cache"] for p in _params(client)] == [1, 1]


def test_one_item_is_asked_without_clear_cache(client):
    client.get_one("geomap/api/locations/1")
    assert "clear_cache" not in _params(client)[0]
