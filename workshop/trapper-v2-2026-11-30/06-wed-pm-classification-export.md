# Wed 2 Dec, 14:30–17:00 — Technical audit of OpenAPI v2, part II: classification & export

**Goal:** audit the classification, tagging, bulk validation and export endpoints. **Output:** part II audit log and a
decision on each problem below.

> **Problems are described in the master document**, [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md),
> each with its entry for v1, v2 and the new API, a real example and a proposal.

## Agenda

| Time | Block | Problems |
|---|---|---|
| 14:30 | Writing classifications: the import and the missing write API | #53, #10, #82, #55 |
| 15:15 | Reading classifications: rows and filters | #54, #59, #63, #58 |
| 15:45 | The tables: paging, contents, filters | #49, #50, #51, #52 |
| 16:10 | The data package and the other exports | #66, #67, #68 |
| 16:35 | API-to-UI alignment (this morning's journey) and decisions | — |

## Problems to discuss

**The goal is to improve the new API (v2-ninja).** These are the problems of this session: found on Trapper v1, v2
and/or the new API, and grouped by what the new API already did with them: **already solved** (confirm it),
**solved partly** (is the rest needed?) and **still to solve** (should the new API solve it, how, and how soon?). The
v1 and v2 columns only say where the problem was seen. The answers go to *Output: decisions*, and from there to the
triage of Thursday.

<!-- issues:wed-pm -->
**Already solved in the new API** (3). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 10 | Answer an invalid classification import with a `400` and the report | ✅ solved | ❌ open | ❌ open | Solved: keep it; add unknown `_id` and box shape to the validation |
| 59 | Call the filter for an approved classification the same in v1 and v2 | ✅ solved | ❌ open | ❌ open | Solved: keep |
| 58 | Answer `classified` and `classified_ai` in the results and media tables | ✅ solved | — no | ❌ open | Solved: keep |

**Solved partly in the new API** (5). Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 55 | Document the format of the results table that can be imported, and what `observationID` is | 🟡 partly | ❌ open | ❌ open | One importable format; what `observationID` is |
| 54 | Return in the classification list the fields the results table has | 🟡 partly | ❌ open | ❌ open | Typed attributes with species pk; project pk in the row |
| 63 | Filter the user and AI lists by deployment or collection without the project | 🟡 partly | ❌ open | ❌ open | Tables by deployment/collection without project (by design?) |
| 51 | Filter by the collection's own pk, not by its link to the classification project | 🟡 partly | ❌ open | ❔ not checked | Key by collection pk, not by link pk |
| 52 | Make `private_species` of the media table work | 🟡 partly | ❌ open | ❌ open | `private_species`: does it hide anything? (no `500` now) |

**Still to solve in the new API** (7). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 53 | Create, update and approve classifications through the API | ❌ open | ❌ open | ❌ open | Classification write/approve for every project; bulk approval |
| 82 | Reject unknown values of the classification import flags | ❌ open | ❔ not checked | ❔ not checked | Strict boolean parsing of the import flags |
| 49 | Let the media table be read in pages | ❌ open | ❌ open | ❌ open | Paginate the tables, or a documented limit |
| 50 | Say in the media table what each image shows, and fill `exifData` | ❌ open | ❌ open | ❌ open | Observations in the media table; fill or drop `exifData` |
| 66 | Read the list parameters of the data package (`keywords`, `licenses`, `private_species`) | ❌ open | ❌ open | ❌ open | List parameters of the package (`keywords`, `licenses`, `private_species`) |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | ❌ open | ❔ not checked | ❌ open | Package cache: no duplicates; `get_released` with no release → `404` |
| 68 | Do not fail the data package of a project with no admin | ❔ not checked | ❌ open | ❔ not checked | Package of a project with no admin: fall back or say why |
<!-- /issues -->

Related, discussed in other sessions: #9 (task endpoint, Mon AM), #31 and #48 (empty answers, Mon AM), #65 (booleans,
Mon PM), #56, #75, #85 (boxes and species on import, Tue PM), #41 (downloads, Tue AM).

## Working material

### The endpoints of this session (new API)

