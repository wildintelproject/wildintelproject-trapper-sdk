"""AI provenance, AI runs, value warnings and downloads with the API credentials. No server needed."""
from __future__ import annotations

import json

import httpx
import pytest

from trapper_client import TrapperClient, err

RESOURCE = {"id": 3, "resource_type": "I", "name": "a.jpg", "url": "/storage/resource/media/3/pfile/",
            "original_url": "/storage/resource/media/3/file/", "thumbnail_url": "t", "mime_type": "image/jpeg"}
SPECIES = {"id": 17506, "latin_name": "Oryctolagus cuniculus", "english_name": "European Rabbit", "taxon_rank": "species"}
RUN_ID = "e8e7ea83-7377-433b-966a-38be4992bcb6"
PREDICTION = {"observation": 28, "attribute_type": "species", "label": "", "value": "Oryctolagus cuniculus",
              "species": SPECIES, "confidence": 0.93, "tier": "direct", "is_winner": True, "stage_order": 0,
              "ai_provider": 1, "ai_run": RUN_ID, "candidates": [{"label": "4", "value": None, "species": None,
                                                                  "confidence": 0.1}]}
OBSERVATION = {"id": 28, "observation_type": "animal", "species": SPECIES, "count": 1, "attrs": {"collar": "yes"},
               "derived_from": 7, "ai_run": RUN_ID, "ai_provider": 1, "predictions": [PREDICTION]}
SOURCE = {"id": 54, "classification_type": "AI", "project": 1, "owner": 1, "owner_name": "x"}
USER_ROW = {"id": 57, "owner": 5, "final_classification": 23, "resource": RESOURCE, "static_attrs": {},
            "dynamic_attrs": [OBSERVATION], "source_classification": SOURCE, "confirms_source": False,
            "frames_url": "/api/v2/files/classifications/57/frames/"}
RUN = {"id": RUN_ID, "name": "Imported results", "kind": "imported", "status": "done", "project": 1,
       "created_at": "2026-12-08T22:58:00Z", "media_total": 2, "error": "",
       "stages": [{"order": 0, "kind": "detection", "ai_provider": 1}]}


def _client(handler, version="v2"):
    sent = []

    def record(request):
        sent.append(request)
        return handler(request)

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(record))
    return client, sent


def _answers(body, status=200):
    return lambda request: httpx.Response(status, json=body)


def test_an_annotation_reads_its_provenance_and_passes_on_the_warnings():
    warning = {"field": "dynamic.0.species", "message": "Not on the classificator."}
    client, _ = _client(_answers({**USER_ROW, "warnings": [warning]}, 201))

    with pytest.warns(err.AnnotationValueWarning, match=r"dynamic\.0\.species") as warned:
        saved = client.classification_results.annotate(23, [{"observation_type": "animal", "species": 1}])

    assert warned[0].filename == __file__
    observation = saved.dynamic_attrs[0]
    assert (observation.pk, observation.derived_from, observation.attrs) == (28, 7, {"collar": "yes"})
    assert observation.predictions[0].species.pk == 17506
    assert saved.source_classification.pk == 54
    assert saved.resource.url_original == "/storage/resource/media/3/file/"


def test_a_set_keeps_the_warnings():
    warning = {"field": "dynamic.0.species", "message": "Not on the classificator."}
    client, _ = _client(_answers({"warnings": [warning], "skipped": []}, 201))

    with pytest.warns(err.AnnotationValueWarning):
        result = client.classification_results.annotate_many(1, [15], {"observation_type": "animal", "species": 1})

    assert result.warnings[0].field == "dynamic.0.species"


def test_predictions_of_a_classification():
    answer = {"classification": 54, "dynamic_attrs": [{"id": 28, "predictions": [PREDICTION]}]}
    client, sent = _client(_answers(answer))

    result = client.classification_results.predictions(54)

    assert sent[0].url.path == "/api/v2/classifications/54/predictions/"
    assert result.dynamic_attrs[0].pk == 28
    assert result.dynamic_attrs[0].predictions[0].candidates[0].label == "4"


def test_ai_runs_list_find_and_snapshot():
    def handler(request):
        if request.url.path.endswith("/snapshot/"):
            return httpx.Response(200, json={"name": "Imported results"})
        if request.url.path.rstrip("/").endswith(RUN_ID):
            return httpx.Response(200, json=RUN)
        return httpx.Response(200, json={"pagination": {"page": 1, "page_size": 50, "pages": 1, "count": 1},
                                         "results": [RUN]})

    client, sent = _client(handler)

    run = next(iter(client.ai_runs.where(project=1)))
    assert run.pk == RUN_ID and run.stages[0].ai_provider == 1
    assert "sort_by" not in sent[0].url.params
    assert client.ai_runs.find(run).pk == RUN_ID
    assert client.ai_runs.snapshot(run) == {"name": "Imported results"}
    assert sent[-1].url.path == f"/api/v2/ai-runs/{RUN_ID}/snapshot/"


@pytest.mark.parametrize("call", [
    lambda c: list(c.ai_runs.where()),
    lambda c: c.ai_runs.snapshot(RUN_ID),
    lambda c: c.classification_results.predictions(54),
    lambda c: c.classification_results.download_frames(None, "x"),
])
def test_v1_has_none_of_them(call):
    client, sent = _client(_answers({}), version="v1")

    with pytest.raises(err.UnsupportedVersionError):
        call(client)
    assert sent == []


def test_the_new_api_serves_the_files_to_the_token(tmp_path):
    client, sent = _client(lambda r: httpx.Response(200, content=b"JPEG", headers={"content-type": "image/jpeg"}))

    path = client.resources.download(3, tmp_path / "a.jpg")

    assert path.read_bytes() == b"JPEG"
    assert sent[0].url.path == "/storage/resource/media/3/file/"
    assert sent[0].headers["authorization"] == "Token SECRET"


def test_frames_are_saved_as_they_come(tmp_path):
    client, sent = _client(lambda r: httpx.Response(200, content=b"zstd", headers={"content-type": "application/x-msgpack+zstd"}))
    record = client.user_classifications._to_model({**USER_ROW, "pk": 57, "resource": {**RESOURCE, "pk": 3},
                                                    "dynamic_attrs": [], "source_classification": None}, True)

    path = client.classification_results.download_frames(record, tmp_path / "f" / "57.msgpack.zst")

    assert path.read_bytes() == b"zstd"
    assert sent[0].url.path == "/api/v2/files/classifications/57/frames/"
    with pytest.raises(ValueError, match="no frames"):
        client.classification_results.download_frames(record.model_copy(update={"frames_url": None}), path)
