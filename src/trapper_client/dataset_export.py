# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Write a classification project as a dataset to train a detector or a classifier (**Trapper v2 only**).

The images of the project are downloaded and, beside them, their boxes are written in the layout of the format:

- ``"yolo"``: ``images/<split>/<image>`` and ``labels/<split>/<image>.txt`` (one line per box, ``class cx cy w h``,
  normalised), ``classes.txt`` and ``data.yaml`` (the file that Ultralytics reads; it has a ``val`` only if the export has
  a validation split, ``val_fraction``: the training images are never passed off as validation ones).
- ``"coco"``: ``images/<split>/<image>`` and ``annotations/instances_<split>.json`` (boxes in pixels, ``[x, y, w, h]``).
- ``"megadetector"``: ``images/<image>`` and ``megadetector.json``, the format of the batch output of MegaDetector
  (``images``, ``detection_categories``, ``classification_categories``; boxes normalised ``[x, y, w, h]``). It declares
  ``format_version`` ``"1.4"``, with the ``max_detection_conf`` of each image, which the current documentation of the
  format (1.6) no longer lists; the detections are in the order of the observations, not sorted by confidence.

A box is what Trapper stores on an observation: ``bbox = [x, y, w, h]``, normalised to 0-1, from the top left corner.
It comes from the **final classifications** (``source="human"``, the approved ones by default) or from the **AI
classifications** (``source="ai"``, with the confidence of each box; ``min_confidence`` drops the weak ones). The two
are not mixed: a person and a model do not draw the same box twice. An observation without a box is not a
detection and is left out, and a box that falls outside the image is clipped to it.

The class of a box is the species (its latin name) of an animal observation, and the observation type (``human``,
``vehicle``) of any other. The ids go in the order of ``classes`` if it is given (and a box of another class is
dropped), else in the alphabetical order of the names found, so the same project gives the same ids; they are in
``classes.txt``, ``data.yaml``, ``categories`` and ``classification_categories``, and in :class:`DatasetExport`
(``classes`` has the ids that are in the files: from 0 in YOLO and MegaDetector, from 1 in COCO).

The classifications and the boxes are read first (they are small and are kept in memory), then the images are
downloaded, a few at a time. A file that is there already is not downloaded again, so an interrupted export is continued
by running it again.

The folder keeps ``.trapper-dataset.json``, the server it is from and the list of the files that the SDK wrote in it. When
the folder is used again with other parameters (another ``seed``, another format, another ``classes``) the image that
changes split is moved, not downloaded again, and what no longer belongs to the dataset is removed, so a validation image
is never left in ``train`` too. A file that the SDK did not write, and so is not in that list, is never removed; that
includes an image that was in its place already, which is used as it is and never moved or removed: if the resource
would now go to the other split, it stays in the one where that image is, and a warning says so (copying it would have it
in ``train`` and in ``val``). An image is on the list only once it is in its place; while a run is in progress those are
noted in ``.trapper-dataset.journal``, so a run that is cut does not lose them (one that is killed between the moment an
image is in its place and the line that notes it leaves that image unlisted: it is then never moved or removed, and at
worst downloaded once more). The journal is trusted as much as the list is. The list
is a file on the disk and is not trusted blindly: it can only remove what is inside the folder and of the shape of what the
SDK writes (``images/``, ``labels/``, ``annotations/`` and the files at the top; a path with ``.``, ``..`` or an empty
segment is never of that shape). It cannot tell an image that the SDK wrote from a file of yours that has the same shape in
those folders, so a list that was put there can remove a photo of yours that is in ``images/<split>/``.

**Its own names.** ``classes.txt``, ``data.yaml``, ``megadetector.json``, ``annotations/instances_<split>.json`` and the
labels of the images are written by the export over whatever is at those paths, and are on its list from then on.

**No links.** The folder may itself be a link, but there can be none in the places the export uses (``images``,
``labels``, ``annotations``, the files at the top and all that is under them): it is a ``ValueError`` before anything is
downloaded or written. A link would make two names of the dataset one file or one folder. A folder that holds the dataset
of another server is refused too: the images have the same names there and they are not the same images.

