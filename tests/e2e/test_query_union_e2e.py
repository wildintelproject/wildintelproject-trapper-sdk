"""
End-to-end tests for ``APIQuery.union()`` against a real Trapper server (v1 and v2).

Requires environment variables:
    WILDINTEL_BASE_URL, WILDINTEL_ACCESS_TOKEN, WILDINTEL_SMOKE_ENABLED=1
"""
from __future__ import annotations

import os

import pytest

from trapper_client import TrapperClient

pytestmark = pytest.mark.skipif(os.getenv("WILDINTEL_SMOKE_ENABLED") != "1", reason="WILDINTEL_SMOKE_ENABLED is not 1")


@pytest.fixture(scope="module")
def client():
    return TrapperClient(
        base_url=os.environ["WILDINTEL_BASE_URL"].strip(),
        access_token=os.getenv("WILDINTEL_ACCESS_TOKEN", "").strip() or None,
    )


@pytest.mark.e2e
def test_two_searches_are_joined_and_a_row_of_both_counts_once(client):
    places = client.locations.where().take(2)
    if len(places) < 2:
        pytest.skip("This server has fewer than two locations")
    first, second = (client.locations.where(search=p.location_id) for p in places)
    both = first.union(second)
    expected = {r.pk for r in first} | {r.pk for r in second}

    assert {r.pk for r in both} == expected and both.count() == len(expected)
    assert both.exists() and both.first().pk in expected
    assert sorted(both.pluck("pk")) == sorted(expected)
    assert first.union(first).count() == first.count()  # the same query twice: each row once
