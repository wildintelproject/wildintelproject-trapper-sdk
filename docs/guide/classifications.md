# Classifications

!!! info "Trapper compatibility"
    **v1** ✔ · **v2** ✔ — except `import_classifications(overwrite_attrs=True)`, which is **v1 only**. See [Trapper versions](versions.md).

`client.classification_results` — the **final classifications** of a classification project. Its class is
`ClassificationResultsComponent` (also known as `ClassificationsComponent`: the same class).

## What it represents

In a classification project every resource has one **final classification**: the record that holds the result for
that resource (what it shows), taken from the classification someone made or imported and then approved (from
Trapper's source). `approved` says whether that has happened; the resources nobody has classified have a final
classification too, with the observation type `unclassified`. This component reads those records in three ways, each
with its own shape (checked on Trapper v1 and v2):

| | List (`where()`, `find()`) | Results table (`where_project_results()`, `export_project_results()`) | Import |
|---|---|---|---|
| One row per | **resource** | **observation** (a resource with two species has two rows) | the `_id` of a final classification |
| Species | text (`"European Rabbit (Oryctolagus cuniculus)"`), no pk | `scientificName` | `scientificName` |
| `sex`, `lifeStage`, `behavior`, `bboxes` | **not there** | yes | yes |
| Identifier | `pk`, the primary key of the classification | `_id` (only with `camtrapdp=False`); `observationID` is only the **row number** in the table you asked for (it changes with the filters) and is not in the list | `_id` |
| Needs a project | for `deployment` and `collection` | yes, in the URL | yes |

So **to know what each image shows, use the results table**; the list tells you which resources are classified and
approved, and nothing more. On v1 its `dynamic_attrs` carry only `observation_type`, `species` and `count`; on v2 each
observation has the fields of the results table (`bbox`, `confidence`, `sex`, ... checked on a live server), which is
what `export_dataset()` reads.

### What each thing is

- **Classification:** what one person (or the AI) decided about one resource, and it is a **set of observations**: zero
  (nothing classified yet), one, or several. Each user's classification of a resource is its own record
  (`user_classifications`, see [User classifications](user_classifications.md)); the **final** classification is the one
  record per resource that this component reads. When someone's classification is approved, the final one is taken from it
  (from Trapper's source and checked on v1 and v2): it is **one** classification chosen, copied, not a merge of several.
- **Observation:** one thing seen in the resource, with its type (`animal`, `human`, `blank`, ...), species, `count`,
  `sex`, `lifeStage` and `behavior`. It is a row of the results table. An image with nothing in it has one (`blank`, or
  `unclassified` when nobody has looked).
- **Bounding box:** an optional position of the observation in the image. It says *where*, not *what*: what is there is
  said by the observation, and who said it by `classificationMethod` (`human` or `machine`) and `classifiedBy`. The
  server versions store it differently, see [Boxes](#boxes) below.
- **`_id`:** the primary key of the final **classification**, the same as the `pk` of the list. It is the identifier of
  the classification, not of an observation: the rows of the same image share it (checked: a rabbit and a lynx in one
  image are two rows with the same `_id`). It is what the import needs.
- **`observationID`:** only the **number of the row** in the table you asked for. It changes with the filters (the
  same observation is 4 in the whole table and 1 with `sex=male`) and with the format (on v1 the same observation is 4
  with `camtrapdp=False` and 28 with `camtrapdp=True`), so it identifies nothing and cannot be compared between two
  requests. An observation has no identifier of its own: to find it again, use `_id` and the species.

#### Several things in one image

They are several observations of **one** classification, one row each, with the same `_id` and different `observationID`
(checked on v1 and v2: a rabbit and a lynx in one image give two rows). Several animals of the **same** species are one
observation with a `count` (a rabbit twice is `count=2`, one row). The boxes, which are optional, are stored differently
by the two Trapper versions:

#### Boxes

| | Trapper v1 | Trapper v2 |
|---|---|---|
| Stored per observation | a **list of boxes**: `[[x, y, w, h], [x, y, w, h]]` | **one** box: `[x, y, w, h]`, that of the first occurrence (from Trapper's model) |
| `camtrapdp=False` | one row per observation, `bboxes` is the list | one row per observation, `bboxes` is `[x, y, w, h]` |
| `camtrapdp=True` (default) | **one row per box**, each with `count` 1 | one row per observation, with `bboxX`, `bboxY`, `bboxWidth`, `bboxHeight` |

So on v1 an observation of `count=2` with two boxes is **two rows** in the default format, and one in the other. Both
are relative coordinates (0 to 1). A box is optional: `[]` when there is none.

With `camtrapdp=False` the SDK reads both shapes into `row.bboxes`, a list of `BBox` (a v2 observation has one).

!!! warning "A box in the other version's shape breaks the whole results table"
    The default format (`camtrapdp=True`) answers **`500` for the entire project** if one row has its boxes in the
    other version's shape (a flat box on v1, a list of boxes on v2). I met it writing test data by hand; whether the tools
    of each version can produce it was not checked. The `camtrapdp=False` format keeps working.

!!! note "Two people, one image"
    The results table has the **final** classification only, so it never holds two users' observations of the same
    image. `user_classifications` lists **all** of them, each its own record (checked with three users on one image:
    three records, with their own `pk` and owner), and `approved` marks the one the final classification is taken from.
    When another is approved, the final one **copies** it (on v1 it replaces the observations, boxes included; the
    others are left as they were), and the `approved` mark moves.

    Trapper does not match the observations of two classifications (from its source and checked on v1 and v2): there is
    no link between "the rabbit of ana" and "the rabbit of luis", and the user classification list **does not carry the
    boxes** (only `bboxes: true`; the species, type and count are there), so through the API the boxes of a user's
    classification cannot be read until it is approved, and then they are in the results table. Its only use of boxes
    is the task `CopyBboxesFromAI`, which copies the boxes of an AI classification to the approved expert one **when
    both have the same total count and observation type and the expert's objects are indistinguishable**, giving them
    to the objects at random (its docstring). To tell whether two observations are the same animal, compare their species
    and count, and, for the approved classification only, its boxes (their overlap).

!!! note "Not to be confused with the media table"
    [`client.classification_media`](classification_media.md) is the table of the project's *files*; this is *what
    they show*. Join them by `mediaID`: there is an example there.

!!! note "Reading, then editing"
    The API cannot create, edit or approve a classification: the list is read-only (`Allow: GET, HEAD, OPTIONS`
    on v1 and v2) and the only write is the [import](#importing-observations-from-a-csv). To correct classifications
    by script: export the results table with **`camtrapdp=False`** (the format that carries `_id`, which the import
    requires; the default `camtrapdp=True` does not), edit it and import it.

**Endpoints:**

- `GET /media_classification/api/classifications` (list + detail)
- `GET /media_classification/api/classifications/results/{project_id}/` — CSV/model export of observations for one project
- `POST /media_classification/api/classifications/import/` — import observations from a CSV

## Filters

| Parameter | Type | Description |
|---|---|---|
| `project` | PK | The project of the list. **Required for `deployment` and `collection`**: Trapper checks them against the project's own and, without it, answers `400 "Select a valid choice"` (which reads as if the deployment did not exist), so the SDK raises a `ValueError` before the request. The project-scoped methods below take it from the URL |
| `owner` | boolean | `true` = resources where user is owner/manager |
| `deployment` | list of PKs | Deployment PKs (needs `project`) |
| `collection` | list of PKs | The pk of the **link between the project and the collection**, not the collection's pk (needs `project`; see entry 51 of `TRAPPER_API_IMPROVEMENTS.md`) |
| `locations_map` | comma-separated PKs | Filter by location PKs |
| `rdate_from` / `rdate_to` | date | `date_recorded` range |
| `rtime_from` / `rtime_to` | HH:MM | Time-of-day range |
| `ftype` | choice | Resource type (IMAGE, VIDEO, ...) |
| `bboxes` | boolean | Has bounding boxes |
| `classified`, `classified_ai` | boolean | Has a classification by a user / by AI (on **v2** the results and media tables answer `500` to these two; the list works) |
| `approved` | boolean | Approved. It works on **both**: Trapper v1 ignores `approved` and calls the same filter `status`, so the SDK sends it as `status` there |
| `status` | boolean | Approved, Trapper v1's own name for it (Trapper v2 ignores it, and the SDK warns) |
| `species` | list of PKs | Filter by species PKs |
| `observation_type` | choice | Filter by observation type |
| `sex` | choice | Filter by sex |
| `age` | choice | Filter by age |

!!! warning "Filters that this endpoint ignores"
    Trapper ignores a parameter it does not know **without an error**, and the list comes back unfiltered. Besides
    the ones above, `user`, `feedback`, `confidence` and `ai_provider`, which a previous version of this guide listed,
    do nothing here (checked on v1 and v2: `user=1` and `ai_provider=1` return every row; they belong to the lists of
    user and AI classifications). A filter that leaves no row answers `200` with an empty list, but the results table
    and the media table answer `400 "Empty queryset..."`, which the SDK reads as an empty result (it is also the answer
    to a missing permission).

    The SDK emits an `UnknownFilterWarning` that names a parameter the server version does not apply (the request is
    still sent). Trapper also makes a filter of each custom attribute of the project's classificator, which the SDK
    cannot know: the warning says so, and `warnings.simplefilter("ignore", err.UnknownFilterWarning)` silences it.

## The six access patterns

```python
page = client.classification_results.get(page=1, page_size=50, approved=True)
for row in client.classification_results.where(species=42):
    print(row)
result = client.classification_results.get_all(page_size=100)
row = client.classification_results.find(1)
```

See [Usage](../usage.md) if any of this looks unfamiliar — it's the same interface on every component.

!!! warning "The list has no stable order"
    Trapper does not order the classification list, so its pages repeat some rows and skip others. `where()`,
    `all()` and `get_all()` ask for it in pages of 500, the most Trapper sends: a list that fits is read in one
    request and is complete. A longer one is read page by page with the repeated rows dropped, and an
    `UnstableOrderWarning` says that some may be missing — narrow it with a filter (`project`, `deployment`, ...).
    `get()` returns the page you ask for, as it comes.

## Annotating and approving (Trapper v2 only)

On the new API a classification can be annotated, approved and commented on without a CSV. The `classification_id` of
these methods is the resource's **final** classification. They need an access token; on v1 they raise
`UnsupportedVersionError`.

```python
from trapper_client import Observation

project = client.classification_projects.find(1)
species = client.classificators.find(project.classificator).species     # the classificator's species
fox = next(s for s in species if s.latin_name == "Vulpes vulpes")
final = next(c for c in client.classification_results.where(query={"project": project.pk}) if not c.approved)

annotation = client.classification_results.annotate(                    # yours; replaces your earlier one
    final, [Observation(observation_type="animal", species=fox, count=2)])
client.classification_results.approve(final, annotation.owner)          # owner and admins
client.classification_results.give_feedback(final, [Observation(observation_type="animal", species=fox, count=3)])

result = client.classification_results.annotate_many(                   # a set of resources
    project, [15, 21, 22], Observation(observation_type="animal", species=fox, count=1))
print([(s.id, s.reason) for s in result.skipped])                       # [(22, "approved")]

client.ai_classifications.annotate(                                     # a model's annotation
    final, ai_provider_id=1,
    observations=[Observation(observation_type="animal", species=fox, count=1, confidence=0.8)])
```

| Method | What it does |
|---|---|
| `annotate`, `annotate_many` | Create or replace your annotation of one resource, or one annotation for a set |
| `set_group_annotations`, `set_group_annotations_many` | Replace your counts that are not tied to one object, on one resource or on a set (up to 10,000) |
| `approve` | Make one user's annotation the result (one resource at a time) |
| `give_feedback`, `give_feedback_many` | Comment, with observations, on approved resources |
| `delete_annotations`, `delete_user_annotation` | Delete yours, or one user's (admins) |
| `mark_favorite` | Add a resource to your favourites, or remove it (`is_favorite=False`); not a toggle |
| `request_new_species` | Ask the project's admins to add a species (50 and 500 characters at most; Trapper allows 10 an hour per user, then `err.TooManyRequestsError`) |
| `ai_classifications.annotate` | Record the annotation of a model |

Take into account:

- **A species off the classificator is saved.** Trapper accepts any species it has; one that the classificator does not
  offer comes back as an `err.AnnotationValueWarning`. Attributes the classificator does not record, and group
  annotations it does not enable, are an `err.BadRequestError`. To refuse it before saving, pass `check_species=True` to
  `annotate()`, `annotate_many()`, `give_feedback()`, `give_feedback_many()`, `set_group_annotations()`, `set_group_annotations_many()` or
  `ai_classifications.annotate()`: a `ValueError` names the species that the project's classificator does not list. It
  reads the project and its classificator once and keeps them for 5 minutes; an empty classificator offers every species.
  Trapper also takes the **ancestors** of a listed species (a genus of one of them), which the SDK cannot tell, so this
  check refuses those: leave it off if you annotate at a higher rank.
- **A set can be done in part.** Trapper answers with success; the resources left alone are in `skipped` and a
  `SkippedAnnotationsWarning` is emitted.
- **`Observation` refuses unknown keys.** The classificator's custom attributes go in `attributes`, and
  `derived_from` names the observation (its `pk`) that yours was edited from, such as the AI's.
- **Citizen-science projects** need the account to have accepted the GDPR terms and the terms of service (a `403`
  otherwise), and an expert only annotates what the citizen-science application shows them.

## Where the results come from (Trapper v2)

A classification of the new API says who made it. A final one has `approved_by`, `approved_at`,
`source_classification` and `ai_classifications`; each observation of a user or AI classification has `derived_from`,
`ai_run`, `ai_provider` and `predictions`.

```python
ai = next(iter(client.ai_classifications.where(project=1, with_candidates=True)))  # candidates of each prediction
run = client.ai_runs.find(ai.ai_run)                       # state, times, media counts and model stages
client.ai_runs.snapshot(run)                               # the settings it used
client.classification_results.predictions(ai)              # per observation; not for a final classification
client.classification_results.download_frames(ai, "frames.msgpack.zst")   # every box, zstd MessagePack
```

## Observation export, scoped to a project

The export endpoint returns a *different* schema than the one above — CamtrapDP or Trapper-flavoured
observation rows (`ClassificationRecordExport`), depending on what the server returns:

```python
# One page
page = client.classification_results.get_project_results(
    project_id=7, page=1, page_size=50, approved=True,
)
for row in page.results:
    print(row.observationID, row.scientificName)

# Lazy iteration
for row in client.classification_results.where_project_results(project_id=7):
    print(row)

# Straight to CSV
client.classification_results.export_project_results(project_id=7, file="observations.csv")

# Or get model instances instead of a file
records = client.classification_results.export_project_results(project_id=7, file=None)
```

Additional field on the export endpoints:

| Parameter | Type | Default | Description |
|---|---|---|---|
| `camtrapdp` | boolean | `True` | `True` = CamtrapDP standard rows, `False` = Trapper's internal format |

## Annotations as JSONL or CSV (Trapper v2 only)

`export_annotations()` writes the classifications of a project in a plain format, to analyse or to share. JSONL has
**one record per classification** with its observations nested; CSV has **one row per observation** (a classification
without any, a blank, is one row with the observation columns empty). The format comes from the suffix of the file.

```python
done = client.classification_results.export_annotations(
    project_id=7, file="annotations.jsonl",
    approved=True,               # the filters of where()
    include_resource=True,       # name, date recorded, deployment ... and not only the pk
    include_predictions=True,    # what the AI models said about each resource
)
print(done)   # AnnotationExport(path=..., format='jsonl', classifications=1250, rows=1250)
```

It is streamed: the file is written as the pages come, to a `.part` file beside it, and moved into place when whole. The only
thing kept in memory, with `include_predictions=True`, is a compact index of the AI classifications, read once and
not row by row. `ai_provider=` and `ai_run=` choose one model for the predictions.

A JSONL record:

```json
{"classification": 12, "project": 7, "approved": true, "approved_by": "ana", "approved_at": "2026-12-09T10:00:00+00:00",
 "updated_at": "...", "resource": 5,
 "observations": [{"observation": 31, "observation_type": "animal", "species": "Lynx pardinus", "count": 1,
                   "sex": "male", "age": "adult", "behaviour": "undefined", "individual_id": null,
                   "bbox": [0.1, 0.2, 0.3, 0.4], "observation_level": "group", "first_frame_index": 0, "distance": null,
                   "attrs": {"collar": "yes"}, "attr_confidence": null}],
 "predictions": [{"ai_classification": 54, "ai_provider": 1, "ai_provider_name": "...", "ai_run": "...",
                  "observations": [{"observation": 28, "species": "Lynx pardinus", "confidence": 0.93,
                                    "predictions": [{"attribute_type": "species", "value": "Lynx pardinus",
                                                     "numeric_value": null, "species": "Lynx pardinus",
                                                     "confidence": 0.93, "is_winner": true,
                                                     "candidates": [{"label": "", "value": "Lynx lynx",
                                                                     "species": "Lynx lynx", "confidence": 0.05}]}]}]}]}
```

With `include_resource=True`, `resource` is an object: `pk`, `name`, `resource_type`, `mime`, `date_recorded`,
`deployment` (its pk), `deployment_id` (its readable id) and `url`. In CSV those are the `resource_*` columns, and
`predictions` is one column with a JSON text, and so are `bbox`, `attrs` and `attr_confidence`. `attrs` holds the custom attributes of the project's classificator, different in every project, so they go in one column and the header stays fixed. Each prediction says who made it (`ai_provider`, `ai_provider_name`, `ai_run`, `stage_order`, `created_at`), because the predictions behind one observation can come from different stages or models. A prediction of a number (a count) has it in `numeric_value` and `value` empty; one of a species has `species` (its latin name). The `candidates` of each prediction (the alternatives the model gave) come filled when the server has them. The names are Trapper's own, not Camtrap DP's: for
Camtrap DP rows use `export_project_results()` above.

**Spreadsheets.** A text cell that starts with `=`, `+`, `-`, `@`, a tab or a return would be run as a formula when the
CSV is opened in a spreadsheet, and the text of an annotation is free (an individual id, a name). By default the CSV
puts a `'` before such a cell, so the spreadsheet shows it. Pass `spreadsheet_safe=False` to write the text as it is
(for a program that reads the CSV); JSONL is never changed.

It sends a `progress_callback` event per classification (`task="export"`, `unit="classifications"`).

## A dataset to train a model (Trapper v2 only)

`export_dataset()` downloads the images of a project and writes their boxes in the layout that a training tool
expects: **YOLO**, **COCO** or **MegaDetector**.

```python
done = client.classification_results.export_dataset(
    project_id=7, directory="dataset/",
    format="yolo",               # "coco" (the default), "yolo" or "megadetector"
    source="human",              # the final classifications; "ai" for the boxes of the models
    val_fraction=0.2,            # hold out a fifth of the images as validation
)
print(done)   # DatasetExport(images=840, boxes=1213, classes={'Lynx pardinus': 0, ...}, splits={'train': 672, 'val': 168})
```

| Format | What is written |
|---|---|
| `yolo` | `images/<split>/`, `labels/<split>/<image>.txt` (`class cx cy w h`, normalised), `classes.txt` and `data.yaml` (with a `val` only if there is a validation split: pass `val_fraction`) |
| `coco` | `images/<split>/` and `annotations/instances_<split>.json` (boxes in pixels `[x, y, w, h]`, categories from 1) |
| `megadetector` | `images/` and `megadetector.json` (`detection_categories`, `classification_categories`, boxes normalised `[x, y, w, h]`) |

**Where the boxes come from.** A box is the `bbox` of an observation, `[x, y, w, h]` normalised to 0-1 from the top left
corner. `source="human"` reads the final classifications (`approved=True` by default; `None` takes all of them);
`source="ai"` reads the AI classifications and keeps their `confidence` (`score` in COCO, `conf` in MegaDetector), and
`min_confidence=` drops the weak ones. The two are not mixed. An observation with no box is not a detection and is left
out, and a box that falls outside the image is clipped to it; one with no area is dropped. With `source="ai"`, pass
`ai_provider=` or `ai_run=` to choose one model: an image with the classifications of several would get the boxes of all.

**The classes.** The class of a box is the species (its latin name) of an animal, or the type of the observation
(`human`, `vehicle`) of any other. The ids follow the order of `classes=[...]` if you give it (a box of another class is
left out), else the alphabetical order of the names found, so the same project gives the same ids. They are in
`done.classes`, `classes.txt`, `data.yaml` and the categories of the JSON, with the ids that are in the files: from 0 in
YOLO, from 1 in COCO. In MegaDetector the file has two kinds of category: the detections (`animal` 1, `person` 2,
`vehicle` 3, which are the ones of the format and are not in `done.classes`) and the classification of the species of an
animal, which are the ones in `done.classes`, from 0, so a project with no species has none.

**The split.** `val_fraction=0.2` holds out about a fifth of the images. Which ones depends on the resource and on
`seed=`, so it is the same in every run and a resource never changes side. MegaDetector has one file and cannot hold out a
split.

**The MegaDetector file** declares `format_version` `"1.4"` and has the `max_detection_conf` of each image, which the
current documentation of the format (1.6) no longer lists. It is valid as the version it says it is, and the detections
are in the order of the observations (not sorted by confidence). If a tool needs a newer version, change that line.

**The images.** The originals are downloaded `max_workers=4` at a time and a file that is there already is not
downloaded again, so an interrupted export is continued by running it again. The folder keeps
`.trapper-dataset.json`, the list of the files the SDK wrote in it: if you export to the same folder with other
parameters (another `seed`, another format, other `classes`), an image that changes split is moved (not downloaded again)
and what no longer belongs to the dataset is removed, so a validation image is never left in `train` as well. A file
that the SDK did not write is never touched (an image that was in its place already is used as it is, and never moved or
removed: if its resource would now go to the other split, it stays in the one where your image is, and a warning says so).
An image is on the list only once it is in its place; during a run those are noted in `.trapper-dataset.journal`, so a
run that is cut does not lose them. The list can only make it remove what is inside the folder and has the
shape of what it writes (`images/`, `labels/`, `annotations/` and the files at the top; never a path with `..`). It
cannot tell an image that the SDK wrote from a file of yours with the same shape in those folders, so do not keep your
own files in `images/<split>/` of a dataset folder. A download that fails does not stop the
rest: the image is left out and is in `done.failed` (`{resource pk: error}`, without any token). `download_images=False`
downloads nothing: COCO then needs the images to be in place, to read their size, and those of an earlier export are
still moved or removed when the selection changes. An image with no box is left out unless `include_empty=True`; for a
human source, an image with no box is one that nobody drew a box on, which is not the same as an image with nothing in
it. A video or a sound is not an image, and is counted in `done.skipped`.

**What the folder must be.**

- **No links** in `images`, `labels`, `annotations`, the files at the top or anything under them: it is a `ValueError`
  before anything is downloaded or written. The folder itself may be a link, to keep the dataset on another disk.
- **Its own names.** `classes.txt`, `data.yaml`, `megadetector.json`, `annotations/instances_<split>.json` and the
  labels of the images are written over whatever is at those paths, and a later export may remove them. Do not keep your
  own files under those names.
- **One server.** `.trapper-dataset.json` notes which one, and a folder with the dataset of another is a `ValueError`.
- **One export at a time.** Two in the same folder at once are not supported.
- **It is changed in place.** An export that fails or is cut leaves the folder half changed: run it again, or export to a
  new folder if the previous dataset has to stay as it was until the new one is ready.

The classifications and the boxes are read first and kept in memory (they are small); the images are not. It sends a
`progress_callback` event per image (`task="export"`, `unit="images"`).

## Importing observations from a CSV

Unlike locations/deployments import (which simulate an HTML form), this is a **real, token-authenticated
REST endpoint** — the proper way an import should look, and the model the locations/deployments
workarounds explicitly fall short of.

```python
result = client.classification_results.import_classifications(
    project_id=7,
    file="observations.csv",
    approve=True,
    import_bboxes=True,
    import_expert_classifications=True,
    import_ai_classifications=False,   # set True + ai_provider_id to import AI rows too
    overwrite_attrs=False,
)
print(result.data.message, result.data.task_id)
```

If the server runs the import as a Celery task, `result.data.task_id` is set and the message tells
you it's running asynchronously; otherwise the message reflects the synchronous result.

The **new API always queues it** (`202`, since Trapper `27c0250`): `result.data.message` and `result.data.task_id` read
the same as on v1, and `client.tasks.wait(result)` waits until the import has run, raising `err.TaskFailedError`
(with the task and its `error`) if it failed. See [Background tasks](tasks.md).

By default, `check_table=True` checks the table locally before sending it (columns `_id` and
`classificationMethod` present, `sex` only `female`/`male`) and raises a `ValueError` naming the problem,
instead of letting Trapper answer with a bare HTTP 500. Pass `check_table=False` to skip the check.

The `bboxes` column (with `import_bboxes=True`) is a JSON list whose shape **depends on the version**:

| Version | A row with two boxes |
|---|---|
| v1 | `[[0.1, 0.2, 0.3, 0.4], [0.5, 0.5, 0.1, 0.1]]` in one row |
| v2 | two rows, each with its box: `[0.1, 0.2, 0.3, 0.4]` and `[0.5, 0.5, 0.1, 0.1]` |

Trapper v2 stores the v1 shape without complaint, and from then on **every** export of the project fails (the
results with a 500, the package with a 400). So `check_table` also checks this column for the server's version,
and that each cell is valid JSON (Trapper drops one that is not without a word).

### Splitting large CSVs

Like `import_locations`/`import_deployments`, this accepts `split`/`delay`/`chunk_size` to break a
large CSV into several smaller, self-contained chunks (each repeating the header row), uploaded one
at a time with a delay between them:

```python
results = client.classification_results.import_classifications(
    project_id=7, file="huge_observations.csv",
    split=True, delay=2,  # <=512 KiB chunks, 2s apart
)
for r in results:
    print(r.data.message, r.data.task_id)
```

With `split=True` the return value is a **list** of results (one per chunk), instead of a single one.

### Retrying a failed upload

If the connection to the server cannot be made, the upload fails with a network-level error rather than a
normal error response. `retry_attempts`/`retry_min_wait`/`retry_max_wait` retry that
specific failure mode (using [tenacity](https://github.com/jd/tenacity), exponential backoff) —
never a 4xx/5xx response, since that's a validation failure a retry can't fix:

```python
client.classification_results.import_classifications(
    project_id=7, file="observations.csv",
    split=True, chunk_size=128 * 1024,  # smaller chunks if the server keeps timing out
    retry_attempts=5, retry_min_wait=2, retry_max_wait=30,
)
```

Set `retry_attempts=1` to disable retrying.

!!! warning "Only a failure to connect is retried by default"
    After a read timeout or a connection reset the server may have processed the request already, and these
    imports carry no idempotency key: sending it again could import the same rows twice (or fail on what the first
    try wrote). So by default only the failures where the request was never sent (the connection cannot be made, or
    none is free) are retried. `retry_ambiguous=True` also retries the unknown outcomes: use it only for an import
    that you can repeat safely, and check the result afterwards.

!!! note "This endpoint doesn't need it the way locations/deployments do"
    Unlike locations/deployments, this is a real REST endpoint meant to take a full file in one
    request — only reach for `split` if a large CSV hits a request-size limit or times out.

!!! note "This updates existing classifications — it doesn't create new observations"
    The CSV's `_id` column must reference classifications that **already exist** in the target
    project (the server checks it against a whitelist of that project's classification PKs and
    rejects anything else). This import re-applies expert/AI classification data (species, count,
    approval, ...) to those existing rows — it's not a way to add brand-new observations from
    scratch.

There's also a ready-to-run script: [`examples/import_classifications.py`](https://github.com/wildintelproject/wildintelproject-trapper-sdk/blob/refactor/examples/import_classifications.py).
It has a `--fetch N` mode that writes N *real* existing observation rows from your own project to
a CSV (read-only, safe) — since a CSV with made-up `_id` values will always be rejected, this is the
practical way to get something you can actually test with.