An export changes the folder in place. Two at the same time in one folder are not supported, and one that fails or is cut
leaves the folder half changed (run it again, or export to a new folder if the previous dataset has to stay as it was).
"""
from __future__ import annotations

import json
import logging
import math
import mimetypes
import numbers
import os
import struct
import threading
import uuid
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence, Set, Tuple

import httpx

from trapper_client._redact import redact_text
from trapper_client.annotation_export import _existing_mode, _fields, _mode_of, _observation
from trapper_client.components._concurrency import run_concurrently
from trapper_client.components._downloads import safe_filename
from trapper_client.progress import Progress

__all__ = ["DatasetExport", "export_dataset"]

logger = logging.getLogger(__name__)

FORMATS = ("yolo", "coco", "megadetector")
SOURCES = ("human", "ai")
#: The categories of MegaDetector, by the type of an observation (anything else goes after them, in order).
_MD_CATEGORIES = {"animal": "1", "human": "2", "vehicle": "3"}
_MD_NAMES = {"animal": "animal", "human": "person", "vehicle": "vehicle"}


@dataclass(frozen=True)
class DatasetExport:
    """What :func:`export_dataset` wrote.

    Attributes:
        directory: The folder of the dataset.
        format: ``"yolo"``, ``"coco"`` or ``"megadetector"``.
        source: ``"human"`` or ``"ai"``.
        images: How many images are in the dataset.
        boxes: How many boxes.
        classes: The class ids, ``{name: id}``, as they are in the files: from 0 in YOLO and MegaDetector (where the
            species are the ``classification_categories``), from 1 in COCO.
        splits: How many images each split has (``{"train": 80, "val": 20}``; ``{"train": n}`` with no split).
        files: The annotation files that were written.
        skipped: What was left out and how many: ``not_image`` (a video or a sound), ``no_box`` (an image with no box,
            unless ``include_empty``), ``bad_box`` (a box that is not four numbers or has no area), ``other_class``
            (a box of a class that ``classes`` does not name) and ``low_confidence``.
        failed: The images that could not be downloaded, ``{resource pk: error}``; they are not in the dataset.
    """

    directory: Path
    format: str
    source: str
    images: int
    boxes: int
    classes: Dict[str, int]
    splits: Dict[str, int]
    files: List[Path]
    skipped: Dict[str, int] = field(default_factory=dict)
    failed: Dict[int, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """``True`` if every image was downloaded."""
        return not self.failed


@dataclass
class _Box:
    name: str            # the class
    kind: str            # the type of observation
    species: str | None
    bbox: Tuple[float, float, float, float]      # x, y, w, h, normalised
    confidence: float | None


@dataclass
class _Image:
    pk: int
    name: str
    mime: str | None
    boxes: List[_Box] = field(default_factory=list)
    file_name: str = ""
    split: str = "train"
    width: int | None = None
    height: int | None = None


def _box(value: Any) -> Tuple[float, float, float, float] | None:
    """A box ``[x, y, w, h]`` clipped to the image, or ``None`` if it is not four numbers or has no area."""
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x, y, w, h = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        return None
    x0, y0, x1, y1 = max(0.0, x), max(0.0, y), min(1.0, x + w), min(1.0, y + h)
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1 - x0, y1 - y0


def _kind_and_class(row: Mapping[str, Any]) -> Tuple[str, str, str | None]:
    """The type of the observation, its class and its species: an animal's class is its species, else its type."""
    kind = str(row.get("observation_type") or "").strip().lower() or "animal"
    species = row.get("species")
    species = str(species).strip() if species not in (None, "", "None") else None   # v1 writes a missing one as "None"
    if kind == "animal":
        return kind, species or "animal", species
    return kind, kind, species


def _is_image(resource: Any) -> bool:
    mime = getattr(resource, "mime", None) or getattr(resource, "mime_type", None)
    if mime:
        return str(mime).lower().startswith("image/")
    return getattr(resource, "resource_type", None) in (None, "I", "Image")


def _boxes_of(items: Sequence[Any], source: str, counts: Dict[str, int], min_confidence: float) -> List[_Box]:
    out = []
    for item in items or []:
        row = _observation(item)
        if row.get("bbox") in (None, "", []):
            continue
        box = _box(row["bbox"])
        if box is None:
            counts["bad_box"] += 1
            continue
        confidence = None
        if source == "ai":
            fields = _fields(item)
            # ``classification_confidence`` is the one the schema normalises (a v2 observation that has its confidence
            # inside ``species`` or ``observation_type`` has only this one); ``confidence`` is for what has no other
            confidence = fields.get("classification_confidence")
            if confidence in (None, ""):
                confidence = fields.get("confidence")
            try:
                confidence = None if confidence is None else float(confidence)
            except (TypeError, ValueError):
                confidence = None
            if confidence is not None and confidence < min_confidence:
                counts["low_confidence"] += 1
                continue
        kind, name, species = _kind_and_class(row)
        out.append(_Box(name, kind, species, box, confidence))
    return out


