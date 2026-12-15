"""Fixes of a second review: text coordinates, a BOM, the progress of a failed import, ``export()`` without project,
``annotate`` with an ``AIProvider``, the sequences of a citizen-science project, pagination that leaves keys out,
the TUS server and a token in an error page."""
from __future__ import annotations

import json
from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client import TrapperClient, err
from trapper_client.api_query import APIQuery
from trapper_client.components.tus_uploader import TusUploader
from trapper_client.csv_chunking import split_csv_by_size
from trapper_client.schemas import AIProvider


def _client(routes, version="v2"):
    """``routes``: ``{path: Response, list of Responses or callable}``; ``sent`` collects (method, path, query, body)."""
    sent = []
    queues = {k: list(v) if isinstance(v, list) else v for k, v in routes.items()}

    def handler(request):
        body = json.loads(request.content) if request.content and request.headers.get(
            "content-type", "").startswith("application/json") else None
        sent.append((request.method, request.url.path, dict(request.url.params), body))
        answer = queues.get(request.url.path)
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        return answer or httpx.Response(404, json={"status": 404, "code": "not_found"})

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


# ── to_geodataframe ───────────────────────────────────────────────────────────

def test_coordinates_that_come_as_text_are_numbers():
    pytest.importorskip("geopandas")
    from trapper_client import data
    geo = data.to_geodataframe([{"pk": 1, "longitude": "-6.44", "latitude": "37.05"},
                                {"pk": 2, "longitude": "far", "latitude": "10"},
                                {"pk": 3, "longitude": "400", "latitude": "10"}])
    assert [g is not None and not g.is_empty for g in geo.geometry] == [True, False, False]
    assert (geo.geometry[0].x, geo.geometry[0].y) == (-6.44, 37.05)


# ── csv chunks ────────────────────────────────────────────────────────────────

def test_a_bom_is_not_part_of_the_first_column(tmp_path):
    path = tmp_path / "t.csv"
    path.write_bytes((b"\xef\xbb\xbf\"_id\",name\n" + "".join(f"{n},name-{n}\n" for n in range(30)).encode()))
    chunks = split_csv_by_size(path, max_bytes=80)
    try:
        assert len(chunks) > 1
        for chunk in chunks:
            assert not chunk.read_bytes().startswith(b"\xef\xbb\xbf") and chunk.read_text().startswith("_id,name")
    finally:
        for chunk in chunks:
            chunk.unlink()


# ── the progress of a classification import that failed ───────────────────────

def _import_client():
    client = MagicMock(api_flavor="legacy")
    client.post_multipart.return_value = MagicMock(
        status_code=400, text="no", json=MagicMock(return_value={"data": {"message": "bad", "errors": {"x": 1}}}))
    return client


@pytest.mark.parametrize("split", [False, True])
def test_a_failed_import_that_is_not_raised_does_not_finish_ok(tmp_path, split):
    from trapper_client.components.classifications import ClassificationsComponent
    table = tmp_path / "c.csv"
    table.write_text("_id,name\n" + "".join(f"{n},{'x' * 40}\n" for n in range(40)), encoding="utf-8")
    seen = []
    comp = ClassificationsComponent(_import_client())

    comp.import_classifications(project_id=1, file=table, check_table=False, raise_on_error=False, split=split,
                                chunk_size=600, delay=0, retry_attempts=1,
                                progress_callback=lambda e, d: seen.append((e, dict(d))))

    assert seen[-1][0] == "finish" and seen[-1][1]["ok"] is False
    assert all(d["ok"] is False for e, d in seen if e == "advance")


# ── export() without project on v1 ────────────────────────────────────────────

@pytest.mark.parametrize("name", ["classification_results", "user_classifications", "classifications_map"])
def test_export_asks_for_the_project_before_the_request(name):
    client, sent = _client({}, version="v1")
    component = getattr(client, name, None)
    if component is None:
        pytest.skip(f"no {name}")

    with pytest.raises(ValueError, match="need project"):
        component.export(deployment=5)
    assert sent == []


