# Data frames (pandas, Polars, GeoPandas)

Any query, and any page of results, can be read as a table. The libraries are optional:

```bash
pip install "wildintel-trapper-sdk[data]"     # pandas and GeoPandas
pip install "wildintel-trapper-sdk[polars]"   # Polars
```

Without them the SDK works as before; the first call to `to_dataframe()` says which extra is missing.

## `to_dataframe()`

```python
df = client.locations.where(research_project=1).to_dataframe()
df = client.locations.where(research_project=1).to_dataframe(columns=["location_id", "name", "longitude", "latitude"])
df = client.deployments.where(research_project=1).to_dataframe(library="polars")

page = client.research_projects.get(page_size=20)
df = page.to_dataframe()
```

- It reads **every page** of the query and leaves the query as it was, like `pluck()` and `take()`.
- One row per item; a date is a real date; a field that is a list or a nested object stays one object per cell.
- A location or a deployment also has `longitude` and `latitude` columns.
- `columns=[...]` keeps those columns, in that order; one that is not there is a `ValueError`.
- `library` is `"pandas"` (default) or `"polars"`.

## `to_geodataframe()`

```python
places = client.locations.where(research_project=1).to_geodataframe()
places.crs      # EPSG:4326
places.explore()
```

The rows become points in WGS 84. A row with no valid place (nothing, or out of range) is kept with an empty
geometry. For a GeoJSON answer use the function:

```python
from trapper_client.data import to_geodataframe

points = to_geodataframe(client.deployments.geojson(research_project=1))
```

`trapper_client.data` also has `to_dataframe(source)` and `records(source)` (a list of dictionaries) for a query, a page,
a list of models or dicts, or a `FeatureCollection`.
