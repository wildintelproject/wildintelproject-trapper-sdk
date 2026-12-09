"""``find_many()``."""
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.classification_media import ClassificationMediaComponent
from trapper_client.components.locations import LocationsComponent
from trapper_client.components.users import UsersComponent


def _client(flavor="legacy", stored=range(1, 1000)):
    """A client whose list filters by the keys it is given (``pk`` on v1, ``id`` on the new API)."""
    client = MagicMock()
    client.api_flavor = flavor
    client.server_version = "v1" if flavor == "legacy" else "v2"

    def get(endpoint, query, **kwargs):
        asked = query.get("pk", query.get("id"))
        keys = [int(k) for k in asked.split(",")] if asked else list(stored)
        rows = [{"pk": k} for k in sorted(keys, reverse=True) if k in stored]
        size, page = query["page_size"], query["page"]
        return {
            "results": rows[(page - 1) * size:page * size],
            "pagination": {"page": page, "pages": max(1, -(-len(rows) // size)), "count": len(rows)},
        }

    client.get.side_effect = get
    return client


def _pks(rows):
    return [r["pk"] if isinstance(r, dict) else r.pk for r in rows]


@pytest.mark.parametrize("flavor", ["legacy", "ninja"])
def test_gives_them_in_the_order_asked_and_once(flavor):
    component = LocationsComponent(_client(flavor))
    assert _pks(component.find_many([3, 1, "2", 3], validate=False)) == [3, 1, 2]


def test_asks_in_batches():
    client = _client()
    assert len(LocationsComponent(client).find_many(range(1, 251), validate=False)) == 250
    assert client.get.call_count == 3


def test_no_keys_ask_nothing():
    client = _client()
    assert LocationsComponent(client).find_many([]) == []
    client.get.assert_not_called()


def test_a_missing_key_raises_unless_told_not_to():
    component = LocationsComponent(_client(stored=[1, 2]))
    with pytest.raises(err.NotFoundError, match="7"):
        component.find_many([1, 7], validate=False)
    assert _pks(component.find_many([1, 7], raise_if_missing=False, validate=False)) == [1]


@pytest.mark.parametrize("wrong", ["12", 12, [None], ["a"]])
def test_what_is_not_a_list_of_keys_is_refused_before_any_request(wrong):
    client = _client()
    with pytest.raises(TypeError):
        LocationsComponent(client).find_many(wrong)
    client.get.assert_not_called()


def test_the_keys_cannot_be_given_as_a_filter_too():
    with pytest.raises(TypeError):
        LocationsComponent(_client()).find_many([1], pk=2)


@pytest.mark.parametrize("given", [
    {"page": 2}, {"page_size": 5}, {"overwrite_endpoint": "x/"}, {"overwrite_schema": dict},
    {"query": {"page_size": 5}}, {"query": {"pk": 2}},
])
def test_what_is_not_a_filter_is_refused_before_any_request(given):
    client = _client()
    with pytest.raises(TypeError, match="find_many"):
        LocationsComponent(client).find_many([1], **given)
    client.get.assert_not_called()


def test_filters_in_query_and_filter_fn_still_work():
    component = LocationsComponent(_client())
    assert _pks(component.find_many([1, 2], query={"search": "a"}, validate=False)) == [1, 2]
    assert _pks(component.find_many([1, 2], filter_fn=lambda r: True, validate=False)) == [1, 2]


def test_a_component_without_it():
    with pytest.raises(TypeError, match="find_many"):
        ClassificationMediaComponent(_client()).find_many([1])


def test_users_of_v1_are_filtered_here():
    client = _client(stored=range(1, 7))
    assert _pks(UsersComponent(client).find_many([5, 2], validate=False)) == [5, 2]
    assert "pk" not in client.get.call_args.args[1]


def test_users_of_v1_refuse_the_filters_they_would_ignore():
    client = _client(stored=range(1, 7))
    with pytest.raises(TypeError, match="search"):
        UsersComponent(client).find_many([5, 2], search="luis")
    client.get.assert_not_called()


def test_users_of_the_new_api_take_filters():
    client = _client("ninja", stored=[1, 2])
    UsersComponent(client).find_many([1, 2], search="a", validate=False)
    assert client.get.call_args.args[1]["search"] == "a"


def test_users_of_the_new_api_for_who_is_not_staff():
    client = _client("ninja")
    client.get.side_effect = err.BadRequestError("no", errors=[{"field": "search"}])

    def profile(url, **kwargs):
        if "/9/" in url:
            raise err.NotFoundError("no")
        return {"pk": int(url.split("/")[-3])}

    client.get_one.side_effect = profile
    rows = UsersComponent(client).find_many([2, 9, 1], raise_if_missing=False, validate=False)
    assert _pks(rows) == [2, 1]
