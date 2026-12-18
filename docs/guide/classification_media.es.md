# Medios de clasificación

!!! info "Compatibilidad con Trapper"
    **v1** ✔ · **v2** ✔ — el mismo código en ambas. Consulta [Versiones de Trapper](versions.md).

`client.classification_media` — filas de medios (con URL de descarga) de un proyecto de clasificación.

**Endpoint:** `GET /media_classification/api/media/{project_id}/`.

!!! note "No se puede usar directamente con `get()`/`where()`"
    El endpoint necesita un `project_id` en su URL, así que llamar a `get()`/`get_all()`/`where()`/
    `all()`/`find()` genéricos, heredados de todos los componentes, no funcionaría aquí: usa los métodos
    `_project_media`/`_collection_media` de más abajo, que resuelven la URL por ti.

## Qué representa

Un **proyecto de clasificación** toma colecciones de resources y registra qué hay en cada uno (su
*clasificación*). `client.classification_media` es la **tabla de media de ese proyecto**: una fila por resource del
proyecto, con la forma del fichero *media* de Camtrap DP (Trapper la construye a partir de la clasificación final
de cada resource, según su código). **No** es una lista de todos los resources de Trapper: un resource que no está
en ningún proyecto de clasificación no tiene fila aquí, y por tanto tampoco URL de descarga con token. Para esos,
véase [Descargar el fichero](resources.md#descargar-el-fichero) en la guía de resources.

Cada fila es un [`Media`](../api/schemas/classifications.md), con las mismas once columnas en Trapper v1 y v2:

| Columna | Qué es |
|---|---|
| `mediaID` | La **clave primaria del resource** (`Resource.pk`) |
| `deploymentID` | El texto `deployment_id` del deployment (`don01-2024a`), no su clave primaria |
| `captureMethod` | Cómo captura el deployment (`activityDetection` en los datos de Trapper) |
| `timestamp` | `date_recorded`, con su desfase UTC (`2024-03-19T13:30:31+0100`) |
| `filePath` | La URL para descargar el fichero, con el token del resource si el fichero es público (véase abajo) |
| `filePublic` | `True` si `filePath` lleva el token, `False` si no |
| `fileName` | El nombre del resource, **sin extensión** (`don01-2024a_0004`) |
| `fileMediatype` | Su tipo MIME (`image/jpeg`) |
| `exifData` | Siempre vacío: Trapper no lo rellena (según su código) |
| `favorite`, `mediaComments` | Marca y comentarios; vacíos en los datos comprobados |

Cómo llega: el servidor manda la tabla entera en un único CSV gzip e **ignora la paginación**. `page_size` no
tiene efecto, y `page=2` devuelve las mismas filas que `page=1`, con `pages=1`. `where_project_media()` y
`get_all` lo manejan bien; no te apoyes en `page` para recorrerla.

!!! note "Lo que hay en cada imagen no está aquí"
    La tabla describe los **resources del proyecto de clasificación** y sus ficheros, no lo que muestran. En una fila
    no hay animal, vehículo, especie, número, sexo ni caja: eso está en los resultados de clasificación del proyecto
    ([`client.classification_results`](classifications.md)). Un resource que no está en ningún proyecto de
    clasificación tampoco tiene fila aquí. Para tener las dos cosas, únelas por `mediaID`:

    ```python
    vistos = {}
    for obs in client.classification_results.where_project_results(7):
        vistos.setdefault(obs.mediaID, []).append(obs.observationType)

    for row in client.classification_media.where_project_media(7):
        print(row.fileName, vistos.get(row.mediaID))    # don01-2024a_0004 ['animal']
    ```

    Los [filtros](#filtros) sí miran la clasificación (`species`, `observation_type`, ...), así que puedes pedir las
    imágenes con un lince, pero la fila que recibes no dice que es un lince.

### Ficheros públicos y privados

`filePath` siempre está, pero solo un fichero **público** lleva `?rt=<token>`, y solo esa URL se puede descargar
sin sesión. Por defecto Trapper oculta las imágenes de **personas** y de **vehículos**: su fila tiene `filePublic`
a falso y una URL sin token, que contesta `404`. Los parámetros extra lo deciden:

- `private_human` y `private_vehicle` (por defecto **ocultan**): `True` oculta los ficheros cuya observación es una
  persona, o un vehículo; `False` los muestra con su token.
- `private_species`: sirve para ocultar los ficheros de unas especies (claves primarias), pero Trapper contesta **`500`**
  con cualquier valor, también con uno vacío (comprobado en v1 y v2). No lo uses.
- `trapper_url_token`: `False` deja el token fuera de todas las URLs, así que todas las filas son privadas.

!!! note "Booleanos: `True`, `False` o el texto"
    Trapper solo lee el texto exacto `True` como verdadero, y cualquier otro, `true` incluido, como falso (así que un
    cliente que envía un booleano de la forma habitual obtiene lo contrario). El SDK envía `private_human`,
    `private_vehicle`, `trapper_url` y `trapper_url_token` como el texto `True`/`False` por sí mismo: da un booleano de
    Python, o el texto `true`/`false` en cualquier caso. Cualquier otra cosa (`1`, `"yes"`, `None`) es un `ValueError`
    antes de la petición. *Antes de esto (issue #85), `private_human=True` mostraba a las personas.*

Por ejemplo, con un proyecto que tiene dos imágenes de personas (comprobado en Trapper v2, 28 filas):

```python
cm = client.classification_media

# Por defecto: personas y vehículos son privados. 26 de las 28 filas son públicas.
rows = list(cm.where_project_media(7))
print(sum(r.filePublic for r in rows))                       # 26
print([r.fileName for r in rows if not r.filePublic])        # las dos privadas: su URL no lleva token

# Tratar personas y vehículos como públicos: todas las URL llevan el token
rows = list(cm.where_project_media(7, private_human=False, private_vehicle=False))
print(sum(r.filePublic for r in rows))                       # 28

# Las personas siguen siendo privadas, los vehículos no
rows = list(cm.where_project_media(7, private_human=True, private_vehicle=False))

# Los mismos parámetros valen para las descargas: con el valor por defecto, los ficheros privados no se descargan
cm.download_project_media_files(7, "out/", private_human=False, private_vehicle=False)
```

Deja `private_human` como está si vas a compartir las filas o los ficheros: por defecto la URL de una persona no
lleva token, así que su imagen no se puede descargar con ella.

Una tabla de proyecto sin nada que mostrar (un filtro que no deja filas, o un proyecto que la cuenta no puede ver)
la contesta Trapper con un `400` («Empty queryset or you have no permission...»), no con una lista vacía. El SDK lo lee
como **un resultado vacío** en `get_*`, `where_*`, `export_*` y las descargas (`count` 0, nada que iterar, `[]`, un
fichero vacío), como hace la lista de clasificaciones. El `400` es también la respuesta a un permiso que falta, así que
un proyecto que la cuenta no puede ver parece vacío; cualquier otro `400` (un valor de filtro erróneo) sigue siendo un
`BadRequestError`.

## Filtros

| Parámetro | Tipo | Descripción |
|---|---|---|
| `owner` | booleano | `true` = recursos donde el usuario es propietario o gestor |
| `deployment` | lista de PK | Filtra por PK de despliegue |
| `collection` | lista de PK | La pk del **vínculo entre el proyecto y la colección** (`ClassificationProjectCollection`), **no** la pk de la colección. Con `where_project_media(collection=3)`, 3 es un vínculo: en Trapper v1 devuelve las filas del vínculo 3, que puede ser otra colección, y ningún error. Para dar la pk de la colección usa [`where_collection_media()`](#medios-limitados-a-una-coleccion-dentro-del-proyecto), que la traduce. Los vínculos los lista `classification_projects.get_all_project_collections()` (`link.pk`, `link.collection_pk`) |
| `locations_map` | PK separadas por comas | Filtra por PK de localización |
| `rdate_from` / `rdate_to` | fecha | Rango de `date_recorded` |
| `rtime_from` / `rtime_to` | HH:MM | Rango de hora del día sobre `date_recorded` |
| `ftype` | opción | Filtra por tipo de recurso (IMAGE, VIDEO, ...) |
| `classified` | booleano | Clasificado por un usuario (**`500` en Trapper v2** para esta tabla) |
| `classified_ai` | booleano | Clasificado por IA (**`500` en Trapper v2** para esta tabla) |
| `approved` | booleano | Clasificación aprobada. Funciona en las dos: Trapper v1 lo llama `status`, y el SDK lo envía así allí |
| `bboxes` | booleano | Tiene cajas delimitadoras |
| `species` | lista de PK | Filtra por PK de especie |
| `observation_type` | opción | Filtra por tipo de observación |
| `sex` | opción | Filtra por sexo |
| `age` | opción | Filtra por edad |

**Parámetros adicionales** (independientes del filtrado):

| Parámetro | Tipo | Por defecto | Descripción |
|---|---|---|---|
| `trapper_url` | bool | `True` | Trapper lo lee pero no lo usa: la URL siempre es absoluta (según su código) |
| `trapper_url_token` | bool | `True` | `False` deja el token fuera de todas las URL (todos los ficheros pasan a ser privados) |
| `private_human` | bool | `True` | `True` oculta los ficheros de personas (véase [Ficheros públicos y privados](#ficheros-publicos-y-privados)) |
| `private_vehicle` | bool | `True` | `True` oculta los ficheros de vehículos |
| `private_species` | lista de PK | `[]` | Sirve para ocultar los ficheros de esas especies; contesta `500` con cualquier valor |

## Medios de todo un proyecto

```python
# Una página
page = client.classification_media.get_project_media(project_id=7, page_size=200)

# Iteración perezosa
for row in client.classification_media.where_project_media(project_id=7, deployment=12):
    print(row)

# Exportación a CSV
client.classification_media.export_project_media(project_id=7, file="media.csv")

# Encontrar una fila de medios por su ID de medio/recurso
row = client.classification_media.get_project_media_by_id(project_id=7, media_id=4831)
```

## Medios limitados a una colección dentro del proyecto

```python
page = client.classification_media.get_collection_media(project_id=7, collection_id=5)

for row in client.classification_media.where_collection_media(project_id=7, collection_id=5):
    print(row)

client.classification_media.export_collection_media(
    project_id=7, collection_id=5, file="collection_media.csv",
)
```

## Descargar los ficheros

El `filePath` de cada fila de medios es una URL absoluta lista para descargar (ya lleva el token de
acceso del recurso). Es necesario para los recursos privados, porque la vista que sirve los ficheros no
forma parte de la API DRF y no respeta la cabecera `Authorization`.

```python
# Descargar todos los ficheros multimedia de un proyecto
files = client.classification_media.download_project_media_files(
    project_id=7, output_dir="media",
)

# Lo mismo, pero limitado a una colección, en paralelo y comprimido en un único ZIP
files = client.classification_media.download_collection_media_files(
    project_id=7, collection_id=5, output_dir="collection_media",
    parallel=True, compress=True,
)

# Descargar un fichero directamente si ya tienes su URL
path = client.classification_media.download_media_file(
    file_url=row.filePath, file="media_4831.jpg",
)
```

Solo se envía la URL: ni el token de la API ni sesión, así que funciona con solo el token. El fichero se escribe
por partes en un `.part` temporal que se mueve a su sitio cuando está completo, así que una descarga que falla
nunca deja un fichero a medias. Los fallos de red y las respuestas `502`/`503`/`504` se reintentan con espera
exponencial (`retry_attempts`, `retry_min_wait`, `retry_max_wait`); un `404` (fichero que no existe o token que
ya no vale) es un `NotFoundError` y no se reintenta.

### Qué devuelven las descargas de un proyecto o de una colección

`download_project_media_files()` y `download_collection_media_files()` devuelven un **informe de los ficheros**
(un `DownloadReport`, el mismo que el de las otras descargas en lote): las rutas que se descargaron, y lo que pasó con el resto:

```python
files = client.classification_media.download_project_media_files(7, "media/")
print(len(files), "descargados")      # len(files) y `for path in files` cuentan y recorren los ficheros nuevos
print(files.failed)        # {7: 'download of http://.../media/7/file/: the server answered 404', ...}
print(files.ok)            # False si algo falló
```

- Un fichero que falla (tras sus reintentos) está en `.failed` (`{id de media: mensaje}`) y se registra en el log; los demás
  siguen. Con `on_error="raise"` el primer fallo lo detiene. Antes un fallo desaparecía: con el `private_human` por
  defecto los ficheros de personas (una fila sin token) se quedaban fuera y nada lo decía.
- `skip_existing=True` deja un fichero que ya está en la carpeta, así que una ejecución interrumpida se repite con la
  misma llamada; esos están en `.skipped`. Los ficheros se llaman `media_<id>`, sin extensión.

!!! note "El mismo informe que `resources`"
    Las descargas de `classification_media`, `resources`, `deployments` y `collections` devuelven todas un `DownloadReport`
    (`.downloaded`, `.skipped`, `.failed`, `.directory`, `.manifest`, `.archive`, `.total` y `.ok`; ver
    [Resources](resources.md)). No es una `list`: recórrelo (`for path in files`) o usa `len(files)` para los ficheros
    escritos, y `files.downloaded` para la lista. **Siempre es verdadero** en un `if`, aunque no se haya escrito nada
    (pregunta a `files.ok`), y no tiene índice (`files[0]` es un `TypeError`: usa `files.downloaded[0]`). `.failed` es
    `{id de media: mensaje}` aquí y `{pk del resource: mensaje}` en las otras. `.archive` es el ZIP de `compress=True`.
