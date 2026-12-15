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
    assert header == {"manifest": 2, "server": SERVER}
    assert [(e["id"], e["state"], e["path"], e["size"]) for e in entries] == [
        ("original:1@img1.jpg", "done", "img1.jpg", len("file 1")), ("original:2@img2.jpg", "done", "img2.jpg", len("file 2"))]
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
        "original:1@img1.jpg": "done", "original:2@img2.jpg": "failed", "original:3@img3.jpg": "pending"}
    assert manifest.entries["original:2@img2.jpg"]["error"] == "boom"
    resources.fail, resources.calls = {}, []

    report = resources.download_many([res(1), res(2), res(3), res(4)], tmp_path, manifest=True)

    assert resources.calls == [2, 3, 4] and [p.name for p in report.skipped] == ["img1.jpg"]
    assert DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).counts() == {"pending": 0, "done": 4, "failed": 0}


def test_a_file_from_before_the_manifest_is_trusted_by_its_name_and_noted(resources, tmp_path):
    (tmp_path / "img1.jpg").write_text("from an earlier run")

    report = resources.download_many([res(1), res(2)], tmp_path, manifest=True)

    assert resources.calls == [2] and [p.name for p in report.skipped] == ["img1.jpg"]
    entry = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries["original:1@img1.jpg"]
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

    assert list(manifest.entries) == ["original:1@img1.jpg"] and not manifest.discarded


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

    assert sorted(DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries) == [
        "original:1@img1.jpg", "thumbnail:1@img1-thumbnail.jpg"]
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


def test_one_manifest_for_two_folders_keeps_an_entry_for_each_and_does_not_mix_them_up(resources, tmp_path):
    where = tmp_path / "run.jsonl"
    resources.download_many([res(1)], tmp_path / "a", manifest=where)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "img1.jpg").write_text("other 6")           # the same name and size, other content
    resources.calls.clear()

    resources.download_many([res(1), res(2)], tmp_path / "b", manifest=where)
    # what is in the manifest for "a" is not taken for what is in "b": the file of "b" had no entry of its own, so it
    # is trusted by its name (as without a manifest) and noted under its own path, and "a" keeps its entry
    assert resources.calls == [2]
    manifest = DownloadManifest(where, SERVER)
    assert sorted(manifest.entries) == ["original:1@a/img1.jpg", "original:1@b/img1.jpg", "original:2@b/img2.jpg"]

    (tmp_path / "a" / "img1.jpg").write_text("changed in a")       # damaged in "a" only
    resources.calls.clear()
    resources.download_many([res(1)], tmp_path / "a", manifest=where)
    resources.download_many([res(1)], tmp_path / "b", manifest=where)
    assert resources.calls == [1] and (tmp_path / "a" / "img1.jpg").read_text() == "file 1"
    assert (tmp_path / "b" / "img1.jpg").read_text() == "other 6"


def test_moving_the_folder_with_its_manifest_keeps_the_record(resources, tmp_path):
    resources.download_many([res(1), res(2)], tmp_path / "old", manifest=True)
    (tmp_path / "old").rename(tmp_path / "moved")
    resources.calls.clear()

    report = resources.download_many([res(1), res(2)], tmp_path / "moved", manifest=True)

    assert resources.calls == [] and len(report.skipped) == 2


@pytest.mark.parametrize("workers", [1, 3])
def test_the_file_that_stops_a_run_with_on_error_raise_is_noted_as_failed(resources, tmp_path, workers):
    resources.fail = {2: RuntimeError("boom")}

    with pytest.raises(RuntimeError):
        resources.download_many([res(1), res(2)], tmp_path, manifest=True, on_error="raise", max_workers=workers)

    entry = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries["original:2@img2.jpg"]
    assert entry["state"] == "failed" and entry["error"] == "boom"


