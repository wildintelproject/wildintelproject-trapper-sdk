"""Export a project as a dataset (YOLO, COCO, MegaDetector). No server needed."""
import json
from pathlib import Path
import struct
from unittest import mock
from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client import DatasetExport, TrapperClient, err
import trapper_client.dataset_export as dataset_export
from trapper_client.dataset_export import _image_size, export_dataset
from trapper_client.schemas import AIClassification, Classification

WIDTH, HEIGHT = 100, 50


def jpeg(width=WIDTH, height=HEIGHT):
    """The head of a JPEG with the size in it: enough to read it."""
    return (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
            + b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", height, width) + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
            + b"\xff\xd9")


def _resource(pk, resource_type="I", mime="image/jpeg", name=None):
    return {"pk": pk, "name": name or f"cam01_{pk:04d}", "resource_type": resource_type, "mime": mime,
            "deployment": 3, "deployment_id": "cam01-2024a"}


def _classification(pk, observations, **resource):
    return Classification.model_validate({
        "pk": pk, "resource": _resource(pk, **resource), "collection": 1, "updated_at": "2026-12-08T22:57:39Z",
        "approved": True, "approved_by_name": "ana", "project": 1, "is_setup": False, "classified": True,
        "classified_ai": False, "bboxes": True, "dynamic_attrs": observations})


def _obs(pk, species="Lynx pardinus", observation_type="animal", bbox=(0.1, 0.2, 0.3, 0.4), **extra):
    return {"pk": pk, "observation_type": observation_type, "species": species, "count": "1",
            "bbox": None if bbox is None else list(bbox), **extra}


def _ai(pk, final, boxes, provider=1):
    return AIClassification.model_validate({
        "pk": pk, "final_classification": final, "resource": _resource(final), "ai_provider": provider,
        "ai_provider_name": f"model {provider}", "ai_run": "run-a", "project": 1, "approved": False,
        "dynamic_attrs": [{"pk": 100 + i, "observation_type": "animal", "species": species, "count": "1",
                           "bbox": box, "confidence": conf} for i, (species, box, conf) in enumerate(boxes)]})


class Client:
    """A v2 client: it lists what it is given and ``resources.download`` writes a JPEG."""

    def __init__(self, results=(), ais=(), flavor="ninja", fail=()):
        self.api_flavor = flavor
        self.base_url = "https://trapper.test"
        self.classification_results = MagicMock()
        self.classification_results.where.side_effect = lambda **kw: iter(results)
        self.ai_classifications = MagicMock()
        self.ai_classifications.where.side_effect = lambda **kw: iter(ais)
        self.downloads = []
        self.fail = set(fail)
        self.resources = MagicMock()
        self.resources.download.side_effect = self._download

    def _download(self, pk, target, kind="original"):
        self.downloads.append(pk)
        if pk in self.fail:
            raise err.APIError(f"resource {pk}: redirected to https://cdn.test/x?token=SECRET123&a=1")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(jpeg())
        return target


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _two():
    return [_classification(1, [_obs(10), _obs(11, species="Oryctolagus cuniculus", bbox=(0.5, 0.5, 0.2, 0.2))]),
            _classification(2, [_obs(12, observation_type="human", species=None, bbox=(0, 0, 1, 1))])]


# ── yolo ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_yolo_writes_the_images_the_labels_the_classes_and_the_yaml(tmp_path):
    result = export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert isinstance(result, DatasetExport) and result.ok
    assert result.images == 2 and result.boxes == 3
    assert result.classes == {"Lynx pardinus": 0, "Oryctolagus cuniculus": 1, "human": 2}     # alphabetical, case apart
    assert (tmp_path / "images" / "train" / "cam01_0001-1.jpg").read_bytes() == jpeg()
    lines = (tmp_path / "labels" / "train" / "cam01_0001-1.txt").read_text().splitlines()
    assert lines == ["0 0.250000 0.400000 0.300000 0.400000",       # centre and size, normalised
                     "1 0.600000 0.600000 0.200000 0.200000"]
    assert (tmp_path / "labels" / "train" / "cam01_0002-2.txt").read_text() == "2 0.500000 0.500000 1.000000 1.000000\n"
    assert (tmp_path / "classes.txt").read_text() == "Lynx pardinus\nOryctolagus cuniculus\nhuman\n"
    yaml = (tmp_path / "data.yaml").read_text()
    assert "train: images/train" in yaml and "val:" not in yaml.replace("# no val", "")       # no split: no val
    assert "# no val: export with val_fraction" in yaml
    assert '0: "Lynx pardinus"' in yaml and '2: "human"' in yaml


# ── coco ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_coco_has_the_boxes_in_pixels_and_the_categories_from_one(tmp_path):
    result = export_dataset(Client(_two()), tmp_path, 1)           # coco is the default

    document = _json(tmp_path / "annotations" / "instances_train.json")
    assert result.files == [tmp_path / "annotations" / "instances_train.json"]
    assert document["categories"] == [{"id": 1, "name": "Lynx pardinus"}, {"id": 2, "name": "Oryctolagus cuniculus"},
                                      {"id": 3, "name": "human"}]
    assert document["images"][0] == {"id": 1, "file_name": "train/cam01_0001-1.jpg", "width": WIDTH, "height": HEIGHT}
    first = document["annotations"][0]
    assert first["bbox"] == [10.0, 10.0, 30.0, 20.0] and first["category_id"] == 1 and first["image_id"] == 1
    assert first["area"] == 600.0 and first["iscrowd"] == 0 and "score" not in first
    assert [a["id"] for a in document["annotations"]] == [1, 2, 3]


def test_coco_needs_the_size_of_the_images_so_without_them_it_says_so(tmp_path):
    with pytest.raises(ValueError, match="COCO needs the size"):
        export_dataset(Client(_two()), tmp_path, 1, download_images=False)


def test_coco_without_downloading_uses_the_images_that_are_in_place(tmp_path):
    (tmp_path / "images" / "train").mkdir(parents=True)
    for pk in (1, 2):
        (tmp_path / "images" / "train" / f"cam01_000{pk}-{pk}.jpg").write_bytes(jpeg(200, 100))
    client = Client(_two())

    export_dataset(client, tmp_path, 1, download_images=False)

    assert client.downloads == []
    assert _json(tmp_path / "annotations" / "instances_train.json")["images"][0]["width"] == 200


