# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Base schemas shared across all Trapper components."""
from datetime import datetime
from typing import Any, Generic, Sequence, TypeVar, get_origin

from pydantic import (BaseModel, BeforeValidator, ConfigDict, TypeAdapter, ValidationError, ValidationInfo,
                      field_validator, model_validator)

TTrapperSchema = TypeVar("TTrapperSchema", bound="TrapperSchema")


def choice(enum: type) -> BeforeValidator:
    """Validator for a field typed with one of :mod:`trapper_client.enums`.

    It accepts the enum's member, number or label, whatever ``enum.parse()`` accepts.

    Returns:
        A ``BeforeValidator`` that turns the value into a member of ``enum``.
    """
    return BeforeValidator(lambda value: enum.parse(value, enum.__name__))


def renamed_keys(mapping: dict):
    """A ``before`` validator that reads the keys the new API names otherwise as the ones of this model.

    ``mapping`` is ``{key of the new API: key of the model}``; a key of the model that is already there wins.
    """

    def _rename(cls, data):
        if isinstance(data, dict):
            data = dict(data)
            for new, old in mapping.items():
                if new in data and old not in data:
                    data[old] = data[new]
        return data

    return model_validator(mode="before")(classmethod(_rename))


_DATETIME = TypeAdapter(datetime)


def read_datetime(value: Any) -> Any:
    """Read a date from Trapper as a timezone-aware ``datetime``.

    Trapper writes the same instant as ``2024-01-01T00:00:00+01:00`` in a JSON list and as
    ``2024-01-01T00:00:00+0100`` in a CSV export. An empty value is ``None``; one that cannot be read is kept
    as it came, so that a strange value does not break a listing.

    Returns:
        A timezone-aware ``datetime``; ``None`` if ``value`` is empty; ``value`` itself if it cannot be read.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, datetime):
        return value
    try:
        return _DATETIME.validate_python(value.strip() if isinstance(value, str) else value)
    except ValidationError:
        return value


class Pagination(BaseModel):
    """Pagination metadata returned by Trapper endpoints."""

    page: int = 1
    page_size: int = 0
    pages: int = 1
    count: int = 0
    total: int | None = None
    filtered: int | None = None


class NullListsAreEmpty(BaseModel):
    """Read a ``null`` where a list is expected as an empty list (a field typed ``list | None`` keeps ``None``)."""

    @field_validator("*", mode="before")
    @classmethod
    def _null_list(cls, value: Any, info: ValidationInfo) -> Any:
        if value is None and get_origin(cls.model_fields[info.field_name].annotation) is list:
            return []
        return value


class TrapperSchema(NullListsAreEmpty):
    """Base schema for Trapper API objects."""

    model_config = ConfigDict(extra="allow")


class PaginatedResult(BaseModel, Generic[TTrapperSchema]):
    """Normalized paginated result with typed ``results`` entries."""

    pagination: Pagination
    results: list[TTrapperSchema]

    def to_dataframe(self, library: str = "pandas", columns: "Sequence[str] | None" = None) -> Any:
        """The page as a data frame, one row per result (see :func:`trapper_client.data.to_dataframe`).

        Needs ``pip install "wildintel-trapper-sdk[data]"`` (pandas) or ``[polars]``.

        Returns:
            A ``pandas.DataFrame`` or a ``polars.DataFrame``.
        """
        from trapper_client.data import to_dataframe

        return to_dataframe(self.results, library, columns)

    def to_geodataframe(self, longitude: str = "longitude", latitude: str = "latitude") -> Any:
        """The page as a GeoPandas ``GeoDataFrame`` of points, for results that have a place.

        Returns:
            A ``GeoDataFrame`` in WGS 84.
        """
        from trapper_client.data import to_geodataframe

        return to_geodataframe(self.results, longitude, latitude)


class EmbeddedResource(BaseModel):
    """The resource inside a classification record, as the three kinds of classification send it."""

    ninja_names = renamed_keys({"mime_type": "mime", "original_url": "url_original"})

    pk: int
    name: str | None = None
    url_original: str | None = None  # new API only here: the original file (``url`` is the one to display)
    resource_type: str | None = None
    thumbnail_url: str | None = None
    url: str | None = None
    mime: str | None = None
    date_recorded: datetime | str | None = None
    deployment: int | None = None
    deployment_id: str | None = None

    @field_validator("date_recorded", mode="before")
    @classmethod
    def _date_as_datetime(cls, v):
        return read_datetime(v)
