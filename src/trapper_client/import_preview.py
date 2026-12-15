# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Preview an import of locations or deployments: what each row would do, before anything is sent.

The local checks of :mod:`trapper_client.validation` find what is wrong in the table by itself. A preview adds what only
the project knows: whether a location or a deployment exists already, which Trapper's importers treat as follows (read in
its source):

Trapper imports a table in **one transaction**: with a single error, in a row or in the table as a whole, it imports
nothing. So the preview says ``create`` or ``update`` for the rows only when the whole table is ``ok``; otherwise a row
with an error is ``refused`` and every other row is ``blocked``.

* **Locations**: each ``locationID`` (in its stored, slugified form) must be new in the research project. One that exists
  makes Trapper refuse the **whole table**: the import only creates.
* **Deployments**: without ``update``, each ``deploymentID`` must be new in the research project (the whole table is
  refused otherwise); with ``update``, each ``_id`` must be a deployment of the project, and the row updates it. Without
  ``create_locations`` each ``locationID`` must be a location of the project, and all of them must have the time zone and
  the ``ignore_DST`` that the import is given; with ``create_locations`` each ``locationID`` must be new.

Example::

    preview = client.locations.preview_import("locations.csv", research_project=7)
    print(preview)                      # 40 locations: 38 to create
    if not preview.ok:
        for issue in preview.report.errors:
            print(issue)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping

from trapper_client.validation import (
    ValidationReport,
    _read,
    is_pk_text,
    slugify,
    validate_deployments_csv,
    validate_locations_csv,
)

__all__ = ["ImportPreview", "RowPlan", "preview_locations_table", "preview_deployments_table"]

CREATE = "create"
UPDATE = "update"
REFUSED = "refused"
BLOCKED = "blocked"


@dataclass(frozen=True)
class RowPlan:
    """What one row would do. ``action`` is:

    * ``"create"`` or ``"update"``: the row would create or update a record. Only when the table has **no error**: Trapper
      imports a table in one transaction, so with one error it imports nothing.
    * ``"refused"``: the row has an error of its own.
    * ``"blocked"``: the row has none, but the table has errors (in other rows, or in the table as a whole, such as a
      time zone that does not match), so Trapper would refuse it and the row would not be imported.

    ``key`` is the identifier of the row as Trapper stores it (the slugified ``locationID`` or ``deploymentID``);
    ``row`` counts as a spreadsheet does (the header is row 1).
    """

    row: int
    key: str
    action: str


@dataclass
class ImportPreview:
    """What an import would do, row by row, and what is wrong with it.

    Attributes:
        kind: ``"locations"`` or ``"deployments"``.
        plans: One :class:`RowPlan` for each row of the table.
        report: The findings: those of the local checks and those that come from comparing with the project
            (``already_exists``, ``unknown_id``, ``timezone_mismatch``, ...). Nothing is sent to any server.
    """

    kind: str
    plans: List[RowPlan] = field(default_factory=list)
    report: ValidationReport = field(default_factory=ValidationReport)

    @property
    def ok(self) -> bool:
        """``True`` when Trapper would take the table (no error; warnings may be)."""
        return self.report.ok

    def __bool__(self) -> bool:
        return self.ok

    @property
    def to_create(self) -> List[RowPlan]:
        """The rows that would create a location or a deployment: none unless the whole table is ``ok``."""
        return [p for p in self.plans if p.action == CREATE]

    @property
    def to_update(self) -> List[RowPlan]:
        """The rows that would update a deployment: none unless the whole table is ``ok``."""
        return [p for p in self.plans if p.action == UPDATE]

    @property
    def refused(self) -> List[RowPlan]:
        """The rows that have an error of their own."""
        return [p for p in self.plans if p.action == REFUSED]

    @property
    def blocked(self) -> List[RowPlan]:
        """The rows with no error that Trapper would not import either, because it refuses the table."""
        return [p for p in self.plans if p.action == BLOCKED]

    def raise_if_refused(self) -> None:
        """Raise ``ValueError`` listing the errors, if there is any (see :meth:`ValidationReport.raise_if_invalid`)."""
        self.report.raise_if_invalid()

    def to_dict(self) -> Dict[str, Any]:
        """The preview as plain data."""
        return {
            "kind": self.kind, "ok": self.ok,
            "plans": [{"row": p.row, "key": p.key, "action": p.action} for p in self.plans],
            "issues": [{"severity": i.severity, "code": i.code, "message": i.message, "row": i.row, "column": i.column}
                       for i in self.report.issues],
        }

    def __str__(self) -> str:
        def plural(n: int, word: str) -> str:
            return f"{n} {word}{'' if n == 1 else 's'}"

        total = plural(len(self.plans), self.kind[:-1])
        if self.ok:
            parts = []
            if self.to_create or not self.to_update:
                parts.append(f"{len(self.to_create)} to create")
            if self.to_update:
                parts.append(f"{len(self.to_update)} to update")
            head = f"{total}: " + ", ".join(parts)
        else:
            why = (f"{plural(len(self.refused), 'row')} with errors, {len(self.blocked)} others blocked"
                   if self.refused else "the error is of the table as a whole, not of a row")
            head = f"{total}: Trapper would refuse the table and import nothing ({why})"
        findings = [f"  [{i.severity}] {i}" for i in self.report.issues[:50]]
        more = [f"  ... and {len(self.report.issues) - 50} more"] if len(self.report.issues) > 50 else []
        return "\n".join([head, *findings, *more])


