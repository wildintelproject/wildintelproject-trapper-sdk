"""``first()``, ``exists()`` and ``sole()``, on a component and on the query of ``where()``."""
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.api_query import APIQuery, LazyRows
from trapper_client.components.locations import LocationsComponent


def _client(*rows):
    """A client whose list has ``rows``, paged as asked."""
    client = MagicMock()

    def get(endpoint, query, **kwargs):
        size, page = query["page_size"], query["page"]
        pages = max(1, -(-len(rows) // size))
        return {"results": list(rows[(page - 1) * size:page * size]), "pagination": {"page": page, "pages": pages}}

    client.get.side_effect = get
    return client


def _query(client, **kwargs):
    return APIQuery(client, "things/", **kwargs)


def _sizes(client):
    return [c.args[1]["page_size"] for c in client.get.call_args_list]


def test_first_asks_for_one_row():
    client = _client({"n": 1}, {"n": 2})
    assert _query(client).first() == {"n": 1}
    assert _sizes(client) == [1]


def test_first_with_a_condition_reads_normal_pages():
    client = _client({"n": 1}, {"n": 2})
    assert _query(client, filter_fn=lambda r: r["n"] == 2).first() == {"n": 2}
    assert _sizes(client) == [50]


def test_first_starts_over_and_does_not_consume_the_query():
    query = _query(_client({"n": 1}, {"n": 2}, {"n": 3}))
    assert next(query) == {"n": 1}
    assert query.first() == {"n": 1}
    assert next(query) == {"n": 2}


def test_nothing_found():
    query = _query(_client(), query={"search": "don-99"})
    with pytest.raises(err.NotFoundError, match="don-99"):
        query.first()
    assert query.first(raise_if_missing=False) is None
    assert query.exists() is False
    with pytest.raises(err.NotFoundError):
        query.sole()


def test_sole_asks_for_two_rows_and_requires_one():
    client = _client({"n": 1})
    assert _query(client).sole() == {"n": 1}
    assert _sizes(client)[0] == 2
    with pytest.raises(err.MultipleResultsError, match="more than one"):
        _query(_client({"n": 1}, {"n": 2}, {"n": 3})).sole()


def test_they_work_on_a_query_over_a_file():
    query = LazyRows(lambda: [1, 2], filter_fn=lambda n: n > 1)
    assert list(query) == [2]
    assert (query.first(), query.sole(), query.exists()) == (2, 2, True)


def test_an_error_is_not_a_missing_item():
    client = _client()
    client.get.side_effect = err.ForbiddenError("no")
    with pytest.raises(err.ForbiddenError):
        _query(client).first(raise_if_missing=False)
    with pytest.raises(err.ForbiddenError):
        _query(client).exists()


def test_the_component_methods_use_the_query_of_where():
    component = LocationsComponent(MagicMock())
    component.where = MagicMock()
    rows = component.where.return_value
    assert component.first(research_project=1, raise_if_missing=False) is rows.first.return_value
    rows.first.assert_called_once_with(raise_if_missing=False)
    assert component.sole() is rows.sole.return_value
    assert component.exists() is rows.exists.return_value
    assert component.where.call_args.kwargs["validate"] is False
    component.exists(filter_fn=bool)
    assert component.where.call_args.kwargs["validate"] is True
