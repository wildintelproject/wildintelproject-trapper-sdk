"""The manifest of a batch download: record the run, and continue it. No server needed."""
from __future__ import annotations

import json
import logging
import threading
from unittest.mock import MagicMock

import pytest

from trapper_client import Collection, Deployment, Resource
from trapper_client.components._downloads import DEFAULT_MANIFEST, DownloadManifest
from trapper_client.components.collections import CollectionsComponent
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.resources import ResourcesComponent

SERVER = "https://trapper.test"


def res(pk, name=None):
    return Resource(pk=pk, name=name if name is not None else f"img{pk}", mime="image/jpeg")


@pytest.fixture
def resources():
    """A resources component whose ``download()`` writes ``body(pk)`` into the file, and fails for ``comp.fail``."""
    client = MagicMock()
    client.base_url = SERVER
    comp = ResourcesComponent(client)
    comp.fail = {}
    comp.calls = []
    comp.threads = set()
    comp.body = lambda pk: f"file {pk}"

    def download(pk, file, kind="original", **kw):
        comp.calls.append(pk)
        comp.threads.add(threading.current_thread().name)
        if pk in comp.fail:
            raise comp.fail[pk]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(comp.body(pk))
        return file

    comp.download = download
    return comp


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_the_run_is_recorded_one_line_per_file_with_the_size_it_was_written_with(resources, tmp_path):
    report = resources.download_many([res(1), res(2)], tmp_path, manifest=True)

    path = tmp_path / DEFAULT_MANIFEST
    assert report.manifest == path
    header, *entries = lines(path)
    assert header == {"manifest": 1, "server": SERVER}
    assert [(e["id"], e["state"], e["path"], e["size"]) for e in entries] == [
        ("original:1", "done", "img1.jpg", len("file 1")), ("original:2", "done", "img2.jpg", len("file 2"))]
    assert report.ok and DownloadManifest(path, SERVER).counts() == {"pending": 0, "done": 2, "failed": 0}


def test_a_repeated_run_skips_what_is_done_and_whole(resources, tmp_path):
    resources.download_many([res(1), res(2)], tmp_path, manifest=True)
    resources.calls.clear()

    report = resources.download_many([res(1), res(2)], tmp_path, manifest=True)

    assert resources.calls == [] and [p.name for p in report.skipped] == ["img1.jpg", "img2.jpg"]


def test_a_file_that_changed_or_was_cut_is_downloaded_again_although_it_is_there(resources, tmp_path):
    resources.download_many([res(1), res(2)], tmp_path, manifest=True)
    (tmp_path / "img1.jpg").write_text("half")        # another size than the one that was written
    (tmp_path / "img2.jpg").unlink()                    # gone
    resources.calls.clear()

    report = resources.download_many([res(1), res(2)], tmp_path, manifest=True)

    assert sorted(resources.calls) == [1, 2] and report.skipped == []
    assert (tmp_path / "img1.jpg").read_text() == "file 1"


def test_a_failed_file_and_an_interrupted_one_are_tried_again(resources, tmp_path):
    resources.fail = {2: RuntimeError("boom"), 3: KeyboardInterrupt()}
    with pytest.raises(KeyboardInterrupt):
        resources.download_many([res(1), res(2), res(3), res(4)], tmp_path, manifest=True)
    manifest = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER)
    assert {k: v["state"] for k, v in manifest.entries.items()} == {
        "original:1": "done", "original:2": "failed", "original:3": "pending"}
    assert manifest.entries["original:2"]["error"] == "boom"
    resources.fail, resources.calls = {}, []

    report = resources.download_many([res(1), res(2), res(3), res(4)], tmp_path, manifest=True)

    assert resources.calls == [2, 3, 4] and [p.name for p in report.skipped] == ["img1.jpg"]
    assert DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).counts() == {"pending": 0, "done": 4, "failed": 0}


def test_a_file_from_before_the_manifest_is_trusted_by_its_name_and_noted(resources, tmp_path):
    (tmp_path / "img1.jpg").write_text("from an earlier run")

    report = resources.download_many([res(1), res(2)], tmp_path, manifest=True)

    assert resources.calls == [2] and [p.name for p in report.skipped] == ["img1.jpg"]
    entry = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries["original:1"]
    assert entry["state"] == "done" and entry["size"] == len("from an earlier run")