def _collect(client: Any, project: int, source: str, approved: bool | None, min_confidence: float,
             filters: Dict[str, Any], counts: Dict[str, int]) -> Dict[int, _Image]:
    """The images with their boxes, by resource pk, in the order they were read."""
    images: Dict[int, _Image] = {}
    not_images: set = set()
    if source == "human":
        query = dict(filters)
        if approved is not None:
            query.setdefault("approved", approved)
        rows: Any = client.classification_results.where(project=project, **query)
    else:
        rows = client.ai_classifications.where(project=project, **filters)
    for row in rows:
        resource = row.resource
        if resource is None or resource.pk is None:
            continue
        if not _is_image(resource):
            if resource.pk not in not_images:    # a resource, once: a video that two models classified is one video
                not_images.add(resource.pk)
                counts["not_image"] += 1
            continue
        image = images.get(resource.pk)
        if image is None:
            image = images[resource.pk] = _Image(
                resource.pk, getattr(resource, "name", None) or f"resource-{resource.pk}",
                getattr(resource, "mime", None) or getattr(resource, "mime_type", None))
        image.boxes.extend(_boxes_of(row.dynamic_attrs, source, counts, min_confidence))
    return images


def _extension(mime: str | None) -> str:
    extension = mimetypes.guess_extension((mime or "").split(";")[0].strip()) or ".jpg"
    return ".jpg" if extension == ".jpe" else extension


def _file_name(image: _Image) -> str:
    extension = _extension(image.mime)
    stem = safe_filename(image.name, fallback=f"resource-{image.pk}")
    if stem.lower().endswith(extension.lower()):
        stem = stem[: -len(extension)]
    return f"{stem}-{image.pk}{extension}"


def _split_of(pk: int, val_fraction: float, seed: int) -> str:
    """``"val"`` for the share of images that is held out, else ``"train"``; it depends on the resource and the seed."""
    if val_fraction <= 0:
        return "train"
    return "val" if (zlib.crc32(f"{seed}:{pk}".encode()) % 100000) / 100000 < val_fraction else "train"


def _image_size(path: Path) -> Tuple[int, int] | None:
    """The width and the height of a JPEG, PNG, GIF or WebP file, read from its header, or ``None``."""
    try:
        with open(path, "rb") as f:
            head = f.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                return struct.unpack(">II", head[16:24])
            if head[:6] in (b"GIF87a", b"GIF89a"):
                return struct.unpack("<HH", head[6:10])
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                kind = head[12:16]
                if kind == b"VP8X":
                    return (int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1)
                if kind == b"VP8L":
                    bits = int.from_bytes(head[21:25], "little")
                    return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
                if kind == b"VP8 ":
                    return (struct.unpack("<H", head[26:28])[0] & 0x3FFF, struct.unpack("<H", head[28:30])[0] & 0x3FFF)
                return None
            if head[:2] != b"\xff\xd8":
                return None
            f.seek(2)
            while True:
                marker = f.read(2)
                if len(marker) < 2 or marker[0] != 0xFF:
                    return None
                if marker[1] == 0xFF:  # fill bytes may come before a marker: this one is not it yet
                    f.seek(-1, os.SEEK_CUR)
                    continue
                if marker[1] in (0xD8, 0x01) or 0xD0 <= marker[1] <= 0xD7:
                    continue
                size = f.read(2)
                if len(size) < 2:
                    return None
                length = struct.unpack(">H", size)[0]
                if marker[1] in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    data = f.read(5)
                    height, width = struct.unpack(">HH", data[1:5])
                    return width, height
                f.seek(length - 2, os.SEEK_CUR)
    except (OSError, struct.error):
        return None


STATE = ".trapper-dataset.json"
#: The images that the run in progress has finished, one a line: what a run that is cut has not put in :data:`STATE`.
JOURNAL = ".trapper-dataset.journal"


#: The files at the top of a dataset folder that the SDK writes.
_TOP_FILES = frozenset({"classes.txt", "data.yaml", "megadetector.json"})

