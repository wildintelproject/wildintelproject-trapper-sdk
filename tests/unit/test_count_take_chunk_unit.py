"""``count()``, ``take()`` and ``chunk()``."""
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.api_query import APIQuery, LazyRows


def _client(number, flavor="legacy"):
    """A client with a list of ``number`` rows, paged as asked."""
    client = MagicMock()
    client.api_flavor = flavor
    rows = [{"n": n} for n in range(number)]

    def get(endpoint, query, **kwargs):
        size, page = query["page_size"], query["page"]
        return {
            "results": rows[(page - 1) * size:page * size],
            "pagination": {"page": page, "pages": max(1, -(-number // size)), "count": number},
        }

    client.get.side_effect = get
    return client


def _asked(client):
    return [c.args[1] for c in client.get.call_args_list]


def test_count_asks_for_the_total_with_one_row():
    client = _client(7)
    assert APIQuery(client, "things/").count() == 7
    assert _asked(client) == [{"page": 1, "page_size": 1}]


def test_count_rebuilds_the_cache_of_the_new_api():
    client = _client(7, "ninja")
    APIQuery(client, "things/").count()
    assert _asked(client)[0]["clear_cache"] is True


def test_count_goes_on_without_clear_cache_where_it_is_unknown():
    client = _client(7, "ninja")
    paged = client.get.side_effect

    def get(endpoint, query, **kwargs):
        if "clear_cache" in query:
            raise err.BadRequestError("no", errors=[{"field": "clear_cache"}])
        return paged(endpoint, query)

    client.get.side_effect = get
    assert APIQuery(client, "things/").count() == 7


@pytest.mark.parametrize("number", [0, 1])
def test_a_total_that_may_be_of_the_page_only_is_checked_by_reading(number):
    assert APIQuery(_client(number), "things/").count() == number


def test_count_with_a_condition_reads_every_row():
    assert APIQuery(_client(120), "things/", filter_fn=lambda r: r["n"] % 2 == 0).count() == 60


def test_take_gives_a_list_and_asks_for_no_more_than_it_needs():
    client = _client(10)
    query = APIQuery(client, "things/")
    assert query.take(3) == [{"n": 0}, {"n": 1}, {"n": 2}]
    assert [q["page_size"] for q in _asked(client)] == [3]
    assert next(query) == {"n": 0}
    assert query.take(0) == []
    assert len(query.take(99)) == 10
    with pytest.raises(ValueError):
        query.take(-1)


def test_take_more_than_a_page_holds():
    assert len(APIQuery(_client(1200), "things/").take(1100)) == 1100


def test_chunk_gives_lists_read_as_asked():
    client = _client(5)
    chunks = APIQuery(client, "things/").chunk(2)
    client.get.assert_not_called()
    assert [len(c) for c in chunks] == [2, 2, 1]
    assert list(APIQuery(_client(0), "things/").chunk(2)) == []
    with pytest.raises(ValueError):
        APIQuery(client, "things/").chunk(0)


def test_over_a_file():
    query = LazyRows(lambda: [1, 2, 3])
    assert (query.count(), query.take(2), list(query.chunk(2))) == (3, [1, 2], [[1, 2], [3]])


def test_count_asks_without_order():
    client = _client(7, "ninja")
    APIQuery(client, "things/", query={"sort_by": "id", "reverse": True, "a": 1}).count()
    assert _asked(client) == [{"a": 1, "page": 1, "page_size": 1, "clear_cache": True}]


def test_an_exact_count_reads_the_rows():
    client = _client(7)
    paged = client.get.side_effect

    def stale(endpoint, query, **kwargs):
        answer = paged(endpoint, query)
        answer["pagination"]["count"] = 3
        return answer

    client.get.side_effect = stale
    assert APIQuery(client, "things/").count() == 3
    assert APIQuery(client, "things/").count(exact=True) == 7
