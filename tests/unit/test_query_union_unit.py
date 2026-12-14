"""``APIQuery.union()``: the rows of several queries, each once. No server needed."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

from trapper_client import err
from trapper_client.api_query import APIQuery, UnionQuery


class Row(BaseModel):
    pk: int
    name: str


def _client(data: dict[str, list[dict]]):
    """A client whose list endpoint answers by the ``search`` filter; ``asked`` collects the searches."""
    asked: list[str] = []
    client = MagicMock()

    def get(endpoint, query=None, **kwargs):
        search = (query or {}).get("search")
        asked.append(search)
        rows = data[search]
        return {"pagination": {"page": 1, "pages": 1, "page_size": len(rows), "count": len(rows)}, "results": rows}

    client.get.side_effect = get
    return client, asked


def _query(client, search, endpoint="api/rows/"):
    return APIQuery(client, endpoint, {"search": search}, Row)


DATA = {
    "don": [{"pk": 1, "name": "don-1"}, {"pk": 2, "name": "don-2"}],
    "sierra": [{"pk": 2, "name": "don-2"}, {"pk": 3, "name": "sierra-1"}],
    "none": [],
}


def test_the_rows_of_both_queries_come_once_and_in_order():
    client, _ = _client(DATA)

    rows = list(_query(client, "don").union(_query(client, "sierra")))

    assert [r.pk for r in rows] == [1, 2, 3]


def test_nothing_is_requested_until_it_is_iterated():
    client, asked = _client(DATA)

    joined = _query(client, "don").union(_query(client, "sierra"))

    assert isinstance(joined, UnionQuery) and asked == []
    next(joined)
    assert asked == ["don"]  # the second is read only when the first runs out


def test_count_counts_a_repeated_row_once():
    client, _ = _client(DATA)

    assert _query(client, "don").union(_query(client, "sierra")).count() == 3


def test_first_exists_sole_take_chunk_and_pluck():
    client, _ = _client(DATA)
    joined = _query(client, "none").union(_query(client, "sierra"))

    assert joined.first().pk == 2 and joined.exists()
    assert [r.pk for r in joined.take(1)] == [2]
    assert [[r.pk for r in c] for c in joined.chunk(1)] == [[2], [3]]
    assert joined.pluck("name") == ["don-2", "sierra-1"]
    with pytest.raises(err.MultipleResultsError):
        joined.sole()
    assert _query(client, "none").union(_query(client, "none")).exists() is False
    with pytest.raises(err.NotFoundError):
        _query(client, "none").union(_query(client, "none")).first()


def test_sole_counts_a_row_of_both_queries_once():
    client, _ = _client({"a": [{"pk": 7, "name": "x"}], "b": [{"pk": 7, "name": "x"}]})

    assert _query(client, "a").union(_query(client, "b")).sole().pk == 7


def test_it_can_be_read_again_and_the_parts_are_untouched():
    client, _ = _client(DATA)
    first, second = _query(client, "don"), _query(client, "sierra")
    joined = first.union(second)

    assert len(list(joined)) == 3 and len(list(joined._restarted(50))) == 3
    assert len(list(first)) == 2  # the part was not used up


def test_a_union_of_a_union_is_one_union_and_three_queries_join():
    client, _ = _client(DATA)

    joined = _query(client, "don").union(_query(client, "sierra")).union(_query(client, "none"))

    assert len(joined.parts) == 3 and [r.pk for r in joined] == [1, 2, 3]
    assert [r.pk for r in _query(client, "don").union(_query(client, "sierra"), _query(client, "none"))] == [1, 2, 3]


def test_dicts_are_dropped_by_pk_or_id():
    client = MagicMock()
    client.get.side_effect = lambda e, q=None, **k: {"pagination": {"page": 1, "pages": 1, "page_size": 1, "count": 1},
                                                      "results": [{"id": 5}]}

    rows = list(APIQuery(client, "a/").union(APIQuery(client, "a/")))

    assert rows == [{"id": 5}]


@pytest.mark.parametrize("call", [
    lambda u: u.where(search="x"),
    lambda u: u.order_by("name"),
])
def test_narrowing_or_sorting_a_union_is_refused(call):
    client, _ = _client(DATA)

    with pytest.raises(TypeError, match="union"):
        call(_query(client, "don").union(_query(client, "sierra")))


def test_wrong_arguments_are_refused_at_the_call():
    client, _ = _client(DATA)
    base = _query(client, "don")

    with pytest.raises(ValueError, match="another query"):
        base.union()
    with pytest.raises(ValueError, match="same endpoint"):
        base.union(_query(client, "sierra", endpoint="api/other/"))
    with pytest.raises(TypeError, match="not list"):
        base.union([1, 2])


def test_a_row_without_a_pk_is_an_error_not_a_silent_duplicate():
    client = MagicMock()
    client.get.side_effect = lambda e, q=None, **k: {"pagination": {"page": 1, "pages": 1, "page_size": 1, "count": 1},
                                                      "results": [{"name": "x"}]}

    with pytest.raises(TypeError, match="pk"):
        list(APIQuery(client, "a/").union(APIQuery(client, "a/")))

