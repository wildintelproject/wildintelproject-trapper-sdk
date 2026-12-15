# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Rows of Trapper as tables: pandas or Polars data frames, and GeoPandas for what has a place.

The libraries are optional: ``pip install "wildintel-trapper-sdk[data]"`` brings pandas and GeoPandas, and
``[polars]`` brings Polars. Nothing here is imported until a function is called.

Example::

    from trapper_client.data import to_dataframe, to_geodataframe

    df = client.locations.where(research_project=1).to_dataframe()
    places = client.locations.where(research_project=1).to_geodataframe()
    points = to_geodataframe(client.locations_geojson.get(research_project=1))
"""
from __future__ import annotations

from typing import Any, Iterable, Literal, Sequence

from pydantic import BaseModel

from trapper_client.schemas.locations import parse_lon_lat

__all__ = ["records", "to_dataframe", "to_geodataframe"]

Library = Literal["pandas", "polars"]
WGS84 = "EPSG:4326"
_EXTRA = {"pandas": "data", "geopandas": "data", "polars": "polars"}


def _need(module: str) -> Any:
    """Import an optional library, or say which extra of the package brings it."""
    import importlib

    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise ImportError(
            f"{module} is needed for this: pip install \"wildintel-trapper-sdk[{_EXTRA[module]}]\""
        ) from exc


def _record(item: Any) -> dict[str, Any]:
    """One row as a dictionary: a model's fields (and its ``longitude``/``latitude``, when it has them), or the dict."""
    if isinstance(item, BaseModel):
        row = item.model_dump()
        for axis in ("longitude", "latitude"):
            if axis not in row and isinstance(getattr(type(item), axis, None), property):
                row[axis] = getattr(item, axis)
        return row
    if isinstance(item, dict):
        return dict(item)
    raise TypeError(f"a row is a model or a dict, not {type(item).__name__}")


def _rows(source: Any) -> list[Any]:
    """The rows of a query, a page, a list, or a GeoJSON ``FeatureCollection`` (its features' properties)."""
    if isinstance(source, dict) and source.get("type") == "FeatureCollection":
        return [{**(feature.get("properties") or {}), "geometry": feature.get("geometry")}
                for feature in source.get("features") or []]
    if hasattr(source, "results") and not isinstance(source, (list, dict)):
        return list(source.results)
    if isinstance(source, dict):
        raise TypeError("a dict is not a list of rows: pass its rows, or a GeoJSON FeatureCollection")
    return list(source)


def records(source: Iterable[Any]) -> list[dict[str, Any]]:
    """The rows of ``source`` as dictionaries (a query, a page of results or a list of models or dicts).

    Returns:
        One dictionary per row; nested models stay nested as dictionaries and lists.
    """
    return [_record(item) for item in _rows(source)]


def to_dataframe(source: Iterable[Any], library: Library = "pandas", columns: Sequence[str] | None = None) -> Any:
    """The rows of ``source`` as a data frame.

    Args:
        source: A query (``client.locations.where(...)``), a page of results, or a list of models or dicts.
        library: ``"pandas"`` or ``"polars"``.
        columns: The columns to keep, in this order; all of them by default. One that a row lacks is an error.

    Returns:
        A ``pandas.DataFrame`` or a ``polars.DataFrame``. Dates are real dates; a field that is a list or a nested
        model stays one object per cell.

    Raises:
        ImportError: The library is not installed.
        ValueError: ``library`` is neither ``"pandas"`` nor ``"polars"``, or a column is not in the rows.
    """
    if library not in ("pandas", "polars"):
        raise ValueError(f"library is 'pandas' or 'polars', not {library!r}")
    rows = records(source)
    module = _need(library)
    if library == "pandas":
        frame = module.DataFrame(rows)
        if columns is not None:
            missing = [name for name in columns if name not in frame.columns]
            if missing:
                raise ValueError(f"no such column: {', '.join(missing)}")
            frame = frame[list(columns)]
        return frame
    frame = module.DataFrame(rows, infer_schema_length=None) if rows else module.DataFrame()
    if columns is not None:
        missing = [name for name in columns if name not in frame.columns]
        if missing:
            raise ValueError(f"no such column: {', '.join(missing)}")
        frame = frame.select(list(columns))
    return frame


def to_geodataframe(source: Any, longitude: str = "longitude", latitude: str = "latitude") -> Any:
    """The rows of ``source`` as a GeoPandas ``GeoDataFrame`` of points (WGS 84, ``EPSG:4326``).

    Args:
        source: A GeoJSON ``FeatureCollection`` (``client.locations_geojson.get()``, ``client.deployments.geojson()``),
            or rows with a place: a query, a page or a list of locations or deployments.
        longitude: The column with the longitude, for rows (a location or deployment has it as ``longitude``).
        latitude: The column with the latitude.

    Returns:
        A ``GeoDataFrame``. A row with no valid place (nothing, or out of range) has an empty geometry; it is kept.

    Raises:
        ImportError: GeoPandas is not installed.
        ValueError: The rows have no longitude and latitude columns.
    """
    geopandas = _need("geopandas")
    if isinstance(source, dict) and source.get("type") == "FeatureCollection":
        return geopandas.GeoDataFrame.from_features(source.get("features") or [], crs=WGS84)
    frame = to_dataframe(source)
    if frame.empty:
        return geopandas.GeoDataFrame(frame, geometry=geopandas.GeoSeries([], crs=WGS84), crs=WGS84)
    if longitude not in frame.columns or latitude not in frame.columns:
        if "coordinates" in frame.columns:  # a location read as text: "-6.44, 37.05"
            parsed = [parse_lon_lat(value) for value in frame["coordinates"]]
            frame[longitude] = [p[0] if p else None for p in parsed]
            frame[latitude] = [p[1] if p else None for p in parsed]
        else:
            raise ValueError(f"the rows have no '{longitude}' and '{latitude}' columns")
    from shapely.geometry import Point  # it comes with GeoPandas

    # rows that come as text (a CSV read by hand, "-6.44") are numbers here; what is not a number has no place
    pandas = _need("pandas")
    frame[longitude] = pandas.to_numeric(frame[longitude], errors="coerce")
    frame[latitude] = pandas.to_numeric(frame[latitude], errors="coerce")
    valid = frame[longitude].between(-180, 180) & frame[latitude].between(-90, 90)
    points = [Point(x, y) if ok else None for x, y, ok in zip(frame[longitude], frame[latitude], valid)]
    return geopandas.GeoDataFrame(frame, geometry=geopandas.GeoSeries(points, index=frame.index, crs=WGS84), crs=WGS84)
