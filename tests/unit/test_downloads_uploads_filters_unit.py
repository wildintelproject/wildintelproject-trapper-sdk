"""Filters of the scoped lists, the HTTP uploader, downloads, and the rows read from a file."""
from __future__ import annotations

import asyncio
import warnings
import zipfile

import httpx
import pytest

from trapper_client import err, schemas
from trapper_client.components.http_uploader import HTTPUploader, HTTPUploaderError, _UploadState
from trapper_client.trapper_client import TrapperClient

BASE = "https://trapper.test"


def _client(handler, version="v1", **auth):
    client = TrapperClient(base_url=BASE, trapper_version=version, **(auth or {"access_token": "t"}))
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    if version == "v2":
        client._detected_flavor = "ninja"
    return client


def _page(rows):
    return httpx.Response(200, json={"pagination": {"page": 1, "pages": 1}, "results": rows})


def _recording(seen):
    def handler(request):
        seen.append(request)
        if "deployments" in request.url.path:
            return _page([{"id": 5, "pk": 5}, {"id": 6, "pk": 6}])
        return _page([])
    return handler


# ── resources of a collection or a location (new API) ─────────────────────────

@pytest.mark.parametrize("given, sent", [(None, ["5", "6"]), (6, ["6"]), ([6, 99], ["6"]), (99, ["0"])])
@pytest.mark.parametrize("as_query", [True, False])
def test_deployments_given_narrow_the_location(given, sent, as_query):
    seen = []
    kwargs = {} if given is None else ({"query": {"deployments": given}} if as_query else {"deployments": given})
    list(_client(_recording(seen), "v2").resources.where_by_location(1, validate=False, **kwargs))
    assert seen[-1].url.params.get_list("deployments") == sent


def test_another_collection_cannot_replace_the_collection():
    client = _client(_recording([]), "v2")
    with pytest.raises(ValueError, match="collections"):
        client.resources.where_by_collection(1, collections=99)


def test_where_by_location_asks_nothing_until_iterated():
    seen = []
    query = _client(_recording(seen), "v2").resources.where_by_location(1, validate=False)
    assert seen == []
    assert list(query) == [] and len(seen) == 2


def test_a_resource_without_deployment_is_not_at_any_location():
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200, json={"id": 9, "pk": 9, "deployment": None})

    with pytest.raises(err.NotFoundError):
        _client(handler, "v2").resources.find_by_location(1, 9, validate=False)
    assert len(seen) == 1


# ── HTTP uploader ─────────────────────────────────────────────────────────────

def _http(handler):
    return httpx.AsyncClient(base_url=BASE + "/", transport=httpx.MockTransport(handler))


def test_the_uploader_login_needs_a_user_and_a_password():
    async def run():
        async with _http(lambda r: pytest.fail("no request expected")) as http:
            await HTTPUploader(_client(_recording([])))._login(http)

    with pytest.raises(HTTPUploaderError, match="user_name"):
        asyncio.run(run())


@pytest.mark.parametrize("status, attempts", [(403, 1), (404, 1), (500, 3)])
def test_a_chunk_is_retried_on_server_errors_only(status, attempts, tmp_path, monkeypatch):
    async def no_wait(_seconds):
        return None

    monkeypatch.setattr("asyncio.sleep", no_wait)
    (tmp_path / "f").write_bytes(b"x" * 10)
    calls = []

    async def run():
        async with _http(lambda r: calls.append(1) or httpx.Response(status)) as http:
            await HTTPUploader(_client(_recording([])))._upload_chunk(http, str(tmp_path / "f"), "r", 0, 0, 10, "h")

    with pytest.raises(HTTPUploaderError):
        asyncio.run(run())
    assert len(calls) == attempts


@pytest.mark.parametrize("content", ["", '{"file": "x"', "[]"])
def test_unreadable_upload_state_is_computed_again(content, tmp_path):
    (tmp_path / "f").write_bytes(b"x" * 10)
    (tmp_path / "m.json").write_text(content)
    state = _UploadState(path=str(tmp_path / "m.json"))
    uploader = HTTPUploader(_client(_recording([])))
    file_hash, chunks = asyncio.run(uploader._load_or_create_metadata(state, tmp_path / "f", "r", 10))
    assert file_hash and len(chunks) == 1


# ── downloads ─────────────────────────────────────────────────────────────────

def _bytes(request):
    return httpx.Response(200, content=b"data")


def test_a_path_ending_in_a_slash_is_a_directory(tmp_path):
    component = _client(_bytes).classification_package
    saved = component.download_package({"data": {"package": f"{BASE}/p/pack.zip"}}, f"{tmp_path}/downloads/")
    assert saved == tmp_path / "downloads" / "pack.zip"  # and not pack.zip.zip


def test_a_relative_url_is_one_of_the_server(tmp_path):
    seen = []
    client = _client(lambda r: seen.append(str(r.url)) or _bytes(r))
    client.classification_media.download_media_file("/storage/media/1/?rt=x", tmp_path / "m")
    assert seen == [f"{BASE}/storage/media/1/?rt=x"]