# ── megadetector ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_megadetector_has_detections_with_normalised_boxes_and_the_species(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="megadetector")

    document = _json(tmp_path / "megadetector.json")
    assert document["detection_categories"] == {"1": "animal", "2": "person"}
    assert document["classification_categories"] == {"0": "Lynx pardinus", "1": "Oryctolagus cuniculus"}
    first, second = document["images"]
    assert first["file"] == "images/cam01_0001-1.jpg" and (tmp_path / first["file"]).is_file()
    assert first["detections"][0] == {"category": "1", "conf": 1.0, "bbox": [0.1, 0.2, 0.3, 0.4],
                                      "classifications": [["0", 1.0]]}
    assert second["detections"][0]["category"] == "2" and "classifications" not in second["detections"][0]
    assert first["max_detection_conf"] == 1.0


def test_megadetector_has_one_file_so_it_cannot_hold_out_a_split(tmp_path):
    with pytest.raises(ValueError, match="one file"):
        export_dataset(Client(_two()), tmp_path, 1, format="megadetector", val_fraction=0.2)


# ── ai ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_boxes_of_a_model_come_with_their_confidence_and_the_weak_ones_can_be_left_out(tmp_path):
    ais = [_ai(54, 1, [("Lynx pardinus", [0.1, 0.1, 0.2, 0.2], 0.9), ("Lynx pardinus", [0.5, 0.5, 0.2, 0.2], 0.2)])]

    result = export_dataset(Client(ais=ais), tmp_path, 1, source="ai", min_confidence=0.5)

    assert result.source == "ai" and result.boxes == 1 and result.skipped["low_confidence"] == 1
    annotation = _json(tmp_path / "annotations" / "instances_train.json")["annotations"][0]
    assert annotation["score"] == 0.9


def test_a_source_that_does_not_exist_is_refused(tmp_path):
    with pytest.raises(ValueError, match="source"):
        export_dataset(Client(), tmp_path, 1, source="both")


# ── the boxes ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_box_outside_the_image_is_clipped_and_one_without_area_or_that_is_not_a_box_is_dropped(tmp_path):
    results = [_classification(1, [
        _obs(10, bbox=(0.9, 0.9, 0.5, 0.5)),            # goes out of the image: clipped to 0.9, 0.9, 0.1, 0.1
        _obs(11, bbox=(0.2, 0.2, 0.0, 0.3)),            # no width
        _obs(12, bbox=(2, 2, 0.1, 0.1)),                # out of the image altogether
        _obs(13, bbox=None),                            # an observation with no box is not a detection
        {**_obs(14), "bbox": [0.1, 0.2, 0.3]},          # three numbers
        {**_obs(15), "bbox": ["a", 0, 1, 1]}])]         # not numbers

    result = export_dataset(Client(results), tmp_path, 1, format="yolo")

    assert result.boxes == 1 and result.skipped["bad_box"] == 4
    assert (tmp_path / "labels" / "train" / "cam01_0001-1.txt").read_text() == "0 0.950000 0.950000 0.100000 0.100000\n"


def test_an_image_with_no_box_is_left_out_unless_empty_ones_are_asked_for(tmp_path):
    results = [_classification(1, [_obs(10)]), _classification(2, [_obs(11, bbox=None)])]

    left = export_dataset(Client(results), tmp_path / "a", 1, format="yolo")
    kept = export_dataset(Client(results), tmp_path / "b", 1, format="yolo", include_empty=True)

    assert left.images == 1 and left.skipped["no_box"] == 1
    assert kept.images == 2 and (tmp_path / "b" / "labels" / "train" / "cam01_0002-2.txt").read_text() == ""


def test_a_video_is_not_an_image_and_is_left_out(tmp_path):
    results = [_classification(1, [_obs(10)]), _classification(2, [_obs(11)], resource_type="V", mime="video/mp4")]
    client = Client(results)

    result = export_dataset(client, tmp_path, 1, format="yolo")

    assert result.images == 1 and result.skipped["not_image"] == 1 and client.downloads == [1]


# ── the classes ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_classes_are_chosen_and_ordered_by_the_caller_and_the_rest_are_left_out(tmp_path):
    result = export_dataset(Client(_two()), tmp_path, 1, format="yolo", classes=["Oryctolagus cuniculus", "Lynx pardinus"])

    assert result.classes == {"Oryctolagus cuniculus": 0, "Lynx pardinus": 1} and result.skipped["other_class"] == 1
    assert (tmp_path / "classes.txt").read_text() == "Oryctolagus cuniculus\nLynx pardinus\n"
    assert result.images == 1            # the image of the person has no box left


def test_the_same_project_gives_the_same_ids_whatever_the_order_it_is_read_in(tmp_path):
    first = export_dataset(Client(_two()), tmp_path / "a", 1, format="yolo")
    second = export_dataset(Client(list(reversed(_two()))), tmp_path / "b", 1, format="yolo")

    assert first.classes == second.classes


# ── the split ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _many(n):
    return [_classification(pk, [_obs(1000 + pk)]) for pk in range(1, n + 1)]


def test_a_share_of_the_images_is_held_out_and_it_is_the_same_in_every_run(tmp_path):
    first = export_dataset(Client(_many(60)), tmp_path / "a", 1, format="yolo", val_fraction=0.25)
    again = export_dataset(Client(_many(60)), tmp_path / "b", 1, format="yolo", val_fraction=0.25)
    other = export_dataset(Client(_many(60)), tmp_path / "c", 1, format="yolo", val_fraction=0.25, seed=7)

    assert first.splits == again.splits and set(first.splits) == {"train", "val"}
    assert 5 <= first.splits["val"] <= 25 and sum(first.splits.values()) == 60
    assert sorted(p.name for p in (tmp_path / "a" / "images" / "val").iterdir()) == sorted(
        p.name for p in (tmp_path / "b" / "images" / "val").iterdir())
    assert sorted(p.name for p in (tmp_path / "a" / "images" / "val").iterdir()) != sorted(
        p.name for p in (tmp_path / "c" / "images" / "val").iterdir())
    assert "val: images/val" in (tmp_path / "a" / "data.yaml").read_text()
    assert (tmp_path / "a" / "labels" / "val").is_dir()


