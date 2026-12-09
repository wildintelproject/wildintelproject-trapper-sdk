"""The resources of a project's collection on the new API, which has no route of their own (#195)."""
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.classification_projects import ClassificationProjectsComponent

LINK = 7


def _row(resource):
    return {
        "id": 100 + resource, "is_approved": True, "is_classified": False,
        "resource": {"id": resource, "name": f"r{resource}", "thumbnail_url": "/t", "url": "/u",
                     "mime_type": "image/jpeg", "resource_type": "I", "date_recorded": "2024-03-01T10:00:00+01:00"},
    }


@pytest.fixture
def client():
    client = MagicMock()
    client.api_flavor = "ninja"
    client.server_version = "v2"

    def get_all(endpoint, query=None):
        if "sequences" in endpoint:
            rows = [{"sequence_id": 3, "resources": [1, 2]}]
        else:
            keys = [query["resource"]] if "resource" in query else [1, 2, 3, 4, 5]
            rows = [_row(k) for k in keys]
        return {"results": rows, "pagination": {"page": 1, "pages": 1, "count": len(rows)}}

    client.get_all.side_effect = get_all
    client.get.return_value = {"results": [_row(1)], "pagination": {"page": 2, "pages": 5, "count": 5}}
    return client


@pytest.fixture
def component(client):
    return ClassificationProjectsComponent(client)


def test_the_rows_look_like_those_of_the_old_route(component):
    first, _, third = component.get_all_collection_resources(LINK).results[:3]
    assert (first.pk, first.name, first.mime, first.sequence, third.sequence) == (1, "r1", "image/jpeg", 3, None)
    assert (first.classification_data.pk, first.classification_data.is_approved) == (101, True)


def test_what_is_asked(component, client):
    component.get_collection_resources(LINK, page=2, page_size=1, approved=True)
    endpoint = client.get.call_args.args[0]
    query = client.get.call_args.kwargs["query"]
    assert endpoint == "api/v2/classifications/"
    assert query == {"project_collection": LINK, "sort_by": "date_recorded", "is_approved": True,
                     "page": 2, "page_size": 1}


def test_pk_is_the_resource_not_the_classification(component, client):
    assert [r.pk for r in component.where_collection_resources(LINK, pk=4)] == [4]
    query = client.get_all.call_args_list[0].kwargs["query"]
    assert query["resource"] == 4 and "id" not in query and "pk" not in query


def test_the_query_reads_nothing_until_used_and_filters_here(component, client):
    query = component.where_collection_resources(LINK, filter_fn=lambda r: r.pk > 3)
    client.get_all.assert_not_called()
    assert query.pluck("pk") == [4, 5]
    with pytest.raises(TypeError):
        query.where(pk=4)


@pytest.mark.parametrize("current, expected", [(1, [1, 2, 3]), (3, [1, 2, 3, 4, 5]), (5, [3, 4, 5])])
def test_the_window_around_a_resource(component, current, expected):
    page = component.get_collection_resources_around(LINK, current, size=2)
    assert [r.pk for r in page.results] == expected
    assert (page.pagination.total, page.pagination.filtered) == (5, 5)


def test_a_resource_that_is_not_there(component):
    with pytest.raises(err.NotFoundError):
        component.get_collection_resources_around(LINK, 99)
