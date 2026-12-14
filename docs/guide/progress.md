# Following long operations (progress)

Downloads, uploads and imports in chunks take a while. All of them take the same argument,
`progress_callback=callback`, and call `callback(event, data)` with the same three **standard events**, always in this
order: one `start`, any number of `advance`, one `finish`.

| Event | `data` |
|---|---|
| `start` | `task` (`"download"`, `"upload"`, `"import"`), `total` (`None` if unknown), `unit` (`"files"`, `"bytes"`, `"chunks"`), `done` |
| `advance` | `task`, `n` (what was done now), `done` (all so far), `total`, `unit`, and what the operation says about it (a download: `status`, `path`, `resource` or `media_id`, `error`) |
| `finish` | `task`, `ok` (`False` if something failed or the operation stopped), `done`, `total`, `unit` |

`finish` comes also when the operation stops on an error (`ok=False`).

| Operation | Task | Unit | Total |
|---|---|---|---|
| `resources.download_many()`, `collections` and `deployments` downloads | `download` | `files` | `total=` if given |
| `classification_media.download_project_media_files()`, `download_collection_media_files()` | `download` | `files` | the files to download |
| `HTTPUploader` (v1), `TusUploader` (v2) | `upload` | `bytes` | the size of the file |
| `import_locations()`, `import_deployments()`, `import_classifications()` | `import` | `chunks` | 1, or the chunks with `split=True` |

An upload that resumes starts with `done` at what was already sent.

The operations also keep sending the events of their own that they always had (`"downloaded"`, `"skipped"`,
`"failed"`, `"chunk_progress"`, `"upload_created"`...): a callback that reads only the three above works with all of
them.

## Bars ready to use

```python
from trapper_client.progress import rich_progress, tqdm_progress

client.resources.download_many(resources, "./imgs", progress_callback=tqdm_progress())

with rich_progress() as progress:
    client.get_uploader(progress_callback=progress).upload("package.zip", "season1/package.zip")
```

`pip install "wildintel-trapper-sdk[progress]"` brings `tqdm` and `rich`. Bytes are shown as bytes.

## Your own

```python
def callback(event, data):
    if event == "advance":
        print(f"{data['task']}: {data['done']}/{data['total']} {data['unit']}")
```

Anything called as `callback(event, data)` is a `trapper_client.progress.ProgressCallback`. The download methods call
it from the calling thread, so it needs no locking; the uploaders call it from the thread of their event loop.