def test_the_next_run_does_not_glue_its_first_entry_to_a_line_that_was_cut(resources, tmp_path):
    resources.download_many([res(1)], tmp_path, manifest=True)
    with open(tmp_path / DEFAULT_MANIFEST, "a", encoding="utf-8") as f:
        f.write('{"id": "original:9@z.jpg", "state": "pend')       # cut in the middle of a line, with no newline

    manifest = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER)
    manifest.start("original:2@img2.jpg", tmp_path / "img2.jpg")
    manifest._out.close()
    manifest._out = None                                             # as a run that is cut before it ends

    raw = (tmp_path / DEFAULT_MANIFEST).read_text(encoding="utf-8").splitlines()
    unparseable = []
    for line in raw:
        try:
            json.loads(line)
        except ValueError:
            unparseable.append(line)
    assert unparseable == ['{"id": "original:9@z.jpg", "state": "pend']            # only the fragment itself
    assert DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries["original:2@img2.jpg"]["state"] == "pending"


def test_a_manifest_of_another_version_is_not_used(resources, tmp_path, caplog):
    """The first format (1) had ids without the path: an entry of it would never be found, so it is not read at all."""
    path = tmp_path / DEFAULT_MANIFEST
    path.write_text('{"manifest": 1, "server": "%s"}\n{"id": "original:1", "state": "done", "path": "img1.jpg", '
                    '"size": 6, "error": null}\n' % SERVER)
    (tmp_path / "img1.jpg").write_text("file 1")

    with caplog.at_level(logging.WARNING):
        manifest = DownloadManifest(path, SERVER)

    assert manifest.entries == {} and manifest.discarded and "another server or version" in caplog.text


@pytest.mark.parametrize("bad", ["", "folder"])
def test_a_manifest_that_is_a_folder_or_empty_is_refused_with_a_clear_message(resources, tmp_path, bad):
    (tmp_path / "folder").mkdir()
    target = str(tmp_path / bad) if bad else ""

    with pytest.raises(ValueError, match="must be a file"):
        resources.download_many([res(1)], tmp_path / "out", manifest=target)

    assert resources.calls == []


def test_a_manifest_of_another_server_is_replaced_even_when_no_file_is_downloaded(resources, tmp_path, caplog):
    path = tmp_path / DEFAULT_MANIFEST
    path.write_text('{"manifest": 2, "server": "https://other.test"}\n')

    with caplog.at_level(logging.WARNING):
        report = resources.download_many([], tmp_path, manifest=True)

    assert report.manifest == path and "another server" in caplog.text
    assert lines(path) == [{"manifest": 2, "server": SERVER}]        # the record of the other server is gone
    assert resources.calls == []


@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("suffix", ["", ".part"])
def test_a_manifest_that_is_the_path_of_a_download_is_refused_and_the_file_is_not_touched(resources, tmp_path, workers, suffix):
    where = tmp_path / f"photo.jpg{suffix}"
    resources.body = lambda pk: "the image"

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], tmp_path, manifest=where, max_workers=workers)

    assert resources.calls == [] and not where.exists()


def test_a_file_that_is_not_a_manifest_is_never_replaced_by_one(resources, tmp_path):
    where = tmp_path / "somebody.jpg"
    where.write_bytes(b"\xff\xd8\xff\xe0 image")
    text = tmp_path / "notes.txt"
    text.write_text("my notes\n")

    for path in (where, text):
        with pytest.raises(ValueError, match="is not a download manifest"):
            resources.download_many([res(1)], tmp_path / "out", manifest=path)

    assert where.read_bytes() == b"\xff\xd8\xff\xe0 image" and text.read_text() == "my notes\n"
    assert resources.calls == []


def test_an_empty_file_can_be_the_manifest(resources, tmp_path):
    (tmp_path / DEFAULT_MANIFEST).write_text("")

    resources.download_many([res(1)], tmp_path, manifest=True)

    assert lines(tmp_path / DEFAULT_MANIFEST)[0] == {"manifest": 2, "server": SERVER}


