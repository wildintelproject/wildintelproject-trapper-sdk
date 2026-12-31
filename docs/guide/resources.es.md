# Recursos

!!! info "Compatibilidad con Trapper"
    **v1** ✔ · **v2** ✔ — el mismo código en ambas. Consulta [Versiones de Trapper](versions.md).

`client.resources` — ficheros multimedia individuales (imágenes y vídeos) registrados en un despliegue.

**Endpoints:**

- `GET /storage/api/resources` (listado + detalle)
- `GET /storage/api/resources/collection/{collection_id}` (limitado a una colección)
- `GET /storage/api/resources/location/{location_pk}` (limitado a una localización)

## Filtros

| Parámetro | Tipo | Descripción |
|---|---|---|
| `pk` | PK separadas por comas | Filtra por PK concretas de recursos |
| `resource_type` | opción | Filtra por tipo de recurso |
| `status` | opción | Filtra por estado del recurso |
| `rdate_from`, `rdate_to` | fecha | Rango de `date_recorded` |
| `udate_from`, `udate_to` | fecha | Rango de `date_uploaded` |
| `rtime_from`, `rtime_to` | HH:MM | Rango de hora del día sobre `date_recorded` |
| `owner` | booleano | `true` = solo recursos propiedad o gestionados por el usuario actual |
| `locations_map` | lista de PK | Filtra mediante `deployment__location` (**solo v1**: Trapper v2 lo ignora) |
| `collections` | lista de PK | Filtra por una o más PK de colección (cualquiera de ellas) |
| `deployments` | lista de PK | Filtra por PK de despliegue (cualquiera de ellas) |
| `tags` | lista de PK | Filtra por PK de etiqueta |
| `observation_type` | cadena | Búsqueda de texto completo de `observation_type:<valor>` (v1, v2) |
| `species` | lista de PK | Búsqueda de texto completo de `species_id:<valor>` (v1, v2) |
| `timestamp_error` | booleano | `true` = recursos fuera del rango de fechas del despliegue |
| `search` | cadena | Búsqueda de texto completo en el nombre y los vectores de datos (v1, v2) |

Las listas (`pk`, `locations_map`, `collections`, `deployments`, `tags`, `species`) se pueden dar como lista o como
cadena separada por comas: `collections=[2, 3]` y `collections="2,3"` son lo mismo. Trapper lee cada una de forma
distinta (`deployments` y `collections` como parámetros repetidos, `pk` y `locations_map` como una cadena con comas)
y se equivoca sin avisar si recibe la otra: `deployments="1,2"` se ignora y devuelve todos los recursos,
`collections="2,3"` da un `400`, `pk=[1, 2]` se queda con un solo pk y `locations_map=[1, 2]` no encuentra nada. El
SDK envía cada una como Trapper la lee.

!!! warning "Un filtro que Trapper no aplica"
    Trapper ignora un parámetro que no es uno de sus filtros **sin dar error**, y la lista vuelve sin filtrar; el SDK
    emite un `UnknownFilterWarning` que lo nombra (la petición se envía igualmente). Además de los de la tabla, la
    lista aplica `name`, `deployment`, `mime_type`, `file_size`, `token` y `file_checksum_hash`. `locations_map` lo
    ignora v2, y `ordering` e `in_bbox` las dos. `deployment__isnull`, que una versión anterior de esta guía
    listaba, hace que Trapper conteste **`500`** en v1 y v2, valga lo que valga: el SDK avisa y no hay filtro para
    los recursos sin despliegue. Para silenciar el aviso: `warnings.simplefilter("ignore", err.UnknownFilterWarning)`.

### En la API nueva

La API nueva (Trapper `2.0.0a6`) ya no copia los resultados de clasificación en el recurso: `observation_type`,
`species` y `search` responden `400` (el SDK avisa), y `resource.observation_type` y `resource.species` vienen vacíos.
Los resultados se leen con `client.classification_results`. Añade los filtros `owners` (PK de usuarios) y
`has_original_backup`, y los filtros de fecha y hora leen el día y el reloj de la cámara en vez de UTC
(`rtime_from="22:00", rtime_to="04:00"` se queda con la noche).