def test_coco_has_a_file_per_split(tmp_path):
    export_dataset(Client(_many(60)), tmp_path, 1, val_fraction=0.25)

    train, val = (_json(tmp_path / "annotations" / f"instances_{s}.json") for s in ("train", "val"))
    assert len(train["images"]) + len(val["images"]) == 60 and val["images"]
    assert val["images"][0]["file_name"].startswith("val/")


@pytest.mark.parametrize("value", [-0.1, 1, 1.5, True])
def test_a_val_fraction_that_is_not_a_share_is_refused(tmp_path, value):
    with pytest.raises(ValueError, match="val_fraction"):
        export_dataset(Client(_two()), tmp_path, 1, val_fraction=value)


# ── the images ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_an_image_that_is_there_already_is_not_downloaded_again(tmp_path):
    first, second = Client(_two()), Client(_two())

    export_dataset(first, tmp_path, 1, format="yolo")
    export_dataset(second, tmp_path, 1, format="yolo")

    assert sorted(first.downloads) == [1, 2] and second.downloads == []


def test_an_image_that_cannot_be_downloaded_is_reported_without_the_token_and_left_out(tmp_path):
    client = Client(_two(), fail={2})

    result = export_dataset(client, tmp_path, 1, format="yolo")

    assert not result.ok and result.images == 1 and list(result.failed) == [2]
    assert "SECRET123" not in result.failed[2] and "token=***" in result.failed[2]
    assert not (tmp_path / "labels" / "train" / "cam01_0002-2.txt").exists()


def test_the_images_are_downloaded_at_once_and_the_progress_is_told_per_image(tmp_path):
    events = []

    export_dataset(Client(_many(5)), tmp_path, 1, format="yolo", max_workers=3,
                   progress_callback=lambda event, info: events.append((event, info.get("task"))))

    assert events[0][0] == "start" and events[-1][0] == "finish"
    assert sum(1 for e, _ in events if e == "advance") == 5 and {t for _, t in events} == {"export"}


@pytest.mark.parametrize("workers", [0, True, "2"])
def test_a_max_workers_that_is_not_a_count_is_refused(tmp_path, workers):
    with pytest.raises(ValueError, match="max_workers"):
        export_dataset(Client(_two()), tmp_path, 1, max_workers=workers)


def test_a_name_that_is_not_a_safe_file_name_is_made_one_and_two_with_one_name_do_not_meet(tmp_path):
    results = [_classification(1, [_obs(10)], name="a/b:c?.jpg"), _classification(2, [_obs(11)], name="a/b:c?.jpg")]

    export_dataset(Client(results), tmp_path, 1, format="yolo")

    names = sorted(p.name for p in (tmp_path / "images" / "train").iterdir())
    assert len(names) == 2 and all("/" not in n and ":" not in n and "?" not in n for n in names)


# ── on a v1 server, and through the component ────────────────────────────────────────────────────────────────

def test_it_is_not_for_trapper_v1(tmp_path):
    with pytest.raises(err.UnsupportedVersionError):
        export_dataset(Client(flavor="legacy"), tmp_path, 1)


def test_the_component_method_reads_the_classifications_through_the_client(tmp_path):
    def handler(request):
        if request.url.path.endswith("/files/") or "/storage/" in request.url.path:
            return httpx.Response(200, content=jpeg())
        body = {"pagination": {"page": 1, "pages": 1, "page_size": 10, "total": 1},
                "results": [_classification(1, [_obs(10)]).model_dump(mode="json", by_alias=False)]}
        return httpx.Response(200, json=body)

    client = TrapperClient(base_url="https://trapper.test", access_token="T", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    client.resources.download = lambda pk, target, kind="original": (target.parent.mkdir(parents=True, exist_ok=True),
                                                                      target.write_bytes(jpeg()), target)[-1]

    result = client.classification_results.export_dataset(1, tmp_path, format="yolo", approved=None)

    assert result.images == 1 and result.boxes == 1 and (tmp_path / "labels" / "train" / "cam01_0001-1.txt").is_file()


# ── the size of an image ──────────────────────────────────────────────────────────────────────────────────────────

def test_the_size_is_read_from_the_head_of_the_file(tmp_path):
    png = tmp_path / "a.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 640, 480) + b"\x08\x02\x00\x00\x00")
    gif = tmp_path / "a.gif"
    gif.write_bytes(b"GIF89a" + struct.pack("<HH", 320, 200) + b"\x00\x00\x00")
    webp = tmp_path / "a.webp"
    webp.write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8X\x0a\x00\x00\x00\x00\x00\x00\x00" + (799).to_bytes(3, "little")
                     + (599).to_bytes(3, "little"))
    other = tmp_path / "a.bin"
    other.write_bytes(b"not an image at all")

    assert _image_size(png) == (640, 480) and _image_size(gif) == (320, 200) and _image_size(webp) == (800, 600)
    assert _image_size(tmp_path / "a.jpg") is None and _image_size(other) is None
    (tmp_path / "b.jpg").write_bytes(jpeg(1920, 1080))
    assert _image_size(tmp_path / "b.jpg") == (1920, 1080)


def test_a_jpeg_with_fill_bytes_before_a_marker_is_read(tmp_path):
    """The JPEG may have ``FF`` fill bytes before a marker: the size is after them."""
    padded = jpeg(640, 480).replace(b"\xff\xc0\x00\x11", b"\xff\xff\xff\xff\xc0\x00\x11")
    (tmp_path / "padded.jpg").write_bytes(padded)

    assert _image_size(tmp_path / "padded.jpg") == (640, 480)


# ── a folder that is used again ──────────────────────────────────────────────────────────────────────────────────

def _names(folder, sub):
    return {p.name for p in (folder / sub).iterdir()} if (folder / sub).is_dir() else set()


def test_a_second_export_with_another_seed_moves_the_images_and_no_image_is_in_both_splits(tmp_path):
    first, second = Client(_many(40)), Client(_many(40))

    export_dataset(first, tmp_path, 1, format="yolo", val_fraction=0.3, seed=0)
    result = export_dataset(second, tmp_path, 1, format="yolo", val_fraction=0.3, seed=9)

    train, val = _names(tmp_path, "images/train"), _names(tmp_path, "images/val")
    assert not train & val and len(train) + len(val) == 40 == result.images
    labels_train = {Path(n).stem for n in _names(tmp_path, "labels/train")}
    labels_val = {Path(n).stem for n in _names(tmp_path, "labels/val")}
    assert not labels_train & labels_val and labels_train == {Path(n).stem for n in train}
    assert second.downloads == []                       # the ones that changed side were moved, not downloaded again