@pytest.mark.parametrize("workers", [1, 3])
def test_the_error_text_is_stored_without_the_token_of_a_signed_link(resources, tmp_path, workers):
    from trapper_client import err

    resources.fail = {1: err.UnauthorizedError("resource 1: redirected to https://cdn.test/x?token=SECRET123&a=1: not valid")}

    resources.download_many([res(1)], tmp_path, manifest=True, max_workers=workers)

    text = (tmp_path / DEFAULT_MANIFEST).read_text(encoding="utf-8")
    assert "SECRET123" not in text and "cdn.test" in text and "token=***" in text


def test_a_file_that_holds_the_bytes_of_another_resource_is_not_adopted_by_a_resource_of_the_same_name(resources, tmp_path):
    resources.download_many([res(1, "photo"), res(2, "photo")], tmp_path, manifest=True)
    assert sorted(p.name for p in tmp_path.glob("photo*")) == ["photo-2.jpg", "photo.jpg"]
    resources.calls.clear()

    report = resources.download_many([res(2, "photo")], tmp_path, manifest=True)

    # photo.jpg is resource 1's: resource 2, alone now, is downloaded over it and the manifest says so
    assert resources.calls == [2] and report.skipped == []
    assert (tmp_path / "photo.jpg").read_text() == "file 2"
    entries = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries
    assert entries["original:2@photo.jpg"]["state"] == "done"
    assert entries["original:1@photo.jpg"]["state"] == "pending"        # no longer whole: it will be downloaded again
    resources.calls.clear()

    resources.download_many([res(1, "photo")], tmp_path, manifest=True)

    assert resources.calls == [1] and (tmp_path / "photo.jpg").read_text() == "file 1"


def test_a_file_from_before_the_manifest_is_still_adopted_when_no_other_resource_has_it(resources, tmp_path):
    (tmp_path / "photo.jpg").write_text("file 7")

    report = resources.download_many([res(7, "photo")], tmp_path, manifest=True)

    assert resources.calls == [] and [p.name for p in report.skipped] == ["photo.jpg"]


def test_a_file_whose_download_over_it_failed_is_not_adopted_by_a_third_resource_of_the_same_name(resources, tmp_path):
    resources.download_many([res(1, "photo")], tmp_path, manifest=True)
    resources.fail = {2: RuntimeError("boom")}
    resources.download_many([res(2, "photo")], tmp_path, manifest=True)      # fails; photo.jpg is still resource 1's
    entries = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries
    assert (entries["original:1@photo.jpg"]["state"], entries["original:2@photo.jpg"]["state"]) == ("pending", "failed")
    resources.fail, resources.calls = {}, []

    report = resources.download_many([res(3, "photo")], tmp_path, manifest=True)

    assert resources.calls == [3] and report.skipped == [] and (tmp_path / "photo.jpg").read_text() == "file 3"
    resources.calls.clear()
    resources.download_many([res(2, "photo")], tmp_path, manifest=True)     # the one that failed is tried again too
    assert resources.calls == [2] and (tmp_path / "photo.jpg").read_text() == "file 2"


def _grouped_by_path(manifest):
    out = {}
    for key, entry in manifest.entries.items():
        out.setdefault(entry["path"], set()).add(key)
    return out


def test_the_index_of_paths_is_exact_after_a_load_a_run_and_a_change_of_path(resources, tmp_path):
    resources.download_many([res(1, "photo"), res(2, "photo"), res(3, "other")], tmp_path, manifest=True)
    resources.download_many([res(4, "photo")], tmp_path, manifest=True)           # takes photo.jpg over
    manifest = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER)               # read from disk
    assert manifest._by_path == _grouped_by_path(manifest) and manifest._by_path["photo.jpg"] == {
        "original:1@photo.jpg", "original:4@photo.jpg"}

    manifest._set("original:3@other.jpg", {"state": "failed", "path": "elsewhere.jpg", "size": None, "error": "x"})
    assert manifest._by_path == _grouped_by_path(manifest) and "other.jpg" not in manifest._by_path


