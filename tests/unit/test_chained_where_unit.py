"""``where(...).where(...)``."""
from unittest.mock import MagicMock

import pytest

from trapper_client.api_query import LazyRows
from trapper_client.components.deployments import DeploymentsComponent


def _component(flavor="legacy", rows=()):
    client = MagicMock()
    client.api_flavor = flavor
    client.server_version = "v1" if flavor == "legacy" else "v2"
    client.get.return_value = {"results": list(rows), "pagination": {"page": 1, "pages": 1}}
    return DeploymentsComponent(client)


def test_the_filters_add_up_and_the_first_query_is_left_alone():
    base = _component().where(research_project=1)
    narrower = base.where(location=3).where(query={"search": "a"})
    assert narrower.query == {"research_project": 1, "location": 3, "search": "a"}
    assert base.query == {"research_project": 1}


def test_nothing_is_requested_until_it_is_read():
    component = _component()
    component.where(research_project=1).where(location=3)
    component.client.get.assert_not_called()


def test_both_conditions_must_hold():
    component = _component(rows=[{"pk": 1}, {"pk": 2}, {"pk": 3}])
    query = component.where(filter_fn=lambda d: d.pk > 1, validate=False)
    narrower = query.where(filter_fn=lambda d: d.pk < 3)
    assert [d.pk for d in narrower] == [2]


def test_page_size_and_validate_are_not_filters():
    query = _component().where(page_size=10).where(location=3, page_size=5, validate=False)
    assert (query._page_size, query.validate, query.query) == (5, False, {"location": 3})


def test_the_same_value_again_is_accepted_and_another_one_refused():
    base = _component().where(location=1)
    assert base.where(location=1).query == {"location": 1}
    with pytest.raises(ValueError, match="location"):
        base.where(location=2)


def test_two_names_of_one_filter_are_the_same_filter():
    base = _component("ninja").where(owner=True)
    with pytest.raises(ValueError, match="is_mine"):
        base.where(is_mine=False)


def test_a_query_over_a_file_takes_only_a_condition():
    rows = LazyRows(lambda: [1, 2, 3], filter_fn=lambda n: n > 1)
    assert list(rows.where(filter_fn=lambda n: n < 3)) == [2]
    with pytest.raises(TypeError):
        rows.where(location=1)
