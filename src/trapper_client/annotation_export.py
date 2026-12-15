# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Write the annotations of a classification project as JSONL or CSV (**Trapper v2 only**).

One record per **classification** (the result of one resource) in JSONL, with its observations nested. One row per
**observation** in CSV, with the columns of the record repeated; a classification without observations (a blank) is
one row with the observation columns empty. Optionally the resource (name, date, deployment) and the predictions of
the AI models are added.

The classifications are read page by page and written as they come, so a project of tens of thousands does not sit in
memory. The only thing kept is, with ``include_predictions=True``, a compact index of the AI classifications by
resource: it is one read of ``ai_classifications`` for the whole export, not one request per row.

The fields are Trapper's own names. A JSONL record is::

    {"classification": 12, "project": 1, "approved": true, "approved_by": "ana", "approved_at": "...",
     "updated_at": "...", "resource": 5 | {...},
     "observations": [{"observation": 31, "observation_type": "animal", "species": "Lynx pardinus", "count": 1,
                       "sex": "unknown", "age": "adult", "behaviour": "undefined", "individual_id": null,
                       "bbox": [x, y, w, h], "observation_level": "group", "first_frame_index": 0, "distance": null,
                     "attrs": {"collar": "yes"}, "attr_confidence": null}],
     "predictions": [{"ai_classification": 54, "ai_provider": 1, "ai_provider_name": "...", "ai_run": "...",
                      "observations": [{"observation": 28, ..., "confidence": 0.93,
                                        "predictions": [{"attribute_type": "species", "value": "Lynx pardinus",
                                                         "numeric_value": null, "species": "Lynx pardinus",
                                                         "label": "", "confidence": 0.93, "tier": "direct",
                                                         "is_winner": true, "stage_order": 0, "ai_provider": 1,
                                                         "ai_provider_name": "...", "ai_run": "...",
                                                         "created_at": "...",
                                                         "candidates": [{"label": "", "value": "Lynx lynx",
                                                                         "species": "Lynx lynx",
                                                                         "confidence": 0.05}]}]}]}]}

``resource`` is the primary key, or with ``include_resource=True`` an object with ``pk``, ``name``, ``resource_type``,
``mime``, ``date_recorded``, ``deployment`` (its pk), ``deployment_id`` (its readable id) and ``url``.
``predictions`` is there only with ``include_predictions=True``.

