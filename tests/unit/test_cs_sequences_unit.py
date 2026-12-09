"""``sequences.of_cs_project()``: the sequences of a citizen-science project (#261). No server needed."""
from __future__ import annotations

import httpx
import pytest

from trapper_client import CSSequence, Sequence, TrapperClient, err


def _client(answer=None, status=200, version="v2"):
    sent = []

    def handler(request):
        sent.append((request.method, request.url.path, dict(request.url.params)))
        return httpx.Response(status, json=answer if answer is not None else [])

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


def test_it_asks_for_the_sequences_and_reads_the_rows():
    client, sent = _client([{"id": 12, "sequence_id": 1, "classifications": [301, 302]},
                            {"id": 15, "sequence_id": 2, "classifications": None}])

    rows = client.sequences.of_cs_project("lynx-watch", [12, 15])

    assert sent == [("GET", "/api/v2/cs/projects/lynx-watch/sequences/", {"id": "12,15"})]
    assert rows == [CSSequence(id=12, sequence_id=1, classifications=[301, 302]),
                    CSSequence(id=15, sequence_id=2, classifications=[])]


def test_the_filters_and_the_media_items_are_sent_too():
    client, sent = _client()

    client.sequences.of_cs_project("p", [Sequence(pk=4, sequence_uuid="u", created_at="2024-01-01T00:00:00Z")],
                                   classifications=[301, 410], species=[8650], observation_type="animal")

    assert sent[0][2] == {"id": "4", "classifications": "301,410", "species": "8650", "observation_type": "animal"}


def test_without_sequences_nothing_is_sent():
    client, sent = _client()
    assert client.sequences.of_cs_project("p", []) == [] and sent == []


@pytest.mark.parametrize("slug", ["", "  ", None, 3])
def test_a_wrong_slug_is_refused_before_any_request(slug):
    client, sent = _client()
    with pytest.raises(ValueError, match="slug"):
        client.sequences.of_cs_project(slug, [1])
    assert sent == []


def test_a_wrong_sequence_is_refused_before_any_request():
    client, sent = _client()
    with pytest.raises(TypeError):
        client.sequences.of_cs_project("p", ["abc"])
    assert sent == []


def test_it_needs_the_new_api():
    client, sent = _client(version="v1")
    with pytest.raises(err.UnsupportedVersionError):
        client.sequences.of_cs_project("p", [1])
    assert sent == []


@pytest.mark.parametrize("status, error", [(404, err.NotFoundError), (403, err.ForbiddenError), (400, err.BadRequestError)])
def test_the_servers_refusals_are_errors(status, error):
    client, _ = _client({"detail": "no"}, status)
    with pytest.raises(error):
        client.sequences.of_cs_project("p", [1])
