# Seguir las operaciones largas (progreso)

Las descargas, las subidas y las importaciones en trozos tardan. Todas toman el mismo argumento,
`progress_callback=callback`, y llaman a `callback(event, data)` con los mismos tres **eventos estándar**, siempre en
este orden: un `start`, cualquier número de `advance` y un `finish`.

| Evento | `data` |
|---|---|
| `start` | `task` (`"download"`, `"upload"`, `"import"`, `"export"`), `total` (`None` si no se sabe), `unit` (`"files"`, `"bytes"`, `"chunks"`, `"classifications"`), `done` |
| `advance` | `task`, `n` (lo hecho ahora), `done` (todo hasta ahora), `total`, `unit`, y lo que diga la operación (una descarga: `status`, `path`, `resource` o `media_id`, `error`) |
| `finish` | `task`, `ok` (`False` si algo falló o la operación se detuvo), `done`, `total`, `unit` |

`finish` llega también cuando la operación se detiene por un error (`ok=False`).

| Operación | Tarea | Unidad | Total |
|---|---|---|---|
| `resources.download_many()`, descargas de `collections` y `deployments` | `download` | `files` | `total=` si se da |
| `classification_media.download_project_media_files()`, `download_collection_media_files()` | `download` | `files` | los ficheros por descargar |
| `resources.download()`, `classification_package.download_package()` / `download_project_package()`, `classification_media.download_media_file()`, `classification_results.download_frames()`, `client.download_to()` | `download` | `bytes` | el `Content-Length`, `None` si el servidor no lo envía |
| `HTTPUploader` (v1), `TusUploader` (v2) | `upload` | `bytes` | el tamaño del fichero |
| `import_locations()`, `import_deployments()`, `import_classifications()` | `import` | `chunks` | 1, o los trozos con `split=True` |
| `classification_results.export_annotations()` | `export` | `classifications` | `None`: las páginas llegan sobre la marcha |
| `classification_results.export_dataset()` | `export` | `images` | las imágenes a descargar |

Una subida que se reanuda empieza con `done` en lo que ya se había enviado. Una descarga que se reintenta (una conexión
cortada, un `502`/`503`/`504`) vuelve a enviar sus eventos desde `0`: el intento que falló termina con `finish` y
`ok=False`, así que una barra se cierra antes de que se abra la siguiente. Los bytes contados son los que llegaron por la
red, así que con una respuesta comprimida coinciden con el `Content-Length` y no con el tamaño del fichero guardado.

## Un fichero grande

Un paquete de datos es un zip de cientos de megabytes. Un solo fichero no muestra progreso entre ficheros, así que informa
de bytes:

```python
from trapper_client.progress import tqdm_progress

client.classification_package.download_project_package(7, "doñana.zip", progress_callback=tqdm_progress())
client.resources.download(29, "images/", progress_callback=tqdm_progress())
```

`download_to()` hace lo mismo con cualquier URL del servidor que ya tengas (el enlace de una fila de media, el
`download_url` de un paquete). El fichero va a un `.part` junto a él y se mueve a su sitio solo cuando está entero; los fallos
de red y los `502`/`503`/`504` se reintentan. Los enlaces que da Trapper llevan su propio token, así que con ellos no se
envía nada; `authenticate=True` envía tus credenciales a una ruta de la API, y solo a una URL de tu propio servidor:

```python
ruta = client.download_to(package.download_url, "paquetes/", progress_callback=tqdm_progress())
ruta = client.download_to("api/v2/...", "original.jpg", authenticate=True)
```

Los métodos que descargan muchos ficheros (`download_many()`, las descargas de una colección o de un despliegue)
informan de ficheros, no de los bytes de cada uno.

Las operaciones siguen enviando además los eventos propios que siempre tuvieron (`"downloaded"`, `"skipped"`,
`"failed"`, `"chunk_progress"`, `"upload_created"`...): un callback que lea solo los tres de arriba sirve para todas.

## Barras listas para usar

```python
from trapper_client.progress import rich_progress, tqdm_progress

client.resources.download_many(resources, "./imgs", progress_callback=tqdm_progress())

with rich_progress() as progress:
    client.get_uploader(progress_callback=progress).upload("package.zip", "season1/package.zip")
```

`pip install "wildintel-trapper-sdk[progress]"` trae `tqdm` y `rich`. Los bytes se muestran como bytes.

## La tuya

```python
def callback(event, data):
    if event == "advance":
        print(f"{data['task']}: {data['done']}/{data['total']} {data['unit']}")
```

Cualquier cosa que se llame como `callback(event, data)` es un `trapper_client.progress.ProgressCallback`. Los métodos de
descarga lo llaman desde el hilo que los llama, así que no necesita cerrojos; los uploaders lo llaman desde el hilo de su
bucle de eventos.
