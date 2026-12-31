# Changelog

WildINTEL project provides up-to-date release notes for `wildintel-trapper-sdk`. This document
contains information about recent changes, including new features, bug fixes, and improvements.
It is intended to help users and developers understand the evolution of the project over time.

You can find release notes and source distributions on the
[releases page](https://github.com/wildintelproject/wildintelproject-trapper-sdk/releases).

To report a bug or request a new feature, please open an
[issue](https://github.com/wildintelproject/wildintelproject-trapper-sdk/issues).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Upcoming release

### Lists cut short on v1
- On the old API, a list asked again after items were added came back with as many rows as before, with no sign that some were missing: Trapper keeps the total of a list for an hour and cuts the rows to it. Every paginated read of the old API now drops that total (`clear_cache=1`) (#369).
- A list asked with `sort_by` can still be cut: Trapper keeps its total apart and offers no way to drop it.

### Duplicate collections from packages processed at once
- New `client.collections.wait_for_collection(name, research_project=None)` waits until the collection a package creates is there (#368).
- **Do not send a second package for a new collection before the first one has created it.** Trapper creates the collection by name with nothing that stops two tasks from doing it at once, so it ends up duplicated and every later package that names it fails. This is a problem of Trapper (v1, v2 and the new API); the SDK can only keep your own packages apart.

### Ninja `53cdccfc` (Trapper `2.0.0a6`)
- New `client.resources.update(pk, ...)` changes a resource (name, description, status, tags, managers, owner, MIME and resource type, file measures) (#370).
- Resources on the new API: **breaking:** the filters `species`, `observation_type` and `search` are gone (Trapper answers `400`; the SDK warns) and `Resource.species` / `observation_type` are empty, because Trapper no longer copies classification results on a resource. New filters `owners` and `has_original_backup`, and field `has_original_backup`.
- Classification lists: **breaking:** `confidence` (and `avg_confidence_min` / `max`) are gone; use `detection_confidence_min` / `max` and `species_confidence_min` / `max`. `user` is sent as `owners`. New `species_exact` and `species_unresolved`; `species` now matches the taxa below the ones named.
- `classification_package.list_packages()` takes `owners`.
- Trapper no longer sends a location's `coordinates` text or a species' `__str__`: the SDK builds `Location.coordinates` and `Species.display_name` from the numbers and names.
- On the server side: camera times are written in whole seconds with their offset, coordinates have six decimals, and the date and time filters read the camera's own day and clock (`rtime_from` later than `rtime_to` wraps past midnight).
- v1 is unchanged.

### Ninja `1b98443e`: imports and locations
- The import of locations and of deployments reports the columns of the file that Trapper does not read: an `err.IgnoredColumnsWarning` names them (#366).
- `import_deployments(apply_capture_method=True)` is deprecated and ignored (it emits a `DeprecationWarning`): Trapper reads the `captureMethod` column itself now, so the SDK no longer waits for the task and updates each deployment, and `import_timeout` has no effect. **Breaking:** `err.CaptureMethodError` is gone, and a call that relied on the `ValueError` for a bad `captureMethod` cell or a row that would be renamed is no longer checked by the SDK (Trapper rejects the row).
- `research_projects_member`, the filter of locations and the field of a location, is gone from the new API (a `Location` from it has `[]`); it stays on v1 only.
- Trapper answers a `deployment_id` that another deployment of the project has with a `400` keyed `deployment_id` (it was `deployment_code`), and refuses `count_new` above `count`.
- `deployments.update()` keeps `deployment_id` unless it is sent (`None` builds it again); the docstring said it was rebuilt on every change.

### Ninja `eb2e8d53`: sets of annotations
- New `classification_results.set_group_annotations_many(project, classification_pks, observations)` replaces your group-level annotations of a set of resources (Trapper v2 only; up to 10,000). It returns a `GroupAnnotationsSetResult` (`created`, `skipped`, `warnings`) and emits a `SkippedAnnotationsWarning` for the resources it leaves alone (#364).
- `give_feedback_many()` returns a `BulkAnnotationResult` (it returned `None`): Trapper now lists in `skipped` the resources without objects, and the SDK warns about them. **Breaking** for code that compared the result with `None` (or tested it for truth: the result is always true).
- `annotate_many()` no longer creates an object where a resource has none: such a resource is skipped with the reason `no_objects` (`SkippedAnnotation.reason` also has `no_groups`).

### The account of the user
- New `client.account` (Trapper v2 only): `get()` reads the profile of the account that logs in (a `UserProfile`, with the consents and the default citizen-science project), `update(...)` changes `username`, the names, `phone_number`, `institution`, `about_me` and the `avatar` (a path to upload, or `None` to remove it), `accept_terms()` accepts the GDPR notice and the terms of service, and `set_default_cs_project(slug)` sets or clears the default project (#352).
- `terms()` and `gdpr_notice()` read the consent documents (a `Consent`), in a language if you give one.
- On Trapper v1 every method raises `UnsupportedVersionError` before it asks for the routes (a client built with `trapper_version="v1"` sends nothing; one that detects the version reads it first), and on a client that detects the version a call that is wrong in itself is a `ValueError` before any request. Deleting the account is left to the web on purpose.

### One result for every batch download
- `download_project_media_files()` and `download_collection_media_files()` return a `DownloadReport`, the same as `resources`, `deployments` and `collections`, and `DownloadedFiles` is gone (#303). `for path in files` and `len(files)` still go over and count the files written; `files.failed`, `.skipped`, `.ok` and `.archive` stay, and `.directory` and `.total` are new.
- **Breaking:** the result is no longer a `list`. `isinstance(files, list)`, `files == [...]`, `files[0]` and `files + other` need `files.downloaded`.
- The report is always true in an `if`, even when nothing was written: ask `.ok`. It has no index.
- `.failed` is `{media id: message}` for the media and `{resource pk: message}` for the rest, and the guides say so.

### A server with its own certificate
- `verify_ssl` also takes the path of a CA certificate (PEM, `str` or `Path`), so a server with a self-signed certificate or one of your institution is trusted without turning the check off. `True` and `False` mean what they did. `None` is `True` and an `ssl.SSLContext` is used as it is. It reaches the clients of the API and of the web views and the two uploaders (#357).
- A path that is not a file, or not a certificate, is a `ValueError` when the client is built.
- A certificate that is not trusted raises `err.CertificateVerificationError`, which says to pass the CA (or `verify_ssl=False` for a test server), instead of the raw TLS error. It is an `OSError`, not an `APIError` (the server gave no answer), so `raise_on_error=False` does not hide it and the uploaders do not retry it.

### A Trapper 2 that does not serve the new API
- With `trapper_version="auto"`, a v2 server that does not serve `api/v2/probe/auth/` is refused with `UnsupportedVersionError` that names the version it reports (`Version 2.0.0a4 of this server is not supported: ...`), or says that it could not be read. The message used to say that the server runs the 2.0.0a2 version, whatever it reported (#358).
- A version that the server reports is stripped of its spaces, and taken as none if it is blank or has more than one word (a message cannot be broken into lines by it); if the server fails (`5xx`) when it is asked, that is not remembered, so the next call asks again.

### Waiting for an AI run
- `client.ai_runs.wait(run)` (new API only) polls until the run ends; `failed` and `canceled` raise `err.TaskFailedError`, `partial` is returned (#349).
- `schemas.AIRunStatus` has the states, and `AIRun.ended` and `succeeded` say how a run stands.
- The message of `err.TaskFailedError` masks the secrets that the server's error text may carry, also for `tasks.wait()`.
- Masking of secrets now covers quoted values (`password='…'`) and `Authorization: Token|Bearer|Basic` headers, everywhere the SDK masks text.

### Each download has its own staging file
- Two downloads to the same destination no longer share `<file>.part`: each one writes to its own `.<random>.part`, so neither removes or publishes the other's half-written file; the last one to replace the file wins (#344).
- A `.part` left by a killed process is no longer replaced by the next run: delete it by hand.
- A download manifest may now be named `<file>.part`, since no download writes there.

### Capture method of imported deployments
- `deployments.import_deployments(..., apply_capture_method=True)` (new API only) sets the capture method from the `captureMethod` column, which Trapper's importer ignores; `err.CaptureMethodError` says which deployments could not be changed (#97 of `TRAPPER_API_IMPROVEMENTS.md`).

### Trapper `2700bed` (new API): package options, task progress, AI run deployment
- `DataPackage.options` holds the settings a package was built with (the server dropped its `format` and `file_type` keys); `format` and `file_type` are read from it (#307).
- `TaskStatus.PROGRESS`: a task that reports how far it is has its counts so far in `result`; `tasks.where(name=...)` filters by task (#307).
- `AIRun.deployment` and `deployment_id`, and the `deployment` filter of `ai_runs` (#307).
- `TRAPPER_API_IMPROVEMENTS.md` records the change of 15 Dec 2026, with notes in #9 and #86.

### Downloads with a byte count
- `resources.download()`, `classification_package.download_package()` / `download_project_package()`, `classification_media.download_media_file()` and `classification_results.download_frames()` take `progress_callback=`: it is told how many bytes came (`task="download"`, `unit="bytes"`, the `Content-Length` as `total`), so `tqdm_progress()` and `rich_progress()` draw a bar for one big file. A retried download starts its events again, and the attempt that failed ends with `ok=False`.
- New `client.download_to(url, file, authenticate=False, progress_callback=..., retry_*)` for any file of the server whose URL you have: streamed to a `.part` file and moved into place only when whole, with the retries of the other downloads. `authenticate=True` sends your credentials, and only to a URL of your own server.
- The four streamed downloads (and `download_to`) share one implementation, in place of four copies of the write loop. `download_frames` now streams to disk instead of reading the whole file into memory, and a failure no longer leaves a `.part` file behind (#298).

### A dataset to train a model
- New `client.classification_results.export_dataset(project_id, directory, ...)` (**Trapper v2 only**) downloads the images of a project and writes their boxes as **YOLO** (`images/`, `labels/`, `classes.txt`, `data.yaml`), **COCO** (`annotations/instances_<split>.json`, boxes in pixels) or **MegaDetector** (`megadetector.json`). The boxes come from the final classifications (`source="human"`, the approved ones by default) or the AI classifications (`source="ai"`, with `min_confidence`); the class of a box is the species of an animal or the type of the observation, numbered in alphabetical order or in the order of `classes=`; `val_fraction` and `seed` hold out a validation split that is the same in every run. The images are downloaded `max_workers` at a time, a file that is there is not downloaded again, and one that fails is in `DatasetExport.failed` without any token. The folder keeps `.trapper-dataset.json` with the files the SDK wrote, so exporting again to it with another seed, format or `classes` moves the images that change split and removes what no longer belongs, and never touches a file it did not write (an image of yours stays in its split, and its resource with it, instead of being copied to the other; an image is only listed once it is in its place, and `.trapper-dataset.journal` keeps those of a run that is cut, #347); `DatasetExport.classes` has the ids that are in the files (from 1 in COCO, from 0 in YOLO, and in MegaDetector the ones of the species, since its detection categories are the format's own), a file that could not be removed stays on the list for the next export, and the `data.yaml` of YOLO has a `val` only if there is a validation split. The folder itself may be a link, but a link in any place the export uses is a `ValueError` before anything is downloaded or written, and so is a folder that holds the dataset of another server; `.trapper-dataset.json` can only make the export remove what is inside the folder and has the shape of what it writes, a file that is there keeps its permissions, two exports at once in one folder are not supported, and one that is cut leaves the folder half changed. A text where `classes` goes, or a `val_fraction` or `min_confidence` that is not a number in range, is a `ValueError`; a video that two models classified is one in `skipped["not_image"]`. See the classifications guide (#285).

### A manifest for the batch downloads
- `resources.download_many()`, `deployments.download_resources()` and `collections.download_resources()` take `manifest=True` (or a path): the run is recorded in `<folder>/.trapper-download.jsonl`, one line per file (`pending`, `done` with the size it was written with, or `failed` with the error), appended as it goes and rewritten whole at the end. A repeated run skips a file only if the manifest says it is done, under the same name and with that size, so a file that was changed or cut is downloaded again, which `skip_existing` alone, trusting the name on disk, did not notice. Failed and pending files are retried, a file from before the manifest is trusted by its name and noted, and the manifest of another server is discarded. `DownloadReport.manifest` is its path. An entry is by resource, kind and path from the folder of the manifest, so one manifest can serve several folders, and with `on_error="raise"` the file that stopped the run is noted as failed. The error text it stores has the token of a signed link masked, a path that is where a file is downloaded (or a file that is not a manifest) is refused, a path that another resource has an entry for, in any state, is not adopted by its name, and it is for one run at a time. In `download_many()` (with or without a manifest) a folder where a file should go is a failure of that file ("is a folder"), and not a download into the folder (it is no longer counted as a file that was there already). Two resources whose names lead to the same file name (`photo-2`, and two called `photo`) each get their own file, and a manifest that was refused is not rewritten over the file at its path. With a `list` or a `tuple` the path of the manifest is checked against the files of all the resources before the first download (with a lazy iterator it is found when its resource is reached). The downloads of `classification_media` do not have it yet (#327).

### Annotations as JSONL or CSV
- New `client.classification_results.export_annotations(project_id, file, ...)` (**Trapper v2 only**) writes the classifications of a project as JSONL (one record per classification, observations nested) or CSV (one row per observation; a blank is one row with the observation empty). `include_resource=True` adds the resource (name, date, deployment); `include_predictions=True` adds what the AI models said, joined with one read of the AI classifications and not one request per row, and `ai_provider=` / `ai_run=` choose one model. The filters of `where()` (`approved=True`, ...) go through. It is streamed to a `.part` file beside it and moved into place when whole, and it reports `task="export"` to `progress_callback`. It returns an `AnnotationExport` with the path and the counts. The names are Trapper's own, not Camtrap DP's. In CSV, a text cell that starts like a formula (`=`, `+`, `-`, `@`) gets a `'` before it, so a spreadsheet does not run it; `spreadsheet_safe=False` writes it as it is (#329).
- `AIObservationAttr` (and `UserObservationAttr`, its base) no longer drop `observation_level`, `first_frame_index`, `distance` and `attr_confidence` that Trapper v2 sends: they were read for the final classification and lost for the AI and user ones. A custom attribute named `value` no longer makes an observation fail to parse (`attrs` and `attr_confidence` are not read as a `{"value": x}` wrapper). The custom attributes (`attrs`) are in the export too, as an object in JSONL and one JSON column in CSV.

### Fixes to the streamed downloads
- `classification_results.download_frames()` sent the account token to whatever URL `frames_url` held, so a hostile or redirected server could collect it. It now follows the same rule as every other request: the credentials go only to a URL with the scheme, host and port of `base_url`, and any other URL is fetched without them.
- A relative URL given to `download_to()`, `download_package()` or `download_media_file()` keeps the path prefix of a server mounted under one (`https://host/trapper`); `/api/v2/files/1/` no longer lost it.
- `download_to(authenticate=True)` accepts the address of your own server written with its default port (`https://host:443`) or in another case, like the rest of the SDK. One shared rule decides it everywhere (#338).

### Fixes to the preview and the status check
- `preview_import(update=True)` no longer crashes on an `_id` such as `²` or `١٠`: only ASCII digits are a primary key, in the preview and in `validate_deployments_csv`.
- The summary of an `ImportPreview` counts in the singular and says when the error is of the table as a whole and not of a row. With `update=True`, a deployment with no `deployment_id` still counts by its pk.
- `client.status()` returns a report, and does not raise, for the unsupported 2.0.0a2 server. Asking only for features that are not probed on a version (`uploads` on v1) no longer says the server may be down.

### Previewing an import
- `client.locations.preview_import(file, research_project)` and `client.deployments.preview_import(file, timezone, research_project, update=..., create_locations=..., ignore_dst=...)` say what each row of a CSV would do, without sending it: `create` or `update` only when the whole table is ok (Trapper imports a table in one transaction, so with one error it imports nothing), `refused` for a row with an error of its own and `blocked` for the others, with the findings of the local checks plus those from comparing with the project (a `locationID` or `deploymentID` that exists already, an `_id` that is not the project's, locations with another time zone). They return an `ImportPreview`, true when Trapper would take the table. The rules are those of Trapper's importers, read in its source and checked on a live server (#326).

### Checking the server
- `client.status()` asks the server what it is and what it offers, and answers with a `ServerStatus`: `reachable`, `version`, `flavor`, `release`, `authenticated`, `user` and the state of each feature (`available`, `forbidden`, `unavailable` or `unknown`: the lists, `uploads` and `citizen_science`). It does not raise for a server that is down, that refuses the credentials or that lacks a route; `status.available("tasks", "ai_runs")` and `status.to_dict()` read it (#328).

### Secrets, uploads and imports
- **Fix:** the DEBUG logs, the error messages and the `httpx` logger no longer carry download tokens (`?rt=`, `token`, `X-Amz-Signature`, ...): the value of sensitive parameters is masked in URLs, queries, CSV samples, error answers (JSON problems included) and HTML error snippets. The `detail` and `errors` of an error are masked too (#309, #318).
- **Fix:** a TUS upload resumes only from a URL that is on the configured server under `uploader/tus/`, so a doctored `.tusmeta.json` cannot make the SDK send the token elsewhere; the HTTP uploader of v1 records the server in its state and does not reuse chunks sent to another one (#311).
- **Fix:** a TUS upload resumes on a server mounted under a path prefix (`https://host/trapper`): the prefix is not added twice (#313).
- **Fix:** the imports of classifications, locations and deployments retry by default only when the request was never sent (`ConnectError`, `ConnectTimeout`, `PoolTimeout`); after a read timeout or a reset connection the server may have imported the chunk, and there is no idempotency key. `retry_ambiguous=True` retries those too (#315).
- **Fix:** the overlap check of `validate_deployments_csv` compares each deployment with every earlier one still running, not only with the previous row, and names them all (#317).
- **Fix:** `to_geodataframe()` reads coordinates that come as text; `split_csv_by_size()` drops a BOM; a classification import that fails without being raised (`raise_on_error=False`) no longer finishes its progress as `ok`; `export()` of the classification lists asks for `project` on v1 like the other reads; `annotate()` takes an `AIProvider`; `sequences.of_cs_project()` refuses a string or `None` instead of sending them; pagination that leaves out `next_after` or has `page: null` ends instead of looping or failing; the TUS state ignores a trailing slash of the server; the message of an error page does not carry a token (#324).

### Trapper `0fa1787` (new API): tasks, AI providers, the import and the package
- **`client.tasks`** (`GET /api/v2/tasks/`): lists and reads the background tasks, and `client.tasks.wait(task)` polls one until it ends. It takes the id, a `Task`, or the answer of an import, a package or a collection's process, and raises `err.TaskFailedError` (new) if it ended as `FAILURE`, `REVOKED` or `EXPIRED`.
- **`client.ai_providers`** (`GET /api/v2/ai-providers/`): the AI models whose results the account may record, the `ai_provider` of `ai_classifications.annotate()`.
- **`import_classifications()`** reads the new answer (`{"task_id", "message"}`, `202`, no `data` envelope) into the same shape as v1: `result.data.message` and `result.data.task_id` keep working. `trigger_collection()` documents the same change.
- **`classification_package.get_project_package()`** asks the new API with `POST` and a JSON body (the route changed), waits for the task that builds the package (`wait`, `timeout` and `interval`; `wait=False` gives the `task_id`) and answers in the same form as v1, so `download_package()` and `download_project_package()` work on both. `keywords`, `licenses` and `private_species` are real lists there. `get_released` is gone on the new API: new `list_packages()` (`is_released`, `is_mine`) and `get_package()`, with the new `DataPackage` schema.
- `TRAPPER_API_IMPROVEMENTS.md`: #9, #46 and #66 are solved on the new API, #57 by the source, #86 is partly still.

### Evaluating a model
- `trapper_client.evaluation`: `evaluate_ai(client, project, ai_provider=...)` scores an AI model against the approved results (confusion matrix, precision, recall and f1 by species, confidence sweep). New API only. The criteria are in `guide/evaluation.md`.

### Queries
- `query.union(other, ...)`: the rows of several queries over one endpoint, each once (an "or"). `where()` and `order_by()` are not available on the result.

### Species check before annotating
- `check_species=True` on `annotate()`, `annotate_many()`, `give_feedback()`, `give_feedback_many()`, `set_group_annotations()` and `ai_classifications.annotate()`: a species that the project's classificator does not list raises `ValueError` before anything is written. Off by default; it keeps the project's species for 5 minutes.
- Local check of a CSV of locations or deployments (`trapper_client.validation`, `check_table=` on the imports) and one progress interface (`trapper_client.progress`).

### Tags and keywords by name (new API, Trapper `5c5396bd`)
- The `tags` of a deployment travel as `tags` when it is created or changed (Trapper dropped `tag_names`).
- On the new API the `tags` filter of resources and deployments and the `keywords` filter of research projects take **names**, not primary keys: a number raises `err.UnknownFilterWarning`, and a tag name with a comma is no longer split. `keyword` and `keyword_names` are sent as `keywords`.

### Whole lists read by `after` (new API, Trapper `f2f6b02a`)
- `where()`, `get_all()` and `export()` read a list ordered by `id` with `after=<id>` instead of page numbers: rows added or deleted during the read neither repeat nor skip others, and `get_all().pagination.count` is the number of rows read, not the server's cached total. Lists without it (citizen science, AI runs) and earlier servers are read by pages, as before.

### Annotations, AI provenance and downloads (new API, Trapper `9e63c165`)
- **Annotations:** the custom attributes of `Observation.attributes` travel nested in `attrs`, and `source_row_id` is now `derived_from`, as Trapper names them. Trapper refuses unknown attributes, and group annotations the classificator does not enable.
- A value Trapper saves but flags (a species off the classificator) is emitted as `err.AnnotationValueWarning`.
- Classifications and observations read where they come from (`source_classification`, `ai_classifications`, `approved_by`/`approved_at`, `confirms_source`, `derived_from`, `ai_run`, `ai_provider`, `predictions`), `frames_url` and `resource.url_original`.
- New `client.ai_runs` (list, find, `snapshot()`), `classification_results.predictions()` and `.download_frames()`.
- `resources.download()` and `download_many()` use the API credentials on the new API: a token is enough, no web session.

### Sequences of a citizen-science project (new API)
- `sequences.of_cs_project(slug, sequences, classifications=None, **filters)` covers `GET /api/v2/cs/projects/{slug}/sequences/`, where Trapper moved them, and returns `CSSequence` rows (#261).

### Favourites and new-species requests (new API)
- `classification_results.mark_favorite()` and `.request_new_species()` cover the routes that Trapper moved out of its dissolved `classify` group (`classifications/{id}/mark-as-favorite/` and `.../request-new-species/`). The limits of the text (50 and 500 characters) are checked before any request (#260).
- New `err.TooManyRequestsError` for HTTP 429 (a rate limit: new-species requests, logins, volunteers' writes); it is an `APIError`, as the generic error it replaces.

### Parallel downloads
- `resources.download_many()`, `deployments.download_resources()` and `collections.download_resources()` take `max_workers` (default `1`, as before) to download several files at once. Names and `skip_existing` are decided in the calling thread, `progress_callback` is called from it too, and `on_error="raise"` stops starting new files (#258).
- An expired web session is renewed once, not once per thread: the web login is guarded by a lock on the client.
- If the login that renews an expired session is refused (Trapper rate-limits logins with `429`), it is not asked again for ten seconds: the files report that error instead of each one hitting the login form.

### Embedded resource models
- `ClassificationResource`, `ResourceAI` and `ResourceUser` share the new base `EmbeddedResource` (#253).

### Type hints for who installs the SDK
- Added `py.typed` (PEP 561), so mypy and pyright read the annotations of the installed package (#252).

### Expired web session
- **Fix:** downloads, forms and imports log in again, once, when the web session has expired, instead of failing. An
  expired session gets `404` or `403` from some views, so the SDK checks the session before retrying (#251).

### One base for the errors of the uploaders
- `HTTPUploaderError` and `TusUploaderError` inherit from the new `err.UploaderError` (an `APIError`), and
  `get_uploader()` is typed with `UploaderProtocol`.
- **Changed:** the v1 uploader raises `HTTPUploaderError` when the server cannot be reached, not an `httpx` error (#250).

### Release workflow
- The version and the ref names reach the shell through `env`, and a version that is not well formed (such as
  `0.2.0`, `0.2.0rc1` or `0.2.0.dev0`) stops the release (#247).

### Offsets of the v2 upload
- **Fix:** an upload is no longer reported as complete when the server says it holds more bytes than the file has. A
  saved upload that does not fit the file (offset or `Upload-Length`) starts again, and an answer to a chunk that does
  not advance, or advances more than what was sent, raises `TusUploaderError` instead of looping or skipping (#246).

### Documentation: diagrams
- The architecture page now also shows the web session, which method to use and the errors and warnings.

### Defaults of two schemas
- `static_attrs` and `classification_projects` use `default_factory` (#233).

### Observation schemas
- One validator for the empty cells instead of six copies (#232).

### Splitting large CSV files
- `split_csv_by_size()` reads the file row by row instead of loading it, and removes its temporary files if it
  fails (#231).

### `CollectionStatus` in `enums.__all__`
- **Fix:** `from trapper_client.enums import *` exports it (#230).

### Names of thumbnails and previews
- **Fix:** `IMG_1.jpg` is saved as `IMG_1-thumbnail.jpg`, not `IMG_1.jpg-thumbnail.jpg`. Files saved with the old name
  are downloaded again (#229).

### Resuming a v2 upload of a file that changed
- **Fix:** the state compares the modification time in nanoseconds. An upload left half done by an earlier version
  starts again (#228).

### Booleans as primary keys
- **Fix:** `ClassificationProjectCreate` and `ClassificationProjectMember` refuse `True` and `False`, which were read
  as `1` and `0` (#227).

### Errors of the v2 uploader
- **Changed:** network errors and server errors left after the retries, and answers without `Upload-Offset`, raise
  `TusUploaderError` (not `httpx.TransportError` or `KeyError`). Code that caught the former must change (#226).

### Repeated conflicts in the v2 upload
- **Fix:** after five `409` answers in a row the upload raises `TusUploaderError` instead of looping (#225).

### `where_by_location()` read more than once
- **Fix (v2):** the `deployments` filter was lost from the second reading on, returning rows not asked for (#224).

### CSV of the aggregated results
- Its export uses `to_csv_row()` like the other exports (#216).

### Typing of the location import
- Narrowed the type of `csv_file` (#215).

### Errors of the v1 uploader
- **Changed:** a request the server refuses raises `HTTPUploaderError` (with `status`), not `httpx.HTTPStatusError`.
  Code that caught the latter must catch the former (#214).

### Tidy-up in `find_ondemand()`
- Removed a check that could never act (#213).

### `download_resources()` and paging
- **Fix:** a `page` or `page_size` among the filters is ignored instead of raising `TypeError` (#212).

### Documentation of `find_project()`
- `find_project(validate=False)` returns the model built without validation, not a `dict` (#211).

### Resuming an upload with incomplete data
- **Fix:** an incomplete `.uploadmeta.json` is built again instead of raising `KeyError` (#210).

### `find_many()`: tests and order
- End-to-end tests of `find_many()`, and the docs say that a `set` of keys has no order (#206).

### What `find_many()` accepts
- **Fix:** `page`, `page_size`, `overwrite_endpoint` and `overwrite_schema` are refused with a clear `TypeError`:
  they are not filters, and `page_size` gave an obscure error (#205).

### `users.find_many()` on v1
- **Fix:** it refuses extra filters, which v1 ignores: it returned users that did not meet them (#204).

### Small improvements from a code review
- **Fix (v2):** `sort_by` is translated in `where()`, `get()` and the rest, not only by `order_by()`:
  `sort_by="date_created"` answered `400` (#198).
- The rows of the new API get their `pk` in one walk, not two (#199).
- The guide says that a query over a whole file downloads it again on each method (#200).
- Removed an unused argument (#201) and the unused test dependencies `responses` and `pytest-mock` (#202).

### Resources of a project's collection on v2
- **Fix:** `where_collection_resources()`, `get_collection_resources()`, `get_all_collection_resources()` and
  `get_collection_resources_around()` answered `404` on v2, whose route is gone. They now read the classifications of
  the collection (#195). `where_collection_resources()` also takes `filter_fn`.

### Fixes from a code review
- `filter_fn` is applied on the client by `where_project_media()`, `where_collection_media()` and
  `where_project_results()`: v2 answered `400`, and v1 returned a collection's media unfiltered (#186).
- `download_media_file()` without `file` names the temporary file after the type of the media, not `.csv` (#187).
- `DownloadedFiles.archive` gives the ZIP made with `compress=True` (#188).
- `find()` takes an object as `pk` with an `overwrite_schema` that is not a class (#189).
- The CSV exports of media, results and AI results on v2 use `to_csv_row()` like the other exports (#190).
- `get_all_pages()` no longer fails when a key that was `null` is a list on a later page (#192).
- The docstring of `get_project_package()` says what `validate=False` gives (#193).
- `where_collection_resources()` accepts the numeric `sequence` of Trapper v1 (#194).

### `find_many()`
- **New:** several items by `pk` with one request for each 100 (#183).

### Ordering, `pluck()`, `when()` and create-or-update
- **New:** `order_by()`, `latest()` and `oldest()` on the components and queries (#174, #175, #176); `pluck()` (#177)
  and `when()` (#178).
- **New (v2):** `first_or_create()` and `update_or_create()` on locations and deployments (#179, #180).
- **Fix:** `sort_by` and `reverse` no longer warn as ignored on Trapper v1, which applies them.

### `count()`, `take()` and `chunk()`
- **New:** on the components and on the query of `where()` (#170, #171, #172).

### Chained `where()`
- **New:** the query of `where()` has `where()` too: the filters add up. A filter given again with another value is a
  `ValueError`.

### `first()`, `exists()` and `sole()`
- **New:** the query of `where()` has them too: `client.locations.where(research_project=1).first()`.
- **New:** `find()` takes `raise_if_missing`, as `first()` does: with `False` it returns `None` when there is no such
  item.
- **New:** `sole()` gives the only item that matches; it raises `NotFoundError` if there is none and the new
  `err.MultipleResultsError` if there are several.
- **New:** `exists()` says whether `where()` with the same filters gives any item.
- **New:** every component has `first()`: the first item of `where()` with the same filters. It raises
  `NotFoundError` when there is none, or returns `None` with `raise_if_missing=False`.

### Writes of locations and deployments on the new API
Follows Trapper's branch `refactor/api-ninja` at `899aaecd`.
- **New (v2):** `locations.create()`, `update()`, `delete()`; `deployments.create()`, `update()`, `delete()`,
  `shift_timestamps()`.
- **Changed:** on v2 `import_locations()` and `import_deployments()` post to `api/v2/…/import/` with the token, not
  to the Django admin. A refused table raises `BadRequestError`. They need an image with these routes: older ones
  answer `404`.

### Pending work after the review rounds (issue #152)
- **Changed:** `Sequence.created_at`, `created_at`/`updated_at` of user and AI classifications and the `date_recorded`
  of their resources are `datetime`, not text.
- **Changed:** `Resource.species` gives `Species` objects on the new API, not `dict` (v1 still gives names).
- **Changed:** the validated CSV exports of deployments and locations use Trapper's column names, so they can be
  imported again.
- The resource of a classification validates with only its `pk`.
- `deployments.wait_for_update()` makes at most 5 requests per poll.
- `research_projects.collections`: `pk` lists and `status` in any case work on v1; more than one `owners` on v1 is a
  `ValueError`.
- `cli.py trapper up` warns when it reuses the data of another image.

### Added
- Annotate, approve and give feedback on classifications on the new API (issue #155): `classification_results.annotate()`,
  `annotate_many()`, `approve()`, `give_feedback()`, `give_feedback_many()`, `set_group_annotations()`,
  `delete_annotations()`, `delete_user_annotation()` and `ai_classifications.annotate()`, with the `Observation` model
  and `SkippedAnnotationsWarning` when Trapper leaves resources of a set alone. Not available on v1.
- `client.close()` and `with TrapperClient(...) as client:` close the two HTTP connections of the client.
- Every `*_pk` parameter, and the `pk` of `find()`, also takes the SDK object it stands for (issue #75):
  `client.classification_results.get_project_results(project)` with a `ClassificationProject`. The signatures say
  which (`project_pk: int | ClassificationProject`); an object of another type is a `TypeError` before any request.
  `trapper_client._pk.as_pk()`/`takes_pk()`.
- **The new API of Trapper 2** (`/api/v2/...`, branch `refactor-api-ninja`; issue #129, phase 1 of #99):
  `trapper_version="ninja"`, or auto-detected on a v2 server that serves `GET api/v2/probe/auth/`; `server_version`
  stays `"v2"` and the new `client.api_flavor` is `"legacy"` or `"ninja"`. The read lists use the new routes
  (locations, deployments, resources, collections, research and classification projects and their collections,
  classificators, final/user/AI classifications, classifications map, sequences, species, users), ordered by `pk`
  unless `sort_by` is given; the other routes still go through the old ones, which Trapper serves too. A component
  declares a route of the new API with `versioned(old, ninja=new)`; `ninja_broken_filters` lists the filters that fail
  there. With `trapper_version="auto"` the first call of a list now learns which API to use (one or two requests,
  cached): pass `trapper_version` to skip them.
- `classification_package.download_package()` and `download_project_package()` (issue #111): save the Camtrap DP
  zip (streamed, retried, `.part` file), instead of calling `make_request` on the URL.
- `ClassificationResultsComponent` (issue #100): the class of `client.classification_results`, under a name that says what it reads. It is
  the same class as `ClassificationsComponent`, which stays.
- `uv run python cli.py trapper up|down|destroy|status|logs|env` (issue #101): deploys a Trapper v1 and a Trapper v2 with Docker Compose (the files are
  in `dev/trapper/`), always with the same accounts (`sdktest`, `rp_staff`, `rp_user`, `ana`, `luis`, `plainuser`, with tokens) and the
  research project `SDKT`. `--branch` is the tag of the image of Trapper (`latest`, `development`, `refactor-api-ninja`...), also
  `--v1-branch` and `--v2-branch`; `--port-offset N` makes another instance next to the others; `env` prints the `WILDINTEL_*` variables
  of the e2e tests. Without Trapper AI and the citizen science frontend. The test data (locations, deployments, images and
  classifications) is not deployed yet.
- The batch downloads of `classification_media` (issue #95) return a `DownloadedFiles`: still the list of the downloaded paths,
  with `.failed` (`{media id: message}`), `.skipped` and `.ok`, and the failures are logged. They used to be swallowed: with the
  default `private_human` two private files were left out and nothing said so. New `on_error="raise"` and `skip_existing=True`
  (both default to the old behaviour). The Pydantic serializer warnings of every download are gone.
- `UnknownFilterWarning` for `client.classification_results` and `client.classification_media` (issue #85): they name a filter
  that the server version ignores (`user`, `feedback`, `confidence` and `ai_provider` are not filters of these lists) and
  `private_species`, which makes Trapper answer `500`; and `approved=True` works on Trapper v1, where the filter is called
  `status`, so one name serves both versions.
- **Trapper v2 support** (issue #1). `TrapperClient(trapper_version="auto" | "v1" | "v2")`: with
  `"auto"` (default) the version is detected once, on first use, from
  the public `GET api/cs/version/` (major number of the release), falling back to probing
  `GET storage/api/upload-auth/` (404 → v1; 200/401/403 → v2). Read it with `client.server_version`
  and the exact release with `client.server_release`.
- `client.upload_auth()` (v2): checks that the token may upload packages before sending data.
- `TusUploader` (`trapper_client.components.tus_uploader`): resumable uploads through tusd (tus 1.0),
  the v2 replacement for the v1 chunked uploader. `client.get_uploader()` returns the right uploader
  for the server's version.
- Components that Trapper v2 removed — `maps`, `locations_geojson`, `collections.*_ondemand` —
  raise `UnsupportedVersionError` on a v2 server instead of failing with a bare 404.
- `locations.import_locations()` and `deployments.import_deployments()` work on v2 too, through the
  import actions of its Django admin (`admin/geomap/<location|deployment>/import-*/`). Same signature;
  they need a staff account with the add permission, and v2 processes the import asynchronously (a
  `True` result means the table was validated and queued, not that every row is already in the
  database). Failures report the server's message and the per-row validation errors. A redirect to
  the login page is no longer taken as success.
- `deployments.geojson()` (Trapper v2): deployments as a GeoJSON `FeatureCollection`, filtered by
  `classification_project`, `observation_type`, `species` and date range. It is the v2 replacement for
  `maps` / `locations_geojson`.
- Schemas of classification projects, classification results, the classifications map, classificators
  and user classifications now parse Trapper v2 payloads (`null` UI links and profiles, no
  `status`/`status_ai`/`classification`, attributes wrapped as `{"value": ...}`); v1 payloads still
  parse. They raised `ValidationError` on v2 before.
- `classification_results.import_classifications(overwrite_attrs=True)` raises `UnsupportedVersionError`
  on v2, whose import endpoint no longer reads the option (it used to be dropped silently). The rest
  of the import is the same REST endpoint in both versions.
- A classification import whose table fails validation makes Trapper answer a bare HTTP 500 (it cannot serialize
  its validation report; v1 and v2 alike). The `APIError` now says so and lists what to check.
- `import_classifications(check_table=True)` checks the table locally before sending it (`_id` and
  `classificationMethod` columns present, `sex` only `female`/`male`) and raises a `ValueError` naming
  the problem, instead of letting Trapper answer with a bare 500. `check_table=False` skips it.
- `client.project_deployments` (Trapper v2): the deployments of a classification project
  (`api/deployments/<slug>/`) — list, `locations`, `find`, `update` (PATCH), `delete`,
  `update_timestamps`, AI `progress`, and the depth-calibration / distance-estimation requests.
- `locations.wait_for_import(ids)` / `deployments.wait_for_import(ids)`: wait until an imported
  table is visible through the API. Trapper v2 imports asynchronously and neither version has an API to
  query the import task, so it polls for the rows themselves.
- `deployments.by_collection_with_counts()`: the deployments with at least one resource in a
  collection, each with how many resources it has there.
- **Documentation in English and Spanish** (`mkdocs-static-i18n`, suffix structure: `page.md` is
  English, `page.es.md` Spanish; the API reference stays English-only). Every guide now states which
  Trapper versions it supports, `deployments.geojson()` is documented in the deployments guide, and
  the home page says the SDK covers Trapper v1 and v2.
- Form errors now name the invalid field (`name: ... already exists`) instead of the generic banner, for every form-based write.
- The routes of the new API for `locations.export()` and `deployments.export()` (a CSV file the SDK reads in one request, with `file_type=csv` as the default is a gzip), `deployments.geojson()` and the resources of a collection (`where_by_collection()`, `get_by_collection()`, `get_all_by_collection()` and `find_by_collection()` use the `collections` filter of the list there).
- `import_classifications(check_table=True)` (new API of Trapper 2) refuses a `scientificName` that the classificator of the project does not offer, which the server does not check (it only knows the species table).
- The filters that only the intermediate DRF v2 had, and the warnings about what it ignored or answered `500` to, are gone (`known_filters["v2"]`, the `500` of `approved` in the AI table and of `classified` in the trap rates); `classification_results_agg` reads the trap rates of the new API (`classifications/export/trap-rates/`, a CSV; it has no GeoJSON).
- **Trapper v1 and v2 (the new API) are the two supported versions.** The 2.0.0a2 image (DRF), an intermediate version that was never released, is not supported: `trapper_version="auto"` raises `UnsupportedVersionError` on it, `"v2"` is the new API (as `"ninja"`), and `"drf"` reads the old one for the development tools only (to be removed). `client.upload_auth()` uses the route of the new API there.
- The new API of Trapper 2 of 3 Dec 2026 names the primary key `id` (not `pk`), and several filters and fields otherwise (`is_mine`, `is_classified`, `is_approved`, `has_bboxes`, `resource_type`, `ignore_dst`, `is_blurred`, `created_at`, `keyword_names`, ...): the SDK still gives `pk` (also in the nested objects) and the fields of its models, and sends the filters of v1 and v2 (`owner`, `pk`, `approved`, `ftype`...) with the new names; the project roles come as one `role` per user, also read as `roles`.
- `classification_package.get_project_package()` and `download_project_package()` use `classification-projects/<pk>/packages/` on the new API of Trapper 2.
- `ai_classifications.export()` on the new API reads `ai-classifications/export/observations/` (a CSV in one request): `camtrapdp=False` is its `format=trapper`, `raw=True` saves it as Trapper sends it, and `approved` works there (it warned that v2 answers `500`).
- Results of a project on the new API: `camtrapdp=False` is its `format=trapper` (the one `import_classifications()` reads, with `_id`), `export_project_results(raw=True)` saves the CSV as Trapper sends it, and `import_classifications(overwrite=True)` (new API only) replaces the results the file has new versions of.
- `Classification`, `UserClassification` and `AIClassification` (new API of Trapper 2): `owner` as the pk with `owner_name`, `project` with `project_name`, `final_classification`, `ai_provider_name` and `ai_run`; an observation gives its species as `species` (the latin name, as before) and `species_ref` (the object), with `count` as text and the rest (`sex`, `age`, `bbox`, `confidence`, ...) as fields.
- `classification_results.get_project_results()`, `where_project_results()` and `export_project_results()` (new API of Trapper 2) read `classifications/export/observations/`, a CSV in one request; `observationID` is an `int` or, for a media with no classification, `"final-<pk>"`.
- `classification_media` (new API of Trapper 2): the media table of a project is `classifications/export/media/` there, a CSV file read in one request; `get_project_media()`, `where_project_media()`, `export_project_media()`, `get_project_media_by_id()`, the collection variants and the two `download_*_media_files()` work on it (the collection is the storage collection's pk there, and `private_species` is applied).
- `collections.trigger_collection()` and `upload_auth()` use the routes of the new API (`api/v2/collections/process/` and `api/v2/collections/upload-auth/`), so a package can be uploaded and processed there.
- `collections.where_map()`, `get_map()`, `where_append()`, `get_append()` and their `get_all_*` raise `UnsupportedVersionError` on the new API, whose collections have only the list (`where(owner=True)` for the ones the user owns or manages).
- `Collection` (new API of Trapper 2): `resources_count`, `total_size`, `date_created`, `period_begin`, `period_end`, `research_projects`, `managers`, `is_derived` and `status_label` are typed fields.
- `Resource` (new API of Trapper 2): `deployment` and `deployment_id`, `collections`, `managers`, `status` and `status_label`, `date_uploaded`, `file_size`, `file_checksum_hash`, `humans_blurred` and `resource_type_label` are typed fields.
- `deployments.by_collection()`, `by_collection_with_counts()` and `export_by_collection()` use the `collections` filter of the new API, so only the deployments with a resource in the collection are asked for their count (the resources route they used no longer exists there).
- `deployments.export()` asks the new API for its `trapper` format, as the default one (Camtrap DP) has no `_id`, `timezone` or `ignoreDST`, and so cannot be imported back, and leaves out the deployments with no dates.
- `locations.in_area()` sends a circle to the new API as its `radius` filter (`longitude,latitude,metres`, 1 % larger), as it already sent the box as `in_bbox`; the client still decides.
- `Location.longitude` and `latitude` give the number of the row on the new API (as stored, not rounded to the five decimals of `coordinates`) when it agrees with the string; on v1 and v2 they are read from it as before.
- `Location`, `Deployment`, `Collection` and `Resource` (new API of Trapper 2): `owner` and `research_project` as the pk, with `owner_name` and `research_project_acronym` next to them (v1 and v2: the names); `managers`, `ignore_DST` and, for collections, `status_label`. `resource.species` holds the `Species` objects there.
- `ClassificationProject` and its members and collections (new API of Trapper 2): `owner`, `research_project` and `status` as the pk or code, with `owner_name`, `classificator_name`, `research_project_acronym` and `status_label` next to them; members carry `user_name`, `roles_labels` and `is_superuser`; a collection link has `collection_pk` (the API calls it `collection`). v1 and v2 read as before.
- `research_projects.where()` warns (`UnknownFilterWarning`) about a filter the server does not apply: on Trapper v1 and v2 it is ignored and every project comes back (`name`, `status` and `keyword` among them); the new API has `name`, `status` and `keyword` and answers `400` to the others, which the warning now says.
- `Classificator` (new API of Trapper 2): `species` and `tracked_species` as `Species` objects (which gain `taxon_id` and `taxon_rank`), the standard attributes as booleans, `custom_attributes`, `created_date` and `owner_name`; `owner` is an `int` there and a name on v1 and v2.
- The version detection (`trapper_version="auto"`) also tries the routes of the new API, `api/v2/cs/version/` and `api/v2/collections/upload-auth/`: the 1 Dec 2026 image of `refactor-api-ninja` serves them only there, and a client took it for v1.
- `APIError` (and so every error of the client) carries `status`, `code`, `title`, `detail` and `errors` when the server answers with an RFC 9457 problem, as the new API of Trapper 2 does; `errors_for(field)` gives the items about one field, and the message reads `400 validation_error: <detail> [query] foo: Unknown parameter.` The classification import and package and the resource, media and package downloads carry them too.
- `trapper_client.SamplingDesign`, `SensorMethod`, `AnimalTypes` and `BaitUse`, `ResearchProjectRoleType`: enumerations of fixed Trapper choices; they accept a member, its number or its label.
- `classification_projects.create()`, `.add_collections()` and `.remove_collection()` (Trapper v1):
  create a classification project, link storage collections to it and unlink them, through the
  classic web forms (the REST API is read-only for them). `create()` takes a
  `ClassificationProjectCreate` model. A project can only use the collections of its research
  project; unlinking deletes the classifications made on that collection in the project.
- Enumeration labels are now matched in any case.
- `ClassificationProjectCreate(members=[ClassificationProjectMember(user, role)])` (Trapper v1): the
  users that join a classification project when it is created, with their role
  (`ClassificationProjectRoleType`: admin, expert, collaborator, error proof or citizen).
- `Location.longitude` and `Location.latitude`: the coordinates of a location as numbers. Trapper returns them as
  one string (`"-6.44, 37.05"`, longitude first, in v1 and v2); `coordinates` keeps it as it comes. They are
  `None` when the string is missing, cannot be read or is out of range.
- `deployments.wait_for_update({deployment_id: {field: value}})` (issue #47): waits until an update import
  (`import_deployments(update=True)`) has been applied. The import returns `True` when the table is queued and
  `wait_for_import()` cannot tell an update, because the IDs exist already. The guide now describes the round trip
  export (`raw=True`), edit, import with `update=True`, checked on v1 and v2.
- `client.deployments.in_area(bbox=..., center=..., radius=..., **filters)` (issue #51): the deployments whose
  location is inside a bounding box or a circle. A deployment has no coordinates of its own, so it finds the
  locations in the area (`locations.in_area()`) and asks for their deployments in batches of location pks.
- `client.resources.download(pk, file, kind="original" | "preview" | "thumbnail")` (issue #56): saves the file of a
  resource. The API token cannot fetch it (the web view answers `404`), so it logs in with `user_name` and
  `user_password`, streams to a `.part` file, and retries network failures and `502`/`503`/`504` with tenacity.
- `deployments.download_resources(deployment_pk, directory, ...)` and `collections.download_resources(collection_pk,
  directory, ...)` (issue #69): download the files of a deployment or a collection into a folder, one `download()` per
  resource, with the filters of the resource list and a `filter_fn` to choose which ones, `skip_existing` so a run can
  be repeated, a failure that does not stop the rest, a progress callback and a `DownloadReport`. Both use
  `resources.download_many()`, which takes any list of resources.
- Creating a collection from a package is described and tested (issue #67): upload a YAML and a ZIP with the uploader,
  `collections.trigger_collection()`, and wait for the collection to appear. The guide has the YAML format, what the
  package needs and the gotchas (v1 needs Trapper's nginx for the uploader, and on v2 the first trigger can answer
  `NotFoundError` until the files are in place). An e2e runs the whole path on v1 and v2.
- Resource list filters (issue #58): `pk`, `locations_map`, `collections`, `deployments`, `tags` and `species` take a list
  or a comma-separated string and are sent the way Trapper reads each one (`deployments="1,2"` used to be ignored
  and return every resource, `collections="2,3"` was a `400`). `UnknownFilterWarning` also on the resource list
  (`locations_map` only on v1), and it names `deployment__isnull`, which Trapper answers with a `500`.
- Collection list filters (issue #63): `pk`, `owners`, `research_projects` and `locations_map` take a list or a
  comma-separated string and are sent the way Trapper reads each one (`pk=[2, 1]` kept one pk). New `CollectionStatus`
  enumeration: `status` is resolved in any case and refused with a `ValueError` if it is none of `Private`, `OnDemand`,
  `Public`, `Archived`, since Trapper answers a wrong one with an empty result. `UnknownFilterWarning` on the
  collection list too (`locations_map` only on v1).
- `client.locations.in_area(bbox=..., center=..., radius=..., **filters)` (issue #34): the locations inside a
  bounding box or a circle (radius in metres). Trapper v1's list ignores `in_bbox` and `radius` silently and
  v2's ignores `radius`, so the SDK filters on the client; on v2 a box is also sent as `in_bbox` (issue #40) so
  that fewer pages are read, and on v1 it reads every page that matches the other filters.
- `UnknownFilterWarning` (issue #37): the locations list ignores a filter it does not know without an error, so
  passing one (a typo, `radius`, `ordering`, or `country` on v2) now warns and names it. The filters are those
  each Trapper version applies, checked live; the request is still sent.
- `UnknownFilterWarning` also on the deployments list (issue #45), with the filters each Trapper version applies
  (`in_bbox` only on v2). `colls` and the like are named instead of silently returning every deployment.
- `export(file=..., raw=True)` (issue #36): saves the CSV exactly as Trapper sends it, with its own header,
  column order and values, instead of the SDK's column names sorted alphabetically. `False` by default, so
  nothing changes; it needs `file`.

### Changed
- Internal: the web session, the reading of Django's error pages and of CSV payloads, and the form helpers of the
  components are in their own modules; the methods of the client are the same.
- `base_url` is required (**breaking**): there was a default address, and a client made without one sent the
  credentials to it.
- Installing the SDK no longer installs `mkdocstrings` (with `mkdocs` and the rest it brings): it is in the `docs`
  extra. The package no longer ships the development CLI nor its `cli` command, which failed without `typer`; in a
  checkout of the repository it is `uv run python cli.py`.
- `trapper_version="drf"` is gone: the intermediate Trapper 2 (`2.0.0a2`, DRF) was never released and is not
  supported. `auto` still refuses it with an `UnsupportedVersionError` that says so.
- The test instances (`uv run python cli.py trapper`): `v2` is the new API (image `refactor-api-ninja`, ports 8200/8280/8288) and
  `ninja` is another name of `v2`; the `2.0.0a2` image is not deployed any more. Both datasets are seeded on that image
  directly (checked on a fresh instance: 18 locations, 21 deployments, 666 resources, 3 classification projects, and a
  second run adds nothing), with the SDK on the new API instead of a client for the old routes.
- The Google style in every docstring of `src/` (`pydocstyle`, `convention = "google"`), with `Returns:` and `Raises:`
  on the public functions that had none. No code changed.
- `client.project_deployments` is gone, with its schemas and guide: it read `api/deployments/<slug>/` of the intermediate
  Trapper 2 (DRF, `2.0.0a2`), which was never released and is not supported; the new API has no such route.
- The docstring of `ClassificationsComponent` (issue #97) no longer says AI classifications: it says what the component returns
  (the final classifications, in three shapes) and lists the filters that apply.
- The classification media guide and docstring say that `collection` is the pk of the link between the project and the collection, not
  the collection's (issue #93). It is not translated, because `wildintel-zooniverse` passes the link's pk to `where_project_media()`:
  use `where_collection_media()` to give the collection's.
- An empty results table or media table (`400 "Empty queryset or you have no permission..."`) is an empty result in
  `classification_results` and `classification_media` (issue #91): `get_*` has `count` 0, `where_*` iterates nothing,
  `export_*` gives `[]` or an empty file and the downloads give `[]`, as the classification list does. It used to be a
  `BadRequestError`. A missing permission is the same `400`, so it looks empty too; any other `400` is still an error.
- `classification_results.get()`, `get_all()`, `where()` and `all()` raise a `ValueError` when `deployment` or `collection` is given
  without `project` (issue #89): Trapper answers `400 "Select a valid choice"`, which reads as if the deployment did not exist.
- The classifications guide (issue #83) says that a classification is a set of observations, how several things in one image
  are handled (several observations sharing the `_id`), that `observationID` is only a row number, how boxes are stored in
  v1 (a list) and v2 (one box), and what happens when several users classify one image (checked with three users).
- The classifications guide (issue #81) says what `classification_results` represents (the final classification of each
  resource and its three views: list, results table and import), corrects the filter table (`user`, `feedback`,
  `confidence` and `ai_provider` are ignored; `approved` is v2 only and v1 uses `status`; `deployment` and `collection`
  need `project`) and explains that editing goes through the export with `camtrapdp=False` and the import.
- The classification media guide (issue #76) says what the component represents (the media table of a
  classification project: its eleven columns, how it arrives, public and private files) and describes the
  `private_*` parameters as they work: `True` hides the files of humans and vehicles, and Trapper reads only the
  exact text `True`.
- The classification media guide (issue #79) has an example of treating humans and vehicles as private or public,
  and says that `private_species` answers `500` with any value (checked on v1 and v2).
- **`Resource.date_recorded` is a `datetime`** (issue #60), like the dates of a deployment: timezone-aware, `None` when
  empty, the original text when it cannot be read. Code that used it as a string has to format it. The reader moved to
  `schemas/base.py` (`read_datetime`) and both schemas use it.
- **`deployment__isnull` is no longer documented as a resource filter** (issue #58): Trapper answers `500` to it on v1
  and v2. The SDK warns when it is passed.
- **The dates of a deployment are `datetime`** (issue #49): `Deployment.start_date`/`end_date` and
  `DeploymentExport.start_date`/`end_date` were text, and the JSON and the CSV spell them differently
  (`+01:00` and `+0100`). Both are timezone-aware `datetime` now; one that cannot be read stays as text and an
  empty one is `None`. Code that used them as strings has to format them, and `export(file=...)` writes them
  as ISO text with the colon.
- **The schemas the API returns are named after the resource.** The `Record` suffix is gone:
  `SpeciesRecord` is now `Species`, `ClassificatorRecord` is `Classificator`, `ClassificationRecord`
  is `Classification`, and likewise `User`, `Sequence`, `Map`, `UserClassification`,
  `AIClassification`, `ClassificationMap`, `ClassificationAgg` and `Media`.
  `ClassificationResourceRecord` is now `ClassifiedResource`, because `ClassificationResource` was
  already taken by the resource embedded in a classification. The old names still import (from the
  package, from `trapper_client.schemas` and from their module), are the same classes and raise a
  `DeprecationWarning`; they will be removed in a future release. The export row schemas
  (`ClassificationRecordExport`, ...) keep their names.

### Fixed
- `users.find()` on the new API put the object it was given into the URL instead of its pk
  (`users/User(pk=7, username='ana', ...)/profile/`): the pk is normalized before the branch, as everywhere else,
  so `find(7)`, `find("7")` and `find(user)` all read `users/7/profile/`.
- `classification_projects.remove_collection()` threw away the answer of the unlink web action: a refusal
  (`403`, `500`) was reported as "Trapper did not unlink it, the account may not be allowed to edit the project".
  A status of `400` or more now raises the mapped error with the status and the page's reason.
- `TusUploader` (Trapper v2) could send an upload, and the token, to another host if the `Location` of the server
  had a path that reads as a URL (`//http://other/...`, `/http:other`): the path is now appended to `base_url`.
- The credentials are only sent to the server of `base_url`: an absolute URL to another host, scheme or port (given to
  `make_request()`, `get()`, `post_multipart()`...) got the token too.
- A paginated answer without `pagination.page` made the lazy queries ask for page 0 over and over.
- A server error while detecting the version was read as Trapper v1, or as the unsupported `2.0.0a2`; it raises
  `APIError`, naming the route that failed.
- CSV answers with a byte order mark kept it in the name of the first column.
- The CSV files the SDK writes keep the order of the columns of the rows; they were sorted alphabetically.
- Rows of a table with a Union schema are validated much faster (the `TypeAdapter` is built once).
- Edge cases: `project=None` counts as no project, `"²"` is not a pk, a report of errors holding `};` and form
  attributes in any order are read, two bytes are not enough to take an answer for bzip2, and a forced
  `session_login()` sent back to the form fails. The log of each row is gone and request bodies are logged by key.
- **Behaviour change:** with `raise_on_error=False`, `get()`, `get_one()`, `get_all_pages()`, `export()` and
  `export_all()` return `None` for an error answer. They gave its body as a result or as a row of a CSV file, or failed
  with an unrelated exception; `make_request()` still gives the response.
- Reading every page follows the last page count the server gave, and reads on after a full page when `page_size` is over
  Trapper's maximum of 500: rows were left out. A `{placeholder}` of an endpoint without a value is a `ValueError`.
- A redirect is only a refused form when it goes to a login page (not just any URL with "login", as a project slug);
  error messages in nested HTML blocks are read whole; a ZIP or bzip2 labelled `text/csv` is decompressed; the `pk` of
  an `api/v2/` route is there before the version is detected.
- **Behaviour change:** a collection that is not in the classification project is a `NotFoundError` (its pk was taken
  as the pk of a link, maybe of another collection); `where_by_collection()` refuses another `collections`, and
  `deployments` narrows a location instead of replacing it (Trapper v2).
- HTTP uploader: it needs `user_name`/`user_password` and says so, a chunk is not retried after a 4xx (the HTTP error
  is raised, not a `RetryError`), and an unreadable `.uploadmeta.json` is computed again.
- Downloads: a path ending in `/` is a directory, relative URLs work, an empty answer of a missing proxy is not saved,
  the ZIP also has the files skipped as already there, and `.zip` is not added twice. `download_project_package()`
  takes the retry settings; an unvalidated package response can be downloaded.
- `raw=True` saves the media CSV on the new API; raw exports there ignore `page_size` (the server answered 400);
  `page`/`page_size` under 1 are a `ValueError`; `find()` checks the object against `overwrite_schema`;
  `add_collections()` and `import_classifications()` take the objects.
- `import_locations()` can import a GPX file (`file=None, gpx_file=...`): it always sent the CSV too, which Trapper
  refuses.
- HTTP uploader: an upload is not resumed once the file changed (a `.uploadmeta.json` of before starts again), it has a
  timeout, takes a `str` path, counts the bytes of a retried chunk once, and on v2 raises `UnsupportedVersionError`.
- Refused before the request: `find_map()`/`find_append()`/`find_ondemand()` on v2, an endpoint with a `{placeholder}`
  left, `download_resources(deployment=...)`, a NaN radius. `deployments.in_area()` asks nothing until iterated.
- **Behaviour change:** `ResearchProject.date_created`/`status_date` and `Resource.date_uploaded` are `datetime`
  (they stayed as text).
- Schemas: a `null` list is an empty list; a wrapped `count`, an unreadable `confidence` and a species `"None"` of
  Trapper v2 are read right in user classifications. `TrapperClient.where()` takes `unique_by`.
- `export_all()` ignores a `page` in the query, like `get_all_pages()`: it started the file at that page.
- The `Dockerfile` builds again: the build needs `README.md` and `LICENSE`, which it did not copy.
- `export_all()` (the `raw=True` export of a paginated list) stopped at the cached number of pages of v1 and wrote
  a file with rows missing; it reads the pages like `get_all_pages()`.
- `upload()` of both uploaders works where an event loop is already running (Jupyter).
- One `HTTPUploader` can send several files at once: the resume state is no longer shared by the instance.
- On the new API, `classification_results.where_project_results()`, `classification_media.where_project_media()` and
  `where_collection_media()` returned a plain `list_iterator` that had already made its request; they return a lazy
  `APIQuery` now (`LazyRows`: nothing is read until it is iterated, it works in a `with` block and `close()` stops it).
- `client.users.find(pk)` answered `404` on the new API, which has no `users/<pk>/`: it reads the public profile
  (`users/<pk>/profile/`), which has no `email` and adds `institution`, `about_me` and `classification_projects`.
- `import_classifications(check_table=True)` skipped the check of the species without a word when the classificator
  could not be read; it logs a warning that says so.
- The resource and species lists repeat and skip rows when paged on the old routes, like the classification list
  (issue #132): the workaround of #108 is now `TrapperComponent.unstable_order`, set on the three (pages of 500,
  repeated rows dropped, `UnstableOrderWarning`), and off on the new API, ordered by `sort_by=pk`.
- `classification_projects.*_collection_resources()` failed on Trapper v2: `classification_data.url` is `null` there
  (issue #129).
- The final classification list repeated some rows and skipped others when paged (issue #108): Trapper does not order
  it. `where()`/`all()`/`get_all()` of `classification_results` read it in pages of 500 (one request when it fits);
  a longer list drops the repeated rows and emits the new `UnstableOrderWarning`.
- `maps` and `locations_geojson` (v1, issue #125): `UnknownFilterWarning` for the filters Trapper ignores
  (`locations_geojson.get()` built its query by hand and never warned); the filter table of `locations_geojson`.
- A non-JSON error answer (Trapper's HTML `500` page) is reported as its title plus the method and URL of the request,
  instead of the whole page in the log and in the exception (issue #123).
- `research_projects.collections` (issue #121): `date_created` is a `datetime`; `UnknownFilterWarning` (the filters are
  `status`, `owner`, `owners` and `search`); the docstring example used `client.research_projects_collections`, which
  does not exist; the docs say the list is empty unless the project is approved and the user owns it or has a role.
- `users` (issue #119): `UnknownFilterWarning` for any filter (Trapper applies none and returned every user); the
  warning says "it applies no filter" for an endpoint with none.
- `species` (issue #117): `taxon_class` and `order` of v2; `UnknownFilterWarning` (`genus=Lynx` returned every
  species); the docs say the name filters are exact and case-sensitive and that v2 has the whole taxonomy (36433).
- `sequences` (issue #115): `deployment` is sent comma-separated (a list kept only one deployment); `resources`
  without the repeats of v2; `UnknownFilterWarning` for unknown filters and for `search`, which answers `500`; the
  docs say the list is not paginated and not limited to what the user can see.
- `classifications_map` (issue #113): it is the final classification list, unpaginated and with a light row (the
  docs said "resources pending classification"); the filters of the classification list (`UnknownFilterWarning`,
  `approved` sent as `status` on v1, `ValueError` for `deployment`/`collection` without `project`).
- `UnknownFilterWarning` points at the caller's line again, not at a line of the SDK, whatever the number of SDK
  functions in between (issue #113).
- `classification_package` (issue #111): `keywords`, `licenses` and `private_species` raise a `ValueError` (Trapper
  reads one text per parameter and always answered `400`); the docs said `filter_deployments` takes PKs (it is a text
  contained in `deploymentID`), now also `export_filetype="parquet"` and `split_custom_attrs` (v2); the errors for a v1
  project with no admin and for two cached packages say what to do; `UnknownFilterWarning` for unknown parameters.
- `classification_results_agg` (issue #109): typed rows (`count`, `days`, `trapRate`, coordinates and dates were
  text; the 29 columns are declared); `get_project_results_agg(geojson=True)` returned a meaningless row and is a
  `ValueError` now — new `get_project_geojson()`; no rows instead of a `400 "Empty queryset"`; the filters of the
  results table (`UnknownFilterWarning`, `approved` sent as `status` on v1, a warning for `classified` on v2, which
  answers `500`); `export_project_results_agg(raw=True)`. The guide says what a row is (a deployment and species) and
  documents `count_var`, `all_dep` and `filter_dep`.
- `user_classifications` and `ai_classifications` (issue #105): `UnknownFilterWarning` for the filters each Trapper
  version ignores (the v1 AI list ignores `rdate_*`, `user`, `sex`, ...; the v1 user list `sex`, `age`, `classified`);
  `deployment`/`collection` without `project` raise a `ValueError` (Trapper answered a `404`/`400` that read as if the
  deployment did not exist), the same check as `classification_results`; `ai_classifications.export(approved=...)`
  warns on v2, whose AI table answers `500` to it. Docstrings and guides list the filters of each version.
- `client.ai_classifications` on Trapper v2 and its `export()` on v1 and v2 (issue #104). The v2 list raised
  `ValidationError` (no `owner`, `classification` or `created_at`; attributes as `{"value", "confidence"}`): those
  fields are optional and the confidence is a fraction (`"0.93"`) on both versions, the scale of the `confidence`
  filter. `export()` raised `ValidationError` on both versions (an empty `eventID` turned into `None`; v2's flat
  boxes): its rows are now the results-table rows of `classification_results` (`AIClassificationRecordExport*`
  subclass them), a project with no AI classifications gives `[]` or an empty file instead of a `400`, and there
  is `raw=True`.
- `camtrapdp=True` gave Trapper's format in `classification_results.get_project_results()` and friends, and in
  `ai_classifications.export()` (issue #104): Trapper compares it with the text `"True"` and the SDK sent `true`.
  It is sent as `"True"`/`"False"` now (a boolean or the text `true`/`false`; anything else is a `ValueError`), with
  the same code as the booleans of the media table.
- A missing species in `user_classifications` and `ai_classifications` is `None`, not the text `"None"`
  (issue #104). Their schemas also read the v2 fields `is_setup`, `is_feedback`, `bboxes` and
  `classification_project`.
- **Behaviour change:** `private_human`, `private_vehicle`, `trapper_url` and `trapper_url_token` of the media table
  (issue #85). Trapper reads only the text `True` as true, and a Python `True` is sent as `true`, so `private_human=True`
  used to show the files of the humans (the opposite of what it says). They are now sent as `True`/`False`, so a boolean
  does what it says; a boolean or the text `true`/`false` is accepted, and anything else is a `ValueError`. Code that
  passed `True` expecting the humans to be shown now needs `False`.
- A results row of Trapper v2 with a bounding box (`[x, y, w, h]`) was read as the CamtrapDP class, with `bboxes` as text and no
  error (issue #85). `ClassificationResultRecordTrapper` reads the box of v2 as well as the list of boxes of v1, and the row
  class is chosen by the `_id` column (only the Trapper format has it), so a row it cannot read is a `ValidationError`.
- `classification_media.download_media_file()` (issue #73) read the whole file into memory, retried on any exception
  (a `404` included) and left a half-written file under its final name if the download was cut. It streams to a
  `.part` file that is moved into place when complete, retries only network errors and `502`/`503`/`504`, and sends
  nothing but the URL (no API token). Its signature is the same.
- `DeploymentExport` left `session`, `array`, `tags` and `bait_type` always empty (issue #43): Trapper has no
  column for them, it puts them in `deploymentGroups` and `deploymentTags` (with `baitType:<value>` among the
  tags). They are read from there now, and `camera_depth` is a field.
- A client that had imported locations or deployments (session login) could no longer call any
  token-authenticated POST, such as `import_classifications()`: the web session's cookies were sent
  with every REST call and Trapper answered `403 CSRF Failed`. Session and token requests now use
  separate HTTP clients.
- `resources.get_by_location()` / `find_by_location()` raised `ValidationError`: the
  `/storage/api/resources/location/<pk>` endpoint omits `name`, which `Resource` required. It is now optional.
- `locations_geojson.get()` returned the `{pagination, results}` envelope instead of the documented
  `FeatureCollection`.
- `classification_results.where_project_results()` (and any other `where()` whose schema is a
  `Union`, such as `ClassificationRecordExport`) failed on the first page with
  `AttributeError: model_validate`: `APIQuery` called `model_validate`/`model_construct` on the
  schema directly. It now parses rows the same way `get()` already did — through a `TypeAdapter`
  for a `Union` or `Annotated` schema (always validated, as only validation can pick the member).
- `deployments.by_collection()`/`export_by_collection()` returned every deployment on the server,
  whichever collection was asked for: they sent a `colls` filter Trapper's deployment API doesn't
  have (it silently ignores unknown parameters). They now check each candidate deployment
  against the resource API, which does filter by collection and deployment — pass the usual
  filters (e.g. `research_project=...`) to narrow the candidates. `by_collection()` now returns a
  `list` instead of a lazy `APIQuery`. The docs also no longer list `collections` as a
  deployment filter.
- `classification_package.get_project_package()` no longer surfaces a raw stringified
  `{'data': {...}}` dict as the error message on a failed request (e.g. a package generation
  failure returned as a 400) — it now extracts the server's actual `data.message`/`data.errors`,
  matching the fix already applied to `import_classifications()`. Also no longer crashes with a
  raw `JSONDecodeError` on a non-JSON (HTML) error page from a genuine unhandled server-side
  exception.

## Released

### [0.1.0](https://github.com/wildintelproject/wildintelproject-trapper-sdk/releases/tag/v0.1.0) - 2026-07-21

### Added
- Write access for locations and deployments (`import_locations()`/`import_deployments()`), via the
  classic Trapper web UI's import forms over cookie/session authentication — the REST API is
  read-only for these two resources.
- `split`/`delay`/`chunk_size` options on `import_locations()`, `import_deployments()`, and
  `import_classifications()` to upload large CSVs in smaller, self-contained chunks instead of one
  request.
- Automatic retry (`retry_attempts`/`retry_min_wait`/`retry_max_wait`, via
  [tenacity](https://github.com/jd/tenacity)) on network-level upload failures (timeouts,
  connection resets) for all three import methods.
- `client.classification_results.import_classifications()` — imports expert/AI observations into a
  classification project via a real, token-authenticated REST endpoint.
- `client.locations.all()` as an alias of `where()`.
- Example scripts with sample CSVs for `import_locations`, `import_deployments`, and
  `import_classifications` (`examples/`).
- Per-component documentation guides (`docs/guide/`), a `Features` page, and an `About` page.

### Fixed
- `import_classifications()` no longer crashes with a raw `JSONDecodeError` when the server returns
  a non-JSON (HTML) error page for a genuine unhandled server-side exception; it now raises a clear
  `err.APIError` instead.
- `classificationTimestamp` empty-string values no longer raise a pydantic `ValidationError` in the
  classification/AI-classification export schemas.
- `research_project`/`timezone` are now required parameters of `import_locations()`/
  `import_deployments()`, preventing silent data corruption — a blank `timezone` previously created
  locations with an invalid value that later crashed unrelated requests with an unrelated-looking
  server error.
- `session_login()` now follows redirects when fetching the CSRF cookie, with an HTML-scraping
  fallback, fixing a "No csrftoken cookie found" failure on some server configurations.

### Changed
- Project renamed (distribution name only, package import stays `trapper_client`) to
  `wildintel-trapper-sdk`.
- Documentation restyled to match sibling WildINTEL projects (logo, colors, a "Documentation Map"
  on the index page).