def test_the_manifest_does_not_scan_every_entry_to_look_up_a_path(tmp_path):
    manifest = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER)
    for i in range(3000):
        manifest._set(f"original:{i}@img{i}.jpg", {"state": "done", "path": f"img{i}.jpg", "size": 1, "error": None})

    class Counting(dict):
        reads = 0

        def values(self):
            Counting.reads += 1
            return super().values()

        def items(self):
            Counting.reads += 1
            return super().items()

    manifest.entries = Counting(manifest.entries)
    for i in range(0, 3000, 100):
        manifest.claimed_by_other(f"original:{i}@img{i}.jpg", tmp_path / f"img{i}.jpg")
        manifest.start(f"original:{i}@img{i}.jpg", tmp_path / f"img{i}.jpg")

    assert Counting.reads == 0


def test_a_manifest_on_another_drive_than_the_folder_keeps_the_absolute_path_and_works(resources, tmp_path, monkeypatch):
    import os

    def other_drive(path, start=os.curdir):
        raise ValueError("path is on mount 'D:', start on mount 'C:'")       # what Windows says

    monkeypatch.setattr("trapper_client.components._downloads.os.path.relpath", other_drive)
    where = tmp_path / "manifests" / "run.jsonl"

    first = resources.download_many([res(1), res(2)], tmp_path / "out", manifest=where)
    assert first.ok and resources.calls == [1, 2]
    entries = DownloadManifest(where, SERVER).entries
    assert sorted(e["path"] for e in entries.values()) == sorted(
        [(tmp_path / "out" / "img1.jpg").as_posix(), (tmp_path / "out" / "img2.jpg").as_posix()])
    resources.calls.clear()

    again = resources.download_many([res(1), res(2)], tmp_path / "out", manifest=where)

    assert resources.calls == [] and len(again.skipped) == 2


@pytest.mark.parametrize("workers", [1, 3])
def test_a_manifest_inside_the_path_of_a_download_is_refused_and_no_folder_takes_its_place(resources, tmp_path, workers):
    where = tmp_path / "out" / "photo.jpg" / "run.jsonl"

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], tmp_path / "out", manifest=where, max_workers=workers)

    assert resources.calls == [] and not (tmp_path / "out" / "photo.jpg").exists()


def test_a_manifest_in_a_folder_beside_the_downloads_is_fine(resources, tmp_path):
    where = tmp_path / "out" / "photo.jpg.d" / "run.jsonl"          # not inside the file: another name

    report = resources.download_many([res(1, "photo")], tmp_path / "out", manifest=where)

    assert report.ok and where.is_file() and (tmp_path / "out" / "photo.jpg").is_file()


@pytest.mark.parametrize("workers", [1, 3])
def test_a_manifest_that_is_a_link_to_a_download_or_its_part_file_is_refused(resources, tmp_path, workers):
    (tmp_path / "out").mkdir()
    for name in ("photo.jpg", "photo.jpg.part"):                  # the links do not point at anything yet
        link = tmp_path / f"link-{name}.jsonl"
        link.symlink_to(tmp_path / "out" / name)

        with pytest.raises(ValueError, match="use another path"):
            resources.download_many([res(1, "photo")], tmp_path / "out", manifest=link, max_workers=workers)

    assert resources.calls == [] and not (tmp_path / "out" / "photo.jpg").exists()


@pytest.mark.parametrize("workers", [1, 3])
def test_a_manifest_inside_the_part_file_of_a_download_is_refused(resources, tmp_path, workers):
    where = tmp_path / "out" / "photo.jpg.part" / "run.jsonl"

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], tmp_path / "out", manifest=where, max_workers=workers)

    assert resources.calls == [] and not (tmp_path / "out" / "photo.jpg.part").exists()


