# Inventory of the version checks (#160)

Step 1 of #160: where the SDK tells Trapper v1 (`legacy`) from the new API (`ninja`, v2). Nothing here changes code; it is the
list that the later steps work from. Made from the source on `development`: 190 code sites in 46 files (comments and
docstrings are not counted; the mentions of the dialect there are only explanations).

## How the version is known

- `APIClientBase.api_flavor` (`api_client_base.py`) is `"legacy"` or `"ninja"`. `trapper_version="v1"` or `"v2"` (`"ninja"`)
  forces it; with `"auto"` the server version is detected first and, for a v2 server, `GET api/v2/probe/auth/` decides
  (the intermediate 2.0.0a2 image is refused with `UnsupportedVersionError`). It is detected once and cached.
- `components/base.py` has the helpers that everything else uses:
  - `versioned(legacy, ninja=...)`: a route that is different in v2, read on a component as `endpoint`.
  - `is_ninja(client)`: `api_flavor == "ninja"`.
  - `supported_versions` (a class attribute) with `_require_version(...)` / `_ensure_supported()`: a component or a method
    that exists only in v1 (`("v1",)`) or only in v2 (`("v2",)`).
  - `require_new_api(client, method)` (`components/_annotations.py`): the same for a function that is not a component.
- `UnsupportedVersionError` is in `err.py`; it is what all the guards raise.

## Sites by kind

| Kind | What it is | Sites |
| --- | --- | --- |
| route | `versioned(...)`: another route for the same resource | 20 |
| branch | `is_ninja(...)`, `api_flavor ==` or `_known_ninja(...)` choosing a parameter, a shape or a call | 59 |
| guard | `require_new_api(...)` or a `raise UnsupportedVersionError`: v2-only functions | 35 |
| versions | `supported_versions`, `_require_version(...)`, `_ensure_supported()`: components and methods of one version only | 31 |
| declaration | `ninja_*` class attributes, `export_ninja_query`, `export_is_file_on_ninja`, and the names that the schemas rename (`ninja_names`) | 45 |

The counts are of the patterns above, found by reading the source with a script; they are a guide to the size of the work,
not an exact budget. Other forms of the same check, **not** in the counts:

- `server_version == "v1"` / `"v2"`, which looks at the release and not at the API (`api_client_base.py`, `locations.py`
  for `in_bbox`, `classifications.py` for the flat boxes of the import, `_classification_filters.py`): 5 sites, to be
  looked at one by one in step 3, since the adapter is chosen by `api_flavor`.
- `known_filters` with a key per version (`{"v1": ..., "ninja": ...}, not "legacy"`) in `base.py`, `research_projects.py`,
  `research_project_collections.py`, `classification_projects.py`, `resources.py`, `_classification_filters.py` and others
  (about 25 lines in 12 files): the filters that each dialect accepts. They go with the filter rules to the adapter (step 3).
- `getattr(client, "api_flavor", None) == "ninja"` (it does not use `is_ninja`): `clear_cache` in `api_query.py:515` and
  `overwrite_endpoint` in `_classification_filters.py:114`.
- `SPECIAL_FEATURES` and `if flavor == "ninja"` in `status.py`: the routes by which `check_server` asks for each feature.

Also part of the difference, and not counted: the maps `_NINJA_RENAMES` and `_NINJA_SORT_NAMES` (`components/base.py`),
the pagination by `after` of v2 (`_reads_by_after`, `_next_after`, `_first_of_all` in `api_client_base.py`) against the
pages of v1, and the `id` that v2 calls `pk` (`with_pk`).

## What differs, and where it should end up

| Difference | Examples | Target (step) |
| --- | --- | --- |
| Routes | `versioned("geomap/api/locations", ninja="api/v2/locations/")` | the adapter of each dialect (steps 2-3) |
| Ordering | `ninja_sort_by` (`sort_by=id`), `_NINJA_SORT_NAMES`; `unstable_order` on v1 | adapter, with the rest of the query rules of `base.py` (step 3) |
| Filters that are broken or renamed | `broken_filters`, `ninja_broken_filters`, `_NINJA_RENAMES`; `project`/`ai_provider` names; `tags` with a comma | adapter: the translation of names and of the order belongs to it (step 3) |
| Export | `export_is_file_on_ninja`, `export_ninja_query` | adapter (step 3) |
| Pagination and cache | `after` in `api_client_base.py`; `clear_cache` in `api_query.py` | adapter (step 3) |
| Upload | `NINJA_UPLOAD_AUTH_ENDPOINT`; credentials in the uploader and `resources.py` | adapter (step 4, by area) |
| Normalising the response | `with_pk` (`id` to `pk`) in `api_client_base.py`; the `_ninja_*` conversions of `classification_media` and `classification_projects` | adapter: `with_pk` with the pagination (step 3), the `_ninja_*` ones by area (step 4) |
| Names of fields | `ninja_names` and the `id`/`pk` of `with_pk` | stay in the schemas as data, read by the adapter (step 4) |
| Only one version | `supported_versions` of `maps`, `locations_geojson` (v1) and of `ai_providers`, `ai_runs`, `tasks` (v2), and `_require_version("v1")` in four methods of `collections`; `require_new_api` in annotations, dataset export, evaluation | one mechanism for both, kept as it is (step 4) |
| Per-component branches | `is_ninja` inside `classification_media`, `resources`, `deployments`, ... | move by area into the adapters (step 4) |

