"""
End-to-end tests for ``find_many()`` against a real Trapper server (v1 and v2).

Requires environment variables:
    WILDINTEL_BASE_URL, WILDINTEL_ACCESS_TOKEN, WILDINTEL_SMOKE_ENABLED=1

Optional:
    WILDINTEL_PLAIN_ACCESS_TOKEN  — token of an account that is not staff (on v2 it cannot list users by key)
"""
from __future__ import annotations

import os

import pytest

from trapper_client import TrapperClient, err

COMPONENTS = (
    "locations", "deployments", "resources", "collections", "research_projects", "classification_projects",
    "classificators", "sequences", "species", "users", "classification_results", "user_classifications",
    "ai_classifications",
)
MISSING = 2_000_000_000


@pytest.fixture(scope="module")
def client(real_api_base) -> TrapperClient:
    return TrapperClient(
        base_url=os.environ["WILDINTEL_BASE_URL"].strip(),
        access_token=os.getenv("WILDINTEL_ACCESS_TOKEN", "").strip() or None,
    )


def _some(component) -> list[int]:
    """Up to three keys of the list, in an order that is not the server's."""
    keys = [item.pk for item in component.where().take(3)]
    if not keys:
        pytest.skip("No results available on this server")
    return keys[::-1]


@pytest.mark.e2e
@pytest.mark.parametrize("name", COMPONENTS)
def test_gives_the_items_asked_in_order(client, name):
    component = getattr(client, name)
    keys = _some(component)
    assert [item.pk for item in component.find_many(keys)] == keys
    assert [item.pk for item in component.find_many(keys + [MISSING], raise_if_missing=False)] == keys


@pytest.mark.e2e
def test_a_missing_key_raises(client):
    with pytest.raises(err.NotFoundError):
        client.locations.find_many([MISSING])


@pytest.mark.e2e
def test_more_keys_than_a_url_holds(client):
    """500 keys in one request are refused by the server: they must go in batches."""
    keys = _some(client.species)
    found = client.species.find_many(keys + list(range(MISSING, MISSING + 500)), raise_if_missing=False)
    assert [item.pk for item in found] == keys


@pytest.mark.e2e
def test_users_for_an_account_that_is_not_staff(client):
    token = os.getenv("WILDINTEL_PLAIN_ACCESS_TOKEN", "").strip()
    if not token:
        pytest.skip("Set WILDINTEL_PLAIN_ACCESS_TOKEN")
    keys = _some(client.users)
    plain = TrapperClient(base_url=os.environ["WILDINTEL_BASE_URL"].strip(), access_token=token)
    found = plain.users.find_many(keys + [MISSING], raise_if_missing=False)
    assert [user.pk for user in found] == keys
