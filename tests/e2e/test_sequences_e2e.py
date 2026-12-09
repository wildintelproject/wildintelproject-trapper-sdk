"""
End-to-end tests for SequencesComponent against a real Trapper server.

Requires environment variables:
    WILDINTEL_BASE_URL, WILDINTEL_ACCESS_TOKEN, WILDINTEL_SMOKE_ENABLED=1

Optional:
    WILDINTEL_SEQUENCE_PK  — pk of an existing sequence record
"""
from __future__ import annotations

from tests.base_component_tests import ComponentE2ETestBase
from trapper_client.components.sequences import SequencesComponent
from trapper_client.schemas import Sequence


class TestSequencesComponentE2E(ComponentE2ETestBase):
    component_class = SequencesComponent
    schema = Sequence
    export_schema = Sequence
    env_pk_var = "WILDINTEL_SEQUENCE_PK"


import os  # noqa: E402

import pytest  # noqa: E402

from trapper_client import TrapperClient, err  # noqa: E402


@pytest.mark.e2e
def test_the_sequences_of_a_citizen_science_project():
    """Read-only; needs the new API and a citizen-science project the token can see."""
    base, token = os.getenv("WILDINTEL_BASE_URL", "").strip(), os.getenv("WILDINTEL_ACCESS_TOKEN", "").strip()
    if not (base and token):
        pytest.skip("Missing WILDINTEL_BASE_URL / WILDINTEL_ACCESS_TOKEN")
    client = TrapperClient(base_url=base, access_token=token)
    if client.api_flavor != "ninja":
        pytest.skip("The citizen-science route is of the new API (v2)")
    client.make_request("api/v2/accounts/profile/", method="PATCH", body={"gdpr": True, "tos": True})
    projects = client.make_request("api/v2/cs/projects/", "GET").json()
    if not projects:
        pytest.skip("The account sees no citizen-science project")
    slug = projects[0]["slug"]
    media = client.make_request(f"api/v2/cs/projects/{slug}/media/", "GET", query={"page_size": 100}).json()
    media = media["results"] if isinstance(media, dict) else media
    sequences = sorted({m["sequence"]["id"] for m in media if m.get("sequence")})
    if not sequences:
        pytest.skip("The project has no sequences")

    rows = client.sequences.of_cs_project(slug, sequences[:3])
    assert {row.id for row in rows} <= set(sequences[:3]) and rows
    assert [row.sequence_id for row in rows] == sorted(row.sequence_id for row in rows)
    assert all(not row.classifications for row in client.sequences.of_cs_project(slug, sequences[:3], classifications=[-1]))
    with pytest.raises(err.BadRequestError):
        client.sequences.of_cs_project(slug, sequences[:1], species="abc")
    with pytest.raises(err.NotFoundError):
        client.sequences.of_cs_project("no-such-project", [1])
