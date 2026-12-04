"""``raise_on_error=False``, lists whose page count changes, and a few ways of misreading an answer."""
from __future__ import annotations

import bz2
import io
import zipfile

import httpx
import pytest

from trapper_client import _codecs, _html_errors
from trapper_client.api_query import APIQuery
from trapper_client.components._web_forms import WebFormsMixin
from trapper_client.trapper_client import TrapperClient

BASE = "https://trapper.test"


def _client(handler, version="v1"):
    client = TrapperClient(base_url=BASE, access_token="t", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


# ── raise_on_error=False ──────────────────────────────────────────────────────

METHODS = ["get", "get_one", "get_all_pages", "export", "export_all"]


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("answer", [{"json": {"detail": "Not found."}}, {"html": "<h1>no</h1>"}])
def test_an_error_that_is_not_raised_gives_none(method, answer):
    client = _client(lambda r: httpx.Response(404, **answer))
    assert getattr(client, method)("x", raise_on_error=False) is None


@pytest.mark.parametrize("method", ["get_all_pages", "export_all"])
def test_an_error_in_a_later_page_gives_none_and_not_part_of_the_list(method, tmp_path):
    def handler(request):
        if request.url.params.get("page") == "2":
            return httpx.Response(500, json={})
        return httpx.Response(200, json={"pagination": {"page": 1, "pages": 3}, "results": [{"pk": 1}]})

    kwargs = {"file": tmp_path / "a.csv"} if method == "export_all" else {}
    assert getattr(_client(handler), method)("x", raise_on_error=False, **kwargs) is None
    assert not (tmp_path / "a.csv").exists()


# ── paging ────────────────────────────────────────────────────────────────────

def _pages(sizes, announced, page_size=2):
    """A server with ``sizes[i]`` rows in page ``i+1``, that says there are ``announced(page)`` pages."""
    def handler(request):
        page = int(request.url.params.get("page", 1))
        if page > len(sizes):
            return httpx.Response(404, json={})
        rows = [{"pk": page * 100 + i} for i in range(sizes[page - 1])]
        pagination = {"page": page, "pages": announced(page), "page_size": page_size}
        return httpx.Response(200, json={"pagination": pagination, "results": rows})
    return handler


def test_the_page_count_of_the_last_answer_is_the_one_followed():
    client = _client(_pages([2, 2, 2, 1], lambda page: 2 if page == 1 else 4))
    assert len(client.get_all_pages("x", query={"page_size": 2})["results"]) == 7


def test_more_than_the_maximum_page_size_asked_is_read_to_the_end():
    client = _client(_pages([500, 500, 1], lambda page: 2, page_size=500))  # Trapper serves 500 at most
    assert len(client.get_all_pages("x", query={"page_size": 1000})["results"]) == 1001
    assert len(list(APIQuery(client, "x", page_size=1000))) == 1001


def test_a_placeholder_without_a_value_is_refused_before_the_request():
    asked = []
    client = _client(lambda r: asked.append(r) or httpx.Response(200, json={"results": []}))
    with pytest.raises(ValueError, match="id"):
        list(APIQuery(client, "a/{id}/b"))
    assert asked == []


# ── reading answers ───────────────────────────────────────────────────────────

def _zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.csv", "x\n1\n")
    return buffer.getvalue()


@pytest.mark.parametrize("content", [_zip(), bz2.compress(b"x\n1\n")])
def test_a_compressed_answer_labelled_csv_is_decompressed(content):
    response = httpx.Response(200, content=content, headers={"content-type": "text/csv"})
    assert _codecs.extract_csv_text(response) == "x\n1\n"


def test_an_error_block_with_blocks_inside_is_read_whole():
    page = '<div class="alert alert-danger"><div>Title</div><div>the reason</div></div><p>footer</p>'
    assert _html_errors.extract_html_error_text(page) == "Title the reason"
    panel = '<div class="x border-red-600"><div>head</div><div>the reason</div></div><p>footer</p>'
    assert _html_errors.extract_admin_import_errors(panel) == "head the reason"


@pytest.mark.parametrize("location, accepted", [
    ("/media_classification/project/login-study/", True),
    ("/media_classification/project/login/", True),
    ("/geomap/location/", True),
    ("/account/login/?next=/geomap/location/import/", False),
    ("/accounts/login/", False),
    ("https://trapper.test/admin/login/?next=/admin/", False),
])
def test_only_the_login_page_is_taken_for_a_refusal(location, accepted):
    response = httpx.Response(302, headers={"location": location})
    assert WebFormsMixin._import_accepted(response) is accepted


def test_a_ninja_route_gives_pk_before_the_flavor_is_known():
    client = _client(lambda r: httpx.Response(200, json={"id": 7}), version="auto")
    assert client.get_one("api/v2/things/7/")["pk"] == 7
