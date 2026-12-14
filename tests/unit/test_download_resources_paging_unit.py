"""``page`` and ``page_size`` among the filters of ``download_resources()`` (#212)."""
from unittest.mock import MagicMock, patch

import pytest

from trapper_client.components.collections import CollectionsComponent
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.resources import ResourcesComponent


@pytest.mark.parametrize("component, module, listing, query", [
    (CollectionsComponent, "collections", "get_by_collection", "where_by_collection"),
    (DeploymentsComponent, "deployments", "get", "where"),
])
def test_paging_among_the_filters_is_ignored(tmp_path, component, module, listing, query):
    client = MagicMock()
    client.api_flavor = "legacy"
    client.server_version = "v1"
    client.resources = ResourcesComponent(client)
    built = component(client)
    built.find = MagicMock(return_value=MagicMock(pk=1, name="n", deployment_id="d"))
    with patch.object(ResourcesComponent, listing) as counted, patch.object(ResourcesComponent, query) as listed, \
            patch.object(ResourcesComponent, "download_many") as saved:
        built.download_resources(1, tmp_path, page=3, page_size=5)
    assert counted.call_args.kwargs["page_size"] == 1 and "page" not in counted.call_args.kwargs
    assert listed.call_args.kwargs["page_size"] == 100 and "page" not in listed.call_args.kwargs
    saved.assert_called_once()
