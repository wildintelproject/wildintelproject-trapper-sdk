"""End-to-end test of ``preview_import()`` against a real Trapper server (v1 or v2). It reads and writes nothing.

Requires WILDINTEL_BASE_URL and WILDINTEL_ACCESS_TOKEN (or user and password), WILDINTEL_SMOKE_ENABLED=1, and
WILDINTEL_RPROJECT_PK (the research project of the test data).
"""
from __future__ import annotations

import os

import pytest

from trapper_client import TrapperClient


@pytest.fixture(scope="module")
def project() -> int:
    value = os.getenv("WILDINTEL_RPROJECT_PK", "").strip()
    if not value.isdigit():
        pytest.skip("Missing WILDINTEL_RPROJECT_PK")
    return int(value)


@pytest.mark.e2e
def test_the_preview_of_locations_tells_the_new_from_the_existing(real_session_client: TrapperClient, project, tmp_path):
    client = real_session_client
    existing = next(iter(client.locations.where(research_project=project)), None)
    if existing is None:
        pytest.skip("The research project has no locations")
    table = tmp_path / "locations.csv"
    table.write_text(f"locationID,longitude,latitude\n{existing.location_id},-6.4,37.0\nzz-preview-e2e,-6.5,37.1\n")

    preview = client.locations.preview_import(table, project)

    assert [p.action for p in preview.plans] == ["refused", "blocked"] and not preview.ok
    assert preview.report.errors[0].code == "already_exists"
    assert preview.report.errors[0].row == 2


@pytest.mark.e2e
def test_the_preview_of_deployments_tells_the_new_from_the_existing(real_session_client: TrapperClient, project, tmp_path):
    client = real_session_client
    deployment = next(iter(client.deployments.where(research_project=project)), None)
    if deployment is None or not deployment.location_id:
        pytest.skip("The research project has no deployments")
    table = tmp_path / "deployments.csv"
    table.write_text("deploymentID,locationID,deploymentStart\n"
                     f"{deployment.deployment_id},{deployment.location_id},2026-01-01T00:00:00\n"
                     f"zz-preview-e2e,{deployment.location_id},2026-06-01T00:00:00\n")

    preview = client.deployments.preview_import(table, "Europe/Madrid", project)

    assert preview.plans[0].action == "refused" and preview.report.errors[0].code == "already_exists"
    assert preview.plans[1].key == "zz-preview-e2e"
