# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for location-related Trapper endpoints."""
import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .base import TrapperSchema, renamed_keys

_NUMBER = r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
_WKT_PREFIX = re.compile(r"^\s*(?:SRID=\d+;)?\s*POINT\s*\(\s*(.*?)\s*\)\s*$", re.IGNORECASE)
_PAIR = re.compile(rf"^\s*({_NUMBER})\s*(?:,|\s)\s*({_NUMBER})\s*$")


def parse_lon_lat(value: object) -> tuple[float, float] | None:
    """Read the coordinates Trapper gives for a location as ``(longitude, latitude)``.

    Trapper returns one string with the longitude first (``"-6.44, 37.05"``), in v1 and v2. The WKT
    forms (``POINT (-6.44 37.05)``, ``SRID=4326;POINT (-6.44 37.05)``) are read too.

    Returns:
        The two numbers, or ``None`` when ``value`` is missing, cannot be read, or is out of range
        (longitude beyond ±180, latitude beyond ±90): a wrong number is worse than none.
    """
    if not isinstance(value, str):
        return None
    text = value
    wkt = _WKT_PREFIX.match(text)
    if wkt:
        text = wkt.group(1)
    pair = _PAIR.match(text)
    if not pair:
        return None
    longitude, latitude = float(pair.group(1)), float(pair.group(2))
    if not (-180.0 <= longitude <= 180.0 and -90.0 <= latitude <= 90.0):
        return None
    return longitude, latitude


class Location(TrapperSchema):
    """Schema for ``/geomap/api/locations`` items.

    The new API (ninja) gives ``owner`` and ``research_project`` as primary keys, with ``owner_name`` and
    ``research_project_acronym`` next to them (v1 and v2: the owner's name and the acronym).
    """

    ninja_names = renamed_keys({'created_at': 'date_created', 'ignore_dst': 'ignore_DST'})

    pk: int
    name: str | None = None
    date_created: datetime | str | None = None
    description: str | None = None
    location_id: str | None = None
    is_public: bool | None = None
    coordinates: str | None = None

    owner: int | str | None = None
    owner_name: str | None = None  # new API only: ``owner`` is the pk there
    owner_profile: str | None = None
    managers: list[int] = Field(default_factory=list)  # new API only
    research_projects_member: list[int] = Field(default_factory=list)  # v1 only: the new API dropped it, and a Location from it has []
    coordinate_uncertainty: float | None = None  # new API only

    city: str | None = None
    county: str | None = None
    state: str | None = None
    country: str | None = None

    research_project: int | str | None = None  # the pk on the new API, the acronym on v1 and v2
    research_project_acronym: str | None = None  # new API only
    timezone: str | None = None
    ignore_DST: bool | None = None  # new API only

    update_data: str | None = None
    delete_data: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _coordinates_text(cls, data):
        """``coordinates`` (``"lon, lat"``) from the two numbers: the new API no longer sends the text."""
        if not isinstance(data, dict) or data.get("coordinates") is not None:
            return data
        point = (data.get("longitude"), data.get("latitude"))
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in point):
            return data
        return {**data, "coordinates": "{}, {}".format(round(point[0], 5), round(point[1], 5))}

    def _exact(self, axis: str, parsed: float | None) -> float | None:
        """The number the row itself gives (new API), when it agrees with ``coordinates`` up to its five decimals.

        A payload key that disagrees with the string (or has no valid string to check against a range) does not
        shadow it.
        """
        value = (self.model_extra or {}).get(axis)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return parsed
        if parsed is None:
            limit = 180.0 if axis == "longitude" else 90.0
            return float(value) if -limit <= value <= limit else None
        return float(value) if abs(round(float(value), 5) - parsed) < 1e-9 else parsed

    @property
    def longitude(self) -> float | None:
        """Longitude in degrees, or ``None`` if it cannot be read.

        It is the row's own number on the new API (as stored), else read from ``coordinates``
        (rounded to five decimals on v1 and v2).
        """
        point = parse_lon_lat(self.coordinates)
        return self._exact("longitude", point[0] if point else None)

    @property
    def latitude(self) -> float | None:
        """Latitude in degrees, or ``None`` if it cannot be read.

        It is the row's own number on the new API (as stored), else read from ``coordinates``
        (rounded to five decimals on v1 and v2).
        """
        point = parse_lon_lat(self.coordinates)
        return self._exact("latitude", point[1] if point else None)


class LocationExport(BaseModel):
    """Schema for ``/geomap/api/locations/export/`` rows."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    pk: int = Field(alias="_id")
    location_id: str | None = Field(None, alias="locationID")
    longitude: float | None = None
    latitude: float | None = None
    country: str | None = None
    timezone: str | None = None
    ignore_dst: bool | None = Field(None, alias="ignoreDST")
    habitat: str | None = None
    description: str | None = Field(None, alias="comments")
    research_project_id: int | float | None = Field(None, alias="researchProject")

    def to_csv_row(self) -> dict:
        """The row with Trapper's column names, so that the CSV written from it can be imported again.

        Returns:
            ``{column: value}``.
        """
        return self.model_dump(mode="json", by_alias=True)

    @field_validator("research_project_id", mode="before")
    @classmethod
    def parse_research_project(cls, v: Any) -> Any:
        """Read ``researchProject`` of an import row as an int.

        Args:
            v: Raw value (a number, a number as text, or empty).

        Returns:
            The pk, or ``None`` if the cell is empty or is not a number.
        """
        if v == "" or v is None:
            return None
        try:
            return int(float(v))
        except (ValueError, TypeError):
            return None


class LocationGeoJsonGeometry(BaseModel):
    """GeoJSON geometry object (Point)."""

    model_config = ConfigDict(extra="allow")

    type: str | None = None
    coordinates: list[float] = Field(default_factory=list)


class LocationGeoJsonProperties(TrapperSchema):
    """Properties of a GeoJSON Location feature."""

    pk: int | None = None
    name: str | None = None
    location_id: str | None = None
    description: str | None = None
    owner: int | str | None = None
    owner_profile: str | None = None
    city: str | None = None
    county: str | None = None
    state: str | None = None
    country: str | None = None
    timezone: str | None = None
    is_public: bool | None = None
    research_project: int | str | None = None
    date_created: datetime | str | None = None
    update_data: str | None = None
    delete_data: str | None = None


class LocationGeoJsonFeature(BaseModel):
    """A single GeoJSON Feature representing one location."""

    model_config = ConfigDict(extra="allow")

    type: str | None = None
    geometry: LocationGeoJsonGeometry | None = None
    properties: LocationGeoJsonProperties | None = None


class LocationGeoJsonFeatureCollection(BaseModel):
    """Schema for ``/geomap/api/locations/geojson/`` response.

    Represents a GeoJSON FeatureCollection where each feature is a location.
    """

    model_config = ConfigDict(extra="allow")

    type: str | None = None
    features: list[LocationGeoJsonFeature] = Field(default_factory=list)
