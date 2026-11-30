# Tue 1 Dec, 14:30–17:00 — TrapperAI & classification model architecture

**Goal:** define the end-to-end AI classification workflow, the TrapperAI integration and the inference API
requirements. **Output:** TrapperAI workflow specification + API requirements + a decision on each problem below.

> **Problems are described in the master document**, [`TRAPPER_API_IMPROVEMENTS.md`](../../TRAPPER_API_IMPROVEMENTS.md),
> each with its entry for v1, v2 and the new API, a real example and a proposal.

## Agenda

| Time | Block | Problems |
|---|---|---|
| 14:30 | AI providers, pipelines and runs (how it works now, what the API lacks) | #86 |
| 15:10 | Prediction vs final classification; provenance; confidence | #61, #62, #64 |
| 15:45 | Inputs that break or bypass the model: boxes, species, schema download | #56, #75, #85, #57, #60 |
| 16:20 | Human in the loop (with #53 of Wed PM) | — |
| 16:45 | Workflow specification and decisions | — |

## Problems to discuss

**The goal is to improve the new API (v2-ninja).** These are the problems of this session: found on Trapper v1, v2
and/or the new API, and grouped by what the new API already did with them: **already solved** (confirm it),
**solved partly** (is the rest needed?) and **still to solve** (should the new API solve it, how, and how soon?). The
v1 and v2 columns only say where the problem was seen. The answers go to *Output: decisions*, and from there to the
triage of Thursday.

<!-- issues:tue-pm -->
**Already solved in the new API** (1). Seen on v1/v2, gone on the new API: confirm it and keep a test, so that it does not come back.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 60 | Make `approved` work in the AI results table of v2 | ✅ solved | — no | ❌ open | Solved: keep |

**Still to solve in the new API** (8). There on the new API (open, worse, or not checked there yet): decide whether the new API has to solve it, how and with which priority.

| # | Problem (master document) | New API | Seen on v1 | Seen on v2 | What to decide for the new API |
|---|---|---|---|---|---|
| 86 | Expose AI providers, pipelines and runs through the API | ❌ open | ❌ open | ❌ open | API for AI providers, pipelines and runs |
| 61 | Return the same fields in the AI classification list of v1 and v2 | ❌ open | — no | ❌ open | AI row: owner, created_at, provider pk, model version, run |
| 62 | Use one scale for the confidence of an AI classification | ❌ open | ❌ open | ❌ open | One confidence scale (0-1 number) in list, table and filter |
| 64 | Apply the same filters to the user and AI lists in v1 and v2 | ⬇️ worse | ❌ open | ❌ open | Document every filter the AI list applies |
| 56 | Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row | ❔ not checked | ❌ open | ❌ open | One box shape; one bad row must not break the table |
| 75 | Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2) | ❌ open | 🟡 partly | ❌ open | Validate the box shape on import |
| 85 | Check the species of an import against the project's classificator | ❌ open | ❔ not checked | ❔ not checked | Validate species against the classificator |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | ❌ open | ❔ not checked | ❌ open | Bundle the Camtrap DP schema/profile; no internet needed |
<!-- /issues -->

Related, discussed in other sessions: #9 (task endpoint, Mon AM), #53 (writing and approving classifications, Wed PM),
#10 and #82 (the import, Wed PM).

## Working material

### Before and after

**v1 / v2 2.0.0a2 (push).** Trapper sent a classification job to the AI provider (TrapperAI web); the workers ran it
through RabbitMQ and **called back** `media_classification/api/classify/ai/callback/<token>/` (`PUT`), fetching the
media through `classify/ai/classification_extra/<token>/<job>/<resource>/`. Providers are registered with
`AIProviderConnection` + `manage.py sync_ai_models`; the thresholds are per model, in the worker's configuration.