#: Everything that an export of any format may write, move or remove: there can be no link there.
_PLACES = (STATE, JOURNAL, "images", "labels", "annotations", *sorted(_TOP_FILES))


def _is_ours(relative: str) -> bool:
    """Whether a path from the dataset folder is of the shape of what the SDK writes (and so it may remove it).

    The path has to be written the way the SDK writes it: segments with a name, and no ``.``, ``..`` or empty one, which
    would let ``images/../notes.txt`` pass for a file of ``images/`` while it is another one.
    """
    if "\\" in relative:        # a separator on Windows: ``images/..\\notes.txt`` is not a file of ``images/``
        return False
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    if len(parts) == 1:
        return parts[0] in _TOP_FILES
    if parts[0] == "images":
        return len(parts) in (2, 3)                       # images/<image> (MegaDetector) or images/<split>/<image>
    if parts[0] == "labels":
        return len(parts) == 3 and parts[2].endswith(".txt")
    if parts[0] == "annotations":
        return len(parts) == 2 and parts[1].startswith("instances_") and parts[1].endswith(".json")
    return False


def _refuse_links(folder: Path) -> None:
    """Raise ``ValueError`` if there is a link in any of the places of the folder that an export uses (:data:`_PLACES`).

    A link would let the export write out of the folder, or make two names of the dataset one file or one folder (the
    ``val`` images that are the ``train`` ones). The folder itself may be a link. A path that is not where its name says
    counts too (a Windows junction is not a link for :func:`os.path.islink`).
    """
    root = os.path.realpath(folder)

    def look(path: Path) -> None:
        expected = os.path.join(root, os.path.relpath(path, folder))
        if os.path.islink(path) or os.path.normcase(os.path.realpath(path)) != os.path.normcase(expected):
            raise ValueError(f"{path} is a link, and there can be none in a dataset folder: nothing was written. "
                             "Remove it, or export to another folder")

    for place in _PLACES:
        path = folder / place
        if not os.path.lexists(path):
            continue
        look(path)
        for base, folders, files in os.walk(path):   # top down: a linked folder is refused before it is entered
            for name in [*folders, *files]:
                look(Path(base) / name)


def _inside(folder: Path, relative: Any) -> Path | None:
    """``folder / relative`` if it is a path inside the folder, else ``None`` (the state file is not to be trusted)."""
    if not isinstance(relative, str) or not relative or os.path.isabs(relative):
        return None
    path = folder / relative
    try:
        return path if path.resolve().is_relative_to(folder.resolve()) else None
    except OSError:
        return None


def _server_of(url: str) -> str:
    """``url`` as the name of a server: without user, password, query or fragment, which are not to be written down."""
    try:
        clean = httpx.URL(url).copy_with(userinfo=b"", query=None, fragment=None)
    except httpx.InvalidURL:
        return ""
    return str(clean).rstrip("/")


def _is_there(path: Path) -> bool:
    """Whether there is an image at ``path``: a file (not a folder) with something in it."""
    return path.is_file() and path.stat().st_size > 0


