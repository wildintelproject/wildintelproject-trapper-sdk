"""The filters of ``where_by_location()`` are the same every time the query is read (#224)."""
from unittest.mock import MagicMock

import pytest

from trapper_client.components.resources import ResourcesComponent


@pytest.mark.parametrize("given", [{"deployments": [1]}, {"query": {"deployments": [1]}}])
def test_the_deployments_asked_are_kept(given):
    client = MagicMock()
    client.api_flavor = "ninja"
    client.server_version = "v2"
    def get(endpoint, query=None, **kwargs):
        rows = [{"pk": 1, "id": 1}, {"pk": 2, "id": 2}] if "deployments" in endpoint else []
        return {"results": rows, "pagination": {"page": 1, "pages": 1, "count": len(rows)}}

    client.get.side_effect = get
    client.deployments.where.side_effect = lambda **kwargs: [MagicMock(pk=1), MagicMock(pk=2)]
    query = ResourcesComponent(client).where_by_location(7, **given)

    for _ in range(3):
        query.take(5)
    asked = [call.args[1]["deployments"] for call in client.get.call_args_list
             if "resources" in call.args[0] and "deployments" in call.args[1]]

    assert len(asked) == 3
    assert all(str(value) in ("[1]", "1") for value in asked), asked