def test_an_empty_answer_of_a_missing_proxy_is_not_a_file(tmp_path):
    client = _client(lambda r: httpx.Response(200, headers={"x-accel-redirect": "/p", "content-length": "0"}))
    with pytest.raises(err.APIError, match="proxy"):
        client.classification_media.download_media_file(f"{BASE}/m", tmp_path / "m")
    assert not (tmp_path / "m").exists()


def test_the_zip_has_the_files_that_were_already_there(tmp_path):
    media = _client(_bytes).classification_media
    (tmp_path / "media_1").write_bytes(b"old")
    rows = [(1, f"{BASE}/1"), (2, f"{BASE}/2"), (2, f"{BASE}/2")]
    result = media._download_media_files(rows, tmp_path, parallel=True, compress=True,
                                         archive_file=tmp_path / "a.zip", skip_existing=True)
    assert sorted(zipfile.ZipFile(tmp_path / "a.zip").namelist()) == ["media_1", "media_2"]
    assert result.downloaded == [tmp_path / "media_2"] and not result.failed


# ── packages ──────────────────────────────────────────────────────────────────

def _package(seen):
    def handler(request):
        seen.append(request)
        if "api" in request.url.path:
            return httpx.Response(200, json={"data": {"message": "m", "errors": None, "package": f"{BASE}/p/a.zip"}})
        return _bytes(request)
    return handler


def test_an_unvalidated_package_response_can_be_downloaded(tmp_path):
    component = _client(_package([])).classification_package
    response = component.get_project_package(1, validate=False)
    assert component.download_package(response, tmp_path / "o.zip").read_bytes() == b"data"


def test_retry_settings_are_not_sent_as_filters(tmp_path):
    seen = []
    _client(_package(seen)).classification_package.download_project_package(1, tmp_path / "o.zip", retry_attempts=1)
    assert "retry_attempts" not in seen[0].url.params


# ── lookups, filters and pages ────────────────────────────────────────────────

def test_find_checks_the_object_against_the_schema_it_reads():
    client = _client(lambda r: _page([{"pk": 1}]))
    obj = schemas.Deployment.model_construct(pk=1)
    assert client.locations.find(obj, overwrite_schema=schemas.Deployment, validate=False)


def test_a_collection_that_is_not_in_the_project_is_not_a_link_pk():
    client = _client(lambda r: _page([]))
    with pytest.raises(err.NotFoundError, match="7"):
        client.classification_media.get_collection_media(1, 7)


def test_an_unknown_filter_is_warned_about_once():
    client = _client(_recording([]))
    client.classification_media._resolve_collection_id = lambda project_id, collection_id: collection_id
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        client.classification_media.get_collection_media(1, 2, nonsense=1, validate=False)
    assert len(caught) == 1


def _csv(seen):
    return lambda r: seen.append(r) or httpx.Response(200, text="mediaID,filePath\n1,u\n", headers={"content-type": "text/csv"})


def test_raw_media_export_saves_the_file_and_is_not_a_filter(tmp_path):
    seen = []
    _client(_csv(seen), "v2").classification_media.export_project_media(1, file=tmp_path / "a.csv", raw=True)
    assert "raw" not in seen[-1].url.params and (tmp_path / "a.csv").read_text().startswith("mediaID,filePath")


@pytest.mark.parametrize("component", ["classification_results", "classification_results_agg"])
def test_raw_exports_of_the_new_api_take_no_page_size(component, tmp_path):
    seen = []
    method = "export_project_results" if component == "classification_results" else "export_project_results_agg"
    getattr(getattr(_client(_csv(seen), "v2"), component), method)(1, file=tmp_path / "a.csv", raw=True, page_size=5)
    assert "page_size" not in seen[-1].url.params


@pytest.mark.parametrize("kwargs", [{"page": 0}, {"page_size": 0}])
@pytest.mark.parametrize("call", ["media", "results"])
def test_pages_start_at_one(kwargs, call):
    client = _client(_csv([]), "v2")
    method = client.classification_media.get_project_media if call == "media" else client.classification_results.get_project_results
    with pytest.raises(ValueError, match="page"):
        method(1, validate=False, **kwargs)


def test_a_null_page_count_is_one_page():
    client = _client(lambda r: httpx.Response(200, json={"pagination": {"pages": None}, "results": [{"pk": 1}]}))
    assert len(client.classification_media.get_all(overwrite_endpoint="x", validate=False).results) == 1
    assert len(client.get_all_pages("x")["results"]) == 1
    assert len(list(client.classification_media.where(overwrite_endpoint="x", validate=False))) == 1


def test_add_collections_takes_the_objects():
    client = _client(_recording([]))
    component = client.classification_projects
    link = schemas.ClassificationProjectCollection.model_construct(pk=8, collection_pk=3)
    component.where_project_collections = lambda **kw: [link]
    assert component.add_collections(1, [schemas.Collection.model_construct(pk=3)]) == [link]


def test_import_classifications_takes_the_project_object():
    from trapper_client.components.classifications import ClassificationsComponent

    assert "project_id" in ClassificationsComponent.import_classifications.__pk_types__
