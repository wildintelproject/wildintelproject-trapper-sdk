# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for deployment-related Trapper endpoints."""
from datetime import datetime

from typing import Any

from pydantic import ConfigDict, Field, field_validator, model_validator

from .base import NullListsAreEmpty, TrapperSchema, read_datetime, renamed_keys


class Deployment(TrapperSchema):
    """Schema for ``/geomap/api/deployments`` items.

    The new API (ninja) gives ``owner`` and ``research_project`` as primary keys, with ``owner_name`` and
    ``research_project_acronym`` next to them, and every choice as its stored code plus ``<field>_label``.
    """

    ninja_names = renamed_keys({'created_at': 'date_created', 'ignore_dst': 'ignore_DST', 'is_setup_correct': 'correct_setup', 'is_timestamp_correct': 'correct_tstamp', 'tag_names': 'tags'})

    pk: int
    deployment_code: str | None = None
    deployment_id: str | None = None

    location: int | None = None
    location_id: str | None = None

    start_date: datetime | str | None = None
    end_date: datetime | str | None = None

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def _dates_as_datetimes(cls, v):
        return read_datetime(v)

    owner: int | str | None = None
    owner_name: str | None = None  # new API only: ``owner`` is the pk there
    owner_profile: str | None = None
    managers: list[int] = Field(default_factory=list)  # new API only
    research_project: int | str | None = None  # the pk on the new API, the acronym on v1 and v2
    research_project_acronym: str | None = None  # new API only

    tags: list[str] = Field(default_factory=list)

    timezone: str | None = None  # new API only: the location's
    ignore_DST: bool | None = None  # new API only: the location's
    status: int | str | None = None  # new API only; ``status_label`` is its text
    status_label: str | None = None
    is_incomplete: bool | None = None
    comments: str | None = None
    session: str | None = None
    array: str | None = None
    habitat: str | None = None
    setup_by: str | None = None

    correct_setup: bool | None = None
    correct_tstamp: bool | None = None

    detail_data: str | None = None
    update_data: str | None = None
    delete_data: str | None = None


class DeploymentExport(NullListsAreEmpty):
    """Schema for deployment export endpoint rows.

    Maps the export CSV field names (camelCase) to Python-friendly names.
    Fields marked as optional may be absent depending on the Trapper deployment.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    pk: int | None = Field(None, alias="_id")
    deployment_id: str | None = Field(None, alias="deploymentID")
    location_id: str | None = Field(None, alias="locationID")
    location_name: str | None = Field(None, alias="locationName")

    latitude: float | None = Field(None, alias="latitude")
    longitude: float | None = Field(None, alias="longitude")
    coordinate_uncertainty: float | None = Field(None, alias="coordinateUncertainty")

    start_date: datetime | str | None = Field(None, alias="deploymentStart")
    end_date: datetime | str | None = Field(None, alias="deploymentEnd")

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def _dates_as_datetimes(cls, v):
        return read_datetime(v)

    setup_by: str | None = Field(None, alias="setupBy")
    camera_id: str | None = Field(None, alias="cameraID")
    camera_model: str | None = Field(None, alias="cameraModel")
    camera_interval: int | None = Field(None, alias="cameraDelay")
    camera_height: float | None = Field(None, alias="cameraHeight")
    camera_depth: float | None = Field(None, alias="cameraDepth")
    camera_tilt: float | None = Field(None, alias="cameraTilt")
    camera_heading: float | None = Field(None, alias="cameraHeading")
    detection_distance: float | None = Field(None, alias="detectionDistance")

    bait_type: str | None = Field(None, alias="baitType")
    bait_use: bool | None = Field(None, alias="baitUse")

    timestamp_issues: bool | None = Field(None, alias="timestampIssues")
    feature_type: str | None = Field(None, alias="featureType")
    habitat: str | None = Field(None, alias="habitat")
    session: str | None = Field(None, alias="session")
    array: str | None = Field(None, alias="array")
    comments: str | None = Field(None, alias="deploymentComments")
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _split_groups_and_tags(cls, data: Any) -> Any:
        """Read ``session``, ``array``, ``tags`` and ``bait_type`` from the two columns that hold them.

        Trapper's export has no column for any of those four. ``deploymentGroups`` holds the first two
        (``session:S | array:A``) and ``deploymentTags`` the tags, joined by `` | ``, with
        ``baitType:<value>`` appended when the deployment has a bait type. A value given by its own name
        wins, so a row that already has ``session`` or ``tags`` is left as it is.
        """
        if not isinstance(data, dict):
            return data
        data = dict(data)
        groups = data.pop("deploymentGroups", None)
        tags = data.pop("deploymentTags", None)
        if isinstance(groups, str):
            for part in groups.split("|"):
                key, sep, value = part.partition(":")
                key, value = key.strip(), value.strip()
                if sep and key in ("session", "array") and value and not data.get(key):
                    data[key] = value
        if isinstance(tags, str) and "tags" not in data:
            plain = []
            for name in (t.strip() for t in tags.split("|")):
                if not name:
                    continue
                if name.startswith("baitType:"):
                    if not data.get("bait_type") and not data.get("baitType"):
                        data["bait_type"] = name[len("baitType:"):].strip()
                else:
                    plain.append(name)
            data["tags"] = plain
        return data

    def to_csv_row(self) -> dict:
        """The row with Trapper's column names, so that the CSV written from it can be imported again.

        ``session`` and ``array`` go back into ``deploymentGroups``, and ``tags`` and the bait type into
        ``deploymentTags``, as Trapper's own export writes them.

        Returns:
            ``{column: value}``.
        """
        row = self.model_dump(mode="json", by_alias=True)
        groups = [f"{name}:{row.get(name)}" for name in ("session", "array") if row.get(name)]
        tags = list(row.get("tags") or [])
        if row.get("baitType"):
            tags.append(f"baitType:{row['baitType']}")
        for name in ("session", "array", "tags", "baitType"):
            row.pop(name, None)
        row["deploymentGroups"] = " | ".join(groups)
        row["deploymentTags"] = " | ".join(tags)
        return row

    @field_validator("pk", "camera_interval", mode="before")
    @classmethod
    def _parse_int(cls, v):
        if v == "" or v is None:
            return None
        try:
            return int(float(v))
        except (ValueError, TypeError):
            return None

    @field_validator(
        "latitude", "longitude", "coordinate_uncertainty",
        "camera_height", "camera_depth", "camera_tilt", "camera_heading",
        "detection_distance", mode="before",
    )
    @classmethod
    def _parse_float(cls, v):
        if v == "" or v is None:
            return None
        try:
            return float(v)
        except (ValueError, TypeError):
            return None

    @field_validator("timestamp_issues", "bait_use", mode="before")
    @classmethod
    def _parse_bool(cls, v):
        if v == "" or v is None:
            return None
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.strip().lower() in ("true", "1", "yes")
        return bool(v)