def test_the_files_of_the_other_format_and_the_images_that_no_longer_belong_are_removed(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    assert (tmp_path / "data.yaml").is_file() and (tmp_path / "labels").is_dir()

    result = export_dataset(Client(_two()), tmp_path, 1, format="coco", classes=["Lynx pardinus"])

    assert not (tmp_path / "labels").exists() and not (tmp_path / "data.yaml").exists()
    assert not (tmp_path / "classes.txt").exists()
    assert _names(tmp_path, "images/train") == {"cam01_0001-1.jpg"}            # the image of the person is gone
    assert result.images == 1 and (tmp_path / "annotations" / "instances_train.json").is_file()


def test_a_file_that_the_sdk_did_not_write_is_never_touched(tmp_path):
    (tmp_path / "images" / "train").mkdir(parents=True)
    mine = tmp_path / "images" / "train" / "my-own-photo.jpg"
    mine.write_bytes(b"mine")
    notes = tmp_path / "notes.txt"
    notes.write_text("my notes")
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    export_dataset(Client(_two()), tmp_path, 1, format="coco", classes=["human"])

    assert mine.read_bytes() == b"mine" and notes.read_text() == "my notes"


def test_a_list_of_files_that_points_outside_the_folder_removes_nothing_outside(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    folder = tmp_path / "dataset"
    folder.mkdir()
    (folder / ".trapper-dataset.json").write_text(json.dumps(
        {"version": 1, "files": ["../outside.txt", str(outside), 7, "images/train/../../../outside.txt"]}))

    export_dataset(Client(_two()), folder, 1, format="yolo")

    assert outside.read_text() == "keep"


def test_a_list_of_files_that_is_not_readable_is_ignored(tmp_path):
    (tmp_path / ".trapper-dataset.json").write_text("{not json")

    result = export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert result.images == 2 and json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"]


def test_the_list_of_files_has_what_was_written_and_nothing_else(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    listed = set(json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"])
    on_disk = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()} - {".trapper-dataset.json"}
    assert listed == on_disk


# ── the ids of the classes ───────────────────────────────────────────────────────────────────────────────────────

def test_the_classes_of_the_result_are_the_ids_that_are_in_the_files_of_each_format(tmp_path):
    coco = export_dataset(Client(_two()), tmp_path / "c", 1, format="coco")
    yolo = export_dataset(Client(_two()), tmp_path / "y", 1, format="yolo")
    md = export_dataset(Client(_two()), tmp_path / "m", 1, format="megadetector")

    categories = {c["name"]: c["id"] for c in _json(tmp_path / "c" / "annotations" / "instances_train.json")["categories"]}
    assert coco.classes == categories and min(categories.values()) == 1                   # COCO counts from 1
    assert yolo.classes == {"Lynx pardinus": 0, "Oryctolagus cuniculus": 1, "human": 2}   # the ids of the labels
    in_yolo = dict((line.split(": ", 1)[1].strip('"'), int(line.split(":")[0])) for line in
                   (tmp_path / "y" / "data.yaml").read_text().splitlines() if line.startswith("  "))
    assert in_yolo == yolo.classes
    species = _json(tmp_path / "m" / "megadetector.json")["classification_categories"]
    assert all(md.classes[name] == int(cid) for cid, name in species.items())


def test_with_a_split_the_yaml_has_a_val_that_is_a_real_folder(tmp_path):
    export_dataset(Client(_many(40)), tmp_path, 1, format="yolo", val_fraction=0.3)

    yaml = (tmp_path / "data.yaml").read_text()
    assert "val: images/val" in yaml and (tmp_path / "images" / "val").is_dir() and "# no val" not in yaml


def test_exporting_fewer_resources_to_a_folder_removes_the_images_and_labels_of_the_ones_that_are_gone(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    assert (tmp_path / "images" / "train" / "cam01_0002-2.jpg").is_file()

    result = export_dataset(Client(_two()[:1]), tmp_path, 1, format="yolo")

    assert result.images == 1
    assert _names(tmp_path, "images/train") == {"cam01_0001-1.jpg"}
    assert _names(tmp_path, "labels/train") == {"cam01_0001-1.txt"}
    assert (tmp_path / "classes.txt").read_text() == "Lynx pardinus\nOryctolagus cuniculus\n"


# ── the rules of the files, and the parameters ───────────────────────────────────────────────────────────────────

def test_exporting_again_keeps_the_permissions_of_a_file_that_was_made_private(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    (tmp_path / "data.yaml").chmod(0o600)

    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert (tmp_path / "data.yaml").stat().st_mode & 0o777 == 0o600


# ── nothing is written outside the folder ────────────────────────────────────────────────────────────────────────

def _folder_and_outside(tmp_path):
    folder, outside = tmp_path / "dataset", tmp_path / "outside"
    folder.mkdir()
    outside.mkdir()
    return folder, outside


@pytest.mark.parametrize("fmt, name", [("yolo", "classes.txt"), ("yolo", "data.yaml"), ("coco", "annotations"),
                                       ("megadetector", "megadetector.json"), ("yolo", ".trapper-dataset.json")])
def test_a_file_or_folder_of_the_export_that_is_a_link_out_of_the_folder_is_refused_before_anything_is_written(
        tmp_path, fmt, name):
    folder, outside = _folder_and_outside(tmp_path)
    victim = outside / "important"
    victim.write_text("IMPORTANT") if name.endswith((".txt", ".yaml", ".json")) else victim.mkdir()
    (folder / name).symlink_to(victim)
    client = Client(_two())

    with pytest.raises(ValueError, match="is a link"):
        export_dataset(client, folder, 1, format=fmt)

    assert (victim.read_text() == "IMPORTANT") if victim.is_file() else list(victim.iterdir()) == []
    assert client.downloads == [] and not (folder / "images").exists()          # it did not even download


@pytest.mark.parametrize("name", ["images", "labels"])
def test_a_folder_that_the_images_or_the_labels_go_in_and_is_a_link_out_of_the_folder_is_refused(tmp_path, name):
    folder, outside = _folder_and_outside(tmp_path)
    (folder / name).symlink_to(outside)
    client = Client(_two())

    with pytest.raises(ValueError, match="is a link"):
        export_dataset(client, folder, 1, format="yolo")

    assert list(outside.iterdir()) == [] and client.downloads == []


def test_a_split_folder_that_is_a_link_out_of_the_folder_is_refused(tmp_path):
    folder, outside = _folder_and_outside(tmp_path)
    (folder / "images").mkdir()
    (folder / "images" / "train").symlink_to(outside)

    with pytest.raises(ValueError, match="is a link"):
        export_dataset(Client(_two()), folder, 1, format="yolo")

    assert list(outside.iterdir()) == []


def test_a_label_file_that_is_a_link_out_of_the_folder_is_refused_and_the_file_is_not_written(tmp_path):
    folder, outside = _folder_and_outside(tmp_path)
    victim = outside / "important.txt"
    victim.write_text("IMPORTANT")
    (folder / "labels" / "train").mkdir(parents=True)
    (folder / "labels" / "train" / "cam01_0001-1.txt").symlink_to(victim)

    with pytest.raises(ValueError, match="is a link"):
        export_dataset(Client(_two()), folder, 1, format="yolo")

    assert victim.read_text() == "IMPORTANT"


def test_a_folder_that_is_itself_a_link_is_the_dataset_folder(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "dataset").symlink_to(real)

    result = export_dataset(Client(_two()), tmp_path / "dataset", 1, format="yolo")

    assert result.images == 2 and (real / "classes.txt").is_file() and (real / "images" / "train").is_dir()


# ── the list of the files is not to be trusted ───────────────────────────────────────────────────────────────────

def test_a_list_of_files_that_was_put_there_does_not_make_the_export_remove_what_is_not_of_the_dataset(tmp_path):
    (tmp_path / "notes.txt").write_text("my notes")
    (tmp_path / "thesis").mkdir()
    (tmp_path / "thesis" / "draft.docx").write_text("draft")
    (tmp_path / "images" / "other").mkdir(parents=True)
    (tmp_path / "images" / "other" / "deep" / "x.jpg").parent.mkdir()
    (tmp_path / "images" / "other" / "deep" / "x.jpg").write_text("not a shape of the export")
    (tmp_path / ".trapper-dataset.json").write_text(json.dumps({"version": 1, "files": [
        "notes.txt", "thesis/draft.docx", "images/other/deep/x.jpg", "labels/notes.md", "annotations/other.json"]}))

    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert (tmp_path / "notes.txt").read_text() == "my notes" and (tmp_path / "thesis" / "draft.docx").is_file()
    assert (tmp_path / "images" / "other" / "deep" / "x.jpg").is_file()


@pytest.mark.parametrize("classes", ["Lynx pardinus", b"lynx", [1, 2], ["Lynx pardinus", None], 5])
def test_classes_must_be_a_list_of_names_and_not_a_text_that_would_be_one_class_per_letter(tmp_path, classes):
    with pytest.raises(ValueError, match="classes must be a list of names"):
        export_dataset(Client(_two()), tmp_path, 1, format="yolo", classes=classes)
    assert not tmp_path.exists() or list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name, value", [("val_fraction", "0.2"), ("val_fraction", None), ("val_fraction", float("nan")),
                                         ("min_confidence", "0.5"), ("min_confidence", 1.5), ("min_confidence", -0.1),
                                         ("min_confidence", True)])
def test_a_number_that_is_not_one_or_is_out_of_range_is_a_value_error_with_what_to_pass(tmp_path, name, value):
    with pytest.raises(ValueError, match=name):
        export_dataset(Client(_two()), tmp_path, 1, format="yolo", **{name: value})


def test_a_video_that_two_models_classified_is_counted_once_as_not_an_image(tmp_path):
    video = [_ai(1, 1, [("Lynx pardinus", [0.1, 0.1, 0.2, 0.2], 0.9)]), _ai(2, 1, [("Lynx pardinus", [0.1, 0.1, 0.2, 0.2], 0.8)])]
    for row in video:
        row.resource.mime = "video/mp4"
    other = _ai(3, 2, [("Lynx pardinus", [0.1, 0.1, 0.2, 0.2], 0.9)])
    other.resource.mime = "video/mp4"

    result = export_dataset(Client([], ais=video + [other]), tmp_path, 1, format="yolo", source="ai")

    assert result.skipped["not_image"] == 2 and result.images == 0          # two videos, not three rows


def test_a_species_that_is_the_text_none_is_no_species(tmp_path):
    result = export_dataset(Client([_classification(1, [_obs(1, species="None")])]), tmp_path, 1, format="yolo")

    assert result.classes == {"animal": 0}                                   # an animal of no known species


def test_a_second_run_without_the_images_keeps_the_ones_that_are_there_and_in_the_list(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    before = _names(tmp_path, "images/train")

    again = Client(_two())
    export_dataset(again, tmp_path, 1, format="yolo", download_images=False)

    assert _names(tmp_path, "images/train") == before and again.downloads == []         # not downloaded, not pruned
    listed = json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"]
    assert all(f"images/train/{n}" in listed for n in before)


def test_a_run_that_does_not_download_does_not_list_images_that_are_not_there_and_removes_nothing(tmp_path):
    result = export_dataset(Client(_two()), tmp_path, 1, format="yolo", download_images=False)

    assert result.images == 2 and not (tmp_path / "images").exists()
    listed = json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"]
    assert not [f for f in listed if f.startswith("images/")] and "classes.txt" in listed


# ── each file is looked at before the first download ─────────────────────────────────────────────────────────────

def _link_to_a_file_outside(folder, outside, relative):
    victim = outside / "important"
    victim.write_text("IMPORTANT")
    link = folder / relative
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(victim)
    return victim


@pytest.mark.parametrize("fmt, relative", [("yolo", "labels/train/cam01_0001-1.txt"),
                                           ("yolo", "images/train/cam01_0001-1.jpg"),
                                           ("coco", "annotations/instances_train.json"),
                                           ("coco", "images/train/cam01_0001-1.jpg"),
                                           ("megadetector", "images/cam01_0001-1.jpg")])
def test_a_link_out_of_the_folder_in_the_place_of_one_file_is_refused_before_any_download_or_any_write(
        tmp_path, fmt, relative):
    folder, outside = _folder_and_outside(tmp_path)
    victim = _link_to_a_file_outside(folder, outside, relative)
    client = Client(_two())

    with pytest.raises(ValueError, match="is a link"):
        export_dataset(client, folder, 1, format=fmt)

    assert client.downloads == []                                   # not one image was downloaded...
    assert not (folder / ".trapper-dataset.json").exists()          # ...and the list of files was not written
    assert victim.read_text() == "IMPORTANT"
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() or p.is_symlink()) == [relative]


@pytest.mark.parametrize("planted", ["images/../notes.txt", "labels/../notes.txt", "images/train/../../notes.txt",
                                     "labels/train/../../notes.txt",
                                     "annotations/../notes.txt", "images/./../notes.txt", "images//../notes.txt",
                                     "./notes.txt", "images/train/../../thesis/draft.docx"])
def test_a_planted_path_that_is_only_of_the_shape_once_it_is_simplified_removes_nothing(tmp_path, planted):
    (tmp_path / "notes.txt").write_text("my notes")
    (tmp_path / "thesis").mkdir()
    (tmp_path / "thesis" / "draft.docx").write_text("draft")
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "labels" / "train").mkdir(parents=True)
    (tmp_path / "annotations").mkdir()
    (tmp_path / ".trapper-dataset.json").write_text(json.dumps({"version": 1, "files": [planted]}))

    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert (tmp_path / "notes.txt").read_text() == "my notes" and (tmp_path / "thesis" / "draft.docx").is_file()


def test_the_paths_that_the_export_itself_writes_are_of_its_shape(tmp_path):
    from trapper_client.dataset_export import _is_ours

    for fmt in ("yolo", "coco", "megadetector"):
        folder = tmp_path / fmt
        export_dataset(Client(_many(6)), folder, 1, format=fmt, **({} if fmt == "megadetector" else {"val_fraction": 0.3}))
        listed = json.loads((folder / ".trapper-dataset.json").read_text())["files"]
        assert listed and all(_is_ours(path) for path in listed), [p for p in listed if not _is_ours(p)]


# ── no link in the folder ────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fmt, link, target", [
    ("yolo", "images/val", "images/train"),                        # the two splits would be one folder
    ("yolo", "labels/val", "labels/train"),
    ("yolo", "classes.txt", "data.yaml"),                          # one output would write over the other
    ("yolo", "images/train/cam01_0001-1.jpg", "notes.txt"),        # two images, or an image and a file of the user, as one
    ("yolo", "images/val/cam01_0001-1.jpg", "images/train/x.jpg"),
    ("coco", "annotations", "stash"),
    ("megadetector", "images/cam01_0001-1.jpg", "stash/not-there.jpg"),
    ("megadetector", "labels/train/old.txt", "notes.txt"),         # of another format: the cleanup goes there
    ("coco", ".trapper-dataset.json", "notes.txt"),
])
def test_a_link_inside_the_folder_is_refused_before_anything_is_downloaded_or_written(tmp_path, fmt, link, target):
    (tmp_path / "notes.txt").write_text("my notes")
    path, real = tmp_path / link, tmp_path / target
    for place in (path.parent, real.parent):
        place.mkdir(parents=True, exist_ok=True)
    path.symlink_to(real)
    before = sorted(tmp_path.rglob("*"))
    client = Client(_two())

    with pytest.raises(ValueError, match="is a link"):
        export_dataset(client, tmp_path, 1, format=fmt)

    assert client.downloads == [] and sorted(tmp_path.rglob("*")) == before
    assert (tmp_path / "notes.txt").read_text() == "my notes"


