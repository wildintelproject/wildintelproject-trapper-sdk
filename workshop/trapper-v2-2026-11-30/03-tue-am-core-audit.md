# Tue 1 Dec, 09:30–13:30 — Technical audit of OpenAPI v2, part I: core data & sandbox

**Goal:** audit of research projects, locations, deployments, resources and collections, with live checks in the
sandbox. **Output:** the core endpoints audit, Camtrap DP alignment, and a decision on each problem below.

> **Problems are described in the master document**, [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md),
> each with its entry for v1, v2 and the new API, a real example and a proposal. Sandbox: `http://localhost:11280`
> (dataset 1).

## Agenda

| Time | Block | Problems |
|---|---|---|
| 09:30 | The write surface: what has no API | #1, #2, #6, #7, #8, #11, #15, #16, #22, #27, #34, #42 |
| 10:45 | Filters by place and by collection | #25, #32, #33 |
| 11:15 | Camtrap DP alignment of locations and deployments | #29 (and #23, #24, #28, #30 from Mon PM) |
| 11:45 | Resources and collections | #37, #40, #41, #46, #73 |
| 12:30 | Sandbox: the open checks, performance | (#79 from Mon PM) |
| 13:10 | Decisions | — |

## Problems to discuss

**The goal is to improve the new API (v2-ninja).** These are the problems of this session: found on Trapper v1, v2
and/or the new API, and grouped by what the new API already did with them: **already solved** (confirm it),
**solved partly** (is the rest needed?) and **still to solve** (should the new API solve it, how, and how soon?). The
v1 and v2 columns only say where the problem was seen. The answers go to *Output: decisions*, and from there to the
triage of Thursday.

<!-- issues:tue-am -->
**Already solved in the new API** (4). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 25 | Filter the list of locations by area | ✅ solved | ❌ open | 🟡 partly | Solved (`in_bbox`): keep; `radius` wanted? |
| 33 | Filter the list of deployments by area in every version | ✅ solved | ❌ open | 🟡 partly | Solved (`in_bbox`): keep |
| 29 | Give `session`, `array` and the bait type their own columns in the deployment export | ✅ solved | ❔ not checked | ❌ open | Solved (Camtrap DP export): document how groups/bait are packed |
| 37 | Do not answer `deployment__isnull` with a `500` | ✅ solved | ❌ open | ❌ open | Solved: keep a test |

**Solved partly in the new API** (1). Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 46 | Create a collection from a package through the API, and follow the task | 🟡 partly | ❌ open | ❌ open | Follow the processing task (#9); package YAML schema in the API |

**Still to solve in the new API** (16). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 1 | Add an endpoint to create research projects | ❌ open | ❌ open | ❌ open | Agree the create endpoint and its fields (members in the same call?) |
| 2 | Add update and delete endpoints for research projects | ❌ open | ❌ open | ❌ open | Agree `PATCH`/`DELETE` and who may use them |
| 6 | Manage research project roles and collections through the API | ❌ open | ❌ open | ❌ open | Endpoints for roles and for linking collections |
| 7 | Add create endpoints for classification projects and classificators | ❌ open | ❌ open | ❌ open | Create endpoints; agree the JSON of a classificator first |
| 8 | Import locations and deployments through the API | ❌ open | ❌ open | ❌ open | Import routes on `/api/v2/` instead of admin actions; staff only? |
| 11 | Reject a blank `timezone` and `research_project` on import | ❔ not checked | ❌ open | ❔ not checked | Required fields in the location import (admin action today) |
| 15 | Return the species and standard attributes of a classificator | ❌ open | ❌ open | ❌ open | Return species, tracked species and template of a classificator |
| 16 | Reject unknown species when saving a classificator | ❔ not checked | ❌ open | ❔ not checked | Reject unknown species when saving a classificator (admin) |
| 22 | Create, update and delete locations through the API | ❌ open | ❌ open | ❌ open | CRUD routes for locations |
| 27 | Create, update and delete deployments through the API | ❌ open | ❌ open | ❌ open | CRUD routes for deployments of any project (not only CS) |
| 34 | Create, update and delete resources through the API | ❌ open | ❌ open | ❌ open | Update/delete routes for resources |
| 42 | Create, update and delete collections, and add or remove their resources, through the API | ❌ open | ❌ open | ❌ open | CRUD for collections and their membership |
| 32 | Filter the list of deployments by collection | ❌ open | ❌ open | ❌ open | Collection filter for deployments |
| 40 | Add an export endpoint for resources | ❌ open | ❌ open | ❌ open | A resources export |
| 41 | Download a set of resources through the API, asynchronously and by filters | ❌ open | ❌ open | ❌ open | Asynchronous download of a filtered set of files |
| 73 | Link each collection of a package to its own classification project | ❔ not checked | ❌ open | ❌ open | One classification project per collection of a package |
<!-- /issues -->

## Working material

### The write surface (the headline of this session)

Outside citizen science, teams and accounts, `/api/v2/` writes only three things: `POST collections/process/`,
`POST classifications/import/` and `POST classification-projects/<pk>/open-notebook/`. Everything else is done in the
**admin** (Unfold), which is now Trapper's web interface. The rows even carry `update_data`/`delete_data` (`null`, or
links to `/admin/.../change/` for classificators).

The question for the team: if the admin is the UI, which of its actions get an API twin for v2.0, and which later?
Fill in:

| Resource | Create | Update | Delete | Import | Problems | For v2.0? |
|---|---|---|---|---|---|---|
| Research project | admin | admin | admin | — | #1, #2, #6, #17 | |
| Location | admin import | admin | admin | admin action | #8, #11, #22 | |
| Deployment | admin import | admin (CS: `PATCH`) | admin (CS: `DELETE`) | admin action | #8, #27 | |
| Resource | package upload | admin | admin | — | #34 | |
| Collection | package (`process/`) | admin | admin | — | #42, #46 | |
| Classification project | admin | admin | admin | — | #7 | |
| Classificator | admin | admin | admin | — | #7, #15, #16 | |

### Camtrap DP alignment (deployments export of the 27 Nov image)

`deploymentID, locationID, locationName, latitude, longitude, coordinateUncertainty, deploymentStart, deploymentEnd,
setupBy, cameraID, cameraModel, cameraDelay, cameraHeight, cameraDepth, cameraTilt, cameraHeading, detectionDistance,
timestampIssues, baitUse, featureType, habitat, deploymentGroups, deploymentTags, deploymentComments` + Trapper's
`_id, timezone, ignoreDST`: the export is Camtrap DP 1.0 `deployments` (#29 solved). Questions:

- Dates `2024-03-01T10:00:00+0100`: Camtrap DP asks for ISO 8601 (`+01:00`) (#30).
- How are `session`, `array` and the bait type written into `deploymentGroups` and `deploymentTags`?
- `deploymentID` gets the location as a suffix on v2 (`don01-2024a-don-01`; on v1 it is the code `don01-2024a`), and the
  citizen science `PATCH` rewrites it: is it a stable identifier?
- The JSON row has none of these fields (#28): `?format=camtrapdp` on the list, or a richer row?

### Performance (with silk, installed in the image: `/silk/` when `USE_SILK`)

- [ ] Queries of `GET resources/?page_size=500`, `classifications/`, `ai-classifications/`, `sequences/` (N+1?).
- [ ] Cost of `count` on large tables, and what `clear_cache` clears (#78).
- [ ] `all_filtered=true` on 10⁵ rows.
- [ ] Depth cost of the pages (#79: measured 1.5-2× for the last page of the species list at 26-36k rows).

## Checks still open

Not checked: #11 (new API and v2, the admin import with a blank timezone), #16 (new API and v2, the classificator
form), #73 (new API, a package with two collections). They need a session in the admin of the sandbox.

## Output: decisions

<!-- decisions:tue-am -->
| # | Solve it? (yes / no, and why / later) | How (the master document's proposal, or another) | Priority (critical / desirable / future) | Owner |
|---|---|---|---|---|
| 25 |  |  |  |  |
| 33 |  |  |  |  |
| 29 |  |  |  |  |
| 37 |  |  |  |  |
| 46 |  |  |  |  |
| 1 |  |  |  |  |
| 2 |  |  |  |  |
| 6 |  |  |  |  |
| 7 |  |  |  |  |
| 8 |  |  |  |  |
| 11 |  |  |  |  |
| 15 |  |  |  |  |
| 16 |  |  |  |  |
| 22 |  |  |  |  |
| 27 |  |  |  |  |
| 34 |  |  |  |  |
| 42 |  |  |  |  |
| 32 |  |  |  |  |
| 40 |  |  |  |  |
| 41 |  |  |  |  |
| 73 |  |  |  |  |
<!-- /decisions -->

**New problems found in this session:** add them to the master document with the next number and list them here.
