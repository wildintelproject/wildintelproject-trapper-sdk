"""The research project ``status`` is pending/approved/rejected on the new API. No server needed."""
from __future__ import annotations

import httpx
import pytest

from trapper_client import ResearchProjectStatus, TrapperClient
from trapper_client.schemas import ResearchProject

EMPTY = {"pagination": {"page": 1, "page_size": 50, "pages": 1, "count": 0}, "results": []}


def _client(version="v2"):
    sent = []

    def record(request):
        sent.append(request.url.params)
        return httpx.Response(200, json=EMPTY)

    client = TrapperClient(base_url="https://trapper.test", access_token="x", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(record))
    return client, sent


@pytest.mark.parametrize("value, sent_value", [
    ("Approved", "approved"), ("PENDING", "pending"), ("rejected", "rejected"),
    (ResearchProjectStatus.APPROVED, "approved"), (True, "approved"), (False, "rejected"),
])
def test_status_is_sent_in_the_form_the_new_api_reads(value, sent_value):
    client, sent = _client()

    list(client.research_projects.where(status=value))

    assert sent[0]["status"] == sent_value


def test_a_status_that_does_not_exist_is_refused_before_the_request():
    client, sent = _client()

    with pytest.raises(ValueError, match="pending, approved, rejected"):
        list(client.research_projects.where(status="maybe"))

    assert sent == []


def test_parse_reads_the_old_values():
    assert ResearchProjectStatus.parse(None) is ResearchProjectStatus.PENDING
    assert ResearchProjectStatus.parse(True) is ResearchProjectStatus.APPROVED
    assert ResearchProjectStatus.parse(False) is ResearchProjectStatus.REJECTED


def test_the_schema_keeps_the_stored_status():
    row = ResearchProject.model_validate({"pk": 1, "name": "P", "status": "pending", "status_label": "Pending"})

    assert row.status == "pending" and row.status_label == "Pending"
