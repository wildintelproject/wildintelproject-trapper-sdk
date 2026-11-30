# Mon 30 Nov, 14:30–17:00 — OpenAPI v2 schemas & data contracts review

**Goal:** structural audit of the OpenAPI v2 schema and the Pydantic contracts. **Output:** schema checklist, naming
rules, and a decision on each problem below.

> **Problems are described in the master document**, [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md),
> each with its entry for v1, v2 and the new API, a real example and a proposal. Schema of the 27 Nov image:
> [openapi-v2.html](openapi-v2.html) (open in a browser) and [openapi-v2.json](openapi-v2.json).

## Agenda

This session has the most problems (27): most are small and share a fix, so they are taken in groups.

| Time | Block | Problems |
|---|---|---|
| 14:30 | Naming, routing, verbs; schema quality | #87, #88, #89 |
| 15:05 | Rows: relations as keys, complete shapes, types | #3, #14, #20, #23, #24, #28, #30, #35, #43, #44 |
| 15:45 | Parameters: unknown, lists, enums, booleans | #26, #18, #19, #38, #39, #45, #47, #65 |
| 16:15 | Paging, order and counts | #71, #74, #77, #78, #79, #83 |
| 16:45 | Decisions and the conventions document | — |

## Problems to discuss

**The goal is to improve the new API (v2-ninja).** These are the problems of this session: found on Trapper v1, v2
and/or the new API, and grouped by what the new API already did with them: **already solved** (confirm it),
**solved partly** (is the rest needed?) and **still to solve** (should the new API solve it, how, and how soon?). The
v1 and v2 columns only say where the problem was seen. The answers go to *Output: decisions*, and from there to the
triage of Thursday.

<!-- issues:mon-pm -->
**Already solved in the new API** (1). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 44 | Give the collection endpoints one shape | ✅ solved | ❌ open | ❌ open | Solved: keep one shape (`append/` as a filter?) |

**Solved partly in the new API** (9). Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 89 | Describe the error answers and the CSV answers in the API schema | 🟡 partly | ❌ open | ❌ open | Declare errors and CSV media types in the schema |
| 28 | Return every field of a deployment, and its related objects as keys | 🟡 partly | ❌ open | ❌ open | One complete deployment shape (JSON as rich as the export) |
| 30 | Write the dates of a deployment in one format | 🟡 partly | ❌ open | ❌ open | ISO 8601 with colon in both; timezone name in the JSON |
| 43 | Return every field of a collection, and how many resources it has | 🟡 partly | ❌ open | ❌ open | Return the count and the other fields of a collection |
| 26 | Reject the filters and the ordering the list does not apply | 🟡 partly | ❌ open | ❌ open | Unknown parameters → `400`, as `sort_by` already does |
| 18 | Filter research projects by name, status and keyword, and reject unknown filters | 🟡 partly | ❌ open | ❌ open | Add `name`/`status` filters; keywords by name or a keywords list |
| 38 | Read every list filter of a resource the same way | 🟡 partly | ❌ open | ❌ open | One convention for list parameters (repeated vs commas) |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | 🟡 partly | ❌ open | ❌ open | `pk` as tiebreaker of the default order |
| 77 | Page the lists of sequences, the classifications map and the resources of a location | 🟡 partly | ❌ open | ❌ open | Paginate `classifications/map/` too |

