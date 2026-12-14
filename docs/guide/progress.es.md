# Seguir las operaciones largas (progreso)

Las descargas, las subidas y las importaciones en trozos tardan. Todas toman el mismo argumento,
`progress_callback=callback`, y llaman a `callback(event, data)` con los mismos tres **eventos estándar**, siempre en
este orden: un `start`, cualquier número de `advance` y un `finish`.

| Evento | `data` |
|---|---|
| `start` | `task` (`"download"`, `"upload"`, `"import"`), `total` (`None` si no se sabe), `unit` (`"files"`, `"bytes"`, `"chunks"`), `done` |
| `advance` | `task`, `n` (lo hecho ahora), `done` (todo hasta ahora), `total`, `unit`, y lo que diga la operación (una descarga: `status`, `path`, `resource` o `media_id`, `error`) |
| `finish` | `task`, `ok` (`False` si algo falló o la operación se detuvo), `done`, `total`, `unit` |

`finish` llega también cuando la operación se detiene por un error (`ok=False`).

| Operación | Tarea | Unidad | Total |
|---|---|---|---|
| `resources.download_many()`, descargas de `collections` y `deployments` | `download` | `files` | `total=` si se da |
| `classification_media.download_project_media_files()`, `download_collection_media_files()` | `download` | `files` | los ficheros por descargar |
| `HTTPUploader` (v1), `TusUploader` (v2) | `upload` | `bytes` | el tamaño del fichero |
| `import_locations()`, `import_deployments()`, `import_classifications()` | `import` | `chunks` | 1, o los trozos con `split=True` |

Una subida que se reanuda empieza con `done` en lo que ya se había enviado.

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
