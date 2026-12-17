# Following long operations (progress)

Downloads, uploads and imports in chunks take a while. All of them take the same argument,
`progress_callback=callback`, and call `callback(event, data)` with the same three **standard events**, always in this
order: one `start`, any number of `advance`, one `finish`.

| Event | `data` |
|---|---|
| `start` | `task` (`"download"`, `"upload"`, `"import"`, `"export"`), `total` (`None` if unknown), `unit` (`"files"`, `"bytes"`, `"chunks"`, `"classifications"`), `done` |
| `advance` | `task`, `n` (what was done now), `done` (all so far), `total`, `unit`, and what the operation says about it (a download: `status`, `path`, `resource` or `media_id`, `error`) |
| `finish` | `task`, `ok` (`False` if something failed or the operation stopped), `done`, `total`, `unit` |

`finish` comes also when the operation stops on an error (`ok=False`).

| Operation | Task | Unit | Total |
|---|---|---|---|
| `resources.download_many()`, `collections` and `deployments` downloads | `download` | `files` | `total=` if given |
| `classification_media.download_project_media_files()`, `download_collection_media_files()` | `download` | `files` | the files to download |
| `resources.download()`, `classification_package.download_package()` / `download_project_package()`, `classification_media.download_media_file()`, `classification_results.download_frames()`, `client.download_to()` | `download` | `bytes` | the `Content-Length`, `None` if the server does not send it |
| `HTTPUploader` (v1), `TusUploader` (v2) | `upload` | `bytes` | the size of the file |
| `import_locations()`, `import_deployments()`, `import_classifications()` | `import` | `chunks` | 1, or the chunks with `split=True` |
| `classification_results.export_annotations()` | `export` | `classifications` | `None`: the pages come as it goes |
| `classification_results.export_dataset()` | `export` | `images` | the images to download |

An upload that resumes starts with `done` at what was already sent. A download that is retried (a cut connection, a
`502`/`503`/`504`) starts its events again from `0`: the attempt that failed ends with `finish` and `ok=False`, so a bar
closes before the next one opens. The bytes counted are those that came over the wire, so with a compressed answer they
match the `Content-Length` and not the size of the saved file.

## One big file

A data package is a zip of hundreds of megabytes. A single file shows no progress between files, so it reports bytes:

```python
from trapper_client.progress import tqdm_progress

client.classification_package.download_project_package(7, "doñana.zip", progress_callback=tqdm_progress())
client.resources.download(29, "images/", progress_callback=tqdm_progress())
```

`download_to()` does the same for any URL of the server that you already have (the link of a media row, the
`download_url` of a package). The file goes to a `.part` file beside it and is moved into place only when it is whole; network
failures and `502`/`503`/`504` are retried. The links Trapper gives carry their own token, so nothing is sent with them;
`authenticate=True` sends your credentials to a route of the API, and only to a URL of your own server:

```python
path = client.download_to(package.download_url, "packages/", progress_callback=tqdm_progress())
path = client.download_to("api/v2/...", "original.jpg", authenticate=True)
```

The methods that download many files (`download_many()`, the downloads of a collection or a deployment) report files, not
the bytes of each one.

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