**New API, 27 Nov image (pull),** read in the source ("the AI callback routes went with the legacy pair when v2
replaced remote classification jobs with pipeline runs (2026-11)"):

```
AIPipeline (owner, common settings)            ClassificationProject.ai_pipeline  (a project selects one)
  └─ AIPipelineStage (order, model, overrides)  e.g. detector → classifier
"Run AI" ─▶ AIPipelineRun (snapshot of the pipeline, project, media)
              │ submit one "pipeline" job to the AI Manager (TrapperAIProviderManager)
              │ poll_run every 10 s:  submitted → running → importing → done | partial | failed | canceled
              ├─ AIPipelineRunBatch (import finished batches as they appear; retried)
              ├─ postprocessors (static_filter, removal, …) — a failing one ends the run "partial"
              ├─ link results to the FINALs for review (no approval), blur humans
              └─ "calibration" runs store the deployment calibration
resume_runs (celery beat) restarts runs that stopped polling; prune_ai_runs cleans up.
```

- `AIPipeline.common`: `target_fps, max_frames, minimum_confidence, skip_empty, batch_size, tracker`.
- `AIPipelineStage` overrides per model: `confidence_threshold`, `iou_threshold`, `agnostic_nms`, `crop_size`, ...
- Project-level **warning** thresholds: `observation_type_confidence_warning_threshold`,
  `species_confidence_warning_threshold`.
- Models: `AIProvider` (polymorphic), `AIProviderConnection`, `AIProviderPermission`, `AIObjectPrediction`,
  `UserRemoteTask`. None of it has an API route (#86).
- Worker models available (`wildintel-ai-worker`): detectors MegaDetector v5/v6, DeepFaune detector (DF, MDS, DFbsMDS,
  DFMDS, MDR); classifiers TrapperAI YOLOv8 (18 classes), DeepFaune v1.2-1.4 (30-38 classes), DeerAI (22).

### Questions for the team

**Providers and models (#86, #61)**

1. Is the AI Manager contract (submit, job detail, batches, statuses, failures) specified and published, so other
   providers can implement it? (`trapper_schemas` is imported: is it a public package?)
2. Auth from Trapper to the Manager: per connection; rotation; per-project permissions (`AIProviderPermission`)?
3. Provenance: a run keeps a snapshot of its pipeline. Which of it reaches the AI row and the Camtrap DP export
   (`classifiedBy` with the version)?

**Prediction vs final (#61, #62)**

1. Accepting an AI result: copied into the final row, or linked (`source_classification`)? Is the AI row kept as it was?
2. Where are `approved_by` / `approved_at` in the API? (in the model, not in the rows).
3. Which level does AI write and the reviewer validate: object (`AIObjectPrediction`), media, or sequence (votes)?
4. One scale for confidence: a 0-1 number everywhere (#62)?

**Inputs (#56, #75, #85)**

1. One box shape everywhere; one row per box with `count` 1, grouped by event?
2. How are the model's classes mapped to the species of the project's classificator (`blank`, `human`, `vehicle`,
   classes the classificator lacks)? Today the import accepts any species of the species table (#85).

**Queues and thresholds**

1. Triggers: package processing (`trigger_ai_pipeline`), "Run AI", citizen science uploads. Anything else?
2. `minimum_confidence` stores, the stage threshold filters, the project thresholds warn: agree to **store above a
   low floor and filter at query time** (`?confidence=`).
3. Re-running a pipeline on the same media: new rows, replaced, or skipped?

**Human in the loop** (the routes exist only for citizen science projects; the rest is #53):

| Action | Today (27 Nov) | Needed |
|---|---|---|
| See the AI predictions behind a result | CS: `cs-classifications/<slug>/classifications/<pk>/predictions/` | the same for any project |
| Accept one / many | CS `approve` (one); admin | by ids or by filter (#53) |
| Reject / mark blank | admin | `PATCH` the final (#53) |
| Override species, count, box | CSV import | `PATCH` (#53) |
| "Needs review" filters | `classified`, `classified_ai`, `confidence` | + disagreement, + below the warning threshold |
| Audit | `approved_by`, `approved_at` in the model | in the rows and the export |

## Checks still open

The sandbox has no AI Manager: the two AI rows of dataset 1 were imported from a CSV. Not checked on the new API: #56
(a bad box in the results table). To see a run, ask the team for a test AI Manager.

## Output

**TrapperAI workflow specification:** actors; sequence (trigger → run → batches → postprocessors → link to finals →
review → approval → export); data model (pipeline, stage, run snapshot, prediction, final, provenance, confidence 0-1,
box format); API requirements (from the decisions below); open questions and owners.

<!-- decisions:tue-pm -->
| # | Solve it? (yes / no, and why / later) | How (the master document's proposal, or another) | Priority (critical / desirable / future) | Owner |
|---|---|---|---|---|
| 60 |  |  |  |  |
| 86 |  |  |  |  |
| 61 |  |  |  |  |
| 62 |  |  |  |  |
| 64 |  |  |  |  |
| 56 |  |  |  |  |
| 75 |  |  |  |  |
| 85 |  |  |  |  |
| 57 |  |  |  |  |
<!-- /decisions -->

**New problems found in this session:** add them to the master document with the next number and list them here.
