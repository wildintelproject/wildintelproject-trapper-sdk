# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for classification observations exports."""

from __future__ import annotations

import csv
import json
import logging
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence, Union

from tenacity import Retrying

from trapper_client import err
from trapper_client.api_query import APIQuery, LazyRows
from trapper_client.annotation_export import AnnotationExport, export_annotations
from trapper_client.dataset_export import DatasetExport, export_dataset
from trapper_client.components._annotations import AnnotationsMixin
from trapper_client.components._classification_filters import ClassificationFiltersMixin, RequireProjectMixin, check_page
from trapper_client.components.base import TrapperComponent, csv_row, is_ninja, versioned
from trapper_client.progress import Progress
from trapper_client.csv_chunking import DEFAULT_MAX_CHUNK_BYTES, split_csv_by_size
from trapper_client._redact import redact_text
from trapper_client.retry_utils import retrying_for_chunk_upload
from trapper_client.schemas import (
    ClassificationImportResponse,
    Classification,
    ClassificationRecordExport,
    PaginatedResult,
)
from trapper_client._pk import takes_pk
from trapper_client.schemas import ClassificationProject
from trapper_client.schemas.base import Pagination

logger = logging.getLogger(__name__)


class ClassificationsComponent(AnnotationsMixin, RequireProjectMixin, ClassificationFiltersMixin,
                               TrapperComponent[Classification]):
    """The **final classifications** of a classification project (``client.classification_results``).

    In a classification project every resource has one final classification: the record that holds its result,
    taken from the classification someone made or imported and then approved. It is a set of observations
    (zero, one or several). It is read in three ways, each with its own shape:

    - ``GET /media_classification/api/classifications`` (and ``/{pk}``): the **list**, one row per resource.
      Its ``dynamic_attrs`` only have the observation type, the species (as text) and the count.
    - ``GET /media_classification/api/classifications/results/{project_id}/``: the **results table**, a gzip CSV with
      one row per observation (``get_project_results``, ``where_project_results``, ``export_project_results``).
      Use it to know what each image shows. ``camtrapdp=False`` is the format with ``_id``, the one that can be imported.
    - ``POST /media_classification/api/classifications/import/``: **import** observations from a CSV, by ``_id``
      (``import_classifications``). It updates final classifications that exist; it does not create them.

    On Trapper v1 the API cannot create, edit or approve a classification otherwise. The new API (v2) can annotate,
    approve and give feedback (``annotate``, ``approve``, ``give_feedback``...). Not to be confused with
    ``client.classification_media`` (the table of the project's files) or the user and AI classification lists.
    See the classifications guide for the details, including boxes and what ``_id`` and ``observationID`` are.

    **Filters** of the list and the results table (Trapper ignores any other without an error; the SDK emits an
    ``UnknownFilterWarning``):

    | Parameter | Type | Description |
    |---|---|---|
    | project | PK | The project of the list. **Needed for deployment and collection** (``ValueError`` without it) |
    | owner | boolean | true = resources where the user is owner/manager |
    | deployment | list of PKs | Deployment PKs of the project |
    | collection | list of PKs | PK of the **link** between the project and the collection, not the collection's PK |
    | locations_map | comma-separated PKs | Location PKs |
    | rdate_from / rdate_to | date | ``date_recorded`` range |
    | rtime_from / rtime_to | HH:MM | Time-of-day range |
    | ftype | choice | Resource type (IMAGE, VIDEO, ...) |
    | classified / classified_ai | boolean | Has a classification by a user / by AI (``500`` on v2 in the results table) |
    | approved | boolean | Approved. Works on both versions: v1 calls it ``status`` and the SDK sends it as such |
    | bboxes | boolean | Has bounding boxes |
    | species | list of PKs | Species PKs |
    | observation_type, sex, age | choice | Observation type, sex, age |

    ``user``, ``feedback``, ``confidence`` and ``ai_provider`` are filters of the user and AI classification lists:
    they do nothing here.

    **Extra parameter of the results table:**

    | Parameter | Type | Default | Description |
    |---|---|---|---|
    | camtrapdp | boolean | ``True`` | ``True`` = Camtrap DP rows, ``False`` = Trapper's own format (with ``_id``) |
    """

    #: ``camtrapdp`` is a parameter of the results table, not a filter.
    known_filters = ClassificationFiltersMixin._filters_for(frozenset({"camtrapdp"}))

    #: Where the project goes instead, in the ``ValueError`` of ``deployment``/``collection`` without ``project``.
    project_hint = "or use where_project_results() (the project is in its URL)"

    endpoint = versioned("/media_classification/api/classifications", ninja="api/v2/classifications/")
    export_endpoint = "/media_classification/api/classifications/results/{project_id}/"
    schema = Classification
    supports_find_many = True
    export_schema = ClassificationRecordExport

    #: Trapper does not order the classification list (issue #108): see ``TrapperComponent.unstable_order``.
    unstable_order = True

    def _resolve_export_endpoint(self, project_id: int) -> str:
        """Build the export endpoint for a given project pk."""
        return self.export_endpoint.format(project_id=project_id)

    #: On the new API the observations of a project are a CSV file, read in one request.
    _NINJA_RESULTS = "api/v2/classifications/export/observations/"

    def _ninja_results(self, project_id: int, q: Dict[str, Any], validate: bool) -> list:
        """The observation rows of a project on the new API, as ``ClassificationRecordExport`` models."""
        q = {k: v for k, v in q.items() if k not in ("page", "page_size")}
        if "camtrapdp" in q:  # the flag of v1 and v2 is the ``format`` of the new API
            q["format"] = "camtrapdp" if str(q.pop("camtrapdp")).lower() == "true" else "trapper"
        q = {"file_type": "csv", **q, "project": project_id}
        rows = self._csv_rows(self._NINJA_RESULTS, q)
        return [self._to_model(row, validate=validate, schema=self.export_schema) for row in rows]

    @takes_pk(project_id=ClassificationProject)
    def get_project_results(
            self,
            project_id: int | ClassificationProject,
            query: Dict[str, Any] | None = None,
            page: int = 1,
            page_size: int = 50,
            validate: bool = True,
            **kwargs: Any,
    ) -> PaginatedResult[ClassificationRecordExport]:
        """Fetch one page of observation rows for a classification project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page: Page number to fetch.
            page_size: Number of items per page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Paginated result containing ``ClassificationRecordExport`` items.
        """
        if is_ninja(self.client):
            check_page(page, page_size)
            items = self._ninja_results(project_id, self._merge_query(query, kwargs), validate)
            pages = max(1, -(-len(items) // page_size))
            return PaginatedResult.model_construct(
                pagination=Pagination(page=page, pages=pages, page_size=page_size, count=len(items)),
                results=items[(page - 1) * page_size : page * page_size],
            )
        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._resolve_export_endpoint(project_id),
            overwrite_schema=self.export_schema,
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def where_project_results(
            self,
            project_id: int | ClassificationProject,
            query: Dict[str, Any] | None = None,
            page_size: int = 50,
            validate: bool = True,
            filter_fn: Callable[[Any], bool] | None = None,
            **kwargs: Any,
    ) -> APIQuery[ClassificationRecordExport]:
        """Return a lazy iterator over observation rows for a project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            filter_fn: Client-side condition the rows must meet.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Lazy ``APIQuery[ClassificationRecordExport]`` iterator.
        """
        if is_ninja(self.client):
            q = self._merge_query(query, kwargs)
            return LazyRows(lambda: self._ninja_results(project_id, q, validate), filter_fn)
        return self.where(
            query=query,
            page_size=page_size,
            validate=validate,
            filter_fn=filter_fn,
            overwrite_endpoint=self._resolve_export_endpoint(project_id),
            overwrite_schema=self.export_schema,
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def export_project_results(
            self,
            project_id: int | ClassificationProject,
            query: Dict[str, Any] | None = None,
            file: str | Path | None = None,
            validate: bool = True,
            **kwargs: Any,
    ) -> Path | list[ClassificationRecordExport]:
        """Export observation rows for one project to CSV or model list.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            file: Output CSV file path. If ``None``, returns a list of models.
            validate: Whether to validate rows with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``Path`` when ``file`` is provided, otherwise ``list[BaseModel]``.

        Raises:
            ValueError: ``raw=True`` on the new API with no ``file`` to save to.
        """
        if is_ninja(self.client):
            raw = kwargs.pop("raw", False)
            if raw:  # the CSV exactly as Trapper sends it: the file ``import_classifications()`` reads in its own format
                q = self._merge_query(query, kwargs)
                if file is None:
                    raise ValueError("raw=True saves Trapper's CSV as it comes: give a file")
                if "camtrapdp" in q:
                    q["format"] = "camtrapdp" if str(q.pop("camtrapdp")).lower() == "true" else "trapper"
                q = {k: v for k, v in q.items() if k not in ("page", "page_size")}  # the file is whole: 400 otherwise
                q = {"file_type": "csv", **q, "project": project_id}
                return self.client.export_all(self._NINJA_RESULTS, query=q, file=file)
            items = self._ninja_results(project_id, self._merge_query(query, kwargs), validate)
            if file is None:
                return items
            output_path = self.client._select_file(file)
            self.client._write_csv([csv_row(item) for item in items], output_path)
            return output_path
        return self.export(
            query=query,
            file=file,
            validate=validate,
            overwrite_endpoint=self._resolve_export_endpoint(project_id),
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def export_annotations(
            self,
            project_id: int | ClassificationProject,
            file: str | Path,
            *,
            format: str | None = None,
            include_predictions: bool = False,
            include_resource: bool = False,
            ai_provider: int | None = None,
            ai_run: str | None = None,
            spreadsheet_safe: bool = True,
            progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
            **filters: Any,
    ) -> AnnotationExport:
        """Write the classifications of a project as JSONL or CSV, with the predictions and the resource if wanted.

        JSONL has one record per classification, with its observations nested. CSV has one row per observation (a
        classification without any is one row with the observation columns empty). It is streamed: a project of tens
        of thousands of classifications does not sit in memory. See :mod:`trapper_client.annotation_export` for the
        fields and the column names. **Trapper v2 only.**

        Args:
            project_id: Classification project primary key.
            file: Where to write. ``format`` is taken from its suffix (``.jsonl`` or ``.csv``) unless given. It is
                written to a staging file and moved into place when whole; an existing file keeps its permission bits
                (not its owner, group or ACLs). See :func:`~trapper_client.annotation_export.export_annotations`.
            format: ``"jsonl"`` or ``"csv"``.
            include_predictions: Add what the AI models said about each resource.
            include_resource: Add the resource (name, date, deployment, ...) and not only its primary key.
            ai_provider: With ``include_predictions``, only the predictions of this model.
            ai_run: With ``include_predictions``, only the predictions of this run.
            spreadsheet_safe: In CSV, put a ``'`` before a text cell that starts with ``=``, ``+``, ``-``, ``@``, a tab
                or a return, so a spreadsheet shows it and does not run it as a formula. ``False`` writes the text as
                it is. JSONL is never changed.
            progress_callback: Told once per classification (``task="export"``).
            **filters: Filters of :meth:`where`, e.g. ``approved=True``.

        Returns:
            An :class:`~trapper_client.annotation_export.AnnotationExport` with the path and the counts.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: An unknown ``format``, or ``ai_provider`` / ``ai_run`` without ``include_predictions``.

        Example::

            client.classification_results.export_annotations(
                1, "annotations.jsonl", approved=True, include_predictions=True, include_resource=True)
        """
        return export_annotations(
            self.client, file, project_id, format=format, include_predictions=include_predictions,
            include_resource=include_resource, ai_provider=ai_provider, ai_run=ai_run,
            spreadsheet_safe=spreadsheet_safe, progress_callback=progress_callback, **filters)

    @takes_pk(project_id=ClassificationProject)
    def export_dataset(
            self,
            project_id: int | ClassificationProject,
            directory: str | Path,
            *,
            format: str = "coco",
            source: str = "human",
            approved: bool | None = True,
            min_confidence: float = 0.0,
            classes: Sequence[str] | None = None,
            include_empty: bool = False,
            val_fraction: float = 0.0,
            seed: int = 0,
            download_images: bool = True,
            max_workers: int = 4,
            progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
            **filters: Any,
    ) -> DatasetExport:
        """Download the images of a project and write their boxes as a dataset: YOLO, COCO or MegaDetector.

        The boxes are the ones on the observations of the final classifications (``source="human"``, the approved
        ones by default) or of the AI classifications (``source="ai"``, with ``min_confidence``). The class of a box
        is the species of an animal, or the type of the observation. See :mod:`trapper_client.dataset_export` for the
        layouts and the rules. **Trapper v2 only.**

        Args:
            project_id: Classification project primary key.
            directory: The folder of the dataset.
            format: ``"coco"`` (the default), ``"yolo"`` or ``"megadetector"``.
            source: ``"human"`` or ``"ai"``.
            approved: With ``source="human"``: only the approved (``True``), only the rest (``False``) or all (``None``).
            min_confidence: With ``source="ai"``, leave out the boxes with less confidence than this.
            classes: The classes to keep, in the order of their ids (the others are left out). By default all of them,
                alphabetically.
            include_empty: Also write the images that have no box.
            val_fraction: The share of images held out as ``val`` (``0`` to ``1``), the same in every run.
            seed: To vary which ones.
            download_images: ``False`` downloads nothing. The images of an earlier export in the folder are still moved
                when their split changes, and removed when they no longer belong.
            max_workers: How many images are downloaded at once.
            progress_callback: Told once per image (``task="export"``, ``unit="images"``).
            **filters: Filters of the list that is read (``deployment=3``, ``ai_provider=1``...).

        Returns:
            A :class:`~trapper_client.dataset_export.DatasetExport`.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: A wrong ``format``, ``source``, ``val_fraction`` or ``max_workers``.

        Example::

            client.classification_results.export_dataset(1, "dataset/", format="yolo", val_fraction=0.2)
        """
        return export_dataset(
            self.client, directory, project_id, format=format, source=source, approved=approved,
            min_confidence=min_confidence, classes=classes, include_empty=include_empty, val_fraction=val_fraction,
            seed=seed, download_images=download_images, max_workers=max_workers,
            progress_callback=progress_callback, **filters)

    @takes_pk(project_id=ClassificationProject)
    def import_classifications(
            self,
            project_id: int | ClassificationProject,
            file: str | Path,
            approve: bool = True,
            import_bboxes: bool = True,
            import_expert_classifications: bool = True,
            import_ai_classifications: bool = False,
            overwrite_attrs: bool = False,
            ai_provider_id: int | str | None = None,
            validate: bool = True,
            check_table: bool = True,
            split: bool = False,
            delay: float = 1.0,
            chunk_size: int = DEFAULT_MAX_CHUNK_BYTES,
            retry_attempts: int = 3,
            retry_min_wait: float = 1.0,
            retry_max_wait: float = 10.0,
            retry_ambiguous: bool = False,
            raise_on_error: bool = True,
            overwrite: bool = False,
            progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
    ) -> Union[
        ClassificationImportResponse, Dict[str, Any],
        List[Union[ClassificationImportResponse, Dict[str, Any]]],
    ]:
        """Import expert/AI observations from a CSV file into a classification project.

        Posts to ``media_classification/api/classifications/import/``. The CSV
        must follow the internal Trapper format and contain an ``_id`` column.
        Depending on server configuration the import runs synchronously or is
        scheduled as a Celery task, in which case the response carries a
        ``task_id`` instead of a final result message. The new API always queues it (``202``): ``data.task_id`` is
        the task, and ``client.tasks.wait(result)`` waits for it and raises ``TaskFailedError`` if the import failed.

        Args:
            project_id: Classification project primary key.
            file: Path to the observations CSV file to upload.
            approve: Mark imported classifications as approved.
            import_bboxes: Import bounding boxes present in the ``bboxes`` column, a JSON list. Its
                shape depends on the version: **v1** takes a list of boxes per row
                (``[[x, y, w, h], ...]``); **v2** one box per row (``[x, y, w, h]``), so an observation
                with two boxes takes two rows. v2 stores the v1 shape without complaint and then
                every export of the project fails, so the SDK checks it first (``check_table``).
            import_expert_classifications: Import rows with classificationMethod = human.
            import_ai_classifications: Import rows with classificationMethod = machine.
                Requires ``ai_provider_id``.
            overwrite: **New API only.** Replace the results the file has new versions of (the same person's, or the same AI
                model's, result on a media); off by default. Any other version raises ``UnsupportedVersionError``.
            overwrite_attrs: Overwrite existing classification attributes when
                approving imported AI classifications. **Trapper v1 only**: v2 removed
                the option, so ``True`` raises ``UnsupportedVersionError`` there.
            ai_provider_id: AI provider primary key. Required when
                ``import_ai_classifications=True``.
            check_table: Check the table locally first (required columns, ``sex`` values and, with
                ``import_bboxes``, the ``bboxes`` column) and raise ``ValueError`` instead of sending a
                table Trapper would reject with a bare 500 or store in a shape it cannot export.
            validate: Whether to validate the response with Pydantic.
            split: Instead of uploading ``file`` in one request, split it into
                several smaller, self-contained CSV chunks (each repeating the
                header row) and import them one request at a time, sleeping
                ``delay`` seconds between uploads. Unlike
                :meth:`~trapper_client.components.locations.LocationsComponent.import_locations`,
                this endpoint is a real REST API that can usually take a full
                file in one request — this is only useful as a workaround for
                very large CSVs that hit request-size limits (this server's
                ``DATA_UPLOAD_MAX_MEMORY_SIZE``/reverse-proxy limits) or time
                out. There is no real chunked/resumable upload protocol here
                (see :mod:`trapper_client.csv_chunking`).
            delay: Seconds to sleep between chunk uploads when ``split=True``.
                Ignored otherwise.
            chunk_size: Maximum size in bytes of each chunk when ``split=True``.
                Ignored otherwise. Defaults to 512 KiB.
            retry_attempts: Maximum number of attempts (first try + retries) per chunk/file upload. By default
                only a failure before the request is sent is retried (the connection cannot be made, or none is
                free); a read timeout or a reset connection is not, see ``retry_ambiguous``. HTTP error responses
                are never retried (they are validation failures a retry can't fix). Set to ``1`` to disable retrying.
            retry_min_wait: Minimum exponential backoff delay in seconds
                between retry attempts.
            retry_max_wait: Maximum exponential backoff delay in seconds
                between retry attempts.
            retry_ambiguous: Also retry when the outcome is unknown (a read timeout, a connection reset after the
                request was sent): the server may have imported the chunk already, and the import has no
                idempotency key, so a retry can import it twice. By default only a failure to connect is retried.
            raise_on_error: Whether to raise mapped API exceptions (e.g. missing
                project/AI provider, or invalid CSV rows returned as a 400).
                With ``split=True``, raises as soon as one chunk fails rather
                than uploading the rest.
            progress_callback: ``callback(event, data)`` with the standard events of
                :mod:`trapper_client.progress` (task ``"import"``, counted in ``"chunks"``: one when
                ``split=False``).

        Returns:
            ``ClassificationImportResponse`` when ``validate=True``, otherwise
            the raw response dict. When ``split=True``, a list with one such
            result per chunk (in file order) instead of a single result.

        Raises:
            ValueError: If ``import_ai_classifications=True`` but ``ai_provider_id`` is not set.
            err.APIError: If the import fails (a 4xx/5xx response) and
                ``raise_on_error=True``. The exception message includes the
                server's actual ``data.message``/``data.errors`` (e.g. Django
                form errors per field) when the response is JSON — but a
                genuine unhandled server-side exception (as opposed to a
                validation failure) returns Django's plain HTML error page
                instead, with no JSON body at all; this method detects that
                case and raises a clear error with a text snippet rather than
                crashing on ``response.json()``.

        Example::

            result = client.classification_results.import_classifications(
                project_id=7, file="/tmp/observations.csv",
            )
            print(result.data.message, result.data.task_id)
            client.tasks.wait(result)          # the new API only: until the import has run

            # A very large CSV, uploaded in <=512 KiB chunks, 2s apart:
            results = client.classification_results.import_classifications(
                project_id=7, file="/tmp/huge_observations.csv",
                split=True, delay=2,
            )
        """
        if import_ai_classifications and ai_provider_id is None:
            raise ValueError("ai_provider_id is required when import_ai_classifications=True")
        if check_table:
            # Read lazily: the version is only probed when the table has a box to check.
            flat = (lambda: self.client.server_version != "v1") if import_bboxes else None
            self._check_table(Path(file), flat_bboxes=flat)
            if is_ninja(self.client):
                self._check_species(Path(file), project_id)
        if overwrite_attrs:
            # Trapper v2's import view no longer reads it, so it would be dropped silently.
            self._require_version("v1", feature="classification_results.import_classifications(overwrite_attrs=True)")

        if overwrite:
            if not is_ninja(self.client):
                raise err.UnsupportedVersionError(
                    "import_classifications(overwrite=True) is only available on the new API of Trapper 2: "
                    "use overwrite_attrs=True on Trapper v1"
                )
        data: Dict[str, Any] = {
            "project_id": project_id,
            "approve": approve,
            "import_bboxes": import_bboxes,
            "import_expert_classifications": import_expert_classifications,
        }
        if overwrite_attrs:
            data["overwrite_attrs"] = True
        if overwrite:
            data["overwrite"] = True
        if import_ai_classifications:
            # Sent only when True: the server reads this flag from the raw
            # request body *before* running it through form validation, as a
            # plain Python truthy check — a literal "False" string sent over
            # multipart would still be truthy there.
            data["import_ai_classifications"] = True
            data["ai_provider_id"] = ai_provider_id

        if is_ninja(self.client):  # the form of the new API names them ``project`` and ``ai_provider``
            data["project"] = data.pop("project_id")
            if "ai_provider_id" in data:
                data["ai_provider"] = data.pop("ai_provider_id")

        retrying = retrying_for_chunk_upload(retry_attempts, retry_min_wait, retry_max_wait, retry_ambiguous)

        progress = Progress(progress_callback, "import", 1, "chunks")
        if not split:
            progress.start()
            ok = False
            try:
                outcome: Dict[str, Any] = {}
                result = self._import_classifications_once(
                    data, Path(file), validate, raise_on_error, retrying, outcome)
                ok = outcome.get("ok", True)
                progress.advance(1, ok=ok)
                return result
            finally:
                progress.finish(ok=ok)

        chunk_paths = split_csv_by_size(file, max_bytes=chunk_size)
        progress.start(total=len(chunk_paths))
        completed = False
        try:
            results = []
            all_ok = True
            for i, chunk_path in enumerate(chunk_paths):
                outcome = {}
                results.append(
                    self._import_classifications_once(data, chunk_path, validate, raise_on_error, retrying, outcome)
                )
                chunk_ok = outcome.get("ok", True)
                all_ok = all_ok and chunk_ok
                progress.advance(1, chunk=i, ok=chunk_ok)
                if i < len(chunk_paths) - 1:
                    time.sleep(delay)
            completed = all_ok
            return results
        finally:
            progress.finish(ok=completed)
            for chunk_path in chunk_paths:
                chunk_path.unlink(missing_ok=True)

    #: Values Trapper accepts for ``sex`` (anything else fails validation).
    VALID_SEX = ("female", "male")
    #: Columns Trapper's importer cannot do without.
    REQUIRED_COLUMNS = ("_id", "classificationMethod")

    @staticmethod
    def _bbox_problem(value: str, flat: bool) -> str | None:
        """Why one ``bboxes`` cell is not what this Trapper version stores, or ``None`` if it is."""
        def is_box(b) -> bool:
            return (isinstance(b, list) and len(b) == 4
                    and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in b))
        try:
            boxes = json.loads(value)
        except json.JSONDecodeError:
            return "not JSON (Trapper would drop it without a word)"
        if flat and not is_box(boxes):
            return "must be one box [x, y, w, h] (Trapper v2 keeps one box per row; put each box in its own row)"
        if not flat and not (isinstance(boxes, list) and all(is_box(b) for b in boxes)):
            return "must be a list of boxes [[x, y, w, h], ...]"
        return None

    @classmethod
    def _check_table(cls, file_path: Path, flat_bboxes: bool | Callable[[], bool] | None = None) -> None:
        """Catch locally what Trapper would answer with a bare HTTP 500, or store and then fail to export.

        Checks the required columns, the ``sex`` enum and, when ``flat_bboxes`` is given, the ``bboxes``
        column: one flat box per row on Trapper v2 (``flat_bboxes=True``; a list of boxes there is stored
        as it is and then breaks every export of the project), a list of boxes on v1. Raises
        ``ValueError`` listing every problem found (first 10 rows of each kind). ``flat_bboxes`` may be
        a callable, called only once a row has a box.
        """
        with file_path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            problems = [f"missing column '{c}'" for c in cls.REQUIRED_COLUMNS if c not in header]
            bad_sex, bad_boxes = [], []
            for n, row in enumerate(reader, start=2):
                sex = (row.get("sex") or "").strip()
                if sex and sex not in cls.VALID_SEX:
                    bad_sex.append(f"row {n}: sex={row['sex']!r}")
                boxes = (row.get("bboxes") or "").strip()
                if flat_bboxes is not None and boxes:
                    if callable(flat_bboxes):
                        flat_bboxes = flat_bboxes()
                    why = cls._bbox_problem(boxes, flat_bboxes)
                    if why:
                        bad_boxes.append(f"row {n}: bboxes={boxes!r} {why}")
            if bad_sex:
                problems.append(f"sex must be one of {cls.VALID_SEX} ({'; '.join(bad_sex[:10])})")
            if bad_boxes:
                problems.append(f"{len(bad_boxes)} wrong bboxes ({'; '.join(bad_boxes[:10])})")
        if problems:
            raise ValueError(
                f"{file_path.name} would be rejected by Trapper: " + "; ".join(problems)
                + ". Pass check_table=False to skip this check."
            )

    def _check_species(self, file_path: Path, project_id: int) -> None:
        """Check the species of the table against those of the project's classificator.

        The new API checks them against the species table only, so one the project does not use would be imported
        (issue #85). An empty classificator offers every species, and ``Homo sapiens`` is always allowed.

        Args:
            file_path: The CSV table to import.
            project_id: Classification project the table is imported into.

        Raises:
            ValueError: A row has a species the classificator does not offer.
        """
        try:
            project = self.client.classification_projects.find(project_id)
            allowed = {s.latin_name for s in self.client.classificators.find(int(project.classificator)).species}
        except Exception as exc:  # the project or its classificator cannot be read: leave the check to the server
            logger.warning("species of %s not checked: the classificator of project %s could not be read (%s)", file_path.name, project_id, exc)
            return
        if not allowed:
            return
        allowed.add("Homo sapiens")
        bad = []
        with file_path.open(newline="", encoding="utf-8-sig") as fh:
            for n, row in enumerate(csv.DictReader(fh), start=2):
                name = (row.get("scientificName") or "").strip()
                if name and name not in allowed:
                    bad.append(f"row {n}: {name!r}")
        if bad:
            raise ValueError(
                f"{file_path.name} has species that the classificator of project {project_id} does not offer "
                f"({'; '.join(bad[:10])}); it offers: {', '.join(sorted(allowed))}. Pass check_table=False to skip this check."
            )

    def _import_classifications_once(
            self,
            data: Dict[str, Any],
            file_path: Path,
            validate: bool,
            raise_on_error: bool,
            retrying: Retrying,
            outcome: Dict[str, Any] | None = None,
    ) -> ClassificationImportResponse | Dict[str, Any]:
        """Perform one ``media_classification/api/classifications/import/`` POST for a single CSV file.

        ``outcome``, when given, gets ``ok=False`` if the server answered an error that was not raised
        (``raise_on_error=False``).
        """
        endpoint = f"{self.endpoint.rstrip('/')}/import/"
        with file_path.open("rb") as fh:
            def _do_request():
                # Rewind before every attempt: a retry re-sends the same file
                # object, whose read position may have advanced past a
                # partial read from a prior attempt that timed out mid-upload.
                fh.seek(0)
                # raise_on_error=False here regardless of the caller's setting: this
                # endpoint's error body is {"data": {"message", "errors", "task_id"}},
                # not the {"_error": {"message": ...}} shape APIClientBase._handle_error
                # expects — letting it auto-raise would surface the raw dict repr
                # instead of the server's actual validation message. We parse the
                # real body ourselves below and raise a clean error from it instead.
                return self.client.post_multipart(
                    endpoint=endpoint,
                    data=data,
                    files={"file": (file_path.name, fh, "text/csv")},
                    raise_on_error=False,
                )

            response = retrying(_do_request)

        if not (200 <= response.status_code < 300):
            if raise_on_error:
                detail = self._import_error_detail(response)
                error_cls = err.HTTP_ERRORS_MAP.get(response.status_code, err.APIError)
                raise error_cls(
                    f"Classification import failed (status {response.status_code}): {detail}",
                    **err.problem_fields(response),
                )
            if outcome is not None:
                outcome["ok"] = False
            try:
                return response.json()
            except ValueError:
                return {"data": {"message": response.text[:2000], "errors": None, "task_id": None}}

        try:
            payload = response.json()
        except ValueError as e:
            raise err.APIError(
                f"Classification import returned status {response.status_code} but the "
                f"response body isn't JSON — this is unexpected for a success status; check "
                f"the server logs. Response snippet: {response.text[:1000]}"
            ) from e

        if isinstance(payload, dict) and "data" not in payload and ("task_id" in payload or "message" in payload):
            # Trapper 0fa1787 and later: the new API answers {"task_id", "message"} (202), with no "data" envelope.
            # It is read into the same shape as v1, so that ``result.data.message`` and ``result.data.task_id`` work.
            payload = {"data": payload}

        if validate:
            return ClassificationImportResponse.model_validate(payload)
        return payload

    def _import_error_detail(self, response) -> str:
        """Best-effort extraction of an error detail from a failed import response.

        The endpoint normally returns JSON (``{"data": {"message", "errors", ...}}``)
        even on failure, but a genuine *unhandled* server-side exception (as
        opposed to a validation failure the view catches) bypasses that and
        returns Django's plain HTML error page instead — calling
        ``response.json()`` on that raises ``JSONDecodeError``. This falls
        back to a text snippet in that case so the caller still gets a clear
        error instead of an opaque JSON-parsing traceback.

        Args:
            response: The raw ``httpx.Response`` from the failed request.

        Returns:
            A human-readable detail string.
        """
        try:
            payload = response.json()
        except ValueError:
            hint = ""
            if response.status_code == 500:
                hint = (
                    " Trapper (v1 and v2) answers a table that fails validation with a bare 500, because "
                    "it cannot serialize its validation report. Check the CSV against the project: "
                    "every scientificName must belong to the project's classificator, each _id must "
                    "be a classification of the project, and classificationMethod should be present."
                )
            return redact_text(f"non-JSON response (likely an unhandled server error):{hint} {response.text[:1000]}")

        if err.is_problem(payload):
            return err.problem_text(payload)

        block = (payload.get("data") or payload) if isinstance(payload, dict) else {}
        message = block.get("message") or "Classification import failed"
        errors = block.get("errors")
        if isinstance(errors, dict) and "project" in errors and "valid choice" in str(errors["project"]):
            # Trapper offers only the projects the account administers: an expert or a collaborator gets this.
            message += (" (Trapper accepts the import only from an admin of the classification project: an expert or "
                        "a collaborator of it, or a project that does not exist, gets this answer)")
        return redact_text(f"{message}: {errors}" if errors else message)


#: ``client.classification_results`` is this component: the name says what it reads (the final classifications,
#: and their results table), and does not look like :class:`UserClassificationsComponent` or
#: :class:`AIClassificationsComponent`. It is the same class as :class:`ClassificationsComponent`, which stays.
ClassificationResultsComponent = ClassificationsComponent
