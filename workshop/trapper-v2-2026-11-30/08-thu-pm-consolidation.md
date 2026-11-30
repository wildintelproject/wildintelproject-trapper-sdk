# Thu 3 Dec, 14:30–17:00 — Consolidation of changes & proposal drafting

**Goal:** triage every problem of the master document with the decisions of the week, and draft the TRAPPER v2 Final
Proposal. **Output:** the draft of the Final Technical & Functional Proposal + the prioritised backlog.

> **The goal is to improve the new API (v2-ninja).** The table below has every problem of the master document,
> [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md), grouped by what the new API already did with it,
> with the decision taken in its session (*Solve it?*, *Priority*), **collected automatically** from the session
> documents by `tools/session_tables.py`. The session only fills in the *Final priority*; the rows whose session said
> "yes" become the list of Friday.

## Agenda

| Time | Block |
|---|---|
| 14:30 | Triage: run the script to collect the decisions; go through *Still to solve* and *Solved partly*, set the final priority |
| 15:30 | Draft the proposal (skeleton below) |
| 16:30 | Dependencies and effort (backend API / AI pipeline / frontend) |

Priorities: **Critical** = blocks the v2 release (it breaks or blocks clients, loses or corrupts data, exposes data, or
a `500` on valid input); **Desirable** = short term (consistency, ergonomics; a client can work around it); **Future**
= a new capability; **Keep** = solved on the new API, keep a regression test; **—** = does not apply to the new API.

## Triage of every problem

<!-- triage -->
**Already solved in the new API** (10)

| # | Problem | New API | v1 | v2 | Session | Solve it? (session) | Priority (session) | Proposed priority | Final priority |
|---|---|---|---|---|---|---|---|---|---|
| 10 | Answer an invalid classification import with a `400` and the report | ✅ solved | ❌ open | ❌ open | Wed PM |  |  | Keep |  |
| 25 | Filter the list of locations by area | ✅ solved | ❌ open | 🟡 partly | Tue AM |  |  | Keep |  |
| 29 | Give `session`, `array` and the bait type their own columns in the deployment export | ✅ solved | ❔ not checked | ❌ open | Tue AM |  |  | Keep |  |
| 33 | Filter the list of deployments by area in every version | ✅ solved | ❌ open | 🟡 partly | Tue AM |  |  | Keep |  |
| 37 | Do not answer `deployment__isnull` with a `500` | ✅ solved | ❌ open | ❌ open | Tue AM |  |  | Keep |  |
| 44 | Give the collection endpoints one shape | ✅ solved | ❌ open | ❌ open | Mon PM |  |  | Keep |  |
| 58 | Answer `classified` and `classified_ai` in the results and media tables | ✅ solved | — no | ❌ open | Wed PM |  |  | Keep |  |
| 59 | Call the filter for an approved classification the same in v1 and v2 | ✅ solved | ❌ open | ❌ open | Wed PM |  |  | Keep |  |
| 60 | Make `approved` work in the AI results table of v2 | ✅ solved | — no | ❌ open | Tue PM |  |  | Keep |  |
| 69 | Limit the sequences to what the user can see, and fix their `search` | ✅ solved | ❌ open | ❌ open | Mon AM |  |  | Keep |  |

**Solved partly in the new API** (20)

| # | Problem | New API | v1 | v2 | Session | Solve it? (session) | Priority (session) | Proposed priority | Final priority |
|---|---|---|---|---|---|---|---|---|---|
| 5 | Answer rejected create/update requests with a JSON `400` | 🟡 partly | ❌ open | ❔ not checked | Mon AM |  |  | Desirable |  |
| 12 | Accept token authentication for every write operation | 🟡 partly | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 13 | Do not delete on a `GET` request | 🟡 partly | ❌ open | ❔ not checked | Mon AM |  |  | Desirable |  |
| 18 | Filter research projects by name, status and keyword, and reject unknown filters | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Future |  |
| 21 | Use one URL convention, and answer API paths with JSON | 🟡 partly | ❌ open | ❌ open | Mon AM |  |  | Desirable |  |
| 26 | Reject the filters and the ordering the list does not apply | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 28 | Return every field of a deployment, and its related objects as keys | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 30 | Write the dates of a deployment in one format | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 38 | Read every list filter of a resource the same way | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 43 | Return every field of a collection, and how many resources it has | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 46 | Create a collection from a package through the API, and follow the task | 🟡 partly | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 51 | Filter by the collection's own pk, not by its link to the classification project | 🟡 partly | ❌ open | ❔ not checked | Wed PM |  |  | Future |  |
| 52 | Make `private_species` of the media table work | 🟡 partly | ❌ open | ❌ open | Wed PM |  |  | Future |  |
| 54 | Return in the classification list the fields the results table has | 🟡 partly | ❌ open | ❌ open | Wed PM |  |  | Desirable |  |
| 55 | Document the format of the results table that can be imported, and what `observationID` is | 🟡 partly | ❌ open | ❌ open | Wed PM |  |  | Desirable |  |
| 63 | Filter the user and AI lists by deployment or collection without the project | 🟡 partly | ❌ open | ❌ open | Wed PM |  |  | Desirable |  |
| 70 | Do not show every account and its email to every user, and let the user list be filtered | 🟡 partly | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Critical |  |
| 77 | Page the lists of sequences, the classifications map and the resources of a location | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 89 | Describe the error answers and the CSV answers in the API schema | 🟡 partly | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |

