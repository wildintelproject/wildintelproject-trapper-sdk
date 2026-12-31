# Trapper versions (v1 and v2)

Trapper has two APIs and the SDK talks to both: **v1** (Django REST Framework, the routes of `/media_classification/api/...`)
and **v2**, the new API written with Django Ninja (`/api/v2/...`, release `2.0.0a4`, not released yet). There is no
compatibility between them, and none is intended. A Trapper 2 that still serves the old routes with DRF (for example the
`2.0.0a2` image) is not supported by the SDK (see the end of this page).

```python
client = TrapperClient(access_token="...", base_url="https://trapper.example.org")
client.server_version          # "v1" or "v2" — detected once, then cached
client.server_release          # exact release, e.g. "2.0.0a4" (None if the server does not report it)
```

## Version detection

With `trapper_version="auto"` (the default) the client reads the public `GET api/cs/version/` (`GET api/v2/cs/version/` on
v2) and takes the major number of the release it reports:

| Release reported | Version |
|---|---|
| `v1.7.4-2-g7540e9ed` | v1 |
| `2.0.0a4` | v2 |

If neither route gives a usable answer, the client falls back to `GET storage/api/upload-auth/` (`api/v2/collections/upload-auth/`
on v2), a route that exists only in v2: `404` on both is v1, `200`, `401` or `403` is v2; anything else is inconclusive
(`APIError`: set the version yourself). Skip the probe by passing `trapper_version="v1"` or `"v2"` (`"ninja"` is a synonym).

## What the SDK does on v2

On the new API:

- Every list, export and detail goes through its routes. A list is ordered by `id` (`sort_by=id`) unless you pass `sort_by`:
  its pages never repeat or skip rows. To read a whole list in that order (`where()`, `get_all()`, `export()`), the SDK
  asks with `after=<id>` instead of page numbers (Trapper `f2f6b02a` or later; earlier ones, and the lists without it, are
  read by pages): rows added or deleted meanwhile do not shift the rest, and `get_all()` counts the rows it read instead of
  giving the server's cached `count`. The exports (locations, deployments, media, results, AI results) are CSV files read in one
  request.
- **`id` and `pk`:** the new API names the primary key `id`. The SDK gives `pk` in every row (nested objects too) and accepts
  the filters of v1 (`pk`, `owner`, `approved`, `classified`, `ftype`...) and sends them with the new names, so the same code works on both.
- The errors carry what the server says (`status`, `code`, `errors`: see `APIError`), and the filters it does not know are a `400`.
- `deployment` and `collection` of the classification lists work without `project`.

## Lists on v1: the cached count

The old API keeps the total of a list for an hour and **cuts the rows to it**: a list asked again after something was
added comes back with as many rows as before, and nothing says that some are missing. The SDK sends `clear_cache=1`
with every paginated read of the old API, so `get()`, `where()`, `get_all()` and `count()` give the rows there are.

!!! warning "Not with `sort_by`"
    Trapper keeps the total of an ordered list apart, and `clear_cache` does not reach it: with `sort_by`, a list of v1
    can still be cut for up to an hour. To see what was just added, ask without `sort_by` and sort the rows yourself.

## What differs

| Feature | v1 | v2 |
|---|---|---|
| Package upload | `HTTPUploader` (custom chunked protocol) | `TusUploader` (tus 1.0 / tusd) |
| `client.upload_auth()` | — | ✔ |
| `client.maps`, `client.locations_geojson`, `classifications_map` | ✔ | `UnsupportedVersionError` (use `deployments.geojson()` and the paged classification lists) |
| `deployments.geojson()` | `UnsupportedVersionError` | ✔ |
| `collections.where_map()`, `where_append()`, `*_ondemand` | ✔ | `UnsupportedVersionError` (use `where(owner=True)`) |
| `locations.import_locations`, `deployments.import_deployments` | ✔ (web import form) | ✔ (`api/v2/…/import/` with the token, runs asynchronously) |
| `locations` and `deployments`: `create`, `update`, `delete`; `deployments.shift_timestamps` | ✘ | ✔ |
| `classification_results.import_classifications(overwrite_attrs=True)` | ✔ | `UnsupportedVersionError` (use `overwrite=True`) |
| `bboxes` in `import_classifications` | a list of boxes per row | one box per row |
| `classification_projects.create()`, `.add_collections()`, `.remove_collection()` | ✔ (web forms) | `UnsupportedVersionError` |
| Everything else | ✔ | ✔ |

## A Trapper 2 that does not serve the new API (not supported)

A server of Trapper 2 that does not serve `/api/v2/` (it answers anything but `200` or `401` to `api/v2/probe/auth/`, as `404` does; a `5xx` is an `APIError`)
is a DRF version: the SDK does not support it, whatever release it reports. The number does not tell the servers apart; the route
does. With `trapper_version="auto"` the SDK raises `UnsupportedVersionError` the first time it needs the API,
and the message gives the version that the server reports. There is no option to read it (`trapper_version="drf"` was removed).

## Uploading

```python
uploader = client.get_uploader()          # HTTPUploader on v1, TusUploader on v2
uploader.upload(Path("/data/package.zip"), "season1/package.zip")
```

On v2 the uploader authenticates with `Authorization: Token ...`, so the client needs an
`access_token`. Call `client.upload_auth()` first to find out, before any byte moves, whether the
token may upload (`403` = no uploader account). An interrupted upload resumes from the last byte
the server holds; its URL is kept in a `<file>.tusmeta.json` sidecar.

### Uploader account (v1 and v2)

A valid token is not enough to upload: the user also needs an **HTTP uploader account**
(`UserHttpUploaderAccount`), which a Trapper administrator grants in the Django admin
(*Accounts → User HTTP uploader accounts → Add*, pick the user). Without it the server refuses the
upload with `403 "HTTP uploader access not granted"`.

```python
try:
    client.upload_auth()                    # {"username": "..."} when the token may upload
except err.ForbiddenError:
    ...                                     # valid token, but no uploader account yet
except err.UnauthorizedError:
    ...                                     # unknown or missing token
```

Check it once before a long upload instead of finding out at the first byte. v1 needs the account too —
without it the uploader answers `403` to the login (`uploader/auth/login`) — but has no `upload_auth()` to check it
first (it raises `UnsupportedVersionError`).
