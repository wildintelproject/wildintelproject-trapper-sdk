"""``export_all`` on a paginated JSON list reads the same rows as ``get_all_pages``. No server needed."""
from __future__ import annotations

import csv

import httpx

from trapper_client.api_client_base import APIClientBase


def _client(pages: dict[int, list], claimed: int, page_size: int = 2, asked: list | None = None):
    """A server that says there are ``claimed`` pages (v1 caches that number) and has ``pages``."""

    def handler(request):
        page = int(request.url.params.get("page", 1))
        if asked is not None:
            asked.append(page)
        if page not in pages:
            return httpx.Response(404, json={"detail": "Invalid page."})
        pagination = {"page": page, "page_size": page_size, "pages": claimed, "count": claimed * page_size}
        return httpx.Response(200, json={"pagination": pagination, "results": [{"pk": pk} for pk in pages[page]]})

    client = APIClientBase(base_url="http://trapper.test", access_token="t", trapper_version="v1")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def _pks(path) -> list[int]:
    with path.open(encoding="utf-8") as f:
        return [int(row["pk"]) for row in csv.DictReader(f)]


def test_rows_added_after_the_cached_count_are_written(tmp_path):
    client = _client({1: [1, 2], 2: [3, 4], 3: [5]}, claimed=2)
    assert _pks(client.export_all("x", file=tmp_path / "a.csv")) == [1, 2, 3, 4, 5]


def test_a_404_past_the_last_page_ends_the_export(tmp_path):
    asked: list = []
    client = _client({1: [1, 2], 2: [3, 4]}, claimed=2, asked=asked)
    assert _pks(client.export_all("x", file=tmp_path / "a.csv")) == [1, 2, 3, 4]
    assert asked == [1, 2, 3]


def test_a_short_last_page_needs_no_extra_request(tmp_path):
    asked: list = []
    client = _client({1: [1, 2], 2: [3]}, claimed=2, asked=asked)
    assert _pks(client.export_all("x", file=tmp_path / "a.csv")) == [1, 2, 3]
    assert asked == [1, 2]


def test_a_page_in_the_query_is_ignored_as_get_all_pages_does(tmp_path):
    client = _client({1: [1, 2], 2: [3]}, claimed=2)
    query = {"page": 2}
    assert _pks(client.export_all("x", query=query, file=tmp_path / "a.csv")) == [1, 2, 3]
    assert query == {"page": 2}