def _plans(preview: ImportPreview, keys: List[tuple[int, str]], update: bool = False) -> None:
    """One plan per row. Trapper imports a table in one transaction: with any error, in a row or in the table, nothing is
    imported, so a row with no error of its own is ``blocked``, not ``create``."""
    preview.report.issues.sort(key=lambda i: (i.row is None, i.row or 0))
    bad = {i.row for i in preview.report.errors if i.row is not None}
    fine = UPDATE if update else CREATE
    ok = preview.report.ok
    preview.plans = [RowPlan(n, key, REFUSED if n in bad else fine if ok else BLOCKED) for n, key in keys]


def preview_locations_table(file: str | Path, existing: Iterable[str]) -> ImportPreview:
    """Preview a CSV of locations against the ``locationID`` that the research project has.

    Args:
        file: The CSV, as ``import_locations()`` takes it.
        existing: The ``location_id`` of the locations of the research project (any spelling: they are compared as
            Trapper stores them).

    Returns:
        The :class:`ImportPreview`; nothing is sent to any server.
    """
    preview = ImportPreview("locations", report=validate_locations_csv(file))
    if any(i.code in ("missing_column", "no_file", "unreadable", "empty") and i.row is None for i in preview.report.issues):
        return preview
    have = {slugify(name) for name in existing}
    _, rows = _read(file, ValidationReport())
    keys = []
    for n, row in enumerate(rows, start=2):
        key = slugify(row.get("locationID", ""))
        keys.append((n, key))
        if key and key in have:
            preview.report._add("error", "already_exists", f"locationID '{row['locationID']}' exists already in the "
                                "research project: Trapper refuses the whole table (this import only creates locations)",
                                n, "locationID")
    _plans(preview, keys)
    return preview


def preview_deployments_table(
    file: str | Path,
    *,
    deployments: Mapping[int, str],
    locations: Mapping[str, tuple[str | None, bool | None]],
    timezone: str,
    update: bool = False,
    create_locations: bool = False,
    ignore_dst: bool = False,
) -> ImportPreview:
    """Preview a CSV of deployments against the deployments and the locations that the research project has.

    Args:
        file: The CSV, as ``import_deployments()`` takes it.
        deployments: The deployments of the research project: their primary key and ``deployment_id``.
        locations: The locations of the research project: their ``location_id``, with their time zone and
            ``ignore_DST`` (``None`` where the server does not say).
        timezone: The time zone given to the import.
        update: ``import_deployments(update=True)``.
        create_locations: ``import_deployments(create_locations=True)``.
        ignore_dst: ``import_deployments(ignore_dst=True)``.

    Returns:
        The :class:`ImportPreview`; nothing is sent to any server.
    """
    stored = {slugify(name): info for name, info in locations.items()}
    report = validate_deployments_csv(file, create_locations=create_locations, update=update,
                                      locations=None if create_locations else stored)
    preview = ImportPreview("deployments", report=report)
    if any(i.code in ("missing_column", "no_file", "unreadable", "empty") and i.row is None for i in report.issues):
        return preview
    have_ids = {slugify(name) for name in deployments.values()}
    _, rows = _read(file, ValidationReport())
    keys = []
    referenced: set[str] = set()
    for n, row in enumerate(rows, start=2):
        key = slugify(row.get("deploymentID", ""))
        keys.append((n, key))
        place = slugify(row.get("locationID", ""))
        if update:
            raw = row.get("_id", "")
            if is_pk_text(raw) and int(raw) not in deployments:
                report._add("error", "unknown_id", f"_id {raw} is not a deployment of the research project: "
                            "Trapper refuses the whole table", n, "_id")
        elif key and key in have_ids:
            report._add("error", "already_exists", f"deploymentID '{row['deploymentID']}' exists already in the research "
                        "project: Trapper refuses the whole table (use update=True and an _id column to change it)",
                        n, "deploymentID")
        if create_locations:
            if place and place in stored:
                report._add("error", "location_exists", f"locationID '{row['locationID']}' exists already in the research "
                            "project: with create_locations Trapper refuses the whole table", n, "locationID")
        elif place in stored:
            referenced.add(place)
    if referenced:
        zones = {stored[p][0] for p in referenced}
        flags = {stored[p][1] for p in referenced}
        if None not in zones and (len(zones) > 1 or zones != {timezone}):
            report._add("error", "timezone_mismatch", "the locations of the table have the time zone "
                        f"{', '.join(sorted(map(str, zones)))}, not only {timezone!r}, the one given to the import: "
                        "Trapper refuses the table")
        elif None not in flags and (len(flags) > 1 or flags != {ignore_dst}):
            report._add("error", "ignore_dst_mismatch", "the locations of the table do not all have ignore_DST="
                        f"{ignore_dst}, the value given to the import: Trapper refuses the table")
    _plans(preview, keys, update=update)
    return preview