## Sites by file

| File | route | branch | guard | versions | declaration | total |
| --- | --- | --- | --- | --- | --- | --- |
| `components/base.py` |  | 7 | 1 | 9 | 11 | 28 |
| `components/_annotations.py` |  | 1 | 13 |  |  | 14 |
| `components/deployments.py` | 3 | 3 | 4 | 1 | 3 | 14 |
| `components/classification_projects.py` | 2 | 4 |  | 3 | 3 | 12 |
| `components/resources.py` | 1 | 9 |  | 1 |  | 11 |
| `components/classification_media.py` |  | 8 |  |  | 2 | 10 |
| `components/classifications.py` | 1 | 6 | 1 | 1 | 1 | 10 |
| `components/collections.py` | 1 | 2 | 1 | 4 |  | 8 |
| `components/locations.py` | 2 | 2 | 2 |  | 1 | 7 |
| `components/classification_package.py` | 1 | 2 | 1 |  | 2 | 6 |
| `api_client_base.py` |  | 3 | 2 |  |  | 5 |
| `components/classification_results_agg.py` |  | 3 | 1 |  | 1 | 5 |
| `components/ai_classifications.py` | 1 | 1 | 1 |  | 1 | 4 |
| `components/ai_runs.py` |  |  |  | 3 | 1 | 4 |
| `components/classifications_map.py` | 1 | 1 | 1 | 1 |  | 4 |
| `components/sequences.py` | 1 | 1 | 1 |  | 1 | 4 |
| `schemas/classifications.py` |  |  |  |  | 4 | 4 |
| `components/tasks.py` |  |  |  | 2 | 1 | 3 |
| `components/users.py` | 1 | 2 |  |  |  | 3 |
| `components/_geomap_writes.py` |  |  | 2 |  |  | 2 |
| `components/http_uploader.py` |  | 1 | 1 |  |  | 2 |
| `components/locations_geojson.py` |  |  |  | 2 |  | 2 |
| `components/research_project_collections.py` | 1 | 1 |  |  |  | 2 |
| `components/research_projects.py` | 1 | 1 |  |  |  | 2 |
| `schemas/research_projects.py` |  |  |  |  | 2 | 2 |
| `status.py` |  |  |  | 2 |  | 2 |
| `annotation_export.py` |  |  | 1 |  |  | 1 |
| `components/ai_providers.py` |  |  |  | 1 |  | 1 |
| `components/classificators.py` | 1 |  |  |  |  | 1 |
| `components/maps.py` |  |  |  | 1 |  | 1 |
| `components/species.py` | 1 |  |  |  |  | 1 |
| `components/user_classifications.py` | 1 |  |  |  |  | 1 |
| `dataset_export.py` |  |  | 1 |  |  | 1 |
| `evaluation.py` |  |  | 1 |  |  | 1 |
| `schemas/ai_classifications.py` |  |  |  |  | 1 | 1 |
| `schemas/ai_providers.py` |  |  |  |  | 1 | 1 |
| `schemas/base.py` |  |  |  |  | 1 | 1 |
| `schemas/classificators.py` |  |  |  |  | 1 | 1 |
| `schemas/collections.py` |  |  |  |  | 1 | 1 |
| `schemas/deployments.py` |  |  |  |  | 1 | 1 |
| `schemas/locations.py` |  |  |  |  | 1 | 1 |
| `schemas/provenance.py` |  |  |  |  | 1 | 1 |
| `schemas/resources.py` |  |  |  |  | 1 | 1 |
| `schemas/tasks.py` |  |  |  |  | 1 | 1 |
| `schemas/user_classifications.py` |  |  |  |  | 1 | 1 |
| `trapper_client.py` |  | 1 |  |  |  | 1 |

## What the next steps must keep

- No change of behaviour and none of the public API: the unit tests and the e2e of v1 and v2 must give the same result
  before and after each step.
- `versioned()`, `is_ninja()`, `require_new_api()` and `supported_versions` stay importable while anything uses them; what
  is left of them goes in the last step.
- v1 e2e needs an instance (there is none yet): it has to be created and seeded before step 2 is merged.
