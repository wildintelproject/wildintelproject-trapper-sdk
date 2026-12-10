"""Tags and keywords are names on the new API and primary keys on v1. No server needed."""
from __future__ import annotations

import warnings

import httpx
import pytest

from trapper_client import TrapperClient, err

EMPTY = {"pagination": {"page": 1, "page_size": 50, "pages": 1, "count": 0}, "results": []}


def _client(version="v2"):
    sent = []

    def record(request):
        sent.append(request.url.params)
        return httpx.Response(200, json=EMPTY)

    client = TrapperClient(base_url="https://trapper.test", access_token="x", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(record))
    return client, sent


@pytest.mark.parametrize("name", ["keyword", "keyword_names", "keywords"])
def test_the_keyword_filter_is_sent_as_keywords(name):
    client, sent = _client()

    list(client.research_projects.where(**{name: "mammals"}))

    assert sent[0].get_list("keywords") == ["mammals"]
    assert "keyword" not in sent[0] and "keyword_names" not in sent[0]


@pytest.mark.parametrize("given, expected", [
    ("Lynx, adult", ["Lynx, adult"]),
    (("a", "b"), ["a", "b"]),
    (["a", "b"], ["a", "b"]),
])
def test_a_tag_name_is_not_split_on_the_new_api(given, expected):
    client, sent = _client()

    list(client.resources.where(tags=given))

    assert sent[0].get_list("tags") == expected


def test_tag_pks_are_still_split_on_v1():
    client, sent = _client("v1")

    list(client.resources.where(tags="1,2"))

    assert sent[0].get_list("tags") == ["1", "2"]


@pytest.mark.parametrize("read", [
    lambda c: c.resources.where(tags=3),
    lambda c: c.deployments.where(tags=[3]),
    lambda c: c.research_projects.where(keywords=[1, 2]),
])
def test_a_pk_as_a_name_warns_on_the_new_api_only(read):
    client, _ = _client()
    with pytest.warns(err.UnknownFilterWarning, match="names"):
        list(read(client))

    client, _ = _client("v1")
    with warnings.catch_warnings():
        warnings.simplefilter("error", err.UnknownFilterWarning)
        list(read(client))
