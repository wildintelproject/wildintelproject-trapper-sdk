# Mon 30 Nov, 10:00–13:30 — Refactor architecture overview (API Ninja)

**Goal:** a shared technical baseline of the Django Ninja migration (`refactor-api-ninja`) and of what changes from
v1.7 / v2.0.0a2. **Output:** API v2 architecture map + list of critical migration/compatibility risks + a decision on
each problem below.

> **Problems are described in the master document**, [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md):
> each number has its entry for v1, v2 and the new API, with a real example and a proposal. Read the entry before
> discussing it; this document only says which problems belong to this session and what to decide.

## Agenda

| Time | Block | Problems |
|---|---|---|
| 10:00 | Repository & branch walkthrough (map below) | — |
| 10:45 | Backward compatibility & versioning | #80, #84, #12 |
| 11:30 | Authentication, permissions & teams | #4, #17, #69, #70, #76, #36 |
| 12:15 | Error handling & standards | #5, #81, #21, #31, #48, #13 |
| 12:50 | Asynchronous work | #9 |
| 13:10 | Decisions and risk list | — |

## Problems to discuss

**The goal is to improve the new API (v2-ninja).** These are the problems of this session: found on Trapper v1, v2
and/or the new API, and grouped by what the new API already did with them: **already solved** (confirm it),
**solved partly** (is the rest needed?) and **still to solve** (should the new API solve it, how, and how soon?). The
v1 and v2 columns only say where the problem was seen. The answers go to *Output: decisions*, and from there to the
triage of Thursday.

<!-- issues:mon-am -->
**Already solved in the new API** (1). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 69 | Limit the sequences to what the user can see, and fix their `search` | ✅ solved | ❌ open | ❌ open | Solved: keep (sequences scoped to the user) |

