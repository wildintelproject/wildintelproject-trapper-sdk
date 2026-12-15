# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Check a CSV of locations or deployments on this side, before it is imported.

Trapper reads a table row by row and an import that fails half way can leave part of it in the project. These checks
find, without a request, what the server refuses (a missing column, an identifier twice, coordinates out of range, a
date that cannot be read, an end before the start) and what it accepts but is nearly always a mistake (two deployments
at the same place that overlap in time). Each finding says its row (as a spreadsheet shows it: the header is row 1) and
its column.

Example::

    from trapper_client.validation import validate_deployments_csv

    report = validate_deployments_csv("deployments.csv", create_locations=True)
    print(report)               # 2 errors and 1 warning in 120 rows
    report.raise_if_invalid()   # ValueError with every error, when there is one

The import methods use them: ``client.deployments.import_deployments(..., check_table=True)`` refuses an invalid table
before sending any chunk. ``preview_import()`` of both components adds what only the project knows (what exists already)
and says what each row would do, without sending anything: see :mod:`trapper_client.import_preview`.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Literal

from trapper_client.schemas.base import read_datetime

__all__ = ["Issue", "ValidationReport", "validate_locations_csv", "validate_deployments_csv"]

Severity = Literal["error", "warning"]

LOCATION_REQUIRED = ("locationID", "longitude", "latitude")
DEPLOYMENT_REQUIRED = ("deploymentID", "locationID", "deploymentStart")


def slugify(value: str) -> str:
    """The identifier as Trapper stores or compares it (Django's ``slugify``): ``"Don 01"`` and ``"don-01"`` are one.

    Returns:
        ASCII, lower case, with spaces and hyphens as one hyphen.
    """
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[-\s]+", "-", text).strip("-_")


@dataclass(frozen=True)
class Issue:
    """One thing found in a table.

    Attributes:
        severity: ``"error"``: Trapper refuses it. ``"warning"``: Trapper takes it, but it is probably a mistake.
        code: A short name for the kind of problem (``"missing_column"``, ``"duplicate"``, ``"out_of_range"``...).
        message: What is wrong, in a sentence.
        row: The row as a spreadsheet numbers it (the header is 1); ``None`` for the table as a whole.
        column: The column, if the problem is in one.
    """

    severity: Severity
    code: str
    message: str
    row: int | None = None
    column: str | None = None

    def __str__(self) -> str:
        where = "" if self.row is None else f"row {self.row}: "
        return f"{where}{self.message}"


@dataclass
class ValidationReport:
    """What was found in a table.

    Attributes:
        rows: How many rows of data the table has.
        issues: Every finding, in the order of the rows.
    """

    rows: int = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        """The findings that Trapper refuses."""
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        """The findings that are probably mistakes but that Trapper takes."""
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> bool:
        """``True`` when there is no error (there may be warnings)."""
        return not self.errors

    def __bool__(self) -> bool:
        return self.ok

    def __str__(self) -> str:
        def plural(n: int, word: str) -> str:
            return f"{n} {word}{'' if n == 1 else 's'}"

        head = f"{plural(len(self.errors), 'error')} and {plural(len(self.warnings), 'warning')} in {plural(self.rows, 'row')}"
        return "\n".join([head, *(f"  [{i.severity}] {i}" for i in self.issues[:50])]
                         + ([f"  ... and {len(self.issues) - 50} more"] if len(self.issues) > 50 else []))

    def raise_if_invalid(self) -> None:
        """Raise ``ValueError`` listing the errors (the first 20), if there is any."""
        if self.errors:
            shown = "\n".join(f"  {i}" for i in self.errors[:20])
            more = f"\n  ... and {len(self.errors) - 20} more" if len(self.errors) > 20 else ""
            raise ValueError(f"The table has {len(self.errors)} error(s); nothing was sent:\n{shown}{more}")

    def _add(self, severity: Severity, code: str, message: str, row: int | None = None, column: str | None = None) -> None:
        self.issues.append(Issue(severity, code, message, row, column))


def is_pk_text(value: str) -> bool:
    """Whether a cell is a primary key the SDK can read as an ``int``: ASCII digits only (``"²"`` and ``"١٠"`` are not)."""
    text = value.strip()
    return text.isascii() and text.isdigit()