def test_a_folder_with_the_name_of_a_file_is_not_taken_for_the_file_in_any_run(resources, tmp_path):
    (tmp_path / "photo.jpg").mkdir()

    for _ in range(2):
        report = resources.download_many([res(1, "photo")], tmp_path, manifest=True)
        assert report.skipped == [] and not report.ok and "is a folder" in report.failed[1]   # it fails, clearly

    assert resources.calls == []                                        # nothing is downloaded over a folder
    entry = DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries["original:1@photo.jpg"]
    assert entry["state"] == "failed"


@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("name", ["photo.jpg", "photo.jpg.part"])
def test_a_manifest_that_is_a_hard_link_to_a_download_or_its_part_file_is_refused(resources, tmp_path, workers, name):
    import os

    (tmp_path / "out").mkdir()
    where = tmp_path / "run.jsonl"
    where.write_text(json.dumps({"manifest": 2, "server": SERVER}) + "\n")
    os.link(where, tmp_path / "out" / name)             # another name for the file of the manifest

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], tmp_path / "out", manifest=where, max_workers=workers)

    assert resources.calls == [] and json.loads(where.read_text()) == {"manifest": 2, "server": SERVER}


def _real_client(body=b"IMAGE"):
    """A client of the new API whose server answers any request with an image: the real download runs."""
    import httpx

    from trapper_client import TrapperClient

    client = TrapperClient(base_url=SERVER, access_token="T", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=body, headers={"content-type": "image/jpeg"})))
    return client


@pytest.mark.parametrize("workers", [1, 3])
def test_with_the_real_download_a_folder_in_the_place_of_a_file_fails_and_is_never_recorded_as_done(tmp_path, workers):
    (tmp_path / "photo.jpg").mkdir()
    client = _real_client()

    for _ in range(2):
        report = client.resources.download_many([res(1, "photo")], tmp_path, manifest=True, max_workers=workers)
        assert not report.ok and report.downloaded == [] and "is a folder" in report.failed[1]

    assert list((tmp_path / "photo.jpg").iterdir()) == []                          # nothing was written inside it
    assert DownloadManifest(tmp_path / DEFAULT_MANIFEST, SERVER).entries["original:1@photo.jpg"]["state"] == "failed"


def test_with_the_real_download_a_run_is_recorded_and_the_next_one_skips_it(tmp_path):
    client = _real_client(b"IMAGE")

    first = client.resources.download_many([res(1, "photo")], tmp_path, manifest=True)
    again = client.resources.download_many([res(1, "photo")], tmp_path, manifest=True)

    assert first.ok and (tmp_path / "photo.jpg").read_bytes() == b"IMAGE" and len(again.skipped) == 1


@pytest.mark.parametrize("workers", [1, 3])
def test_a_manifest_linked_to_the_part_file_of_a_download_that_is_a_link_is_refused(resources, tmp_path, workers):
    out = tmp_path / "out"
    out.mkdir()
    where = tmp_path / "run.jsonl"
    where.write_text(json.dumps({"manifest": 2, "server": SERVER}) + "\n")
    (out / "photo.jpg").symlink_to(out / "other.jpg")         # the target is a link that goes nowhere...
    (out / "photo.jpg.part").symlink_to(where)                # ...and the file it is written through is the manifest

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], out, manifest=where, max_workers=workers)

    assert resources.calls == [] and json.loads(where.read_text()) == {"manifest": 2, "server": SERVER}


@pytest.mark.parametrize("workers", [1, 3])
def test_a_manifest_that_was_refused_is_not_written_over_the_file_at_its_path(resources, tmp_path, workers):
    where = tmp_path / "photo.jpg"
    where.write_text("")                                      # an empty file: it would be taken for a manifest to replace

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], tmp_path, manifest=where, max_workers=workers)

    assert where.read_text() == "" and resources.calls == []


