# Wed 2 Dec, 10:00–13:30 — Global vision & user experience (UX v2)

**Goal:** evaluate TRAPPER v2 from the researcher's point of view: friction and functional gaps.
**Output:** user journey map + prioritised UX/UI improvements.

> This session is not about the API, so no problem of the master document
> ([`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md)) has this session as its home. The document gives
> a walkthrough script and a friction log, and lists (§3) the API problems that **a web user also suffers** (they come
> from the same views and permissions), to confirm them in the interface. A UX finding that needs an API change goes
> to the master document with the next number; a finding about the interface alone stays in the friction log.

## Agenda

| Time | Block |
|---|---|
| 10:00 | End-to-end researcher walkthrough (scripted, one driver + observers) |
| 11:30 | Friction & usability review (from the log) |
| 12:15 | AI-assisted tagging & validation, for non-technical users |
| 12:50 | Feature gap analysis |
| 13:15 | Journey map + priorities |

> On the 27 Nov build the classic web UI is gone: `/` redirects to the **admin (Unfold)**, which is now the research
> UI, next to the citizen-science SPA. Walk through the admin. Known changes that touch users: sequences are no longer
> visible to everyone (#69 fixed), e-mails are hidden from non-staff (#70), invalid imports now say which cell is wrong
> (#10 fixed), "Run AI" starts a pipeline run (Tue PM).

## 1. Walkthrough script

Use the sandbox (`http://localhost:11280`, dataset 1 "Doñana": 6 locations, 7 deployments, 26 images in two collections,
members with different roles; dataset 2, with bursts, blanks, humans and vehicles, cannot be seeded on this image yet).
Do each step **twice**: as the project admin and as a collaborator with no staff rights (`luis`; expert: `ana`).

| # | Step | What to watch | Related API issue |
|---|---|---|---|
| 1 | Create a research project | Who can? Pending approval: can the owner see it? Does anyone get notified? | #1, #4, #17 |
| 2 | Add members and roles | | #6 |
| 3 | Import locations (CSV) | Only staff via Django admin on v2? Feedback when it fails (async)? Timezone required? | #8, #9, #11 |
| 4 | Import deployments (CSV) | Same; are errors shown per row? | #8, #9 |
| 5 | Upload media (tus package) | Progress, resume, what happens on failure, how long until visible | #46 |
| 6 | Create collection, link to classification project | One package → one classification project? | #73 |
| 7 | Create classificator (species, attributes) | Unknown species accepted silently? | #15, #16 |
| 8 | Run AI | Where is the button, progress, which model, what threshold | #86 |
| 9 | Classify / validate (sequence view) | Keyboard, bursts, boxes, accept-all, blank in one click | #53 |
| 10 | Import expert classifications (CSV) | Only admins can (experts/collaborators can't, no reason given); species outside the classificator accepted | #76, #10, #85 |
| 11 | Filter "to review" | Can a user find what has no human classification yet, or an AI result below a threshold? | #58 (fixed), #62 |
| 12 | Export results / Camtrap DP package | Release, get released, empty project, project with no admin | #31, #48, #67, #68 |
| 13 | Find a resource again from an observation | | #35 |

## 2. Friction log (fill in live)

| # | Step | Role | What happened | Expected | Severity (blocker / major / minor) | Screenshot |
|---|---|---|---|---|---|---|
| F1 | | | | | | |

Categories to tag: *confusing workflow*, *missing feedback / silent failure*, *slow page*, *navigation*,
*permission surprise*, *data looks wrong*.

## 3. API problems with a user-visible side (to confirm in the interface)

<!-- issues:ux -->
**Already solved in the new API** (2). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | Decided in |
|---|---|---|---|---|---|
| 10 | Answer an invalid classification import with a `400` and the report | ✅ solved | ❌ open | ❌ open | Wed PM |
| 69 | Limit the sequences to what the user can see, and fix their `search` | ✅ solved | ❌ open | ❌ open | Mon AM |

**Solved partly in the new API** (1). Better on the new API, but part of it is left: decide whether the rest has to be solved in the new API.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | Decided in |
|---|---|---|---|---|---|
| 70 | Do not show every account and its email to every user, and let the user list be filtered | 🟡 partly | ❌ open | ❌ open | Mon AM |

**Still to solve in the new API** (14). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | Decided in |
|---|---|---|---|---|---|
| 4 | Let owners see their own pending research projects | ❌ open | ❌ open | ❌ open | Mon AM |
| 17 | Approve or reject a pending research project through the API | ❌ open | ❌ open | ❌ open | Mon AM |
| 8 | Import locations and deployments through the API | ❌ open | ❌ open | ❌ open | Tue AM |
| 9 | Expose the outcome of asynchronous imports | ❌ open | ❌ open | ❌ open | Mon AM |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | ❌ open | ❌ open | ❌ open | Mon AM |
| 85 | Check the species of an import against the project's classificator | ❌ open | ❔ not checked | ❔ not checked | Tue PM |
| 53 | Create, update and approve classifications through the API | ❌ open | ❌ open | ❌ open | Wed PM |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | ❌ open | ❔ not checked | ❌ open | Wed PM |
| 68 | Do not fail the data package of a project with no admin | ❔ not checked | ❌ open | ❔ not checked | Wed PM |
| 31 | Answer an empty export with an empty CSV, not a `400` | ❌ open | ❌ open | ❌ open | Mon AM |
| 48 | Answer an empty media or results table with an empty list, not a `400` | ❌ open | ❌ open | ❌ open | Mon AM |
| 36 | Serve the files of a resource with the API token | ❌ open | ❌ open | ❌ open | Mon AM |
| 86 | Expose AI providers, pipelines and runs through the API | ❌ open | ❌ open | ❌ open | Tue PM |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | ❌ open | ❔ not checked | ❌ open | Tue PM |
<!-- /issues -->

Also to watch: bursts and sequences (does a sequence classification apply to every image of it, and do the boxes per
image stay right?), and the confidence shown as a percentage in one place and as a fraction in another (#62).

## 4. AI-assisted tagging for non-technical users — questions

1. Can a user understand *why* an image is marked "animal 0.43"? Is the model name shown?
2. Is there a confidence slider? Does it change what is shown without rerunning AI?
3. "Accept all above X" for a deployment: exists? Undo?
4. Disagreement between AI and human, or between two humans (dataset 1 has 3 such cases): how is it surfaced?
5. Blank / human / vehicle: one click? Hidden by default?

## 5. Feature gap analysis

| Gap | Who needs it | Workaround today | Must for v2 release? |
|---|---|---|---|
| | | | |

## Output template

**User journey map** (stages × actions × pain points × opportunities):

| Stage | User actions | Touchpoints (page) | Pain points | Opportunities |
|---|---|---|---|---|
| Set up project | | | | |
| Bring in data | | | | |
| Classify (AI + human) | | | | |
| Validate | | | | |
| Export & publish | | | | |

**Prioritised UX/UI improvements:**

| Priority | Improvement | Journey stage | Needs an API change? (→ master document, number) |
|---|---|---|---|