**Still to solve in the new API** (58)

| # | Problem | New API | v1 | v2 | Session | Solve it? (session) | Priority (session) | Proposed priority | Final priority |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Add an endpoint to create research projects | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 2 | Add update and delete endpoints for research projects | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 3 | Return every research project field from the API | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Future |  |
| 4 | Let owners see their own pending research projects | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Desirable |  |
| 6 | Manage research project roles and collections through the API | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 7 | Add create endpoints for classification projects and classificators | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 8 | Import locations and deployments through the API | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Critical |  |
| 9 | Expose the outcome of asynchronous imports | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 11 | Reject a blank `timezone` and `research_project` on import | ❔ not checked | ❌ open | ❔ not checked | Tue AM |  |  | Desirable |  |
| 14 | Return primary keys, not names, for the related objects of a classification project | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 15 | Return the species and standard attributes of a classificator | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Future |  |
| 16 | Reject unknown species when saving a classificator | ❔ not checked | ❌ open | ❔ not checked | Tue AM |  |  | Desirable |  |
| 17 | Approve or reject a pending research project through the API | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Desirable |  |
| 19 | Expose the valid values of the research project choice fields | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Future |  |
| 20 | Return the primary keys of the owner and the members of a research project | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 22 | Create, update and delete locations through the API | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 23 | Return every field of a location, and its related objects as keys | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 24 | Return the coordinates of a location as numbers | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 27 | Create, update and delete deployments through the API | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 31 | Answer an empty export with an empty CSV, not a `400` | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Desirable |  |
| 32 | Filter the list of deployments by collection | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Future |  |
| 34 | Create, update and delete resources through the API | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 35 | Return every field of a resource, and its related objects as keys | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 36 | Serve the files of a resource with the API token | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 39 | Do not turn every model field of a resource into a filter | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 40 | Add an export endpoint for resources | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Future |  |
| 41 | Download a set of resources through the API, asynchronously and by filters | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Future |  |
| 42 | Create, update and delete collections, and add or remove their resources, through the API | ❌ open | ❌ open | ❌ open | Tue AM |  |  | Desirable |  |
| 45 | Reject a collection `status` that does not exist | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 47 | Read the boolean parameters of the media table as booleans | ❔ not checked | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 48 | Answer an empty media or results table with an empty list, not a `400` | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Desirable |  |
| 49 | Let the media table be read in pages | ❌ open | ❌ open | ❌ open | Wed PM |  |  | Desirable |  |
| 50 | Say in the media table what each image shows, and fill `exifData` | ❌ open | ❌ open | ❌ open | Wed PM |  |  | Future |  |
| 53 | Create, update and approve classifications through the API | ❌ open | ❌ open | ❌ open | Wed PM |  |  | Critical |  |
| 56 | Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row | ❔ not checked | ❌ open | ❌ open | Tue PM |  |  | Critical |  |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | ❌ open | ❔ not checked | ❌ open | Tue PM |  |  | Critical |  |
| 61 | Return the same fields in the AI classification list of v1 and v2 | ❌ open | — no | ❌ open | Tue PM |  |  | Desirable |  |
| 62 | Use one scale for the confidence of an AI classification | ❌ open | ❌ open | ❌ open | Tue PM |  |  | Desirable |  |
| 64 | Apply the same filters to the user and AI lists in v1 and v2 | ⬇️ worse | ❌ open | ❌ open | Tue PM |  |  | Desirable |  |
| 65 | Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null` | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 66 | Read the list parameters of the data package (`keywords`, `licenses`, `private_species`) | ❌ open | ❌ open | ❌ open | Wed PM |  |  | Desirable |  |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | ❌ open | ❔ not checked | ❌ open | Wed PM |  |  | Critical |  |
| 68 | Do not fail the data package of a project with no admin | ❔ not checked | ❌ open | ❔ not checked | Wed PM |  |  | Desirable |  |
| 73 | Link each collection of a package to its own classification project | ❔ not checked | ❌ open | ❌ open | Tue AM |  |  | Critical |  |
| 74 | Do not drop rows from a list when its cached count is stale (v1) | ❔ not checked | ❌ open | — no | Mon PM |  |  | Future |  |
| 75 | Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2) | ❌ open | 🟡 partly | ❌ open | Tue PM |  |  | Critical |  |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 78 | Refresh the cached count of a list when rows are added | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Critical |  |
| 79 | Page large lists with a cursor | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Future |  |
| 80 | Give clients a transition when routes are removed, and version the API | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 81 | Do not put exception texts in error responses | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Critical |  |
| 82 | Reject unknown values of the classification import flags | ❌ open | ❔ not checked | ❔ not checked | Wed PM |  |  | Desirable |  |
| 83 | Say when `page_size` is capped | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Desirable |  |
| 84 | Publish the API schema without login | ❌ open | ❌ open | ❌ open | Mon AM |  |  | Desirable |  |
| 85 | Check the species of an import against the project's classificator | ❌ open | ❔ not checked | ❔ not checked | Tue PM |  |  | Critical |  |
| 86 | Expose AI providers, pipelines and runs through the API | ❌ open | ❌ open | ❌ open | Tue PM |  |  | Critical |  |
| 87 | Name the routes of the API consistently | ❌ open | ❌ open | ❌ open | Mon PM |  |  | Critical |  |
| 88 | Remove the operations that do nothing | ❌ open | — no | ❔ not checked | Mon PM |  |  | Desirable |  |

Proposed: Critical: 19, Desirable: 47, Future: 12, Keep: 10
<!-- /triage -->

## Final Proposal: skeleton

```
TRAPPER v2 — Final Technical & Functional Proposal (draft, 3 Dec 2026)

