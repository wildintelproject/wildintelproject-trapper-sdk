"""End-to-end test of ``client.status()`` against a real Trapper server (v1 or v2).

Requires WILDINTEL_BASE_URL and WILDINTEL_ACCESS_TOKEN (or user and password), WILDINTEL_SMOKE_ENABLED=1.
"""
from __future__ import annotations

import pytest

from trapper_client import TrapperClient
from trapper_client.status import AVAILABLE, LIST_FEATURES, UNAVAILABLE


@pytest.mark.e2e
def test_the_status_of_a_real_server(real_session_client: TrapperClient):
    status = real_session_client.status()

    assert status.reachable and status.ok and status.authenticated is True
    assert status.version == real_session_client.server_version
    assert status.flavor == real_session_client.api_flavor
    assert set(status.features) >= set(LIST_FEATURES)
    assert status.available("locations", "deployments", "classification_projects")
    v2_only = [status.features[n].state for n in ("tasks", "ai_runs", "ai_providers")]
    assert v2_only == ([AVAILABLE] * 3 if status.version == "v2" else [UNAVAILABLE] * 3)


@pytest.mark.e2e
def test_a_wrong_token_is_a_report_not_an_error(real_session_client: TrapperClient):
    client = TrapperClient(base_url=real_session_client.base_url, access_token="not-a-token",
                           trapper_version=real_session_client.server_version,
                           verify_ssl=real_session_client.verify_ssl)

    status = client.status(["locations"])

    assert status.reachable and status.authenticated is False and not status.ok