In CSV the columns are the ones of the record, then those of the observation: ``classification, project, approved,
approved_by, approved_at, updated_at, resource``, the ``resource_*`` columns (``include_resource``), ``observation,
observation_type, species, count, sex, age, behaviour, individual_id, bbox, observation_level, first_frame_index,
distance, attrs, attr_confidence`` and, with ``include_predictions``, ``predictions``. ``bbox``, ``attrs``,
``attr_confidence`` and ``predictions`` are JSON texts (``attrs`` holds the custom attributes of the project's
classificator, which are different in every project: one column keeps the header fixed).
"""
from __future__ import annotations

import csv
import json
import os
import stat
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping

from trapper_client.progress import Progress

__all__ = ["AnnotationExport", "export_annotations"]

_RECORD_COLUMNS = ["classification", "project", "approved", "approved_by", "approved_at", "updated_at", "resource"]
_RESOURCE_COLUMNS = ["name", "resource_type", "mime", "date_recorded", "deployment", "deployment_id", "url"]
_OBSERVATION_COLUMNS = ["observation", "observation_type", "species", "count", "sex", "age", "behaviour",
                        "individual_id", "bbox", "observation_level", "first_frame_index", "distance", "attrs",
                        "attr_confidence"]
#: What is a JSON text in CSV: a list or a dict does not fit in a cell.
_JSON_CELLS = ("bbox", "attrs", "attr_confidence")
#: Keyed by the name of a custom attribute, which may be "value": never read as a ``{"value": x}`` wrapper.
_MAPS = frozenset({"attrs", "attr_confidence"})
#: A cell that starts with one of these is a formula for a spreadsheet.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_PREDICTION_FIELDS = ["attribute_type", "value", "numeric_value", "species", "label", "confidence", "tier",
                      "is_winner", "stage_order", "ai_provider", "ai_provider_name", "ai_run", "created_at"]
_ALTERNATIVE_FIELDS = ["label", "value", "species", "confidence"]
_FORMATS = ("jsonl", "csv")


@dataclass(frozen=True)
class AnnotationExport:
    """What :func:`export_annotations` wrote.

    Attributes:
        path: The file.
        format: ``"jsonl"`` or ``"csv"``.
        classifications: How many classifications (records of the JSONL).
        rows: How many lines were written: the same as ``classifications`` in JSONL, one per observation in CSV.
    """

    path: Path
    format: str
    classifications: int
    rows: int


def _plain(value: Any) -> Any:
    """A value of an observation as plain data: a ``{"value": x}`` wrapper (``DynamicAttrValue``) gives ``x``."""
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping) and set(value) == {"value"}:
        return value["value"]
    return value


def _fields(item: Any) -> Dict[str, Any]:
    """The fields of an observation, a model or a dict, as a dict of plain data (the extras of a model included)."""
    raw = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item)
    return {key: value if key in _MAPS else _plain(value) for key, value in raw.items()}


def _count(value: Any) -> Any:
    """The count as a number when it is one (Trapper sends it as text)."""
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return value


def _observation(item: Any) -> Dict[str, Any]:
    data = _fields(item)
    row = {"observation": data.get("pk", data.get("id"))}
    for name in _OBSERVATION_COLUMNS[1:]:
        row[name] = data.get(name)
    row["count"] = _count(row["count"])
    return row


def _read(row: Mapping[str, Any], name: str) -> Any:
    """A field of a prediction or of an alternative; ``species`` (an object on the server) is its latin name."""
    value = _plain(row.get(name))
    if name == "species" and isinstance(value, Mapping):
        return value.get("latin_name") or value.get("display_name") or value.get("english_name")
    return value


def _predictions(data: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The predictions behind an observation: what the model said of each attribute, and the alternatives it gave.

    The alternatives (``candidates``) are inside each prediction, and the server fills them only when asked
    (``with_candidates=True``); with none they are ``None``.
    """
    out = []
    for prediction in data.get("predictions") or []:
        row = {name: _read(prediction, name) for name in _PREDICTION_FIELDS}
        alternatives = prediction.get("candidates")
        row["candidates"] = None if alternatives is None else [
            {name: _read(a, name) for name in _ALTERNATIVE_FIELDS} for a in alternatives]
        out.append(row)
    return out


def _prediction(ai: Any) -> Dict[str, Any]:
    """One AI classification, compact: who made it and what each of its observations says."""
    observations = []
    for item in ai.dynamic_attrs or []:
        data = _fields(item)
        row = _observation(item)
        row["confidence"] = data.get("confidence")
        row["predictions"] = _predictions(data)
        observations.append(row)
    return {"ai_classification": ai.pk, "ai_provider": ai.ai_provider, "ai_provider_name": ai.ai_provider_name,
            "ai_run": ai.ai_run, "observations": observations}


def _resource(resource: Any) -> Dict[str, Any]:
    data = _fields(resource)
    return {"pk": data.get("pk", data.get("id")), **{name: data.get(name) for name in _RESOURCE_COLUMNS}}


def _record(classification: Any, include_resource: bool, predictions: Mapping[Any, list] | None) -> Dict[str, Any]:
    resource = classification.resource
    record: Dict[str, Any] = {
        "classification": classification.pk, "project": classification.project,
        "approved": classification.approved, "approved_by": classification.approved_by_name,
        "approved_at": _plain(getattr(classification, "approved_at", None)),
        "updated_at": _plain(classification.updated_at),
        "resource": _resource(resource) if include_resource else resource.pk,
        "observations": [_observation(item) for item in classification.dynamic_attrs or []],
    }
    if predictions is not None:
        record["predictions"] = _predictions_of(predictions, classification)
    return record


