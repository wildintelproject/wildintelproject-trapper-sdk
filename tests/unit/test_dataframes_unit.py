"""Rows as pandas, Polars and GeoPandas tables. No server needed."""
from __future__ import annotations

import builtins
from unittest.mock import MagicMock

import pytest

from trapper_client import data
from trapper_client.api_query import APIQuery
from trapper_client.schemas import Location, PaginatedResult
from trapper_client.schemas.base import Pagination

pd = pytest.importorskip("pandas")
gpd = pytest.importorskip("geopandas")
pl = pytest.importorskip("polars")


def _location(pk, coordinates, **extra):
    return Location.model_validate({"pk": pk, "name": f"L{pk}", "location_id": f"loc-{pk}", "coordinates": coordinates, **extra})


LOCATIONS = [_location(1, "-6.44, 37.05"), _location(2, "-5.50, 38.10"), _location(3, None)]


def _query(rows):
    client = MagicMock()
    client.get.return_value = {"pagination": {"page": 1, "page_size": 500, "pages": 1, "count": len(rows)},
                               "results": [r.model_dump() for r in rows]}
    return APIQuery(client, "/geomap/api/locations/", schema=Location, page_size=50)


def test_a_query_is_a_pandas_frame_with_one_row_per_item():
    frame = _query(LOCATIONS).to_dataframe()

    assert list(frame["location_id"]) == ["loc-1", "loc-2", "loc-3"]
    assert {"longitude", "latitude"} <= set(frame.columns)  # the properties of a location, as columns
    assert frame.loc[0, "longitude"] == pytest.approx(-6.44)


def test_the_columns_are_kept_in_the_order_asked():
    frame = _query(LOCATIONS).to_dataframe(columns=["name", "location_id"])

    assert list(frame.columns) == ["name", "location_id"]


def test_a_column_that_is_not_there_is_an_error():
    with pytest.raises(ValueError, match="no such column: nope"):
        _query(LOCATIONS).to_dataframe(columns=["name", "nope"])


def test_polars_gives_the_same_rows():
    frame = _query(LOCATIONS).to_dataframe(library="polars")

    assert isinstance(frame, pl.DataFrame) and frame["location_id"].to_list() == ["loc-1", "loc-2", "loc-3"]
    assert _query(LOCATIONS).to_dataframe("polars", ["name"]).columns == ["name"]


def test_an_unknown_library_is_refused():
    with pytest.raises(ValueError, match="pandas.*polars"):
        data.to_dataframe(LOCATIONS, library="numpy")


def test_dicts_and_models_are_both_rows():
    assert data.records([{"a": 1}, _location(1, "-6, 37")])[0] == {"a": 1}
    with pytest.raises(TypeError, match="model or a dict"):
        data.records([1])


def test_a_page_of_results_is_a_frame_too():
    page = PaginatedResult[Location](pagination=Pagination(page=1, page_size=50, pages=1, count=2), results=LOCATIONS[:2])

    assert len(page.to_dataframe()) == 2
    assert len(page.to_geodataframe()) == 2


def test_the_places_are_points_in_wgs84_and_a_missing_one_is_kept_empty():
    geo = _query(LOCATIONS).to_geodataframe()

    assert geo.crs.to_string() == "EPSG:4326" and len(geo) == 3
    assert (geo.geometry.iloc[0].x, geo.geometry.iloc[0].y) == pytest.approx((-6.44, 37.05))
    assert geo.geometry.iloc[2] is None or geo.geometry.iloc[2].is_empty


def test_a_place_out_of_range_has_no_geometry():
    geo = data.to_geodataframe([{"name": "far", "longitude": 400.0, "latitude": 10.0}])

    assert geo.geometry.iloc[0] is None or geo.geometry.iloc[0].is_empty


def test_a_geojson_feature_collection_is_a_geodataframe():
    collection = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"name": "A"}, "geometry": {"type": "Point", "coordinates": [-6.4, 37.0]}},
        {"type": "Feature", "properties": {"name": "B"}, "geometry": {"type": "Point", "coordinates": [-5.5, 38.1]}},
    ]}

    geo = data.to_geodataframe(collection)

    assert list(geo["name"]) == ["A", "B"] and geo.crs.to_string() == "EPSG:4326"
    assert len(data.to_dataframe(collection)) == 2


def test_rows_without_a_place_are_refused():
    with pytest.raises(ValueError, match="longitude.*latitude"):
        data.to_geodataframe([{"name": "x"}])


def test_an_empty_query_gives_an_empty_frame():
    assert _query([]).to_dataframe().empty
    assert _query([]).to_geodataframe().empty


def test_without_the_library_it_says_which_extra_brings_it(monkeypatch):
    real = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name.split(".")[0] in ("pandas", "geopandas", "polars"):
            raise ImportError(name=name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)
    import importlib
    monkeypatch.setattr(importlib, "import_module", lambda name: refuse(name))

    with pytest.raises(ImportError, match=r"wildintel-trapper-sdk\[data\]"):
        data.to_dataframe([{"a": 1}])
    with pytest.raises(ImportError, match=r"wildintel-trapper-sdk\[polars\]"):
        data.to_dataframe([{"a": 1}], library="polars")