# ── annotate with an AIProvider ───────────────────────────────────────────────

def test_annotate_takes_an_ai_provider_object():
    answer = {"id": 56, "final_classification": 23, "is_approved_result": False, "dynamic_attrs": [],
              "static_attrs": {}, "resource": {"id": 3, "resource_type": "I", "deployment": 1, "deployment_id": "D1",
                                               "name": "a.jpg", "url": "u", "thumbnail_url": "t",
                                               "mime_type": "image/jpeg", "date_recorded": "2024-03-01T10:00:00+01:00"}}
    client, sent = _client({"/api/v2/classifications/23/ai-annotations/": httpx.Response(201, json=answer)})
    provider = AIProvider(pk=4, name="Model")

    client.ai_classifications.annotate(23, provider, [{"observation_type": "animal", "species": 1, "count": 1}])

    assert sent[0][3]["ai_provider"] == 4


# ── the sequences of a citizen-science project ────────────────────────────────

@pytest.mark.parametrize("sequences", ["12", b"12", None, 12, [None], [12, None]])
def test_of_cs_project_refuses_what_is_not_a_list_of_sequences(sequences):
    client, sent = _client({})

    with pytest.raises(TypeError):
        client.sequences.of_cs_project("lynx", sequences)
    assert sent == []


def test_of_cs_project_refuses_a_string_or_none_in_classifications():
    client, sent = _client({})
    for bad in ("5", [None]):
        with pytest.raises(TypeError):
            client.sequences.of_cs_project("lynx", [1], classifications=bad)
    assert sent == []


def test_of_cs_project_still_takes_a_list():
    client, sent = _client({"/api/v2/cs/projects/lynx/sequences/": httpx.Response(200, json=[])})

    assert client.sequences.of_cs_project("lynx", [12, "15"], classifications=[3]) == []
    assert sent[0][2] == {"id": "12,15", "classifications": "3"}


# ── pagination that leaves a key out ──────────────────────────────────────────

def test_a_read_by_after_ends_when_the_last_answer_has_no_next_after():
    client, sent = _client({"/api/v2/locations/": [
        httpx.Response(200, json={"results": [{"id": 1}], "pagination": {"page_size": 1, "next_after": 1}}),
        httpx.Response(200, json={"results": [{"id": 2}], "pagination": {"page_size": 1}}),
    ]})

    result = client.get_all("api/v2/locations/", query={"page_size": 1})

    assert [row["id"] for row in result["results"]] == [1, 2]
    assert len(sent) == 2  # it did not ask for the same cursor again


def test_a_null_page_is_the_first_one():
    client, _ = _client({"/api/v2/locations/": httpx.Response(
        200, json={"results": [{"id": 1}], "pagination": {"page": None, "pages": 1, "page_size": 50, "count": 1}})})

    result = client.get_all("api/v2/locations/")

    assert len(result["results"]) == 1


# ── TUS: the server with or without a trailing slash ──────────────────────────

def test_the_tus_state_resumes_with_or_without_a_trailing_slash(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"a" * 10)
    url = "https://host/uploader/tus/abc"
    TusUploader(client=MagicMock(base_url="https://host"))._save_state(path, "r", 10, url)

    assert TusUploader(client=MagicMock(base_url="https://host/"))._load_state(path, "r", 10) == url


# ── a non-JSON error answer with a token ──────────────────────────────────────

def test_the_text_of_an_error_page_does_not_carry_a_token():
    page = httpx.Response(500, text="<html><head><title>Oops ?rt=s3cr3t-token</title></head></html>",
                          headers={"content-type": "text/html"})
    client, _ = _client({"/api/v2/x/": page})

    with pytest.raises(err.ServerError) as caught:
        client.make_request("api/v2/x/", method="GET")
    assert "s3cr3t-token" not in str(caught.value)