1. Context and scope
   1.1 What v2 is (Django Ninja API under /api/v2/, TrapperAI pipeline runs, the admin as web interface, UX v2)
   1.2 Method: the master document (88 problems, each on v1, v2 and the new API, with examples) and the sessions
2. API v2 architecture
   2.1 Principles (one prefix, an OpenAPI contract, Pydantic validation, object permissions)
   2.2 Versioning and the transition from the old API (#80, #84)
   2.3 Authentication and authorisation (token, OAuth2, roles matrix of Mon AM; #12, #36, #70, #76)
   2.4 Error model (#5, #21, #31, #48, #81, #89)
   2.5 Paging, filtering, ordering (#26, #71, #78, #79, #83)
   2.6 Asynchronous work: the task endpoint (#9)
3. Contracts and naming (#87 and the conventions of Mon PM)
4. Core data API: reads and the write surface (Tue AM); Camtrap DP alignment
5. TrapperAI: workflow specification and API (#86, Tue PM)
6. Classification and export API: human in the loop, bulk, the package (Wed PM)
7. UX v2: journey map and prioritised improvements (Wed AM)
8. The validated end-to-end workflow (Thu AM)
9. Backlog: the triage table, with owner and dependency
10. Risks and open questions
Annex A: the master document (TRAPPER_API_IMPROVEMENTS.md)
Annex B: endpoint inventory (TRAPPER_API_ENDPOINTS.md)
```

## Dependencies and effort

| Backlog item | Problems | Backend API | AI pipeline | Frontend | Depends on | Effort (S/M/L) |
|---|---|---|---|---|---|---|
| Transition and versioning policy | #80, #84 | ✔ | | | — | M |
| Task endpoint | #9 | ✔ | ✔ | ✔ (progress) | error model | M |
| Error model and parameter rules | #5, #21, #26, #81, #89 | ✔ | | | — | M |
| Paging and counts | #71, #78, #79, #83 | ✔ | | | — | M |
| Classification write / approve / bulk | #53 | ✔ | | ✔ | error model, task endpoint | L |
| AI providers, pipelines and runs API | #86, #61, #62 | ✔ | ✔ | ✔ | task endpoint | L |
| Core write API | #1, #2, #6, #7, #8, #22, #27, #34, #42 | ✔ | | ✔ (admin on the API) | permissions matrix | L |
| Naming before release | #87, #88 | ✔ | | ✔ | versioning policy | M |
| | | | | | | |

## Output

- The draft of the Final Proposal (`TRAPPER_v2_Final_Proposal_draft.md`), from the skeleton above.
- The triage table above, with a decision on every row: that is the backlog.
