# Tablas de datos (pandas, Polars, GeoPandas)

Cualquier consulta, y cualquier página de resultados, se puede leer como una tabla. Las librerías son opcionales:

```bash
pip install "wildintel-trapper-sdk[data]"     # pandas y GeoPandas
pip install "wildintel-trapper-sdk[polars]"   # Polars
```

Sin ellas el SDK funciona como siempre; la primera llamada a `to_dataframe()` dice qué extra falta.

## `to_dataframe()`

```python
df = client.locations.where(research_project=1).to_dataframe()
df = client.locations.where(research_project=1).to_dataframe(columns=["location_id", "name", "longitude", "latitude"])
df = client.deployments.where(research_project=1).to_dataframe(library="polars")

page = client.research_projects.get(page_size=20)
df = page.to_dataframe()
```

- Lee **todas las páginas** de la consulta y la deja como estaba, igual que `pluck()` y `take()`.
- Una fila por elemento; una fecha es una fecha de verdad; un campo que es una lista o un objeto anidado queda como un objeto por celda.
- Una localización o un despliegue tiene además las columnas `longitude` y `latitude`.
- `columns=[...]` conserva esas columnas, en ese orden; una que no existe es un `ValueError`.
- `library` es `"pandas"` (por defecto) o `"polars"`.

## `to_geodataframe()`

```python
lugares = client.locations.where(research_project=1).to_geodataframe()
lugares.crs      # EPSG:4326
lugares.explore()
```

Las filas pasan a ser puntos en WGS 84. Una fila sin lugar válido (vacío o fuera de rango) se conserva con la geometría
vacía. Para una respuesta GeoJSON se usa la función:

```python
from trapper_client.data import to_geodataframe

puntos = to_geodataframe(client.deployments.geojson(research_project=1))
```

`trapper_client.data` tiene también `to_dataframe(source)` y `records(source)` (una lista de diccionarios) para una
consulta, una página, una lista de modelos o diccionarios, o un `FeatureCollection`.
