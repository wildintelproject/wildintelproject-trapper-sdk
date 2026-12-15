"""
End-to-end tests of ``classification_results.export_annotations()`` (v2). They only read: a project of
``WILDINTEL_CLASSIFICATION_PROJECT_PK`` that has classifications is enough, and AI results for the predictions.
"""
from __future__ import annotations

import csv
import json
import os

import pytest

from trapper_client import TrapperClient


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


@pytest.fixture(scope="module")
def client() -> TrapperClient:
    if not (_env("WILDINTEL_BASE_URL") and _env("WILDINTEL_ACCESS_TOKEN")):
        pytest.skip("Missing WILDINTEL_BASE_URL / WILDINTEL_ACCESS_TOKEN")
    client = TrapperClient(base_url=_env("WILDINTEL_BASE_URL"), access_token=_env("WILDINTEL_ACCESS_TOKEN"))
    if client.api_flavor != "ninja":
        pytest.skip("export_annotations is of the new API (v2)")
    return client


@pytest.fixture(scope="module")
def project() -> int:
    if not _env("WILDINTEL_CLASSIFICATION_PROJECT_PK"):
        pytest.skip("Set WILDINTEL_CLASSIFICATION_PROJECT_PK")
    return int(_env("WILDINTEL_CLASSIFICATION_PROJECT_PK"))


@pytest.mark.e2e
def test_jsonl_has_one_record_per_classification_with_the_resource_and_the_predictions(client, project, tmp_path):
    total = sum(1 for _ in client.classification_results.where(project=project))
    if not total:
        pytest.skip("The project has no classifications")

    done = client.classification_results.export_annotations(
        project, tmp_path / "a.jsonl", include_resource=True, include_predictions=True)

    records = [json.loads(line) for line in (tmp_path / "a.jsonl").read_text(encoding="utf-8").splitlines()]
    assert done.classifications == total == len(records)
    first = records[0]
    assert isinstance(first["resource"], dict) and first["resource"]["name"] and "observations" in first
    assert isinstance(first["predictions"], list)


@pytest.mark.e2e
def test_csv_has_a_row_per_observation_and_the_same_classifications(client, project, tmp_path):
    expected = sum(max(len(c.dynamic_attrs or []), 1) for c in client.classification_results.where(project=project))
    if not expected:
        pytest.skip("The project has no classifications")

    done = client.classification_results.export_annotations(project, tmp_path / "a.csv", include_resource=True)

    with open(tmp_path / "a.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == expected == done.rows
    assert {"classification", "resource_name", "species", "observation"} <= set(rows[0])
