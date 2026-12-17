# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Set the capture method of imported deployments, which Trapper's importer does not read (the new API only)."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List

from trapper_client import err
from trapper_client.components.tasks import task_id_of
from trapper_client.validation import slugify

if TYPE_CHECKING:
    from trapper_client.components.deployments import DeploymentsComponent

COLUMN = "captureMethod"
#: The values of Camtrap DP, and the number Trapper stores for each.
METHODS = {"activityDetection": 1, "timeLapse": 2}


def read_capture_methods(file: str | Path, update: bool) -> List[Dict[str, Any]]:
    """The rows of a deployments CSV that need their capture method set after the import.

    Changing a deployment makes Trapper rebuild its ``deploymentID`` as ``<code>-<locationID>`` (the importer takes
    the code from the ID), so a row whose ID would change is refused.

    Without ``update`` only ``timeLapse`` rows do: activity detection is what Trapper gives a new deployment.

    Raises:
        ValueError: The column is missing, a value is not one of Camtrap DP, or setting it would rename a deployment.

    Returns:
        One ``{"deployment_id", "pk", "method"}`` per row; ``pk`` is the ``_id`` of an update, else ``None``.
    """
    with open(file, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
        header = [name.strip() for name in (reader.fieldnames or [])]
    if COLUMN not in header:
        raise ValueError(f"apply_capture_method=True: the CSV has no {COLUMN!r} column")
    found: List[Dict[str, Any]] = []
    renamed: List[str] = []
    for number, row in enumerate(rows, start=2):
        value = row.get(COLUMN, "")
        if not value:
            continue
        if value not in METHODS:
            raise ValueError(f"row {number}: {COLUMN} {value!r} is not one of {', '.join(METHODS)}")
        if not update and value == "activityDetection":
            continue
        identifier, location = slugify(row.get("deploymentID", "")), slugify(row.get("locationID", ""))
        if slugify(f"{identifier.replace(f'-{location}', '')}-{location}") != identifier:
            renamed.append(f"row {number}: {row.get('deploymentID', '')!r}")
        pk = row.get("_id", "")
        found.append({
            "deployment_id": row.get("deploymentID", ""),
            "pk": int(pk) if update and pk.isdigit() else None,
            "method": value,
        })
    if renamed:
        raise ValueError(
            "apply_capture_method=True: Trapper would rename these deployments when their capture method is set; "
            "their deploymentID must end with -<locationID>: " + "; ".join(renamed[:5]))
    return found


def apply_capture_methods(
    component: "DeploymentsComponent",
    response: Any,
    rows: List[Dict[str, Any]],
    research_project: int,
    timeout: float,
) -> None:
    """Wait for the import task of ``response`` and set the capture method of its ``rows``.

    Raises:
        err.TaskFailedError: The import failed.
        TimeoutError: The import had not ended after ``timeout`` seconds.
        err.CaptureMethodError: Some deployments were imported but keep the wrong capture method.
    """
    if not rows:
        return
    try:
        task_id = task_id_of(response)
    except ValueError:
        task_id = None  # Trapper without Celery imports before it answers
    if task_id:
        component.client.tasks.wait(task_id, timeout=timeout)

    pks: Dict[str, int] = {}
    if any(row["pk"] is None for row in rows):
        for deployment in component.where(research_project=research_project, page_size=500):
            pks[slugify(deployment.deployment_id or "")] = deployment.pk

    pending: Dict[str, str] = {}
    reasons: List[str] = []
    for row in rows:
        pk = row["pk"] if row["pk"] is not None else pks.get(slugify(row["deployment_id"]))
        try:
            if pk is None:
                raise err.NotFoundError("not among the deployments of the research project")
            component.update(pk, validate=False, capture_method=METHODS[row["method"]])
        except Exception as exc:  # go on with the others: the deployments are imported already
            pending[row["deployment_id"]] = row["method"]
            reasons.append(f"{row['deployment_id']}: {exc}")
    if pending:
        raise err.CaptureMethodError(
            f"the deployments were imported, but the capture method of {len(pending)} could not be set: "
            + "; ".join(reasons[:5]), pending=pending)