## Cambiar un recurso

`client.resources.update()` (solo API nueva; superusuario, propietario o gestor) cambia los campos que recibe:

```python
client.resources.update(29, description="Lince en la charca", tags=["lince"], status="Public")
```

Admite `name`, `description`, `status`, `tags`, `managers`, `owner`, `temperature`, `file_width`, `file_height`,
`file_duration`, `file_fps`, `mime_type` y `resource_type`. `tags` y `managers` sustituyen la lista actual.

## Los seis patrones de acceso

```python
# Iteración perezosa con filtros (all() es lo mismo)
for res in client.resources.where(status="Public", deployments=12):
    print(res)

# Una página
page = client.resources.get(page=1, page_size=100, resource_type="I")

# Un solo elemento
item = client.resources.find(123)

# Exportación a CSV
client.resources.export(file="resources.csv", status="Public")
```

Consulta [Uso](../usage.md) si algo de esto te resulta desconocido: es la misma interfaz en todos los componentes.

## Fechas

`date_recorded` es un `datetime` con zona horaria (`2024-03-10T20:49:43+01:00` en el JSON de Trapper), así que los
recursos se pueden comparar y ordenar por cuándo se tomaron. Una que no se puede leer se queda como el texto con el
que llegó, y una vacía es `None`. `export(file="x.csv")` la escribe de vuelta como texto ISO.

## Descargar el fichero

El API REST no da el fichero: lo sirve una vista (`/storage/resource/media/<pk>/file/`) que contesta `404` tanto
cuando el fichero no existe como cuando la cuenta no puede verlo. En Trapper v2 acepta las credenciales de la API:
**basta el token**. En v1 no lo acepta, y `download()` inicia sesión con `user_name` y `user_password` (el *email* de la
cuenta en servidores que entran por email), como las importaciones.

```python
client = TrapperClient(base_url=..., access_token=..., user_name="yo@example.org", user_password="...")   # en v2 basta access_token

path = client.resources.download(29, "images/")                          # un directorio: se guarda como 29-original.jpg
path = client.resources.download(29, "photo.jpg")                        # o un nombre de fichero
thumb = client.resources.download(29, "thumb.jpg", kind="thumbnail")     # "original", "preview" o "thumbnail"

for res in client.resources.where_by_collection(5):
    client.resources.download(res.pk, "collection-5/")
```

- El fichero se escribe a disco por partes, en un `.part` temporal que se mueve a su sitio cuando está completo, así
  que un fallo nunca deja un fichero a medias. Cada descarga tiene su propio `.part` (`.<aleatorio>.part`), así que dos
  descargas a la misma ruta no se estorban: se queda la última que sustituye el fichero. Si se mata el proceso, su `.part` se queda
  ahí y puedes borrarlo.
- Los fallos de red y las respuestas `502`/`503`/`504` se reintentan con espera exponencial (tenacity):
  `retry_attempts` (3, contando el primer intento; `1` lo desactiva), `retry_min_wait` y `retry_max_wait`. Una
  descarga cortada empieza otra vez desde el principio. Un `404` y cualquier otra respuesta no se reintentan.
- Un `404` lanza `NotFoundError` diciendo que puede ser el fichero o el permiso. La vista previa y la miniatura
  pueden no existir si Trapper no las generó.
- En v1, `download()` lanza `ValueError` si el cliente no tiene `user_name`/`user_password`.
- Un Trapper que no está detrás del proxy que sirve sus ficheros (un servidor de desarrollo en su propio puerto)
  contesta `200` con el cuerpo vacío y una cabecera `X-Accel-Redirect`; `download()` lanza `APIError` diciéndolo
  en vez de guardar un fichero vacío. Comprobado en Trapper v2 (el JPEG original); en v1, solo contra uno así.

