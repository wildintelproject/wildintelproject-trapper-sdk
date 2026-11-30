# Thu 3 Dec, 09:30–13:30 — Real-world use cases & automation workshop

**Goal:** check, with a real end-to-end workflow and with the needs of external scripts, what the new API (v2-ninja)
still blocks, and close the decisions left open from Monday to Wednesday. **Output:** validated workflow notes + a
decision on every problem still open.

> **Problems are described in the master document**, [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md).
> No problem has this session as its home: it checks the earlier decisions against a real workflow, and takes the
> problems whose decision was left for later.

## Agenda

| Time | Block | Problems |
|---|---|---|
| 09:30 | Full lifecycle simulation (upload → AI → validation → Camtrap DP export) | #1, #7, #8, #9, #46, #86, #53, #10, #76, #67 |
| 11:00 | External clients and scripting (Python SDK, R, pipelines) | #80, #84, #26, #71, #79, #83, #81, #12, #89 |
| 12:15 | Problems left open on Monday-Wednesday | (from the decision tables) |
| 13:15 | Notes | — |

## Problems this session goes back to

The problems the workflow and the external clients run into, grouped by what the new API already did with them; the
last column says in which session they were decided. Here the question is whether those decisions hold up in a real
workflow: a problem that blocks a step and was left for later should be reconsidered.

<!-- issues:thu-am -->
**Already solved in the new API** (1). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | Decided in |
|---|---|---|---|---|---|
| 10 | Answer an invalid classification import with a `400` and the report | ✅ solved | ❌ open | ❌ open | Wed PM |

**Solved partly in the new API** (5). Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | Decided in |
|---|---|---|---|---|---|
| 46 | Create a collection from a package through the API, and follow the task | 🟡 partly | ❌ open | ❌ open | Tue AM |
| 26 | Reject the filters and the ordering the list does not apply | 🟡 partly | ❌ open | ❌ open | Mon PM |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | 🟡 partly | ❌ open | ❌ open | Mon PM |
| 12 | Accept token authentication for every write operation | 🟡 partly | ❌ open | ❌ open | Mon AM |
| 89 | Describe the error answers and the CSV answers in the API schema | 🟡 partly | ❌ open | ❌ open | Mon PM |

**Still to solve in the new API** (13). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | Decided in |
|---|---|---|---|---|---|
| 1 | Add an endpoint to create research projects | ❌ open | ❌ open | ❌ open | Tue AM |
| 7 | Add create endpoints for classification projects and classificators | ❌ open | ❌ open | ❌ open | Tue AM |
| 8 | Import locations and deployments through the API | ❌ open | ❌ open | ❌ open | Tue AM |
| 9 | Expose the outcome of asynchronous imports | ❌ open | ❌ open | ❌ open | Mon AM |
| 86 | Expose AI providers, pipelines and runs through the API | ❌ open | ❌ open | ❌ open | Tue PM |
| 53 | Create, update and approve classifications through the API | ❌ open | ❌ open | ❌ open | Wed PM |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | ❌ open | ❌ open | ❌ open | Mon AM |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | ❌ open | ❔ not checked | ❌ open | Wed PM |
| 80 | Give clients a transition when routes are removed, and version the API | ❌ open | ❌ open | ❌ open | Mon AM |
| 84 | Publish the API schema without login | ❌ open | ❌ open | ❌ open | Mon AM |
| 79 | Page large lists with a cursor | ❌ open | ❌ open | ❌ open | Mon PM |
| 83 | Say when `page_size` is capped | ❌ open | ❌ open | ❌ open | Mon PM |
| 81 | Do not put exception texts in error responses | ❌ open | ❌ open | ❌ open | Mon AM |
<!-- /issues -->

## 1. Lifecycle simulation

Mark for each step whether it goes through the API, through the admin or a web form (a workaround), or fails. On the
27 Nov image the Python SDK cannot run it yet (it does not detect the new API, SDK issue #134): use `curl` with the
examples of the master document, or the SDK on v2 for comparison.

| Step | v2 2.0.0a2 (old routes) | New API, 27 Nov | Problems | Time | Notes |
|---|---|---|---|---|---|
| 1 Create the research project | web interface | admin only | #1 | | |
| 2 Import locations | admin action (staff) | admin action (session; a token → `302`) | #8, #12 | | |
| 3 Import deployments | admin action (staff) | admin action (session) | #8, #12 | | |
| 4 Upload media (tus + process) | ✔ | ✔ (`collections/process/`); the task cannot be followed | #46, #9 | | |
| 5 Create the classification project and link collections | web interface | admin only | #7 | | |
| 6 Run AI | web button (push callbacks) | admin "Run AI" (pipeline run); no API | #86 | | |
| 7 Read the AI predictions | ✔ | ✔ (`ai_provider` a name, confidence in %) | #61, #62 | | |
| 8 Validate (approve, correct) | CSV round trip | CSV import ✔ (`201` + task id), only admins; no write API | #53, #10, #76, #9 | | |
| 9 Camtrap DP package | ✔ | ✔ once; `get_released` breaks the cache | #67, #66, #65 | | |

**To confirm:** an automated pipeline cannot go end to end through the API: steps 1, 2, 3, 5 and 6 need the admin (a
browser session), and 8 works only for project admins.

## 2. External client ergonomics

What building the SDK showed (master document, 88 issues): the SDK **can** make up for 43 fully and 39 partly, and
**does** it fully for 31 and partly for 34. Each of those is code that every other client (R, a pipeline, a notebook)
has to write again. Where it costs most:

| Cost for a client | Problems | Does the new API help? |
|---|---|---|
| Web forms and admin actions (session, CSRF scraping) for every write | #1, #7, #8, #12 | no |
| Rows repeated or lost when paging; stale counts | #71, #74, #78, #79 | partly (`sort_by=pk`, not the default) |
| Silent parameters | #26, #64, #82, #83 | partly (bad values are `400`, unknown names are not) |
| Errors a program cannot read | #5, #21, #81, #89 | partly |
| No way to follow asynchronous work | #9, #46, #86 | no |
| Joins on the client (resource ↔ deployment ↔ observation) | #23, #28, #35, #50, #54 | no |
| No published, stable contract | #80, #84, #87 | partly (OpenAPI exists, behind a login) |

Questions:

1. Will the schema be published per release, so R and Python clients can be generated and checked (#84)?
2. Tokens with scopes or expiry for pipelines? OAuth2 client credentials for services?
3. Rate limits and `Retry-After`?
4. For R users (camtrapR, camtraptor) the Camtrap DP package is the entry point: is it enough (#65-#68)?
5. Does the Trapper team want the SDK as the reference Python client, with its e2e suite as contract tests?

## 3. Problems left open

Copy here the problems whose decision on Monday-Wednesday was "later" or needs another team:

| # | Left open in | Why | Decision | Owner |
|---|---|---|---|---|
| | | | | |

## Output

- The step table of §1, completed.
- A decision for every problem of §3 (and changes to earlier decisions, noted in the session documents where they
  were taken).
- **New problems found in this session:** add them to the master document with the next number and list them here.
