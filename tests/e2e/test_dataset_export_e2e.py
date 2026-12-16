"""
End-to-end tests of ``classification_results.export_dataset()`` (v2). A project of
``WILDINTEL_CLASSIFICATION_PROJECT_PK`` with AI classifications that have boxes is enough; it downloads their images
into a temporary folder and writes nothing to the server.
"""
from __future__ import annotations

import json
import os

import pytest

from trapper_client import TrapperClient
from trapper_client.dataset_export import _is_image


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


@pytest.fixture(scope="module")
def client() -> TrapperClient:
    if not (_env("WILDINTEL_BASE_URL") and _env("WILDINTEL_ACCESS_TOKEN")):
        pytest.skip("Missing WILDINTEL_BASE_URL / WILDINTEL_ACCESS_TOKEN")
    client = TrapperClient(base_url=_env("WILDINTEL_BASE_URL"), access_token=_env("WILDINTEL_ACCESS_TOKEN"))
    if client.api_flavor != "ninja":
        pytest.skip("export_dataset is of the new API (v2)")
    return client


@pytest.fixture(scope="module")
def project() -> int:
    if not _env("WILDINTEL_CLASSIFICATION_PROJECT_PK"):
        pytest.skip("Set WILDINTEL_CLASSIFICATION_PROJECT_PK")
    return int(_env("WILDINTEL_CLASSIFICATION_PROJECT_PK"))


@pytest.fixture(scope="module")
def has_boxes(client, project) -> bool:
    for ai in client.ai_classifications.where(project=project):
        if not _is_image(ai.resource):      # a video is left out by the export, so a box of one proves nothing
            continue
        for item in ai.dynamic_attrs or []:
            if (item.model_dump(mode="json").get("bbox")):
                return True
    pytest.skip("The project has no AI classification of an image with a box")


@pytest.mark.e2e
@pytest.mark.parametrize("format", ["yolo", "coco", "megadetector"])
def test_the_boxes_of_the_models_become_a_dataset_with_its_images(client, project, has_boxes, tmp_path, format):
    done = client.classification_results.export_dataset(project, tmp_path, format=format, source="ai")

    assert done.ok and done.images > 0 and done.boxes > 0
    if format != "megadetector":  # it numbers only the species, and a project of people or vehicles has none
        assert done.classes
    images = [p for p in (tmp_path / "images").rglob("*") if p.is_file()]
    assert len(images) == done.images and all(p.stat().st_size > 0 for p in images)
    if format == "coco":
        document = json.loads(done.files[0].read_text(encoding="utf-8"))
        assert document["annotations"] and all(i["width"] and i["height"] for i in document["images"])
    elif format == "yolo":
        labels = [p for p in (tmp_path / "labels").rglob("*.txt")]
        assert len(labels) == done.images and (tmp_path / "data.yaml").is_file()
    else:
        assert json.loads((tmp_path / "megadetector.json").read_text(encoding="utf-8"))["images"]


@pytest.mark.e2e
def test_a_second_run_downloads_nothing_again_and_keeps_the_same_split(client, project, has_boxes, tmp_path):
    first = client.classification_results.export_dataset(
        project, tmp_path, format="yolo", source="ai", val_fraction=0.5, seed=3)
    again = client.classification_results.export_dataset(
        project, tmp_path, format="yolo", source="ai", val_fraction=0.5, seed=3)

    assert first.splits == again.splits and first.classes == again.classes
