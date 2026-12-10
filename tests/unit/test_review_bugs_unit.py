"""The bugs of the review: #186 to #190 and #192 to #194."""
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated
from unittest.mock import MagicMock

import pytest

from trapper_client.api_client_base import APIClientBase
from trapper_client.components.classification_media import ClassificationMediaComponent
from trapper_client.components.classifications import ClassificationResultsComponent
from trapper_client.components.locations import LocationsComponent
from trapper_client.schemas import ClassifiedResource, Location


def _client(flavor):
    client = MagicMock()
    client.api_flavor = flavor
    client.server_version = "v1" if flavor == "legacy" else "v2"
    return client


@pytest.mark.parametrize("component, method, args", [
    (ClassificationMediaComponent, "where_project_media", (1,)),
    (ClassificationMediaComponent, "where_collection_media", (1, 2)),
    (ClassificationResultsComponent, "where_project_results", (1,)),
])
@pytest.mark.parametrize("flavor", ["legacy", "ninja"])
def test_filter_fn_stays_on_the_client(component, method, args, flavor):
    built = component(_client(flavor))
    built._resolve_collection_pk = MagicMock(return_value=2)
    condition = lambda row: False  # noqa: E731
    query = getattr(built, method)(*args, filter_fn=condition, validate=False)
    assert query.filter_fn is condition
    assert "filter_fn" not in (getattr(query, "query", None) or {})


def _download_client(kind, status=200):
    client = _client("legacy")
    response = MagicMock(status_code=status, headers={"content-type": kind})
    response.iter_bytes.return_value = [b"abc"]

    @contextmanager
    def stream(method, url):
        yield response

    client._client.stream = stream
    client._select_file = lambda file: Path(file)
    return client


@pytest.mark.parametrize("kind, suffix", [("image/jpeg", ".jpg"), ("video/mp4; x=1", ".mp4"), ("nothing/known", "")])
def test_a_temporary_download_takes_the_extension_of_its_type(kind, suffix):
    path = ClassificationMediaComponent(_download_client(kind)).download_media_file("http://x/file/")
    try:
        assert (path.suffix, path.read_bytes()) == (suffix, b"abc")
    finally:
        path.unlink()


def test_a_failed_temporary_download_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    with pytest.raises(Exception):
        ClassificationMediaComponent(_download_client("image/jpeg", 404)).download_media_file("http://x/file/")
    assert list(tmp_path.iterdir()) == []


def test_the_path_of_the_zip_is_given(tmp_path):
    component = ClassificationMediaComponent(_download_client("image/jpeg"))
    done = component._download_media_files([(1, "http://x/1/")], tmp_path, compress=True)
    try:
        assert done.archive.suffix == ".zip" and done.archive.exists()
    finally:
        done.archive.unlink()
    assert component._download_media_files([(1, "http://x/1/")], tmp_path).archive is None


def test_find_with_an_object_and_a_schema_that_is_not_a_class():
    client = _client("legacy")
    client.get_one.return_value = {"pk": 4}
    client.get.return_value = {"pk": 4}
    location = Location.model_construct(pk=4)
    LocationsComponent(client).find(location, overwrite_schema=Annotated[Location, "x"], validate=False)
    asked = client.get_one.call_args or client.get.call_args
    assert "4" in str(asked) and "Location(" not in str(asked)


def test_pages_whose_key_becomes_a_list_later():
    client = MagicMock()
    client.get.return_value = {"results": [1], "extra": None, "pagination": {"page": 1, "pages": 2}}
    client._first_of_all.return_value = client.get.return_value
    client._next_pages.return_value = iter([{"results": [2], "extra": [3], "pagination": {"page": 2, "pages": 2}}])
    data = APIClientBase.get_all_pages(client, "x/")
    assert (data["results"], data["extra"]) == ([1, 2], [3])


@pytest.mark.parametrize("sequence", [1, "1", None])
def test_the_sequence_of_a_classified_resource(sequence):
    assert ClassifiedResource.model_fields["sequence"].annotation == (int | str | None)
    from pydantic import TypeAdapter
    assert TypeAdapter(ClassifiedResource.model_fields["sequence"].annotation).validate_python(sequence) == sequence