!!! warning "No es un contrato estable de la API"
    Depende de una vista web sin versionar, como las importaciones.

### Descargar todos los ficheros de un deployment o de una colección

Trapper no tiene un endpoint para eso: es `download()` una vez por resource. `deployments.download_resources()` y
`collections.download_resources()` hacen ese bucle, y piden las mismas credenciales que `download()`:

```python
report = client.deployments.download_resources(12, "downloads/")          # downloads/<deployment_id>/<name>.jpg
report = client.collections.download_resources(5, "downloads/")           # downloads/<nombre de la colección>/<name>.jpg
print(report)        # 40 downloaded, 0 already there, 0 failed, in downloads/don01-2024a
```

- **Elegir qué resources.** Cualquier filtro de la lista de resources pasa tal cual, así que elige el servidor
  (`resource_type="I"`, `rdate_from`/`rdate_to`, `rtime_from`/`rtime_to`, `tags`, `species`, `search`, `pk=[...]`, y
  `deployments=[...]` en una colección), y `filter_fn` lo hace en el cliente para lo que el servidor no puede filtrar:
  `client.deployments.download_resources(12, "out/", rdate_from="2024-03-01", filter_fn=lambda r: r.date_recorded.hour < 6)`.
  El primer argumento se llama `deployment_pk` / `collection_id` porque `pk` es uno de esos filtros.
- **Se puede repetir.** Un fichero que ya está en la carpeta se omite (`skip_existing=True`), y un fichero solo recibe
  su nombre cuando está completo (hasta entonces es un `.part`), así que tras una interrupción o un fallo repites la
  misma llamada y continúa.
- **Un manifiesto, para continuar una ejecución con comprobación** (`manifest=True`, o la ruta de un fichero).
  `skip_existing` se fía del nombre de un fichero en disco: uno que cambió, o se dañó después de escribirse, se da
  por hecho. Con un manifiesto la ejecución queda registrada en `<carpeta>/.trapper-download.jsonl`, una línea por
  fichero: `pending` antes de descargarlo, luego `done` con el tamaño con el que se escribió, o `failed` con el
  error. Una ejecución repetida omite un fichero solo si el manifiesto dice que está `done`, con el mismo nombre, y el
  fichero tiene ese tamaño; uno `failed` o `pending`, un fichero que ya no está o que tiene otro tamaño, se descarga
  otra vez. Un fichero que ya estaba antes del manifiesto se acepta por su nombre y se anota. El manifiesto de otro
  servidor se descarta (un aviso lo dice). Se va escribiendo mientras corre la descarga, así que una ejecución
  interrumpida lo deja al día, y se reescribe al final con una línea por fichero. `report.manifest` es su ruta (el fichero no existe si la ejecución no tuvo nada que escribir). La
  lista de resources sigue siendo la que tú das: la ejecución repetida la lee de nuevo. Una entrada es por resource, tipo (el
  original y la vista previa son distintos) y ruta desde la carpeta del manifiesto (la absoluta si están en unidades distintas), así que un manifiesto puede servir
  a varias carpetas sin confundir un fichero de una con el de otra, y mover una carpeta con su manifiesto conserva el
  registro. Con `on_error="raise"` el fichero que detuvo la ejecución queda como `failed` (con varios workers, los que
  seguían en marcha en ese momento quedan `pending`). Se rechazan dos cosas: una ruta de manifiesto que es donde se
  descargaría un fichero (`ValueError`, antes de ese fichero) y un fichero que no es un manifiesto (nunca se
  reemplaza). El texto del error se guarda con el token de un enlace firmado enmascarado. Una ruta de la que otro
  resource tiene una entrada, en cualquier estado (dos resources con el mismo nombre, en una lista que ya no es la
  misma), no se adopta por su nombre: se descarga encima, y un resource que la había completado vuelve a `pending`. Si pasas una `list` o una `tuple`, la ruta del manifiesto se
  comprueba contra los ficheros de todos los resources antes de descargar el primero; con un iterador perezoso (el
  resultado de `where()`) los nombres no se conocen de antemano, así que se detecta al llegar a su resource, después de
  descargar los anteriores. Usa un manifiesto para una ejecución a la vez: dos
  ejecuciones simultáneas que lo comparten pueden pisarse el registro (una detrás de otra no hay problema).
  `client.deployments.download_resources(12, "out/", manifest=True)`, y lo mismo con una colección.