def test_a_link_that_is_not_of_the_export_is_left_alone(tmp_path):
    (tmp_path / "notes.txt").write_text("my notes")
    (tmp_path / "mine").symlink_to(tmp_path / "notes.txt")

    assert export_dataset(Client(_two()), tmp_path, 1, format="yolo").images == 2


# ── a folder is of one server ────────────────────────────────────────────────────────────────────────────────────

def test_a_folder_with_the_dataset_of_another_server_is_refused_and_left_as_it_was(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    other = Client(_two())
    other.base_url = "https://other.test"

    with pytest.raises(ValueError, match="of another server"):
        export_dataset(other, tmp_path, 1, format="megadetector")

    assert other.downloads == [] and {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_the_same_server_written_with_a_slash_at_the_end_is_the_same_one(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    client = Client(_two())
    client.base_url = "https://trapper.test/"

    assert export_dataset(client, tmp_path, 1, format="yolo").images == 2 and client.downloads == []


def test_an_empty_index_of_coco_is_on_the_list_before_it_is_written(tmp_path):
    real = dataset_export._write_text

    def cut(path, text):
        real(path, text)
        if Path(path).name == "instances_train.json":
            raise KeyboardInterrupt

    with mock.patch.object(dataset_export, "_split_of", lambda *a: "val"), mock.patch.object(dataset_export, "_write_text", cut):
        with pytest.raises(KeyboardInterrupt):
            export_dataset(Client(_two(), fail=(1, 2)), tmp_path, 1, format="coco", val_fraction=0.5)

    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert not (tmp_path / "annotations").exists()


# ── what the review of the pull request found ────────────────────────────────────────────────────────────────────

def _ai_nested(pk, final, boxes):
    """A model whose confidence is inside ``species`` and ``observation_type``, as a percentage (the new v2 shape)."""
    return AIClassification.model_validate({
        "pk": pk, "final_classification": final, "resource": _resource(final), "ai_provider": 1,
        "ai_provider_name": "model 1", "ai_run": "run-a", "project": 1, "approved": False,
        "dynamic_attrs": [{"pk": 100 + i, "observation_type": {"value": "animal", "confidence": percent},
                           "species": {"value": species, "confidence": percent}, "count": 1, "bbox": box}
                          for i, (species, box, percent) in enumerate(boxes)]})


def test_the_confidence_of_a_model_that_has_it_inside_the_species_is_the_one_that_min_confidence_looks_at(tmp_path):
    ais = [_ai_nested(54, 1, [("Lynx pardinus", [0.1, 0.1, 0.2, 0.2], 90), ("Lynx pardinus", [0.5, 0.5, 0.2, 0.2], 41)])]

    result = export_dataset(Client(ais=ais), tmp_path / "c", 1, source="ai", min_confidence=0.5)
    export_dataset(Client(ais=ais), tmp_path / "m", 1, source="ai", format="megadetector")

    assert result.boxes == 1 and result.skipped["low_confidence"] == 1                  # the box at 41 % is left out
    assert _json(tmp_path / "c" / "annotations" / "instances_train.json")["annotations"][0]["score"] == 0.9
    detections = _json(tmp_path / "m" / "megadetector.json")["images"][0]["detections"]
    assert sorted(d["conf"] for d in detections) == [0.41, 0.9]                         # and not 1.0 for what has a value


def test_a_confidence_just_below_the_threshold_is_not_rounded_up_to_it(tmp_path):
    ais = [_ai_nested(54, 1, [("Lynx pardinus", [0.1, 0.1, 0.2, 0.2], 49.6), ("Lynx pardinus", [0.5, 0.5, 0.2, 0.2], 50.4)])]

    result = export_dataset(Client(ais=ais), tmp_path, 1, source="ai", min_confidence=0.5)

    assert result.boxes == 1 and result.skipped["low_confidence"] == 1                  # 49.6 % is below 0.5
    assert _json(tmp_path / "annotations" / "instances_train.json")["annotations"][0]["score"] == 0.504


def test_an_image_that_could_not_be_removed_stays_on_the_list_for_the_next_export(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    real_unlink = Path.unlink

    def denied(self, *args, **kwargs):
        if self.name.startswith("cam01_0002"):
            raise PermissionError("denied")
        return real_unlink(self, *args, **kwargs)

    with mock.patch.object(Path, "unlink", denied):
        export_dataset(Client(_two()[:1]), tmp_path, 1, format="yolo")                  # the resource 2 is gone: stale
    listed = json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"]
    assert "images/train/cam01_0002-2.jpg" in listed and "labels/train/cam01_0002-2.txt" in listed   # to try again

    export_dataset(Client(_two()[:1]), tmp_path, 1, format="yolo")                       # the permission is back
    assert _names(tmp_path, "images/train") == {"cam01_0001-1.jpg"} and not (tmp_path / "labels/train/cam01_0002-2.txt").exists()
    assert "images/train/cam01_0002-2.jpg" not in json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"]


def test_megadetector_gives_the_ids_of_the_species_that_the_file_has_and_nothing_for_what_has_none(tmp_path):
    rows = [_classification(1, [_obs(1, species=None, observation_type="human", bbox=(0, 0, 1, 1)),
                                _obs(2, species=None, observation_type="vehicle", bbox=(0.1, 0.1, 0.2, 0.2))])]

    result = export_dataset(Client(rows), tmp_path, 1, format="megadetector")

    document = _json(tmp_path / "megadetector.json")
    assert result.classes == {} and document["classification_categories"] == {}
    assert document["detection_categories"] == {"2": "person", "3": "vehicle"}          # these ids are the format's own


def test_a_run_that_is_cut_after_the_labels_leaves_them_on_the_list_and_the_next_export_removes_them(tmp_path):
    real = dataset_export._write_text

    def cut(path, text):
        if Path(path).name == "data.yaml":
            raise OSError("disk full")
        return real(path, text)

    with mock.patch.object(dataset_export, "_write_text", cut):
        with pytest.raises(OSError):
            export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    assert (tmp_path / "labels/train/cam01_0001-1.txt").exists() and (tmp_path / "classes.txt").exists()

    export_dataset(Client(_two()), tmp_path, 1, format="megadetector")                  # another format: yolo is not wanted

    assert not (tmp_path / "labels").exists() and not (tmp_path / "classes.txt").exists()


@pytest.mark.parametrize("download_images", [True, False])
def test_an_image_that_was_there_already_is_used_and_never_removed_or_moved(tmp_path, download_images):
    mine = tmp_path / "images" / "train" / "cam01_0001-1.jpg"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(jpeg() + b"mine")

    first = export_dataset(Client(_two()), tmp_path, 1, format="yolo", download_images=download_images)
    listed = json.loads((tmp_path / ".trapper-dataset.json").read_text())["files"]
    with mock.patch.object(dataset_export, "_split_of", lambda *a: "val"):
        export_dataset(Client(_two()), tmp_path, 1, format="yolo", val_fraction=0.5)     # it changes split
    export_dataset(Client(_two()[1:]), tmp_path, 1, format="yolo")                       # and then it is left out

    assert first.images >= 1 and "images/train/cam01_0001-1.jpg" not in listed
    assert mine.read_bytes() == jpeg() + b"mine"


def test_the_user_and_password_of_the_server_are_not_written_in_the_folder(tmp_path):
    client = Client(_two())
    client.base_url = "https://alice:secret@TRAPPER.test:443/?key=secret"

    export_dataset(client, tmp_path, 1, format="yolo")

    text = (tmp_path / ".trapper-dataset.json").read_text()
    assert json.loads(text)["server"] == "https://trapper.test" and "secret" not in text and "alice" not in text
    assert export_dataset(Client(_two()), tmp_path, 1, format="yolo").images == 2        # the same server


@pytest.mark.parametrize("path", ["images/..\\notes.txt", "images/train/..\\..\\notes.txt", "labels/train\\..\\x.txt"])
def test_a_path_with_a_backslash_is_never_of_the_shape(path):
    from trapper_client.dataset_export import _is_ours

    assert not _is_ours(path)


def test_a_confidence_is_not_rounded_at_the_sixth_decimal():
    from trapper_client.schemas.user_classifications import _confidence

    assert float(_confidence(49.99996 / 100)) < 0.5 and _confidence("0.93") == "0.93" and _confidence(14.3 / 100) == "0.143"


@pytest.mark.parametrize("fmt", ["yolo", "megadetector"])
def test_a_download_that_comes_empty_is_a_failure_and_leaves_no_file(tmp_path, fmt):
    client = Client(_two())
    real = client.resources.download.side_effect

    def empty_for_the_first(pk, target, kind="original"):
        real(pk, target, kind)
        if pk == 1:
            target.write_bytes(b"")

    client.resources.download.side_effect = empty_for_the_first

    result = export_dataset(client, tmp_path, 1, format=fmt)

    assert not result.ok and list(result.failed) == [1] and "empty" in result.failed[1] and result.images == 1
    assert not list(tmp_path.rglob("cam01_0001-1.jpg"))


@pytest.mark.parametrize("download_images", [True, False])
def test_a_folder_where_an_image_goes_is_a_failure_of_that_image(tmp_path, download_images):
    (tmp_path / "images" / "train" / "cam01_0001-1.jpg").mkdir(parents=True)
    (tmp_path / "images" / "train" / "cam01_0001-1.jpg" / "mine.txt").write_text("mine")
    client = Client(_two())

    result = export_dataset(client, tmp_path, 1, format="yolo", download_images=download_images)

    assert list(result.failed) == [1] and "is a folder" in result.failed[1] and 1 not in client.downloads
    assert (tmp_path / "images" / "train" / "cam01_0001-1.jpg" / "mine.txt").read_text() == "mine"


# ── a folder that is used again (#347) ───────────────────────────────────────────────────────────────────────────

class _Killed(BaseException):
    """The process is gone: nothing else of the export runs."""


def _state(folder):
    return set(json.loads((folder / ".trapper-dataset.json").read_text())["files"])


_REPLACE = Path.replace


def _cut_moving(source, target):
    if source.suffix == ".jpg":
        raise _Killed()
    return _REPLACE(source, target)


def _cut_downloading(folder, pk, **options):
    """An export that is cut when it gets to the resource ``pk``."""
    client = Client(_two())
    real = client._download

    def cut(resource, target, kind="original"):
        if resource == pk:
            raise _Killed()
        return real(resource, target, kind)

    client.resources.download.side_effect = cut
    with pytest.raises(_Killed):
        export_dataset(client, folder, 1, format="yolo", max_workers=1, **options)


FIRST, SECOND = "images/train/cam01_0001-1.jpg", "images/train/cam01_0002-2.jpg"


def test_an_image_that_was_downloaded_before_a_cut_is_still_the_sdks(tmp_path):
    _cut_downloading(tmp_path, 2)
    assert FIRST not in _state(tmp_path)                     # the list was not written again...
    assert (tmp_path / ".trapper-dataset.journal").exists()  # ...the journal has it

    export_dataset(Client(_two()[1:]), tmp_path, 1, format="yolo")

    assert not (tmp_path / FIRST).exists() and not (tmp_path / ".trapper-dataset.journal").exists()


def test_an_image_put_where_a_cut_run_was_going_to_download_is_not_the_sdks(tmp_path):
    _cut_downloading(tmp_path, 2)
    mine = tmp_path / SECOND
    mine.write_bytes(jpeg() + b"mine")

    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    export_dataset(Client(_two()[:1]), tmp_path, 1, format="yolo")

    assert mine.read_bytes() == jpeg() + b"mine"


def test_a_run_cut_before_moving_an_image_does_not_lose_where_it_is(tmp_path):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo")
    with mock.patch.object(Path, "replace", autospec=True, side_effect=_cut_moving), \
            mock.patch.object(dataset_export, "_split_of", lambda *a: "val"), pytest.raises(_Killed):
        export_dataset(Client(_two()), tmp_path, 1, format="yolo", val_fraction=0.5, max_workers=1)

    again = Client(_two())
    with mock.patch.object(dataset_export, "_split_of", lambda *a: "val"):
        export_dataset(again, tmp_path, 1, format="yolo", val_fraction=0.5)

    assert again.downloads == [] and not _names(tmp_path, "images/train")
    assert len(_names(tmp_path, "images/val")) == 2


@pytest.mark.parametrize("fmt", ["yolo", "coco"])
def test_your_image_in_one_split_is_not_copied_to_the_other(tmp_path, caplog, fmt):
    mine = tmp_path / FIRST
    mine.parent.mkdir(parents=True)
    mine.write_bytes(jpeg() + b"mine")
    client = Client(_two())

    with mock.patch.object(dataset_export, "_split_of", lambda *a: "val"):
        result = export_dataset(client, tmp_path, 1, format=fmt, val_fraction=0.5)

    assert client.downloads == [2] and mine.read_bytes() == jpeg() + b"mine"
    assert not (tmp_path / "images/val/cam01_0001-1.jpg").exists() and result.splits == {"train": 1, "val": 1}
    assert FIRST not in _state(tmp_path) and "did not write" in caplog.text
    if fmt == "yolo":
        assert (tmp_path / "labels/train/cam01_0001-1.txt").exists()


def test_with_no_validation_split_an_image_of_yours_in_val_does_not_make_one(tmp_path):
    mine = tmp_path / "images/val/cam01_0001-1.jpg"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(jpeg() + b"mine")

    export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert "\nval:" not in (tmp_path / "data.yaml").read_text()


def test_an_image_of_yours_wins_over_a_copy_of_the_sdk_in_the_other_split(tmp_path, caplog):
    export_dataset(Client(_two()), tmp_path, 1, format="yolo", val_fraction=0.5)
    mine = tmp_path / "images/val/cam01_0001-1.jpg"
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.write_bytes(jpeg() + b"mine")
    assert (tmp_path / FIRST).exists()
    client = Client(_two())

    with mock.patch.object(dataset_export, "_split_of", lambda *a: "train"):
        result = export_dataset(client, tmp_path, 1, format="yolo", val_fraction=0.5)

    assert not (tmp_path / FIRST).exists() and mine.read_bytes() == jpeg() + b"mine"      # the SDK's copy is stale
    assert client.downloads == [] and result.splits == {"train": 1, "val": 1} and "did not write" in caplog.text
    assert "images/val/cam01_0001-1.jpg" not in _state(tmp_path)


def test_a_journal_that_cannot_be_written_does_not_fail_an_image_that_is_in_place(tmp_path):
    import builtins
    real_open = builtins.open

    def refuse(file, *args, **kwargs):
        if str(file).endswith(".journal"):
            raise OSError("read-only")
        return real_open(file, *args, **kwargs)

    with mock.patch.object(builtins, "open", refuse):
        result = export_dataset(Client(_two()), tmp_path, 1, format="yolo")

    assert result.ok and result.images == 2