**Solved partly in the new API** (5). Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 12 | Accept token authentication for every write operation | 🟡 partly | ❌ open | ❌ open | Token for every write = an API route for every write (#1-#8) |
| 5 | Answer rejected create/update requests with a JSON `400` | 🟡 partly | ❌ open | ❔ not checked | One error envelope for the whole API: which one of the three shapes? |
| 21 | Use one URL convention, and answer API paths with JSON | 🟡 partly | ❌ open | ❌ open | JSON 404/405 under `/api/v2/`; the 301 for a missing slash and `POST` |
| 13 | Do not delete on a `GET` request | 🟡 partly | ❌ open | ❔ not checked | Confirm no change happens on a `GET` (admin deletes?) |
| 70 | Do not show every account and its email to every user, and let the user list be filtered | 🟡 partly | ❌ open | ❌ open | Who may list accounts at all? (e-mails already hidden) |

**Still to solve in the new API** (10). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 80 | Give clients a transition when routes are removed, and version the API | ❌ open | ❌ open | ❌ open | Versioning policy; transition for removed routes; stable version route |
| 84 | Publish the API schema without login | ❌ open | ❌ open | ❌ open | Public schema; publish it per release |
| 9 | Expose the outcome of asynchronous imports | ❌ open | ❌ open | ❌ open | A task endpoint for every `task_id` (imports, packages, AI runs) |
| 81 | Do not put exception texts in error responses | ❌ open | ❌ open | ❌ open | No exception texts in errors; error codes |
| 31 | Answer an empty export with an empty CSV, not a `400` | ❌ open | ❌ open | ❌ open | Empty export → empty CSV; forbidden → `403` |
| 48 | Answer an empty media or results table with an empty list, not a `400` | ❌ open | ❌ open | ❌ open | Empty table → empty answer; forbidden → `403` |
| 4 | Let owners see their own pending research projects | ❌ open | ❌ open | ❌ open | Should owners and admins see pending projects? With which `status`? |
| 17 | Approve or reject a pending research project through the API | ❌ open | ❌ open | ❌ open | Approve/reject route, or writable `status` |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | ❌ open | ❌ open | ❌ open | Experts/collaborators may import, or a clear `403` |
| 36 | Serve the files of a resource with the API token | ❌ open | ❌ open | ❌ open | Files with the token; signed URLs: expiry, revocation |
<!-- /issues -->

## Working material

### Architecture map (complete in the session)

What was read in the source of the 27 Nov image:

- Django Ninja + django-ninja-extra, one API at **`/api/v2/`** (`trapper/api.py`), a controller module per app
  (`<app>/api.py`; `api_tables.py`, `api_classify.py`, `api_misc.py` in media_classification; `api_cs.py` in geomap;
  `api_calibration.py`, `api_dashboard.py`, `api_media.py`, `api_upload.py` in citizen_science), `schemas.py` per app,
  services (`media_classification/services/`), shared `common/api_base.py`, `api_params.py`, `pagination.py`,
  `permissions.py`.
- **DRF is removed**; next to `/api/v2/`: `/api/v2/files/` (X-Accel files), `/storage/resource/media/...`, `/admin/`
  (Unfold, now the web UI: `/` redirects there), allauth (`/account/`, `/_allauth/`), OAuth2 provider (`/o/`), tusd
  hooks, silk.
- Auth: `ApiToken` (`Authorization: Token`, keys migrated 1:1), session + CSRF, `X-Session-Token`, OAuth2 bearer, HTTP
  Basic (the last two only on some routes).

| Layer | v1 / v2 | New API (27 Nov) | To ask |
|---|---|---|---|
| Routing | per-app DRF routers | one API at `/api/v2/` + `/api/v2/files/` | what `v2` means (#80) |
| Input validation | serializers; bad values ignored | Pydantic; bad value → `400` by parameter | unknown names still ignored (#26) |
| Filtering | FilterSets | FilterSets behind `api_params.py` | why the schema misses filters (#64) |
| Pagination | envelope, cached count | same envelope, `sort_by`, `all_filtered`, `clear_cache` | #71, #78, #79, #83 (Mon PM) |
| Permissions | per ViewSet | `CanView/CanUpdate/CanDelete`, `get_accessible(user)` | matrix below |
| Async work | celery, no task API | celery; `task_id` returned, no route (#9) | |
| AI | push callbacks | pull: pipeline runs (#86, Tue PM) | |
| Docs | drf_yasg | OpenAPI, needs a token (#84) | |

### Permission matrix (complete in the session)

Checked so far with `sdktest` (superuser, admin of the project), `ana` (expert) and `plainuser` (no role):

| Operation | no role | collaborator | expert | admin | staff |
|---|---|---|---|---|---|
| list research projects | 0 | ? | ? | ✓ | ? |
| own pending research project (#4) | hidden from its owner | | | | ✓ superuser sees it |
| list resources / classifications | 0 | ? | ? | ✓ | ? |
| `GET /users/` (#70) | every account, e-mail `null` | ? | ? | every account, e-mails | ? |
| `GET /sequences/` (#69) | 0 | ? | ? | ✓ | ? |
| `POST /classifications/import/` (#76) | `400 {"project":[]}` | ? | `400 {"project":[]}` | ✓ | ? |
| `GET classifications/package/<pk>/` | `403` | ? | ? | ✓ | ? |
| download a file (#36) | signed `?rt=` URL works with no credentials; `url` of the row → `404` even with a token | | | | |

Questions not tied to one problem:

1. Teams (`/api/v2/teams/...`): only for citizen science, or the future unit of data isolation?
2. Is there a plan for scoped or expiring tokens for pipelines (OAuth2 client credentials is installed)?
3. Will the SDK and `trapper-tools` maintainers be told before routes change (a changelog of the schema)?

### Migration risks (complete in the session)

| ID | Risk | Problem | Severity |
|---|---|---|---|
| R1 | The DRF routes are gone in the branch: every v1/v2 client stops working, with no transition | #80 | critical |
| R2 | Clients detect the server's version through a route that moved | #80 | high |
| R3 | Location and deployment imports only as admin actions (session, staff) | #8, #12 | high |
| R4 | Operations removed between images (`collections/map/`, `resources/location/`) | #80, #35 | medium |
| R5 | AI moved from push callbacks to pulled pipeline runs: providers must implement the AI Manager API | #86 | high |
| R6 | Data shapes that change for clients: species text `"Latin (English) [rank]"`, `ai_provider` a name | #54, #61 | medium |
| R7 | Default order not unique: clients that do not send `sort_by` lose rows | #71 | medium |
| R8 | The species table changed (26,457 taxa against 36,228 on v2): do old exports point to taxa that are gone? | — (ask) | ? |

## Checks still open (sandbox, http://localhost:11280)

Problems of this session *not checked* on some version: #5 and #13 on v2. The commands for the others are in the
examples of each entry of the master document.

```bash
export T=http://localhost:11280 H="Authorization: Token <sdktest>"
curl -s -H "$H" "$T/api/v2/users/?page_size=1"                                # #70, repeat as each role
curl -s -H "Authorization: Token <rp_user>" "$T/api/v2/research/projects/"   # #4
```

## Output: decisions

<!-- decisions:mon-am -->
| # | Solve it? (yes / no, and why / later) | How (the master document's proposal, or another) | Priority (critical / desirable / future) | Owner |
|---|---|---|---|---|
| 69 |  |  |  |  |
| 12 |  |  |  |  |
| 5 |  |  |  |  |
| 21 |  |  |  |  |
| 13 |  |  |  |  |
| 70 |  |  |  |  |
| 80 |  |  |  |  |
| 84 |  |  |  |  |
| 9 |  |  |  |  |
| 81 |  |  |  |  |
| 31 |  |  |  |  |
| 48 |  |  |  |  |
| 4 |  |  |  |  |
| 17 |  |  |  |  |
| 76 |  |  |  |  |
| 36 |  |  |  |  |
<!-- /decisions -->

**New problems found in this session:** add them to the master document with the next number (#90, ...) and list them
here.