- **Un fallo no detiene el resto** (`on_error="continue"`): queda en `report.failed` (`{pk del resource: mensaje}`).
  `on_error="raise"` se detiene en el primero. Cada fichero se reintenta como en `download()` (`retry_attempts`, ...).
- **Varios ficheros a la vez.** `max_workers=4` descarga cuatro ficheros a la vez (por defecto, `1`, uno tras otro).
  Los nombres y las omisiones se deciden antes de empezar ninguna descarga, `progress_callback` se sigue llamando
  desde tu hilo, y un iterador perezoso (o `filter_fn`) solo se lee un poco por delante. Con más de un worker las
  listas del informe salen en el orden en que terminaron las descargas. Empieza con pocos: todos atacan al mismo
  servidor de Trapper.
- **El informe** (`DownloadReport`, el mismo tipo que devuelven las descargas de
  [Classification media](classification_media.md)): `downloaded`, `skipped` (listas de rutas), `failed`, `directory`, `manifest`,
  `archive`, `ok` y `total`. No es una lista, pero `for path in report` recorre los ficheros escritos y `len(report)` los cuenta.
  Es siempre verdadero en un `if`, aunque no se haya escrito nada (pregunta a `report.ok`), y no tiene índice: usa
  `report.downloaded[0]`.
- **Nombres.** `<name><extensión>`, la extensión sale del `mime` del resource; se añade `-<pk>` cuando dos resources
  comparten nombre; el nombre se limpia de los caracteres que un sistema de ficheros rechaza. `kind="thumbnail"` o
  `"preview"` guarda `<name>-thumbnail.jpg`, junto a los originales. La carpeta de una colección es plana: la lista de
  resources no dice a qué deployment pertenece cada uno.
- **Progreso.** `progress_callback(event, data)` se llama por cada fichero con `"downloaded"`, `"skipped"` o `"failed"` y
  `{"resource", "path", "index", "total"}` (también `"error"` en un fallo); `total` es `None` con un `filter_fn`.
- Funciona también sobre la lista de resources que le des: `client.resources.download_many(resources, "folder/")`.

## Limitado a una colección o a una localización

Cada patrón de acceso tiene una variante `_by_collection`/`_by_location`, que usa
`/storage/api/resources/collection/{collection_id}` o `/storage/api/resources/location/{location_pk}`
en lugar del endpoint general:

```python
# Todos los recursos de una colección (perezoso)
for res in client.resources.where_by_collection(collection_id=5):
    print(res)

page = client.resources.get_by_collection(collection_id=5, page=2, page_size=25)
result = client.resources.get_all_by_collection(collection_id=5)
res = client.resources.find_by_collection(collection_id=5, resource_id=123)

# Todos los recursos de una localización (perezoso)
for res in client.resources.where_by_location(location_pk=42):
    print(res)

page = client.resources.get_by_location(location_pk=42, page_size=10)
result = client.resources.get_all_by_location(location_pk=42)
res = client.resources.find_by_location(location_pk=42, resource_id=99)
```

Así es también como se listan los recursos de una [colección](collections.md): `CollectionsComponent`
solo lista *colecciones*, no los recursos que contienen.

!!! note "Paginación"
    En las rutas antiguas Trapper ordena la lista de recursos por fecha de grabación, que no es única, así que sus
    páginas pueden repetir y saltarse filas. `where()`, `all()` y `get_all()` piden páginas de 500 (una petición si
    la lista cabe) y quitan las filas repetidas; una lista más larga emite un `UnstableOrderWarning`. En la API
    nueva se ordena por `pk`.