**Still to solve in the new API** (17). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 87 | Name the routes of the API consistently | ❌ open | ❌ open | ❌ open | Naming rules for `/api/v2/` before release |
| 88 | Remove the operations that do nothing | ❌ open | — no | ❔ not checked | Drop the meaningless calibration operations |
| 3 | Return every research project field from the API | ❌ open | ❌ open | ❌ open | Which fields the row must carry; choice fields as value + label |
| 14 | Return primary keys, not names, for the related objects of a classification project | ❌ open | ❌ open | ❌ open | Relations as pks everywhere (`research_project` is a name here, an acronym elsewhere) |
| 20 | Return the primary keys of the owner and the members of a research project | ❌ open | ❌ open | ❌ open | Owner and members with pks, roles with values |
| 23 | Return every field of a location, and its related objects as keys | ❌ open | ❌ open | ❌ open | One complete location shape; the JSON and the export disagree |
| 24 | Return the coordinates of a location as numbers | ❌ open | ❌ open | ❌ open | Coordinates as numbers (or GeoJSON geometry) |
| 35 | Return every field of a resource, and its related objects as keys | ❌ open | ❌ open | ❌ open | Deployment and collections in the resource row (`resources/location/` is gone) |
| 19 | Expose the valid values of the research project choice fields | ❌ open | ❌ open | ❌ open | Expose the choices (enums in the schema once #1 exists) |
| 39 | Do not turn every model field of a resource into a filter | ❌ open | ❌ open | ❌ open | Which model fields are filters; drop `token`, `file_checksum_hash` |
| 45 | Reject a collection `status` that does not exist | ❌ open | ❌ open | ❌ open | Enum for `status`, `400` for an unknown value |
| 47 | Read the boolean parameters of the media table as booleans | ❔ not checked | ❌ open | ❌ open | Booleans of the media table read as booleans (not checkable on this data) |
| 65 | Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null` | ❌ open | ❌ open | ❌ open | `camtrapdp` (and every boolean) read as a boolean |
| 74 | Do not drop rows from a list when its cached count is stale (v1) | ❔ not checked | ❌ open | — no | Slice with the real queryset (check on the new paginator) |
| 78 | Refresh the cached count of a list when rows are added | ❌ open | ❌ open | ❌ open | Refresh the cached count on writes; what `clear_cache` is for |
| 79 | Page large lists with a cursor | ❌ open | ❌ open | ❌ open | Cursor pagination for large lists |
| 83 | Say when `page_size` is capped | ❌ open | ❌ open | ❌ open | Document the maximum `page_size` (or `400`) |
<!-- /issues -->

## Working material

### Conventions to agree (the output of the session)

Most problems of this session are one rule applied in many places. Agreeing the rules settles them together:

| Rule | Settles | Proposal to start from |
|---|---|---|
| Route names | #87, #88 | plural nouns, `kebab-case`, sub-resources keyed by their own pk, HTTP methods instead of verbs |
| Relations | #14, #20, #23, #28, #35 | every foreign key as `<name>_pk` (a number); a label next to it only if needed |
| One shape per resource | #23, #28, #35, #43, #44 | the JSON detail is the complete shape; exports and GeoJSON derive from it |
| Types | #24, #30, #65 | numbers as numbers, booleans as booleans, ISO 8601 with `+01:00` |
| Enums | #19, #45 | every closed list declared as an enum in the schema; unknown value → `400` |
| Parameters | #26, #38, #39 | unknown parameter → `400`; lists as repeated parameters everywhere; only intended fields are filters |
| Paging | #71, #77, #79, #83 | `pk` as last order key; every list paged; cursor for large ones; documented maximum |
| Counts | #74, #78 | not cached, or refreshed on writes; never used to cut a page |
| Schema | #89 | every operation declares its errors and its real media type |

### Checklist for each schema (apply to the `*Out` schemas of `openapi-v2.json`)

- [ ] Every foreign key exposed as a pk (`<name>_pk`), not as a name, acronym or URL (#14, #20, #23).
- [ ] Numbers are numbers (coordinates, confidence, counts), booleans are booleans, dates ISO 8601 with offset (#24, #30, #62).
- [ ] `required` matches reality; a field that can be `null` is `nullable`.
- [ ] Enums are declared (status, observation type, `ftype`, sex, age, licence) (#19, #45).
- [ ] Field names follow Camtrap DP where one exists (Tue AM).
- [ ] Same field, same name across resources (`owner` vs `owner_profile`, `date_recorded` vs `timestamp`).
- [ ] The web-page fields (`update_data`, `detail_data`, `delete_data`, `owner_profile`) are out of the API, or documented.

### Uniformity of the lists (fill in during the session)

```bash
export T=http://localhost:11280 H="Authorization: Token <sdktest>"
for p in locations deployments resources collections classifications user-classifications ai-classifications \
         sequences species users research/projects classification-projects classificators; do
  printf '%-25s ' $p; curl -s -H "$H" "$T/api/v2/$p/?page_size=1&zzz=1" | jq -c '{pag: .pagination, keys: (.results[0] | keys)}'; done
```

| List | Paged | `sort_by` keys | Default order unique? | Filters in the schema = filters applied? | Unknown parameter → 400? |
|---|---|---|---|---|---|
| | | | | | |

### Documentation quality (#89 and around it)

Good: every operation has a summary and a description (permissions, quirks). To discuss: several known problems are
**documented as behaviour instead of fixed** ("answers 500 when…", "the pk is ignored", "always 400"); propose that a
description says what an operation does, and a problem gets an issue.

## Checks still open

Not checked on the new API: #47 (no approved human in the data), #74 (with stale data). On v1/v2 every problem of this
session is checked.

## Output: decisions

<!-- decisions:mon-pm -->
| # | Solve it? (yes / no, and why / later) | How (the master document's proposal, or another) | Priority (critical / desirable / future) | Owner |
|---|---|---|---|---|
| 44 |  |  |  |  |
| 89 |  |  |  |  |
| 28 |  |  |  |  |
| 30 |  |  |  |  |
| 43 |  |  |  |  |
| 26 |  |  |  |  |
| 18 |  |  |  |  |
| 38 |  |  |  |  |
| 71 |  |  |  |  |
| 77 |  |  |  |  |
| 87 |  |  |  |  |
| 88 |  |  |  |  |
| 3 |  |  |  |  |
| 14 |  |  |  |  |
| 20 |  |  |  |  |
| 23 |  |  |  |  |
| 24 |  |  |  |  |
| 35 |  |  |  |  |
| 19 |  |  |  |  |
| 39 |  |  |  |  |
| 45 |  |  |  |  |
| 47 |  |  |  |  |
| 65 |  |  |  |  |
| 74 |  |  |  |  |
| 78 |  |  |  |  |
| 79 |  |  |  |  |
| 83 |  |  |  |  |
<!-- /decisions -->

**New problems found in this session:** add them to the master document with the next number and list them here.