def _read(file: str | Path, report: ValidationReport) -> tuple[list[str], list[dict[str, str]]]:
    """The header and the rows of a CSV (BOM allowed); an unreadable file is an error of the report."""
    try:
        with open(file, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            header = [name.strip() for name in (reader.fieldnames or [])]
            rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
    except FileNotFoundError:
        report._add("error", "no_file", f"file not found: {file}")
        return [], []
    except (UnicodeDecodeError, csv.Error) as exc:
        report._add("error", "unreadable", f"the file cannot be read as a UTF-8 CSV: {exc}")
        return [], []
    report.rows = len(rows)
    if not header:
        report._add("error", "empty", "the file has no header row")
    return header, rows


def _missing_columns(header: list[str], required: Iterable[str], report: ValidationReport) -> bool:
    missing = [name for name in required if name not in header]
    for name in missing:
        report._add("error", "missing_column", f"the column '{name}' is missing", column=name)
    return bool(missing)


def _number(value: str) -> float | None:
    try:
        number = float(value)
    except ValueError:
        return None
    return number if number == number and abs(number) != float("inf") else None


def _check_coordinates(row: dict[str, str], n: int, report: ValidationReport) -> None:
    """Longitude and latitude of a row: numbers, in range; a row that has neither is the caller's business."""
    for column, limit in (("longitude", 180.0), ("latitude", 90.0)):
        value = row.get(column, "")
        if not value:
            continue
        number = _number(value)
        if number is None:
            report._add("error", "not_a_number", f"{column} '{value}' is not a number", n, column)
        elif abs(number) > limit:
            report._add("error", "out_of_range", f"{column} {value} is out of range (within ±{limit:g})", n, column)
    if _number(row.get("longitude", "")) == 0 and _number(row.get("latitude", "")) == 0:
        report._add("warning", "null_island", "longitude and latitude are both 0: is the place missing?", n, "longitude")


def _check_uncertainty(row: dict[str, str], n: int, report: ValidationReport) -> None:
    value = row.get("coordinateUncertainty", "")
    if value:
        number = _number(value)
        if number is None or number < 1 or number != int(number):
            report._add("error", "invalid_value", f"coordinateUncertainty '{value}' is not a whole number of 1 or more",
                        n, "coordinateUncertainty")


def validate_locations_csv(file: str | Path) -> ValidationReport:
    """Check a CSV of locations, as ``import_locations()`` takes it.

    The columns ``locationID``, ``longitude`` and ``latitude`` are required. Checked: the identifiers are not empty
    nor repeated (``"Don 01"`` and ``"don-01"`` are the same one for Trapper), the coordinates are numbers within
    range, and ``coordinateUncertainty`` is a whole number of 1 or more. A place at 0, 0 is a warning.

    Args:
        file: The CSV.

    Returns:
        The :class:`ValidationReport`; nothing is sent to any server.
    """
    report = ValidationReport()
    header, rows = _read(file, report)
    if not header or _missing_columns(header, LOCATION_REQUIRED, report):
        return report
    seen: dict[str, int] = {}
    for n, row in enumerate(rows, start=2):
        identifier = row.get("locationID", "")
        if not identifier:
            report._add("error", "empty", "locationID is empty", n, "locationID")
        else:
            stored = slugify(identifier)
            if stored in seen:
                report._add("error", "duplicate", f"locationID '{identifier}' is the same as the one of row {seen[stored]}",
                            n, "locationID")
            seen.setdefault(stored, n)
        for column in ("longitude", "latitude"):
            if not row.get(column):
                report._add("error", "empty", f"{column} is empty", n, column)
        _check_coordinates(row, n, report)
        _check_uncertainty(row, n, report)
    return report


def _moment(value: str) -> datetime | str | None:
    """A date as a timezone-aware ``datetime`` (a table without a zone is read as UTC to compare), or the text if it cannot be read."""
    parsed = read_datetime(value)
    if isinstance(parsed, datetime):
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return parsed


def validate_deployments_csv(
    file: str | Path,
    create_locations: bool = False,
    update: bool = False,
    locations: Iterable[str] | None = None,
) -> ValidationReport:
    """Check a CSV of deployments, as ``import_deployments()`` takes it.

    Required: ``deploymentID``, ``locationID`` and ``deploymentStart``; also ``longitude`` and ``latitude`` with
    ``create_locations``, and ``_id`` with ``update``. Checked: the identifiers are not empty nor repeated, the dates
    can be read and the end is after the start, the coordinates are in range, and (with ``locations``) every
    ``locationID`` is one of the project's, unless ``create_locations`` creates it. Two deployments at the same location that
    overlap in time are a warning: Trapper takes them.

    Args:
        file: The CSV.
        create_locations: ``import_deployments(create_locations=True)``: the locations are created from the table.
        update: ``import_deployments(update=True)``: the table updates deployments, by ``_id``.
        locations: The ``locationID`` of the locations that exist in the project, to find a deployment whose location
            is not there. Without it, that is not checked.

    Returns:
        The :class:`ValidationReport`; nothing is sent to any server.
    """
    report = ValidationReport()
    header, rows = _read(file, report)
    required = list(DEPLOYMENT_REQUIRED) + (["longitude", "latitude"] if create_locations else []) + (["_id"] if update else [])
    if not header or _missing_columns(header, required, report):
        return report
    known = None if locations is None else {slugify(name) for name in locations}
    seen: dict[str, int] = {}
    by_location: dict[str, list[tuple[datetime, datetime | None, int]]] = {}
    for n, row in enumerate(rows, start=2):
        identifier = row.get("deploymentID", "")
        if not identifier:
            report._add("error", "empty", "deploymentID is empty", n, "deploymentID")
        else:
            stored = slugify(identifier)
            if stored in seen:
                report._add("error", "duplicate", f"deploymentID '{identifier}' is the same as the one of row {seen[stored]}",
                            n, "deploymentID")
            seen.setdefault(stored, n)
        place = row.get("locationID", "")
        if not place:
            report._add("error", "empty", "locationID is empty", n, "locationID")
        elif known is not None and not create_locations and slugify(place) not in known:
            report._add("error", "unknown_location", f"locationID '{place}' is not a location of the project", n, "locationID")
        if update and not is_pk_text(row.get("_id", "")):
            report._add("error", "invalid_value", f"_id '{row.get('_id', '')}' is not a primary key", n, "_id")
        if create_locations:
            for column in ("longitude", "latitude"):
                if not row.get(column):
                    report._add("error", "empty", f"{column} is empty (the location is created from it)", n, column)
        _check_coordinates(row, n, report)
        _check_uncertainty(row, n, report)

        start_text, end_text = row.get("deploymentStart", ""), row.get("deploymentEnd", "")
        start = _moment(start_text) if start_text else None
        end = _moment(end_text) if end_text else None
        if not start_text:
            report._add("error", "empty", "deploymentStart is empty", n, "deploymentStart")
        elif isinstance(start, str):
            report._add("error", "invalid_date", f"deploymentStart '{start_text}' is not a date", n, "deploymentStart")
        if end_text and isinstance(end, str):
            report._add("error", "invalid_date", f"deploymentEnd '{end_text}' is not a date", n, "deploymentEnd")
        if isinstance(start, datetime) and isinstance(end, datetime):
            if end <= start:
                report._add("error", "end_before_start",
                            f"deploymentEnd {end_text} is not after deploymentStart {start_text}", n, "deploymentEnd")
        if isinstance(start, datetime) and place and not isinstance(end, str):
            by_location.setdefault(slugify(place), []).append((start, end, n))

    for place, spans in by_location.items():
        spans.sort(key=lambda s: s[0])
        open_spans: list = []  # the earlier deployments still running when the next one starts, in row order
        for start_b, end_b, row_b in spans:
            open_spans = [span for span in open_spans if span[1] is None or span[1] > start_b]
            if open_spans:
                rows = [span[2] for span in open_spans]
                if len(rows) == 1:
                    text = f"the deployment overlaps the one of row {rows[0]} at the same location '{place}'" + (
                        " (that one has no end)" if open_spans[0][1] is None else "")
                else:
                    text = (f"the deployment overlaps the ones of rows {', '.join(map(str, rows))} at the same location "
                            f"'{place}'" + (" (some have no end)" if any(span[1] is None for span in open_spans) else ""))
                report._add("warning", "overlap", text, row_b, "deploymentStart")
            open_spans.append((start_b, end_b, row_b))
    report.issues.sort(key=lambda i: (i.row is None, i.row or 0))
    return report