def _csv_rows(record: Mapping[str, Any]) -> Iterator[Dict[str, Any]]:
    """The rows of a record: one per observation, or one with the observation empty (a blank)."""
    base = {name: record[name] for name in _RECORD_COLUMNS if name != "resource"}
    resource = record["resource"]
    if isinstance(resource, Mapping):
        base["resource"] = resource["pk"]
        base.update({f"resource_{name}": resource[name] for name in _RESOURCE_COLUMNS})
    else:
        base["resource"] = resource
    if "predictions" in record:
        base["predictions"] = json.dumps(record["predictions"], ensure_ascii=False)
    for observation in record["observations"] or [{}]:
        row = {**base, **observation}
        for name in _JSON_CELLS:
            if row.get(name):
                row[name] = json.dumps(row[name], ensure_ascii=False)
            elif name in row:
                row[name] = ""
        yield row


def _spreadsheet_safe(row: Dict[str, Any]) -> Dict[str, Any]:
    """Put a ``'`` before a text cell that starts like a formula, so a spreadsheet shows it and does not run it."""
    return {name: f"'{value}" if isinstance(value, str) and value.startswith(_FORMULA_START) else value
            for name, value in row.items()}


def _csv_header(include_resource: bool, include_predictions: bool) -> List[str]:
    columns = list(_RECORD_COLUMNS)
    if include_resource:
        columns += [f"resource_{name}" for name in _RESOURCE_COLUMNS]
    columns += _OBSERVATION_COLUMNS
    return columns + (["predictions"] if include_predictions else [])


def _format_of(file: Path, format: str | None) -> str:
    chosen = (format or file.suffix.lstrip(".")).lower()
    if chosen not in _FORMATS:
        raise ValueError(f"format must be one of {_FORMATS}; {format!r} given and the suffix of {file.name!r} says "
                         f"nothing: pass format=")
    return chosen


def _index_predictions(client: Any, project: int, ai_provider: int | None, ai_run: str | None) -> Dict[Any, list]:
    """The AI classifications of the project, compact, by the classification they predict.

    The key is ``("classification", pk)``. One that Trapper sends without ``final_classification`` is found by its
    resource instead, ``("resource", pk)``: a classification project has one final classification per resource.
    """
    filters = {k: v for k, v in (("ai_provider", ai_provider), ("ai_run", ai_run)) if v is not None}
    index: Dict[Any, list] = defaultdict(list)
    for ai in client.ai_classifications.where(project=project, with_candidates=True, **filters):
        if ai.final_classification is not None:
            index[("classification", ai.final_classification)].append(_prediction(ai))
        elif ai.resource is not None and ai.resource.pk is not None:
            index[("resource", ai.resource.pk)].append(_prediction(ai))
    return index


def _predictions_of(index: Mapping[Any, list], classification: Any) -> list:
    return [*index.get(("classification", classification.pk), []),
            *index.get(("resource", classification.resource.pk), [])]


def _existing_mode(target: Path) -> int | None:
    """The permission bits of the destination, or ``None`` if it is not there (or cannot be read)."""
    try:
        return stat.S_IMODE(target.stat().st_mode)
    except OSError:
        return None


def _mode_of(target: Path) -> int:
    """The permission bits of the destination if it exists, else the usual ones for a new file (the umask applies)."""
    mode = _existing_mode(target)
    return 0o666 if mode is None else mode


