"""The paths of ``ai_classifications`` that the component tests did not reach: the new API's export and ``annotate``.

No server needed: a real client on a mocked transport.
"""
from __future__ import annotations

import json

import httpx
import pytest

from trapper_client import TrapperClient, err

OBSERVATIONS = "/api/v2/ai-classifications/export/observations/"
CSV = (
    "observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,"
    "scientificName,count,classifiedBy,classificationProbability\n"
    "1,d1,10,e1,2026-01-01T10:00:00+0000,2026-01-01T10:00:00+0000,media,animal,Vulpes vulpes,2,Model A,0.9\n"
    "2,d1,11,e2,2026-01-01T11:00:00+0000,2026-01-01T11:00:00+0000,media,animal,,,Model A,\n"
)
ANSWER = {"id": 56, "final_classification": 23, "is_approved_result": False, "dynamic_attrs": [], "static_attrs": {},
          "resource": {"id": 3, "resource_type": "I", "deployment": 1, "deployment_id": "D1", "name": "a.jpg",
                       "url": "u", "thumbnail_url": "t", "mime_type": "image/jpeg",
                       "date_recorded": "2024-03-01T10:00:00+01:00"}}
FOX = {"observation_type": "animal", "species": 8650, "count": 2}


def _client(routes, version="v2"):
    """``routes``: ``{path: httpx.Response}``; ``sent`` collects (method, path, query, body)."""
    sent = []

    def handler(request):
        body = json.loads(request.content) if request.content else None
        sent.append((request.method, request.url.path, dict(request.url.params), body))
        return routes.get(request.url.path) or httpx.Response(404, json={"status": 404, "code": "not_found"})

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


def _csv_response(text=CSV):
    return httpx.Response(200, text=text, headers={"content-type": "text/csv"})


# ── export on the new API ─────────────────────────────────────────────────────

def test_the_new_api_export_reads_the_csv_into_rows():
    client, sent = _client({OBSERVATIONS: _csv_response()})

    rows = client.ai_classifications.export(7)

    assert len(rows) == 2
    assert rows[0].scientificName == "Vulpes vulpes"
    assert sent[0][1] == OBSERVATIONS
    assert sent[0][2]["project"] == "7" and sent[0][2]["file_type"] == "csv"
    assert "page" not in sent[0][2] and "page_size" not in sent[0][2]


@pytest.mark.parametrize("camtrapdp, wanted", [(True, "camtrapdp"), ("True", "camtrapdp"), (False, "trapper"),
                                               ("false", "trapper")])
def test_camtrapdp_is_the_format_of_the_new_api(camtrapdp, wanted):
    client, sent = _client({OBSERVATIONS: _csv_response()})

    client.ai_classifications.export(7, camtrapdp=camtrapdp)

    assert sent[0][2]["format"] == wanted and "camtrapdp" not in sent[0][2]


def test_the_new_api_export_writes_a_validated_csv(tmp_path):
    client, _ = _client({OBSERVATIONS: _csv_response()})
    target = tmp_path / "ai.csv"

    result = client.ai_classifications.export(7, file=target)

    assert result == target
    lines = target.read_text().splitlines()
    assert len(lines) == 3 and "Vulpes vulpes" in lines[1]


def test_validate_false_saves_the_csv_as_it_comes(tmp_path):
    client, _ = _client({OBSERVATIONS: _csv_response()})
    target = tmp_path / "ai.csv"

    assert client.ai_classifications.export(7, file=target, validate=False) == target
    assert target.read_text() == CSV


def test_raw_needs_a_file_and_saves_the_csv_untouched(tmp_path):
    client, _ = _client({OBSERVATIONS: _csv_response()})

    with pytest.raises(ValueError, match="give a file"):
        client.ai_classifications.export(7, raw=True)

    target = tmp_path / "raw.csv"
    assert client.ai_classifications.export(7, raw=True, file=target) == target
    assert target.read_text() == CSV


def test_a_project_without_ai_results_is_an_empty_list_or_file(tmp_path):
    empty = httpx.Response(400, json={"status": 400, "code": "bad_request", "title": "Bad Request",
                                      "detail": "Empty queryset: no AI classification matches"})
    client, _ = _client({OBSERVATIONS: empty})

    assert client.ai_classifications.export(7) == []


# ── export on v1: validate=False ──────────────────────────────────────────────

V1_TABLE = "/media_classification/api/ai-classifications/results/7/"


def test_v1_validate_false_saves_the_csv(tmp_path):
    client, sent = _client({V1_TABLE: _csv_response()}, version="v1")
    target = tmp_path / "v1.csv"

    assert client.ai_classifications.export(7, file=target, validate=False) == target
    assert target.read_text() == CSV and sent[0][1] == V1_TABLE


def test_v1_validate_false_with_no_rows_writes_an_empty_file(tmp_path):
    empty = httpx.Response(400, json={"detail": "Empty queryset: nothing to export"})
    client, _ = _client({V1_TABLE: empty}, version="v1")
    target = tmp_path / "empty.csv"

    assert client.ai_classifications.export(7, file=target, validate=False) == target
    assert target.read_text() == ""


def test_v1_validate_false_passes_on_any_other_error(tmp_path):
    client, _ = _client({V1_TABLE: httpx.Response(500, json={"detail": "boom"})}, version="v1")

    with pytest.raises(err.APIError):
        client.ai_classifications.export(7, file=tmp_path / "x.csv", validate=False)


# ── annotate ──────────────────────────────────────────────────────────────────

ANNOTATIONS = "/api/v2/classifications/23/ai-annotations/"


def test_annotate_sends_only_what_was_given():
    client, sent = _client({ANNOTATIONS: httpx.Response(201, json=ANSWER)})

    client.ai_classifications.annotate(23, 1, [FOX])

    assert sent[0][3] == {"ai_provider": 1, "dynamic": [FOX]}


def test_annotate_sends_the_static_values_and_is_setup():
    client, sent = _client({ANNOTATIONS: httpx.Response(201, json=ANSWER)})

    client.ai_classifications.annotate(23, 1, [FOX], is_setup=False, static_attributes={"weather": "rain"})

    assert sent[0][3]["static"] == {"weather": "rain", "is_setup": False}
    assert "overwrite" not in sent[0][3]


def test_is_setup_alone_is_a_static_value_and_does_not_change_the_callers_dict():
    client, sent = _client({ANNOTATIONS: httpx.Response(201, json=ANSWER)})
    static = {"weather": "rain"}

    client.ai_classifications.annotate(23, 1, [FOX], is_setup=True, static_attributes=static)
    client.ai_classifications.annotate(23, 1, [FOX], is_setup=True)

    assert static == {"weather": "rain"}
    assert sent[1][3]["static"] == {"is_setup": True}


def test_a_conflict_is_raised_when_the_model_has_a_result_already():
    conflict = httpx.Response(409, json={"status": 409, "code": "conflict", "title": "Conflict",
                                         "detail": "The resource has a result of this model."})
    client, _ = _client({ANNOTATIONS: conflict})

    with pytest.raises(err.ConflictError):
        client.ai_classifications.annotate(23, 1, [FOX])


def test_annotate_is_not_on_v1():
    client, sent = _client({}, version="v1")

    with pytest.raises(err.UnsupportedVersionError):
        client.ai_classifications.annotate(23, 1, [FOX])
    assert sent == []
