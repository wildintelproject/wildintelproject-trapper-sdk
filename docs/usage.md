# Usage

## Creating a client

Authenticate with a static token:

```python
from trapper_client import TrapperClient

client = TrapperClient(
    base_url="https://your-trapper.example",
    access_token="<token>",
)
```

Or with username and password:

```python
client = TrapperClient(
    base_url="https://your-trapper.example",
    user_name="user",
    user_password="password",
)
```

### A server with its own certificate

A server whose certificate is self-signed, or signed by the CA of your institution, is not trusted by default. Give the
CA certificate (a file in PEM format) as `verify_ssl`:

```python
client = TrapperClient(
    base_url="https://your-trapper.example",
    access_token="<token>",
    verify_ssl="/etc/ssl/institution-ca.pem",   # or a Path
)
```

`verify_ssl=True` (the default) uses the CA of the system and `verify_ssl=False` turns the check off, which is only for a
test server. `verify_ssl=None` is `True`, and an `ssl.SSLContext` of your own is used as it is. A path that is not a file, or is not a certificate, raises `ValueError` when the client is built. When the
certificate of a server is not trusted, `err.CertificateVerificationError` (an `OSError`, not an `APIError`: the server gave no answer) says so and what to pass; the uploaders raise it too.

Every resource is available as an attribute of `client` — `client.locations`, `client.deployments`,
`client.classification_results`, and so on (see the full list on the [Home](index.md#available-resources)
page). All of them share the exact same interface described below, because they all inherit it from
the same base class (`TrapperComponent`). Learning it once means you already know how to use every
component in the SDK.

---

## The six access patterns

Every component exposes the same six methods. They differ only in *how much* data they fetch and
*when*:

| Method | Returns | Use it when... |
|---|---|---|
| `get(page=1, page_size=50, **filters)` | One `PaginatedResult` page | You want a specific page — e.g. building your own pagination UI |
| `get_all(page_size=100, **filters)` | One `PaginatedResult` with *every* item merged | You want everything at once and it comfortably fits in memory |
| `where(**filters)` | Lazy `APIQuery` iterator | You want to stream through items page-by-page, without loading everything upfront |
| `all(**filters)` | Same as `where()` — it's a plain alias | You just want to read "iterate over all of this resource" |
| `find(pk)` | One typed model instance | You already know the primary key |
| `export(file=..., **filters)` | `Path` to a CSV file, or `list[Model]` if `file=None` | You want a CSV dump, or plain model instances without pagination bookkeeping |

Every `**filters` keyword becomes a query-string parameter sent to the server — which ones are
accepted depends on the component (see each component's page under **Component Guides** in the nav).

### `get()` — one page

```python
page = client.locations.get(page=1, page_size=25)

print(page.pagination.count)   # total items on the server
print(page.pagination.pages)   # total number of pages
for loc in page.results:
    print(loc.pk, loc.name)
```

Pass extra keyword arguments to filter the results:

```python
page = client.deployments.get(page=1, page_size=50, research_project=3)
```

### `get_all()` — every page, merged

`get_all()` calls `get()` repeatedly under the hood and merges every page into a single
`PaginatedResult`. Convenient, but it loads everything into memory before returning.

```python
result = client.research_projects.get_all(page_size=100)
print(len(result.results), "projects")
```

### `where()` and `all()` — lazy iteration

`where()` returns an [`APIQuery`](api/api_query.md): pages are fetched on demand as you iterate,
so memory use stays flat regardless of how many items the server has.

```python
for loc in client.locations.where(page_size=100):
    print(loc.pk, loc.name)
```

`all()` is exactly the same method under a different name — use whichever name reads better at the
call site:

```python
for loc in client.locations.all():
    print(loc.pk, loc.name)
```

Both accept the same arguments: query filters as keywords, plus a client-side `filter_fn`:

```python
active = client.deployments.where(
    page_size=50,
    filter_fn=lambda d: d.end_date is None,
)
for dep in active:
    print(dep.pk)
```

And both can be used as a context manager to stop early without exhausting the iterator:

```python
with client.locations.where(page_size=50) as query:
    first_ten = [next(query) for _ in range(10)]
```

### `find()` — a single item by PK

```python
loc = client.locations.find(42)
print(loc.name, loc.coordinates)
```

### `export()` — dump to CSV (or get plain models)

`export()` writes all results to a CSV file and returns the path:

```python
path = client.locations.export(file="locations.csv")
print(f"Saved to {path}")
```

The CSV is written from the parsed rows, sorted alphabetically. Locations and deployments keep Trapper's
column names (`locationID`, `_id`, ...), so the file can be imported again; the other exports use the SDK's
names. To save the file **exactly as Trapper sends it**, with its own header, column order and values,
pass `raw=True` (it needs `file`, and `validate` does not apply):

```python
client.locations.export(file="locations.csv", raw=True)
```

Pass `file=None` to get a list of model instances instead — no CSV involved, just every item
fetched and parsed:

```python
records = client.deployments.export(file=None)
```

Some components validate/export a *different* schema than the one `get()`/`where()` use (e.g.
CamtrapDP-flavoured rows instead of Trapper's internal format) — that's `export_schema`, and it's
documented on each component's own page when it applies.

---

`find()` raises `err.NotFoundError` when there is no such item; with `raise_if_missing=False` it returns `None`:

```python
loc = client.locations.find(999999, raise_if_missing=False)   # None
```

### `first()` — just one item that matches

`first()` takes the filters of `where()` and returns the first item. If there is none it raises `err.NotFoundError`;
with `raise_if_missing=False` it returns `None`:

```python
dep = client.deployments.first(research_project=1)
loc = client.locations.first(search="don-99", raise_if_missing=False)   # None if there is none
```

`find(pk)` is for when you know the primary key. The order is that of the list (by `pk` on v2), and `search` matches
part of a text: to require an exact value add `filter_fn=lambda l: l.location_id == "don-01"`.

### `exists()` — is there any?

`exists()` takes the same filters and answers `True` or `False`, asking the server for a single row:

```python
if not client.deployments.exists(research_project=1):
    print("no deployments yet")
```

`False` means that the account sees none. A text filter such as `search` matches parts of a value: for an exact one
add `filter_fn`.

### `sole()` — exactly one

`sole()` is `first()` for when there must be only one: it raises `err.NotFoundError` if no item matches and
`err.MultipleResultsError` if more than one does.

```python
loc = client.locations.sole(search="don-01", filter_fn=lambda l: l.location_id == "don-01")
```

`search` alone matches parts of a value (`don-01` also finds `don-010`), hence the `filter_fn`.

### On a query: `where(...).first()`

The query that `where()` returns (and the `where_by_...()` methods) has `first()`, `sole()` and `exists()` too:

```python
client.locations.where(research_project=1).first(raise_if_missing=False)
client.locations.where(search="don-01").sole()
client.resources.where_by_location(42).exists()
```

They read from the beginning, even if you had iterated part of the query, and do not consume it. On the queries that
Trapper v2 answers with a whole file each call reads the file again.

!!! warning "Queries over a whole file (v2)"
    Observations, media and the resources of a project's collection are not read by pages on v2: `exists()`, `first()`, `sole()`, `count()`, `take()`, `pluck()`, `chunk()` and iterating **each download
    everything again**. Nothing is cached, so that you never get stale rows. If you are going to use the result more
    than once, read it once:

    ```python
    rows = list(client.classification_media.where_project_media(1))
    if rows:
        print(len(rows), rows[0])
    ```

### Chaining `where()`

A query can be narrowed with `where()` again; the filters add up (**and**):

```python
deployments = client.deployments.where(research_project=1)
if only_mine:
    deployments = deployments.where(owner=True)

deployments.where(filter_fn=lambda d: d.camera_model == "X").first(raise_if_missing=False)
```

Each call gives a new query and leaves the previous one as it was. Giving a filter again with another value is a
`ValueError`, not a replacement. On the queries over a whole file (v2 observations and media) only `filter_fn` can be
added.

### `union()`: an "or"

Trapper has no "or" between different filters. `union()` joins queries over the same endpoint: each is read on its
own, one after the other, and a row that came before (by its `pk`) is dropped.

```python
near = client.locations.where(search="don")
also = client.locations.where(search="sierra")
for location in near.union(also):             # also union(a, b, c)
    ...
near.union(also).count()                       # a row of both counts once
```

Nothing is requested until it is iterated, and the first query is read before the second. Every row is read, also for
`count()`. `first()`, `exists()`, `sole()`, `take()`, `chunk()`, `pluck()` and `to_dataframe()` work; `where()` and
`order_by()` do not (narrow each query before joining, and use `sorted()`). To match several values of **one** filter
that takes a list, there is no need for it: `client.deployments.where(location=[1, 2])`.

### `count()`, `take()` and `chunk()`

On a component, with filters, or on a query:

```python
client.deployments.count(research_project=1)               # how many
client.locations.where(research_project=1).take(10)        # a list with the first 10

for batch in client.resources.where(deployment=1).chunk(100):
    process(batch)                                         # lists of 100; the last one may be shorter
```

`count()` asks the server for its total with a single row. Trapper caches that total, so it can be behind the data
for a while (on v2 the SDK asks to rebuild it, which does not reach every cached total): `count(exact=True)` reads
and counts the rows, as `count()` with a `filter_fn` does. `chunk()` reads page by page: do not delete or change what
the filters look at while reading, or some rows are skipped.

**Trapper v1 cuts its lists** to the total it keeps for an hour, so a list read again after rows were added comes back
short, with no sign of it. The SDK asks v1 to count again on every read (`clear_cache`), which fixes this for lists in
their default order. It does **not** for a list asked with `order_by()` or `sort_by`: that one can stay short for up to
an hour. To read everything, leave the order out and sort the rows yourself.

### `order_by()`, `latest()` and `oldest()`

The server orders the list. They work on a component, with filters, and on a query:

```python
client.locations.order_by("location_id", research_project=1)
client.deployments.where(location=3).latest("start_date").first()   # the one that started last
client.resources.latest().take(10)                                  # the 10 created last (by pk)
```

A second order replaces the first. A field the list cannot be ordered by fails when the query is read (`400` on v2,
`500` on v1), and the two versions do not order by the same fields. On v1 rows that tie have no fixed order. Queries
that read a whole file (observations and media on v2) cannot be ordered: use `sorted()`.

### `pluck()` and `when()`

```python
client.locations.pluck("location_id", research_project=1)    # ['don-01', 'don-02', ...]

query = client.deployments.where(research_project=1)
query = query.when(only_mine, lambda q: q.where(owner=True))  # applied only if only_mine
```

`pluck()` reads every row. The step of `when()` must return a query; a third argument is applied when the condition
is false.

### `first_or_create()` and `update_or_create()`

For locations and deployments, on v2, so that a load script can be run again:

```python
location, created = client.locations.update_or_create(
    "don-07", research_project=1, longitude=-6.44, latitude=37.05, name="Don 7")

deployment, created = client.deployments.first_or_create(
    "2024A", research_project=1, location=location, start_date="2024-03-01T10:00:00")
```

A location is found by its identifier in the research project, a deployment by its code at the location, compared as
Trapper stores them (`"Don 07"` is `"don-07"`). `first_or_create()` leaves an existing one as it is;
`update_or_create()` writes to it the other fields given. They are not atomic.

### `find_many()`

Several items by `pk`, without a request for each:

```python
client.deployments.find_many([3, 1, 2])                        # in that order
client.locations.find_many([1, 999], raise_if_missing=False)   # only those found
```

The answer follows the order of the keys, so give a list or a tuple: a `set` has no order of its own.
It sends the keys in batches of 100. A key without an item raises `NotFoundError` unless `raise_if_missing=False`. It
works on locations, deployments, resources, collections, research and classification projects, classificators,
sequences, species, users, classification results and user and AI classifications. Users are the exception to the
batches: v1 ignores the filter, so the list is read and filtered here, and on v2 an account that is not staff asks for
one profile at a time. Since v1 ignores every filter of the users, `users.find_many()` refuses extra filters there.

## Beyond the six patterns: component-specific methods

Several components add their own methods on top of the six above, because their underlying
endpoint needs something the generic interface can't express — a resource nested under a parent
(`client.classification_media.get_project_media(project_id=7)`), a write operation simulating the
classic web UI (`client.locations.import_locations(...)`), or a non-paginated response shape
(`client.classification_package.get_project_package(...)`). Those are covered one component at a
time under **Component Guides** in the navigation — start there once you know *which* resource you
need; this page is about the mechanics every component shares.

!!! warning "`collection_id` doesn't always mean the same thing"
    Some of those component-specific methods accept a `collection_id` (or a `collection=` filter)
    that is **not** the storage collection's own pk, but the pk of an intermediate link table —
    `ClassificationProjectCollection` or `ResearchProjectCollection` — because that's what the
    server's `Classification.collection` foreign key actually points to. The parameter name is the
    same either way, so it's easy to pass the wrong pk without any error until the results come back
    empty. See [Classification Projects](guide/classification_projects.md#classified-resources-within-a-project-collection-link)
    and [Research Projects](guide/research_projects.md#collections-linked-to-a-project) for exactly
    which methods expect which pk, and how to resolve one from the other.

---

## Classification results — a worked example

Fetch paginated results for a classification project:

```python
page = client.classification_results.get_project_results(
    project_id=7,
    page=1,
    page_size=50,
    approved=True,
)
for row in page.results:
    print(row.observationID, row.scientificName)
```

Export all results for a project directly to CSV:

```python
client.classification_results.export_project_results(
    project_id=7,
    file="observations.csv",
)
```

Iterate lazily:

```python
for row in client.classification_results.where_project_results(project_id=7):
    print(row)
```

See the [Classifications guide](guide/classifications.md) for the full picture, including
`import_classifications()`.

---

## Passing objects where a primary key goes

Every `*_pk` parameter (and the `pk` of `find()`) takes the primary key as an `int` — or a numeric string — and also
the SDK object it stands for, as the methods return it:

```python
project = client.classification_projects.find(2)
client.classification_results.get_project_results(project)        # same as get_project_results(2)
link = client.classification_projects.get_all_project_collections(project).results[0]
client.classification_projects.get_all_collection_resources(link)  # the link, a ClassificationProjectCollection
client.resources.get_all_by_location(client.locations.find(27))
```

The signatures say which objects each one takes (`project_id: int | ClassificationProject`). An object of another
type — a `ClassificationProject` where a research project goes — is a `TypeError` before any request.

## Generic endpoint

For any endpoint not covered by a component, use `client.where()` directly:

```python
for item in client.where("api/deployments/", query={"research_project": 7}):
    print(item)
```
