"""Every row of a listing of the new API read with ``after=<id>``. No server needed."""
from __future__ import annotations

import csv

import httpx
import pytest

from trapper_client import TrapperClient, err

REFUSED = {"status": 400, "title": "Bad Request", "detail": "One or more values are not valid.", "code": "validation_error",
           "errors": [{"field": "after", "location": "query", "message": "Unknown parameter."}]}


def _client(handler, version="v2"):
    sent = []

    def record(request):
        sent.append(dict(request.url.params))
        return handler(request)

    client = TrapperClient(base_url="https://trapper.test", access_token="x", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(record))
    return client, sent


def _rows(request):
    """Three species, two by two, by ``after`` or by ``page`` as asked."""
    ids = [1, 2, 3]
    params = request.url.params
    size = 2
    if "after" in params:
        left = [i for i in ids if i > int(params["after"])]
        shown, pagination = left[:size], {"page_size": size, "next_after": left[size - 1] if len(left) > size else None}
    else:
        page = int(params.get("page", 1))
        shown = ids[(page - 1) * size:page * size]
        pagination = {"page": page, "page_size": size, "pages": 2, "count": 3}
    return httpx.Response(200, json={"pagination": pagination, "results": [{"id": i} for i in shown]})


def _only_pages(request):
    if "after" in request.url.params:
        return httpx.Response(400, json=REFUSED, headers={"content-type": "application/problem+json"})
    return _rows(request)


def test_where_follows_next_after():
    client, sent = _client(_rows)

    assert [s.pk for s in client.species.where(page_size=2, validate=False)] == [1, 2, 3]
    assert [(q.get("after"), q.get("page")) for q in sent] == [("0", None), ("2", None)]


def test_get_all_says_how_many_rows_it_read():
    client, sent = _client(_rows)

    result = client.species.get_all(page_size=2, validate=False)

    assert [s.pk for s in result.results] == [1, 2, 3]
    assert (result.pagination.count, result.pagination.pages) == (3, 2)
    assert [q["after"] for q in sent] == ["0", "2"]


def test_export_all_reads_by_after(tmp_path):
    client, sent = _client(_rows)

    path = client.export_all("api/v2/species/", query={"sort_by": "id"}, file=tmp_path / "s.csv")

    with path.open() as handle:
        assert [row["id"] for row in csv.DictReader(handle)] == ["1", "2", "3"]
    assert [q["after"] for q in sent] == ["0", "2"]


@pytest.mark.parametrize("read", [
    lambda c: [s.pk for s in c.species.where(page_size=2, validate=False)],
    lambda c: [s.pk for s in c.species.get_all(page_size=2, validate=False).results],
])
def test_a_list_that_refuses_after_is_read_by_pages_and_not_asked_again(read):
    client, sent = _client(_only_pages)

    assert read(client) == [1, 2, 3]
    assert read(client) == [1, 2, 3]
    assert [q for q in sent if "after" in q] == sent[:1]


@pytest.mark.parametrize("order", [{"sort_by": "latin_name"}, {"sort_by": "id", "reverse": True}])
def test_another_order_is_read_by_pages(order):
    client, sent = _client(_rows)

    list(client.species.where(page_size=2, validate=False, **order))

    assert all("after" not in q for q in sent)


def test_one_page_is_still_a_page():
    client, sent = _client(_rows)

    client.species.get(page=2, page_size=2, validate=False)

    assert sent[0]["page"] == "2" and "after" not in sent[0]


def test_another_bad_request_is_not_hidden():
    body = {**REFUSED, "errors": [{"field": "search", "location": "query", "message": "No."}]}
    client, sent = _client(lambda r: httpx.Response(400, json=body, headers={"content-type": "application/problem+json"}))

    with pytest.raises(err.BadRequestError):
        list(client.species.where(validate=False))
    assert len(sent) == 1
