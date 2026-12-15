# Localizaciones

!!! info "Compatibilidad con Trapper"
    **v1** ✔ · **v2** ✔ — `import_locations()` funciona en ambas pero se comporta de forma distinta (ver más abajo). Consulta [Versiones de Trapper](versions.md).

`client.locations` — acceso de lectura y escritura a las localizaciones de fototrampeo.

**Endpoint:** `GET /geomap/api/locations` (listado + detalle), `GET /geomap/api/locations/export/` (exportación CSV).

Para escribir, consulta [Crear, modificar y borrar](#crear-modificar-y-borrar-v2) (solo v2) e
[Importar localizaciones](#importar-localizaciones-acceso-de-escritura) (v1 y v2).

## Filtros

| Parámetro | Tipo | Descripción |
|---|---|---|
| `name` | cadena | Coincidencia parcial, sin distinguir mayúsculas, en el nombre de la localización |
| `description` | cadena | Coincidencia parcial, sin distinguir mayúsculas, en la descripción |
| `owner` | booleano | `true` = solo las localizaciones del usuario actual |
| `owners` | lista de PK | Filtra por las PK de uno o más propietarios |
| `research_project` | lista de PK | Filtra por uno o más proyectos de investigación |
| `locations_map` | lista de PK | Filtra por localizaciones asociadas a un mapa |
| `deployments` | lista de PK | Filtra las localizaciones que tienen esos despliegues |
| `search` | cadena | Búsqueda de texto global en `location_id`, `name`, `description`, `county`, `city` y el nombre de usuario del propietario |

!!! warning "Trapper ignora un filtro que no conoce"
    Un parámetro que no está en esta tabla, o que una errata convirtió en otro nombre, se **ignora sin
    error** y la lista vuelve sin filtrar. El SDK conoce los filtros de cada versión de Trapper y, si pasas
    otro, emite un `UnknownFilterWarning` que lo nombra (la petición se envía igualmente). Además de los de la
    tabla, la lista aplica `pk`, `location_id`, `is_public`, `ignore_DST`, `coordinate_uncertainty`,
    `date_created`, `managers` y `research_projects_member` en las dos versiones, y `country`, `state`,
    `county` y `city` solo en v1 (`locations_map` también solo en v1). `in_bbox` solo lo aplica v2; `radius` y
    `ordering` ninguna. Para silenciarlo: `warnings.simplefilter("ignore", err.UnknownFilterWarning)`.

## Los seis patrones de acceso

```python
# Una página
page = client.locations.get(page=1, page_size=25)

# Todas las páginas unidas
result = client.locations.get_all(page_size=100)

# Iteración perezosa (all() es lo mismo; usa el que se lea mejor)
for loc in client.locations.where(research_project=1):
    print(loc)
for loc in client.locations.all():
    print(loc)

# Por propietario y texto libre
for loc in client.locations.where(owner=True, search="camera"):
    print(loc)

# Un solo elemento
loc = client.locations.find(42)

# Exportación a CSV (también admite filtros)
client.locations.export(file="locations.csv")
client.locations.export(query={"research_project": 5}, file="project5_locations.csv")
```

Consulta [Uso](../usage.md) si algo de esto te resulta desconocido: es la misma interfaz en todos los componentes.

## Coordenadas

Trapper devuelve las coordenadas de una location como una sola cadena, con la **longitud primero**
(`"-6.44, 37.05"`), en v1 y en v2. `Location.coordinates` la conserva tal como llega, y `longitude` y
`latitude` la dan como números:

```python
loc = client.locations.find(16)
loc.coordinates         # "-6.44, 37.05"
loc.longitude           # -6.44
loc.latitude            # 37.05
```

Valen `None` cuando las coordenadas faltan, no se pueden leer o están fuera de rango (longitud más allá de
±180, latitud más allá de ±90): una location rara no rompe un listado. Se leen de `coordinates` cada vez y
no son campos del modelo, así que `model_dump()` no cambia. Las filas de `export(file=None)` ya llevan
`longitude` y `latitude`.

## Filtrar por área

La lista de locations de Trapper no tiene un filtro espacial utilizable. **Trapper v1** ignora `in_bbox` y
`radius` sin error y devuelve todas las locations (el endpoint GeoJSON sí los aplica, pero solo en v1); **v2**
aplica `in_bbox` pero ignora `radius`. `in_area()` filtra en el cliente, con las
[coordenadas](#coordenadas) como números, así que funciona igual en las dos:

```python
# un rectángulo: (min_lon, min_lat, max_lon, max_lat)
for loc in client.locations.in_area(bbox=(-7.0, 36.5, -5.5, 37.5)):
    print(loc.name, loc.longitude, loc.latitude)

# un círculo: el centro como (longitud, latitud), el radio en metros, y los filtros de siempre
cerca = list(client.locations.in_area(center=(-6.44, 37.05), radius=5_000, research_project=3))
```

Se da un rectángulo, un círculo o los dos (la location debe estar entonces en ambos). Los bordes del rectángulo
cuentan como dentro, un rectángulo con `min_lon` mayor que `max_lon` cruza el antimeridiano (±180°) y las
distancias son de círculo máximo (haversine). Cualquier otro argumento es un filtro normal de la lista, que se
envía al servidor y reduce lo que hay que leer. Un área incorrecta (sin nada, `center` sin `radius`, fuera de
rango) lanza `ValueError` antes de hacer ninguna petición.

!!! warning "Lee todas las páginas"
    El servidor no puede hacer todo el filtrado, así que `in_area()` lee las locations que cumplen los otros
    filtros y se queda con las del área. En v2 el rectángulo se envía además al servidor (`in_bbox`) y solo se
    leen las locations que caen dentro, salvo que cruce el antimeridiano; en v1, y con un círculo solo, se leen
    todas las páginas. En un servidor con muchas locations, pasa `research_project` u `owner`. Una location
    cuyas coordenadas no se pueden leer queda fuera.

## Campos: la lista y la exportación

Trapper da una location en dos formas, y **ninguna tiene todos los campos**. `where()`, `get()` y `find()`
devuelven una `Location`, construida con el JSON de Trapper; `export(file=None)` devuelve un
`LocationExport` por cada fila de su CSV. Comprobado en Trapper v1 y v2:

| Campo | `Location` (`find()`, `get()`, `where()`) | `LocationExport` (`export(file=None)`) |
|---|---|---|
| `pk`, `location_id`, `description`, `timezone` | sí | sí |
| `name`, `owner`, `owner_profile`, `is_public`, `date_created` | **sí** | no |
| `city`, `county`, `state` | **sí** (no en v2) | no |
| `country` | sí (no en v2) | **sí** |
| Coordenadas | `coordinates`, una cadena, y `longitude` y `latitude` leídas de ella | `longitude` y `latitude` |
| Research project | `research_project`, su **acrónimo** | `research_project_id`, su **clave primaria** |
| `ignore_dst` | no | **sí** |
| `habitat` | no | **sí** |
| `coordinate_uncertainty`, `managers` | no | no |

Para guardar la exportación tal como la envía Trapper, con su cabecera (`locationID`, `ignoreDST`, `_id`,
`researchProject`, ...) en lugar de los nombres de columna del SDK, usa
`client.locations.export(file="locations.csv", raw=True)`.

Así que para leer el `ignore_dst` de una location, o la clave primaria de su research project, usa la
exportación; para leer su nombre o su propietario, usa la lista. `coordinate_uncertainty` y `managers`
existen en Trapper pero no están en ninguna de las dos, y no se pueden leer. Cuando necesites las dos
cosas, únelas por `pk`; dale a la exportación los mismos filtros que a la lista para que devuelvan las
mismas locations:

```python
filters = {"research_project": 3}
by_pk = {row.pk: row for row in client.locations.export(query=filters, file=None)}

for loc in client.locations.where(**filters):
    row = by_pk.get(loc.pk)
    print(loc.name, loc.longitude, row.ignore_dst, row.research_project_id)
```

Trapper construye cada forma con su propio serializador y su propia lista de campos, y por eso difieren
(entrada 23 de `TRAPPER_API_IMPROVEMENTS.md`).

## Crear, modificar y borrar (v2)

```python
location = client.locations.create("don-07", -6.44, 37.05, research_project=1, name="Marisma")
client.locations.update(location, is_public=True)
client.locations.delete(location)   # ConflictError mientras la use un despliegue
```

Usan `api/v2/locations/` con el token; en v1 lanzan `UnsupportedVersionError`. Trapper guarda `location_id`
convertido en *slug* y deduce la zona horaria de las coordenadas si no la das. Un valor rechazado lanza
`BadRequestError`, y `errors_for("location_id")` dice por qué.

## Importar localizaciones (acceso de escritura)

**En v2** `import_locations()` envía el fichero a `api/v2/locations/import/` con el token: no necesita
`user_password` ni una cuenta staff, solo ser propietario, administrador o colaborador del proyecto de
investigación. El servidor comprueba la tabla en la propia petición: una rechazada lanza `BadRequestError` con un
elemento por error en `errors`, y una aceptada se importa en segundo plano. Las notas sobre el formulario web son
de v1.

**En v1** la API es de solo lectura, así que `import_locations()` lo resuelve simulando el
formulario `geomap/location/import/` de la interfaz web clásica, con autenticación por cookie/sesión en
lugar del token de la API (consulta [`APIClientBase.session_login`](../api/api_client_base.md)).

!!! warning "No es un contrato estable de la API"
    Esto depende de un formulario HTML sin versionar, no de un endpoint documentado: un cambio de
    Trapper en esa página puede romperlo sin avisar. Requiere `user_name`/`user_password` (la
    dirección de *correo* de la cuenta en servidores con `ACCOUNT_LOGIN_METHODS = {"email"}`); un
    token por sí solo no puede autenticarlo. Consulta la advertencia completa en el docstring del
    método antes de depender de ello.

```python
client.locations.import_locations(
    file="locations.csv",
    research_project=7,       # obligatorio: ver la nota más abajo
    timezone="Europe/Madrid", # obligatorio: ver la nota más abajo
)
```

!!! note "`research_project` y `timezone` son obligatorios, aunque los campos del servidor digan lo contrario"
    El `LocationImportForm` del servidor declara ambos campos con `required=False`, pero:

    - `clean_research_project()` rechaza un valor ausente con *"You have to select a research
      project."*: una respuesta `200` (formulario vuelto a mostrar) fácil de confundir con un éxito si
      solo compruebas el código de estado.
    - `timezone` es peor: nada rechaza un valor vacío durante la importación. El servidor guarda las
      localizaciones con `Location.objects.bulk_create()`, que **se salta la validación normal del
      modelo**, de modo que una zona horaria vacía u omitida crea en silencio localizaciones con un
      valor de `timezone` corrupto. No falla nada hasta *más tarde*, cuando algo lista o filtra esas
      localizaciones (esta API, o el propio listado de la interfaz web clásica) y el serializador
      tropieza con el valor erróneo, normalmente con un `500` en una petición aparentemente sin
      relación, mucho después de que la importación informara de éxito. Este método exige `timezone`
      de antemano precisamente para evitar crear ese tipo de corrupción latente y difícil de
      diagnosticar.

### Esperar a que la importación termine

En Trapper v2 la importación se ejecuta en segundo plano: que `import_locations()` devuelva `True`
significa que la tabla se validó y se puso en cola, no que las filas ya existan. Ninguna de las dos
versiones expone la tarea de importación a través de la API, así que `wait_for_import()` comprueba el
resultado: consulta periódicamente hasta que todos los `locationID` aparecen en el listado:

```python
client.locations.import_locations(file="locations.csv", research_project=1, timezone="Europe/Madrid")
client.locations.wait_for_import(["don-01", "don-02"], timeout=60)   # lanza TimeoutError si faltan
```

Pasa `raise_on_timeout=False` para recibir `False` en su lugar. Funciona igual en v1.

También hay un script listo para ejecutar: [`examples/import_locations.py`](https://github.com/wildintelproject/wildintelproject-trapper-sdk/blob/refactor/examples/import_locations.py).

### Qué obtienes en la excepción cuando se rechaza el CSV

Si el CSV falla la validación de tabla del servidor (columnas incorrectas o ausentes, un `locationID`
que ya existe en este proyecto de investigación, ...), el `err.APIError` lanzado incluye los mensajes
reales por fila, no solo el aviso genérico. Por ejemplo:

```
Location import failed (status 200): locationID 'dona-001' already exists; longitude must be a number
```

El servidor presenta esos detalles como un bloque JSON para un widget JS, no como texto HTML plano;
consulta [`APIClientBase._extract_html_error_text`](../api/api_client_base.md) para ver cómo se extraen.

### Subir un CSV muy grande: `split`

Este endpoint no tiene protocolo de subida por fragmentos o reanudable: a diferencia del componente
`HTTPUploader` (un cargador por fragmentos de verdad, para otro endpoint), es un simple POST de
formulario en una sola petición. Si un CSV grande se rechaza o agota el tiempo, pasa `split=True` para
dividirlo en varios CSV más pequeños y autocontenidos (cada uno repite la fila de cabecera) e importarlos
de uno en uno:

```python
client.locations.import_locations(
    file="huge_locations.csv",
    research_project=7,
    timezone="Europe/Madrid",
    split=True,
    delay=2,        # segundos entre fragmentos; por defecto 1
    chunk_size=512 * 1024,  # bytes por fragmento; también es el valor por defecto
)
```

Un fichero GPX se importa en lugar del CSV, nunca junto a él (Trapper rechaza los dos a la vez): pasa
`file=None, gpx_file="puntos.gpx"`. `split` no es compatible con `gpx_file` (lanza `ValueError`). Con
`raise_on_error=True` (el valor por defecto), toda la llamada lanza una excepción en cuanto falla un
fragmento, sin subir el resto; con `raise_on_error=False` sube todos los fragmentos de todos modos y
devuelve `False` si alguno falló.

### Reintentar un fragmento que agota el tiempo: `retry_attempts`

Si un fragmento sigue siendo demasiado grande o lento para el servidor, la petición puede fallar con un
tiempo de espera a nivel de red (en lugar de una respuesta de error normal) antes de que el servidor
llegue a responder. Eso se reintenta automáticamente, con [tenacity](https://github.com/jd/tenacity) y
espera exponencial, hasta `retry_attempts` veces:

```python
client.locations.import_locations(
    file="huge_locations.csv",
    research_project=7,
    timezone="Europe/Madrid",
    split=True,
    chunk_size=128 * 1024,  # prueba fragmentos más pequeños si el servidor sigue agotando el tiempo
    retry_attempts=5,       # por defecto 3
    retry_min_wait=2,       # segundos, por defecto 1
    retry_max_wait=30,      # segundos, por defecto 10
)
```

Solo se reintentan los fallos a nivel de red (tiempos de espera, conexiones reiniciadas, ...), nunca una
respuesta de error HTTP (un 4xx/5xx del servidor es un fallo de validación, no algo que arregle un
reintento). Usa `retry_attempts=1` para desactivar los reintentos.

!!! warning "Por defecto solo se reintenta un fallo al conectar"
    Tras un agotamiento de tiempo de lectura o una conexión cortada, el servidor puede haber procesado ya la
    petición, y estas importaciones no llevan clave de idempotencia: reenviarla podría importar las mismas filas
    dos veces (o fallar por lo que escribió el primer intento). Por eso, por defecto solo se reintentan los fallos
    en los que la petición no llegó a enviarse (no se puede abrir la conexión, o no hay ninguna libre).
    `retry_ambiguous=True` reintenta también los resultados desconocidos: úsalo solo en una importación que
    puedas repetir sin riesgo, y comprueba el resultado después.

## Relacionado: localizaciones como GeoJSON

Para dibujar mapas, usa [`client.locations_geojson`](locations_geojson.md): es otro endpoint que
devuelve un único `FeatureCollection` GeoJSON, con su propio conjunto de filtros (caja delimitadora,
radio, ...). Solo está disponible en Trapper v1.