@pytest.mark.parametrize("workers", [1, 3])
def test_a_resource_named_like_the_fallback_name_of_another_does_not_take_its_file(resources, tmp_path, workers):
    # 7 is "photo-2"; 1 is "photo"; 2 is "photo" too, and its fallback "photo-2" is the name of 7 already
    report = resources.download_many([res(7, "photo-2"), res(1, "photo"), res(2, "photo")], tmp_path,
                                     manifest=True, max_workers=workers)

    files = {p.name: p.read_text() for p in tmp_path.iterdir() if p.suffix == ".jpg"}
    assert report.ok and len(report.downloaded) == 3 and len(files) == 3
    assert sorted(files.values()) == ["file 1", "file 2", "file 7"]
    assert files["photo-2.jpg"] == "file 7"                   # its own, not overwritten by resource 2


@pytest.mark.parametrize("workers", [1, 3])
def test_without_a_manifest_a_folder_where_a_file_goes_fails_and_is_not_taken_for_skipped(resources, tmp_path, workers):
    (tmp_path / "photo.jpg").mkdir()

    report = resources.download_many([res(1, "photo")], tmp_path, max_workers=workers)

    assert not report.ok and report.skipped == [] and "is a folder" in report.failed[1]
    assert resources.calls == []


@pytest.mark.parametrize("workers", [1, 3])
def test_a_hard_link_to_the_manifest_as_the_part_file_of_a_target_that_is_a_link_is_refused(resources, tmp_path, workers):
    import os

    out = tmp_path / "out"
    out.mkdir()
    where = tmp_path / "run.jsonl"
    where.write_text(json.dumps({"manifest": 2, "server": SERVER}) + "\n")
    (out / "existing.jpg").write_bytes(b"EXISTING")
    (out / "photo.jpg").symlink_to(out / "existing.jpg")      # the target is a link to a file that is there
    os.link(where, out / "photo.jpg.part")                    # and the file it is written through is the manifest

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo")], out, manifest=where, skip_existing=False, max_workers=workers)

    assert resources.calls == [] and json.loads(where.read_text()) == {"manifest": 2, "server": SERVER}
    assert (out / "existing.jpg").read_bytes() == b"EXISTING"


@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("batch", [list, tuple])
def test_a_manifest_that_is_the_file_of_a_later_resource_of_a_list_is_refused_before_the_first_download(
        resources, tmp_path, workers, batch):
    where = tmp_path / "run.jpg"                                   # the file name of the second resource

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many(batch([res(1, "a"), res(2, "run"), res(3, "b")]), tmp_path,
                                manifest=where, max_workers=workers)

    assert resources.calls == [] and not where.exists() and list(tmp_path.iterdir()) == []   # nothing was downloaded or created


def test_the_name_that_a_resource_gets_for_having_the_name_of_another_is_checked_too(resources, tmp_path):
    where = tmp_path / "photo-2.jpg"                               # the second "photo" is saved as photo-2.jpg

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "photo"), res(2, "photo")], tmp_path, manifest=where)

    assert resources.calls == []


def test_a_manifest_that_is_inside_the_path_of_a_later_file_of_a_list_is_refused_first(resources, tmp_path):
    where = tmp_path / "run.jpg" / "manifest.jsonl"

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many([res(1, "a"), res(2, "run")], tmp_path, manifest=where)

    assert resources.calls == []


def test_a_list_that_does_not_collide_is_downloaded_whole_with_the_names_it_would_have_had(resources, tmp_path):
    report = resources.download_many([res(1, "photo"), res(2, "photo"), res(7, "photo-2")], tmp_path, manifest=True)

    assert report.ok and sorted(p.name for p in tmp_path.iterdir() if p.suffix == ".jpg") == [
        "photo-2-7.jpg", "photo-2.jpg", "photo.jpg"]


def test_a_lazy_iterator_is_checked_when_its_resource_is_reached_as_the_docs_say(resources, tmp_path):
    where = tmp_path / "run.jpg"

    with pytest.raises(ValueError, match="use another path"):
        resources.download_many((r for r in [res(1, "a"), res(2, "run"), res(3, "b")]), tmp_path, manifest=where)

    assert resources.calls == [1]                                  # the names are not known beforehand
    assert json.loads(where.read_text().splitlines()[0])["manifest"] == 2        # and the manifest is not written over
