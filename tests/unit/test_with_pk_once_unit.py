"""The rows of the new API get their ``pk`` once (#199)."""
from unittest.mock import patch

import httpx
import pytest

import trapper_client.api_client_base as base


@pytest.mark.parametrize("version, endpoint, has_pk", [
    ("v1", "geomap/api/locations", False),
    ("v1", "api/v2/locations/", True),  # the endpoint says what it is
    ("ninja", "api/v2/locations/", True),
    ("ninja", "api/cs/version/", True),
])
def test_get_adds_pk_in_one_walk(version, endpoint, has_pk):
    client = base.APIClientBase(access_token="t", base_url="http://x", trapper_version=version)
    answer = httpx.Response(200, json={"pagination": {"page": 1, "pages": 1}, "results": [{"id": 3}]})
    walk, tops = base.with_pk, []

    def spy(value):
        if isinstance(value, dict) and "results" in value:
            tops.append(1)
        return walk(value)

    with patch.object(client, "make_request", return_value=answer), patch.object(base, "with_pk", spy):
        data = client.get(endpoint)
    assert ("pk" in data["results"][0]) is has_pk
    assert len(tops) == int(has_pk)