def export_annotations(
    client: Any,
    file: str | Path,
    project: int,
    *,
    format: str | None = None,
    include_predictions: bool = False,
    include_resource: bool = False,
    ai_provider: int | None = None,
    ai_run: str | None = None,
    spreadsheet_safe: bool = True,
    progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
    **filters: Any,
) -> AnnotationExport:
    """Write the classifications of a project as JSONL (one record each) or CSV (one row per observation).

    Args:
        client: The client.
        file: Where to write. It is written to a staging file beside it and moved into place when whole, so a failure
            while writing leaves nothing at ``file`` (and keeps the file that was there). The move is the commit
            point: an exception that a ``progress_callback`` raises on the last event comes after it, with the new file
            in place. If ``file`` exists, its permission bits are kept (its owner, group and ACLs are not): the new
            file is created with that mode. A symbolic link is written through: the file it points to is the one that
            is replaced, and the link stays.
        project: The classification project.
        format: ``"jsonl"`` or ``"csv"``. By default, the suffix of ``file``.
        include_predictions: Add what the AI models said about each resource (see the module's description).
        include_resource: Add the resource (name, date, deployment, ...) instead of its primary key only.
        ai_provider: With ``include_predictions``, only the predictions of this model.
        ai_run: With ``include_predictions``, only the predictions of this run.
        spreadsheet_safe: In CSV, put a ``'`` before a text cell that starts with ``=``, ``+``, ``-``, ``@``, a tab or
            a return, which a spreadsheet would run as a formula (the text is free: an individual id, a name). Pass
            ``False`` to write the text as it is. JSONL is never changed.
        progress_callback: Told, once per classification written, ``task="export"``, ``unit="classifications"``.
        **filters: Filters of ``classification_results.where()``, e.g. ``approved=True`` or ``deployment=4``.

    Returns:
        An :class:`AnnotationExport`.

    Raises:
        UnsupportedVersionError: On Trapper v1.
        ValueError: ``format`` is neither ``jsonl`` nor ``csv`` (and the suffix does not say), or ``ai_provider`` /
            ``ai_run`` without ``include_predictions``.
    """
    from trapper_client.components._annotations import require_new_api

    require_new_api(client, "export_annotations")
    requested = Path(file)
    chosen = _format_of(requested, format)
    # A link is written through, like ``open(link, "w")`` does: the staging file and the replacement are beside the
    # file it points to, with its folder and its mode, and the link stays a link.
    target = requested.resolve() if requested.is_symlink() else requested
    if (ai_provider is not None or ai_run is not None) and not include_predictions:
        raise ValueError("ai_provider and ai_run only choose which predictions to add: pass include_predictions=True")
    predictions = _index_predictions(client, project, ai_provider, ai_run) if include_predictions else None
    progress = Progress(progress_callback, "export", unit="classifications")
    target.parent.mkdir(parents=True, exist_ok=True)
    # One staging file per export, beside the destination: two exports to the same path do not share it. Its name does
    # not come from the destination's, which may already be as long as a name can be.
    part = target.with_name(f".{uuid.uuid4().hex}.part")
    created = False
    classifications = rows = 0
    progress.start()
    try:
        # "x": it must not be a file that is there. It is created with the mode of the destination if it exists, so a
        # private file is never written to with wider access while the export runs.
        descriptor = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _mode_of(target))
        created = True
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as out:
            writer = None
            if chosen == "csv":
                writer = csv.DictWriter(out, _csv_header(include_resource, include_predictions), extrasaction="ignore")
                writer.writeheader()
            for classification in client.classification_results.where(project=project, **filters):
                record = _record(classification, include_resource, predictions)
                if writer is None:
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    rows += 1
                else:
                    for row in _csv_rows(record):
                        writer.writerow(_spreadsheet_safe(row) if spreadsheet_safe else row)
                        rows += 1
                classifications += 1
                progress.advance(1)
        mode = _existing_mode(target)  # one look: a destination that went away since is not given a mode it never had
        if mode is not None:  # the umask may have narrowed the mode it was created with: set exactly the destination's
            part.chmod(mode)
        part.replace(target)
    except BaseException:
        if created:  # a staging file that this export did not create is not its to remove
            part.unlink(missing_ok=True)
        progress.finish(ok=False)
        raise
    progress.finish(ok=True)
    return AnnotationExport(requested, chosen, classifications, rows)
