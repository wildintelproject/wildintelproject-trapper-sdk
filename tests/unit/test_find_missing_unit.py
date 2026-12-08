"""``find(raise_if_missing=...)``."""
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.locations import LocationsComponent
from trapper_client.components.users import UsersComponent


def _client(flavor="legacy", **get_one):
    client = MagicMock()
    client.api_flavor = flavor
    client.get_one.configure_mock(**get_one)
    return client


@pytest.mark.parametrize("component, flavor", [
    (LocationsComponent, "legacy"), (UsersComponent, "legacy"), (UsersComponent, "ninja"),
])
def test_a_missing_item_raises_by_default_and_gives_none_when_asked(component, flavor):
    client = _client(flavor, side_effect=err.NotFoundError("404"))
    with pytest.raises(err.NotFoundError):
        component(client).find(9)
    assert component(client).find(9, raise_if_missing=False) is None


def test_an_empty_list_answer_is_missing_too():
    client = _client(return_value={"results": []})
    with pytest.raises(KeyError):
        LocationsComponent(client).find(9)
    assert LocationsComponent(client).find(9, raise_if_missing=False) is None


def test_the_flag_does_not_hide_other_errors():
    client = _client(side_effect=err.ForbiddenError("no"))
    with pytest.raises(err.ForbiddenError):
        LocationsComponent(client).find(9, raise_if_missing=False)


def test_the_flag_is_not_sent_to_the_server():
    client = _client(side_effect=err.NotFoundError("404"))
    LocationsComponent(client).find(9, raise_if_missing=False)
    assert client.get_one.call_args.kwargs["query"] == {}