def _load_state(folder: Path) -> Tuple[set[str], str | None]:
    """The files that an earlier export wrote in the folder, as paths from it, and the server it was from."""
    try:
        data = json.loads((folder / STATE).read_text(encoding="utf-8"))
        server = data.get("server")
        # The list is a file on the disk: what it names is only trusted if it is inside the folder and of the shape of
        # what the SDK writes, so a list that was put there cannot make the export remove anything else.
        files = {r for r in [*data["files"], *_load_journal(folder)] if _inside(folder, r) is not None and _is_ours(r)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set(), None
    return files, _server_of(server) if isinstance(server, str) else None


def _load_journal(folder: Path) -> List[Any]:
    """The lines of the journal of a run that was cut. One that was cut in the middle of its writing is left out."""
    try:
        lines = (folder / JOURNAL).read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return []
    done = []
    for line in lines:
        try:
            done.append(json.loads(line))
        except ValueError:
            continue
    return done


def _save_state(folder: Path, owned: set[str], server: str) -> None:
    _write_text(folder / STATE, json.dumps({"version": 1, "server": server, "files": sorted(owned)}, indent=1))


def _relative(folder: Path, path: Path) -> str:
    return path.relative_to(folder).as_posix()


def _remove(folder: Path, stale: set[str]) -> Set[str]:
    """Remove the files of an earlier export that are not in this one, and the folders that are left empty.

    Returns the paths that could **not** be removed (no permission) and must stay on the list, so that the next export
    tries again.
    """
    kept: Set[str] = set()
    for relative in sorted(stale):
        path = _inside(folder, relative)    # whatever the caller passes, only what is its own
        if path is None or not _is_ours(relative) or path.is_dir():
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("%s was not removed: %s", path, exc)
            kept.add(relative)
            continue
        for parent in path.parents:
            if parent == folder:
                break
            try:
                parent.rmdir()
            except OSError:  # not empty
                break
    return kept


def _as_list(value: Any) -> List[Any] | None:
    """``list(value)``, or ``None`` if it is not something to go through."""
    try:
        return list(value)
    except TypeError:
        return None


def _write_text(path: Path, text: str) -> None:
    """Write a file whole or not at all, as ``export_annotations`` does (:func:`_refuse_links` saw that it is no link).

    A file that is there keeps its permission bits: a private ``data.yaml`` is not made wider by exporting again.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".{uuid.uuid4().hex}.part")
    created = False
    try:
        # "x", with the mode of the destination if it is there: the text is never in a file that others could read
        descriptor = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _mode_of(path))
        created = True
        with os.fdopen(descriptor, "w", encoding="utf-8") as out:
            out.write(text)
        mode = _existing_mode(path)   # one look: the umask may have narrowed the one it was created with
        if mode is not None:
            part.chmod(mode)
        part.replace(path)
    except BaseException:
        if created:   # a staging file that this call did not create is not its to remove
            part.unlink(missing_ok=True)
        raise


def _label_path(folder: Path, image: _Image) -> Path:
    """The label file of an image in YOLO (the one the export writes, and the one that is looked at before)."""
    return folder / "labels" / image.split / f"{Path(image.file_name).stem}.txt"


def _annotation_path(folder: Path, split: str) -> Path:
    """The annotation file of a split in COCO."""
    return folder / "annotations" / f"instances_{split}.json"


def _yolo(folder: Path, images: List[_Image], classes: Dict[str, int]) -> List[Path]:
    for image in images:
        lines = []
        for box in image.boxes:
            x, y, w, h = box.bbox
            lines.append(f"{classes[box.name]} {x + w / 2:.6f} {y + h / 2:.6f} {w:.6f} {h:.6f}")
        _write_text(_label_path(folder, image), "".join(line + "\n" for line in lines))
    names = sorted(classes, key=classes.get)
    _write_text(folder / "classes.txt", "".join(f"{name}\n" for name in names))
    splits = {image.split for image in images}
    lines = [f"path: {json.dumps(folder.resolve().as_posix())}", "train: images/train"]
    if "val" in splits:
        lines.append("val: images/val")
    else:   # no validation images: it does not say that the training ones are (a trainer that needs a val will say so)
        lines.append("# no val: export with val_fraction to hold out a share of the images for validation")
    lines.append("names:")
    lines += [f"  {classes[name]}: {json.dumps(name, ensure_ascii=False)}" for name in names]
    _write_text(folder / "data.yaml", "\n".join(lines) + "\n")
    return [folder / "classes.txt", folder / "data.yaml"]


def _coco(folder: Path, images: List[_Image], classes: Dict[str, int], source: str) -> List[Path]:
    files: List[Path] = []
    categories = [{"id": cid, "name": name} for name, cid in sorted(classes.items(), key=lambda kv: kv[1])]
    for split in sorted({image.split for image in images} or {"train"}):
        out_images, annotations = [], []
        for image in (i for i in images if i.split == split):
            out_images.append({"id": image.pk, "file_name": f"{split}/{image.file_name}",
                               "width": image.width, "height": image.height})
            for box in image.boxes:
                x, y, w, h = box.bbox
                width, height = image.width, image.height
                record = {"id": len(annotations) + 1, "image_id": image.pk, "category_id": classes[box.name],
                          "bbox": [round(x * width, 2), round(y * height, 2), round(w * width, 2), round(h * height, 2)],
                          "area": round(w * width * h * height, 2), "iscrowd": 0}
                if box.confidence is not None:
                    record["score"] = box.confidence
                annotations.append(record)
        path = _annotation_path(folder, split)
        _write_text(path, json.dumps({"info": {"description": f"Trapper, {source} classifications"},
                                      "images": out_images, "annotations": annotations, "categories": categories},
                                     ensure_ascii=False))
        files.append(path)
    return files


def _megadetector(folder: Path, images: List[_Image], classes: Dict[str, int]) -> List[Path]:
    kinds = sorted({box.kind for image in images for box in image.boxes},
                   key=lambda k: (k not in _MD_CATEGORIES, _MD_CATEGORIES.get(k, ""), k))
    ids, next_id = {}, 4
    for kind in kinds:
        if kind in _MD_CATEGORIES:
            ids[kind] = _MD_CATEGORIES[kind]
        else:
            ids[kind], next_id = str(next_id), next_id + 1
    out = []
    for image in images:
        detections = []
        for box in image.boxes:
            detection = {"category": ids[box.kind], "conf": 1.0 if box.confidence is None else box.confidence,
                         "bbox": [round(v, 6) for v in box.bbox]}
            if box.kind == "animal" and box.species:
                detection["classifications"] = [[str(classes[box.name]), detection["conf"]]]
            detections.append(detection)
        record: Dict[str, Any] = {"file": f"images/{image.file_name}", "detections": detections}
        if detections:
            record["max_detection_conf"] = max(d["conf"] for d in detections)
        out.append(record)
    species = {box.name for image in images for box in image.boxes if box.kind == "animal" and box.species}
    document = {"info": {"format_version": "1.4", "detector": "Trapper"},
                "detection_categories": {ids[kind]: _MD_NAMES.get(kind, kind) for kind in kinds},
                "classification_categories": {str(classes[name]): name for name in sorted(species, key=classes.get)},
                "images": out}
    path = folder / "megadetector.json"
    _write_text(path, json.dumps(document, ensure_ascii=False))
    return [path]


def _keep_in_the_split_of_your_image(folder: Path, image: _Image, previous: set[str]) -> None:
    """Leave the resource in the split where there is an image that the SDK did not write, instead of copying it.

    Downloading it to the split that it is given would have the same image in ``train`` and in ``val``. A copy that the
    SDK itself had put in the split that it was given is then stale: the export removes it.
    """
    def yours(split: str) -> bool:
        path = folder / "images" / split / image.file_name
        return _relative(folder, path) not in previous and _is_there(path)

    other = "val" if image.split == "train" else "train"
    if yours(other) and not yours(image.split):
        logger.warning("resource %s stays in %s, not in %s: images/%s/%s is an image that the SDK did not write",
                       image.pk, other, image.split, other, image.file_name)
        image.split = other


def export_dataset(
    client: Any,
    directory: str | Path,
    project: int,
    *,
    format: str = "coco",
    source: str = "human",
    approved: bool | None = True,
    min_confidence: float = 0.0,
    classes: Sequence[str] | None = None,
    include_empty: bool = False,
    val_fraction: float = 0.0,
    seed: int = 0,
    download_images: bool = True,
    max_workers: int = 4,
    progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
    **filters: Any,
) -> DatasetExport:
    """Download the images of a classification project and write their boxes in a training format.

    See the module's description for the layouts, where the boxes come from and how the classes are numbered.
    **Trapper v2 only.**

    Args:
        client: The client.
        directory: The folder of the dataset (created if it is not there).
        project: The classification project.
        format: ``"coco"`` (the default), ``"yolo"`` or ``"megadetector"``.
        source: ``"human"``, the final classifications, or ``"ai"``, the AI classifications.
        approved: With ``source="human"``, only the approved classifications (``True``), only the ones that are not
            (``False``), or all of them (``None``).
        min_confidence: With ``source="ai"``, leave out the boxes with less confidence than this.
        classes: The classes to keep, in the order of their ids. A box of another class is left out. By default every
            class found, in alphabetical order.
        include_empty: Also write the images that have no box, with no boxes. Take care: for a human source an image
            with no box is not necessarily an image with nothing in it, only one that nobody drew a box on.
        val_fraction: The share of the images (``0`` to ``1``) to hold out as ``val``; it is decided by the resource
            and ``seed``, so it is the same in every run. Not for MegaDetector, which has one file.
        seed: To vary which images are held out.
        download_images: ``False`` downloads nothing (the images that are in place already are used to read their size,
            which COCO needs). Those of an earlier export are still moved when their split changes, and removed when they
            no longer belong. The files that are there are never downloaded again.
        max_workers: How many images are downloaded at once.
        progress_callback: Told once per image (``task="export"``, ``unit="images"``).
        **filters: Filters of the list that is read, e.g. ``deployment=3`` or, with ``source="ai"``, ``ai_provider=1``
            (an image that has the classifications of several models gets the boxes of all of them: choose one).

    Returns:
        A :class:`DatasetExport`.

    Raises:
        UnsupportedVersionError: On Trapper v1.
        ValueError: A wrong ``format``, ``source``, ``val_fraction``, ``min_confidence``, ``classes`` (a text instead
            of a list of names) or ``max_workers``, ``val_fraction`` with MegaDetector, a link in the folder, a folder
            with the dataset of another server, or COCO where the size of an image cannot be known.

    Example::

        client.classification_results.export_dataset(1, "dataset/", format="yolo", val_fraction=0.2)
    """
    from trapper_client.components._annotations import require_new_api

    require_new_api(client, "export_dataset")
    if format not in FORMATS:
        raise ValueError(f"format must be one of {FORMATS}, not {format!r}")
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}, not {source!r}")
    if isinstance(val_fraction, bool) or not isinstance(val_fraction, numbers.Real) or not 0 <= val_fraction < 1:
        raise ValueError(f"val_fraction must be a number, at least 0 and less than 1, not {val_fraction!r}")
    if isinstance(min_confidence, bool) or not isinstance(min_confidence, numbers.Real) or not 0 <= min_confidence <= 1:
        raise ValueError(f"min_confidence must be a number from 0 to 1 (a fraction), not {min_confidence!r}")
    if classes is not None:
        names_given = None if isinstance(classes, (str, bytes)) else _as_list(classes)
        if names_given is None or not all(isinstance(name, str) for name in names_given):
            raise ValueError(f"classes must be a list of names, not {classes!r}")
        classes = names_given    # a generator is read once
    if format == "megadetector" and val_fraction:
        raise ValueError("megadetector has one file: it cannot hold out a validation split (val_fraction)")
    if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
        raise ValueError(f"max_workers must be a whole number of 1 or more, not {max_workers!r}")
    folder = Path(directory)
    counts = {"not_image": 0, "no_box": 0, "bad_box": 0, "other_class": 0, "low_confidence": 0}

    found = _collect(client, project, source, approved, min_confidence, filters, counts)
    if classes is not None:
        keep = list(dict.fromkeys(classes))
        for image in found.values():
            before = len(image.boxes)
            image.boxes = [b for b in image.boxes if b.name in keep]
            counts["other_class"] += before - len(image.boxes)
    selected = []
    for image in found.values():
        if not image.boxes and not include_empty:
            counts["no_box"] += 1
            continue
        selected.append(image)
    names = list(dict.fromkeys(classes)) if classes is not None else sorted({b.name for i in selected for b in i.boxes})
    ids = {name: index for index, name in enumerate(names)}
    file_ids = {name: index + 1 for name, index in ids.items()} if format == "coco" else ids   # COCO counts from 1
    for image in selected:
        image.file_name = _file_name(image)
        image.split = _split_of(image.pk, val_fraction, seed)

    progress = Progress(progress_callback, "export", len(selected), "images")
    progress.start()
    failed: Dict[int, str] = {}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        where = (lambda image: folder / "images" / image.file_name) if format == "megadetector" else (
            lambda image: folder / "images" / image.split / image.file_name)
        # Before anything is downloaded or written
        _refuse_links(folder)
        server = _server_of(str(client.base_url))
        previous, recorded = _load_state(folder)
        if recorded is not None and recorded != server:
            raise ValueError(f"{folder} holds the dataset of another server ({recorded or 'unreadable'}): nothing was "
                             "written. Export to another folder")
        if format != "megadetector" and val_fraction > 0:      # with no validation split, there is no other one to be in
            for image in selected:
                _keep_in_the_split_of_your_image(folder, image, previous)
        # A list may name a place where there is nothing (a run that was cut while it moved an image)
        earlier = {Path(r).name: r for r in sorted(previous) if r.startswith("images/") and _is_there(folder / r)}
        # The images that are the SDK's: the ones of an earlier export and the ones that it is going to download or move.
        # One that is in its place and not on the list was put there by someone else: it is used and never listed
        ours: Dict[int, str] = {}
        for image in selected:
            relative = _relative(folder, where(image))
            if relative in previous or (not _is_there(where(image))
                                        and (download_images or image.file_name in earlier)):
                ours[image.pk] = relative
        wanted = set(ours.values())
        if format == "yolo":
            wanted |= {_relative(folder, _label_path(folder, i)) for i in selected} | {"classes.txt", "data.yaml"}
        elif format == "coco":
            wanted |= {_relative(folder, _annotation_path(folder, s)) for s in {i.split for i in selected} or {"train"}}
        else:
            wanted.add("megadetector.json")
        # If this is cut, what it may have written under the SDK's own names is on the list. An image is not until it is
        # in its place (:data:`JOURNAL`): what is found there before that was not put by the SDK
        claimed = previous | {r for r in wanted if not r.startswith("images/")}
        _save_state(folder, claimed, server)
        (folder / JOURNAL).unlink(missing_ok=True)      # what it had is on the list now
        journal_lock = threading.Lock()

        def finished(image: _Image) -> None:
            relative = ours.get(image.pk)
            if relative is None or relative in previous:
                return
            try:
                with journal_lock, open(folder / JOURNAL, "a", encoding="utf-8") as journal:
                    journal.write(json.dumps(relative) + "\n")
            except OSError as exc:      # the image is in place: it is not a failed one, only one that is not noted
                logger.warning("%s was not noted in %s: %s", relative, JOURNAL, exc)

        def fetch(image: _Image) -> None:
            target = where(image)
            if target.is_dir():   # a download to a folder would write a file inside it
                raise OSError(f"{target} is a folder, where the image goes")
            if not target.exists():       # it may be there from an earlier export, in the other split: move it
                relative = earlier.get(image.file_name)
                old = None if relative is None else folder / relative
                if old is not None and old != target and old.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    old.replace(target)
                    finished(image)
            if _is_there(target):
                return
            if download_images:
                client.resources.download(image.pk, target, kind="original")
                if not _is_there(target):
                    target.unlink(missing_ok=True)
                    raise OSError(f"resource {image.pk}: the download is empty")
                finished(image)

        for image, _, error in run_concurrently(selected, fetch, max_workers, thread_name_prefix="trapper-dataset"):
            if error is not None:
                failed[image.pk] = redact_text(str(error))
                logger.warning("image of resource %s was not downloaded: %s", image.pk, failed[image.pk])
            progress.advance(1, status="failed" if error is not None else "done", resource=image.pk)
        selected = [i for i in selected if i.pk not in failed]
        if format == "coco" and not selected:   # it writes an empty index of train, whatever split the images were of
            wanted.add(_relative(folder, _annotation_path(folder, "train")))
            _save_state(folder, claimed | {_relative(folder, _annotation_path(folder, "train"))}, server)
        for image in selected:
            size = _image_size(where(image))
            image.width, image.height = size if size else (None, None)
        if format == "coco":
            unknown = [i.file_name for i in selected if i.width is None]
            if unknown:
                raise ValueError(
                    f"COCO needs the size of every image in pixels and it could not be read for {len(unknown)} "
                    f"(for example {unknown[0]}): leave download_images=True, or have the images in place")
        labels: List[Path] = []
        if format == "yolo":
            files = _yolo(folder, selected, ids)
            labels = [_label_path(folder, i) for i in selected]
        elif format == "coco":
            files = _coco(folder, selected, file_ids, source)
        else:
            # the detection categories are the ones of the format (animal, person, vehicle); the ids that the file has of
            # its own are the ones of the species, so those are the ones the result gives
            species = [n for n in names if any(b.name == n and b.kind == "animal" and b.species
                                               for i in selected for b in i.boxes)]
            file_ids = {name: index for index, name in enumerate(species)}
            files = _megadetector(folder, selected, file_ids)
        written = [*files, *labels] + [where(i) for i in selected if i.pk in ours]
        owned = {_relative(folder, p) for p in written if p.exists()}
        _save_state(folder, owned | _remove(folder, previous - owned), server)
        (folder / JOURNAL).unlink(missing_ok=True)
    except BaseException:
        progress.finish(ok=False)
        raise
    progress.finish(ok=not failed)
    splits: Dict[str, int] = {}
    for image in selected:
        splits[image.split] = splits.get(image.split, 0) + 1
    return DatasetExport(folder, format, source, len(selected), sum(len(i.boxes) for i in selected), file_ids,
                         splits or {"train": 0}, files, counts, failed)