def test_without_skip_existing_everything_is_downloaded_and_recorded(resources, tmp_path):
    resources.download_many([res(1)], tmp_path, manifest=True)
    resources.calls.clear()

    resources.download_many([res(1)], tmp_path, manifest=True, skip_existing=False)

    assert resources.calls == [1]


def test_a_manifest_of_another_server_is_not_used_and_is_replaced(resources, tmp_path, caplog):
    resources.download_many([res(1)], tmp_path, manifest=True)
    resources.client.base_url = "https://other.test"
    resources.calls.clear()

    with caplog.at_level(logging.WARNING):
        resources.download_many([res(1)], tmp_path, manifest=True, skip_existing=True)

    assert "another server" in caplog.text
    # the file is there, so it is trusted by its name and noted again, under the new server
    assert lines(tmp_path / DEFAULT_MANIFEST)[0]["server"] == "https://other.test"


def test_a_line_that_was_being_written_when_the_run_was_cut_is_ignored(resources, tmp_path):
    resources.download_many([res(1)], tmp_path, manifest=True)
    with open(tmp_path / DEFAULT_MANIFEST, "a", encoding="utf-8") as f:
        f.write('{"id": "original:2", "state": "pend')

    manifest = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER)

    assert list(manifest.entries) == ["original:1"] and not manifest.discarded


def test_the_manifest_is_compacted_to_one_line_per_file_when_the_run_ends(resources, tmp_path):
    resources.fail = {1: RuntimeError("x")}
    resources.download_many([res(1)], tmp_path, manifest=True)
    resources.fail = {}
    resources.download_many([res(1)], tmp_path, manifest=True)

    rows = lines(tmp_path / DEFAULT_MANIFEST)

    assert len(rows) == 2 and rows[1]["state"] == "done"      # the header and one file, not its three changes
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []


def test_an_original_and_a_preview_of_one_resource_do_not_share_an_entry(resources, tmp_path):
    resources.download_many([res(1)], tmp_path, manifest=True)
    resources.download_many([res(1)], tmp_path, manifest=True, kind="thumbnail")

    assert sorted(DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries) == ["original:1", "thumbnail:1"]
    resources.calls.clear()
    resources.download_many([res(1)], tmp_path, manifest=True, kind="thumbnail")
    assert resources.calls == []


def test_a_path_can_be_given_and_a_name_that_changed_is_downloaded_again(resources, tmp_path):
    where = tmp_path / "state" / "run.jsonl"
    resources.download_many([res(1, "before")], tmp_path / "files", manifest=where)
    assert where.is_file() and not (tmp_path / "files" / DEFAULT_MANIFEST).exists()
    resources.calls.clear()

    resources.download_many([res(1, "after")], tmp_path / "files", manifest=where)

    assert resources.calls == [1]


def test_with_several_workers_one_thread_writes_the_manifest_and_every_file_is_in_it(resources, tmp_path):
    resources.download_many([res(i) for i in range(1, 13)], tmp_path, manifest=True, max_workers=4)

    manifest = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER)
    assert manifest.counts() == {"pending": 0, "done": 12, "failed": 0}
    resources.calls.clear()
    resources.download_many([res(i) for i in range(1, 13)], tmp_path, manifest=True, max_workers=4)
    assert resources.calls == []


def test_without_a_manifest_nothing_is_written(resources, tmp_path):
    report = resources.download_many([res(1)], tmp_path)

    assert report.manifest is None and [p.name for p in tmp_path.iterdir()] == ["img1.jpg"]


def test_the_collection_and_deployment_downloads_pass_the_manifest_on(tmp_path):
    client = MagicMock()
    for comp, kwargs in ((CollectionsComponent(client), {"collection_id": 5}),
                         (DeploymentsComponent(client), {"deployment_pk": 12})):
        client.reset_mock()
        comp.find = lambda pk, **kw: Collection(pk=pk, name="c") if isinstance(comp, CollectionsComponent) \
            else Deployment(pk=pk, deployment_id="d")
        comp.download_resources(directory=tmp_path, manifest=True, **kwargs)
        assert client.resources.download_many.call_args.kwargs["manifest"] is True