| Endpoint | Replaces (gone in the 27 Nov image) |
|---|---|
| `GET classifications/`, `{pk}/` | `media_classification/api/classifications` |
| `GET user-classifications/`, `{pk}/` | `.../user-classifications` |
| `GET ai-classifications/`, `{pk}/`, `results/{project_pk}/` | `.../ai-classifications` |
| `GET classifications/map/` (unpaginated) | `.../classifications_map` |
| `POST classifications/import/` | `.../classifications/import/` |
| `GET classifications/results/{project_pk}/` (gzip CSV) | `.../classifications/results/<pk>/` |
| `GET classifications/results/agg/{project_pk}/` (GeoJSON or gzip CSV) | `.../results/agg/<pk>/` |
| `GET classifications/media/{project_pk}/` (gzip CSV) | `.../media/<pk>/` |
| `GET classifications/package/{project_pk}/` | `.../package/<pk>/` |
| `GET sequences/`, `{pk}/` | `.../sequences` |
| `POST cs-classifications/{slug}/classify[/...]`, `approve`, `feedback`, `delete` | citizen science app |

### Bulk operations (with #53)

Today "bulk" means the CSV import (asynchronous, all or nothing, outcome only in the database) and the citizen science
`classify/` for a set of resources. A real project has 10⁵-10⁶ AI detections. Proposals to discuss under #53:

- `POST /classifications/bulk/` (JSON lines or CSV) → `202 {task_id}`; the task reports rows accepted and rejected
  with reasons (#9).
- Bulk approval by filter: `POST /classifications/approve/?project=…&ai_provider=…&confidence=0.9` → a task.
- `observationID`/`_id` as the key, so that re-importing updates (#55).
- Validation before queueing: bundled schema (#57), box shape (#75), species of the classificator (#85).

### Exports

| Export | Endpoint | Sync / async | Problems |
|---|---|---|---|
| Observations (Trapper format) | `classifications/results/{pk}/?camtrapdp=False` | sync, gzip | #55, #56 |
| Observations (Camtrap DP) | same, `camtrapdp=True` | sync | #65 |
| Media table | `classifications/media/{pk}/` | sync, not paged | #47-#52 |
| Trap rates | `classifications/results/agg/{pk}/` | sync | |
| AI observations | `ai-classifications/results/{pk}/` | sync | #60, #62 |
| Data package (Camtrap DP zip) | `classifications/package/{pk}/` | builds, then a URL | #66, #67, #68, #57 |
| Locations / deployments | `locations/export/`, `deployments/export/` | sync | #29, #31 |
| Resources (files) | — | — | #40, #41 |

Questions: one asynchronous export-job model for all of them (`POST /exports/` → task → download URL with expiry)?
Which Camtrap DP version is targeted (1.0.x)? Is the package validated with frictionless before it is released?

### API-to-UI alignment

For each user action of the morning's journey, the endpoint that supports it (a gap is a problem for the master
document):

| User action (UX) | Endpoint (new API) | Exists? | Problem # |
|---|---|---|---|
| | | | |

## Checks still open

Not checked: #47 and #52 on the new API (no approved human or species in the data of the image), #68 on v2 and the new
API (a project with no admin). The package cache of project 1 in the sandbox is left broken on purpose (#67).

## Output: decisions

<!-- decisions:wed-pm -->
| # | Solve it? (yes / no, and why / later) | How (the master document's proposal, or another) | Priority (critical / desirable / future) | Owner |
|---|---|---|---|---|
| 10 |  |  |  |  |
| 59 |  |  |  |  |
| 58 |  |  |  |  |
| 55 |  |  |  |  |
| 54 |  |  |  |  |
| 63 |  |  |  |  |
| 51 |  |  |  |  |
| 52 |  |  |  |  |
| 53 |  |  |  |  |
| 82 |  |  |  |  |
| 49 |  |  |  |  |
| 50 |  |  |  |  |
| 66 |  |  |  |  |
| 67 |  |  |  |  |
| 68 |  |  |  |  |
<!-- /decisions -->

**New problems found in this session:** add them to the master document with the next number and list them here.
