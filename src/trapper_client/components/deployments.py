# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /api/deployments/ resource."""

from __future__ import annotations

import math
import time
from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, Literal, Mapping

from tenacity import Retrying

from trapper_client import err
from trapper_client.components._annotations import require_new_api
from trapper_client.components._capture_method import apply_capture_methods, read_capture_methods
from trapper_client.components._concurrency import run_concurrently
from trapper_client.components._geomap_writes import GeomapWritesMixin
from trapper_client.import_preview import ImportPreview, preview_deployments_table
from trapper_client.validation import slugify, validate_deployments_csv
from trapper_client.components._web_forms import WebFormsMixin
from trapper_client.components.base import csv_row, TrapperComponent, is_ninja, versioned
from trapper_client.components.locations import LocationsComponent
from trapper_client.components._downloads import DownloadReport, safe_filename
from trapper_client.components.resources import ResourcesComponent
from trapper_client.progress import Progress
from trapper_client.csv_chunking import DEFAULT_MAX_CHUNK_BYTES, split_csv_by_size
from trapper_client.retry_utils import retrying_for_chunk_upload
from trapper_client.schemas import Deployment, DeploymentExport, Location, ResearchProject
from trapper_client._pk import as_pk, takes_pk


class DeploymentsComponent(GeomapWritesMixin, WebFormsMixin, TrapperComponent[Deployment]):
    """Component for the ``/geomap/api/deployments`` resource.

    **Available endpoints:**

    - ``GET /geomap/api/deployments``: Paginated list of deployments
    - ``GET /geomap/api/deployments/{pk}``: Retrieve a single deployment by ID
    - ``GET /geomap/api/deployments/export/``: Export deployments to CSV (gzipped)

    **Available filter parameters:**

    - ``location`` (int or list): Filter by location ID(s)
    - ``research_project`` (int or list): Filter by research project ID(s)
    - ``tags`` (int or list): Filter by tag ID(s); on the new API, by tag name(s) (str)
    - ``owner`` (bool): Filter by current user ownership (True/False)
    - ``sdate_from``, ``sdate_to`` (date): Filter by start date range (ISO format)
    - ``edate_from``, ``edate_to`` (date): Filter by end date range (ISO format)
    - ``classification_project`` (int): Filter by classification project ID
    - ``correct_setup`` (bool): Filter by setup correctness
    - ``correct_tstamp`` (bool): Filter by timestamp correctness
    - ``search`` (str): Search in deployment_id or owner__username

    There is no collection filter: Trapper's deployment API has none (any
    unknown parameter, such as ``colls``, is silently ignored and every
    deployment comes back). Use :meth:`where_by_collection` instead.

    **Examples:**

        # Deployments with images in collection 5, among research project 3's
        for dep in client.deployments.where_by_collection(5, research_project=3):
            print(dep)

        # Filter by location and date range
        for dep in client.deployments.where(location=42, sdate_from="2024-01-01"):
            print(dep)

        # Export to CSV
        client.deployments.export_by_collection(5, research_project=3, file="/tmp/deps.csv")

    On the new API :meth:`create`, :meth:`update`, :meth:`delete`, :meth:`shift_timestamps` and
    ``import_deployments()`` use its routes, with the token. On Trapper v1 the first four raise
    ``UnsupportedVersionError``, and ``import_deployments()`` is different from the rest of this component: the
    REST API is read-only for deployments there, so it simulates the classic web
    UI's ``geomap/deployment/import/`` form via cookie/session auth instead
    (see :meth:`~trapper_client.api_client_base.APIClientBase.session_login`).
    """

    endpoint = versioned("geomap/api/deployments", ninja="api/v2/deployments/")

    # Checked against live Trapper v1 and v2: a parameter that is not here is ignored by the server.
    _V1_FILTERS = frozenset({
        "pk", "location", "research_project", "tags", "owner", "sdate_from", "sdate_to", "edate_from",
        "edate_to", "classification_project", "correct_setup", "correct_tstamp", "search",
        "deployment_code", "deployment_id", "view_quality", "setup_by", "camera_id", "camera_model",
        "camera_interval", "camera_height", "camera_depth", "camera_tilt", "camera_heading",
        "detection_distance", "bait_type", "feature_type", "habitat", "session", "array", "comments",
        "date_created", "managers", "start_date", "end_date", "is_incomplete", "capture_method", "status",
    })
    known_filters = {
        "v1": _V1_FILTERS,
    }
    export_endpoint = versioned("geomap/api/deployments/export/", ninja="api/v2/deployments/export/")
    export_is_file_on_ninja = True
    #: The default export of the new API is the Camtrap DP table, without the deployments that lack a date and without
    #: ``_id``, ``timezone`` and ``ignoreDST``; ``trapper`` is the format of v1 and v2, the one ``import_deployments()`` reads.
    export_ninja_query = {"format": "trapper"}
    schema = Deployment
    supports_find_many = True
    export_schema = DeploymentExport

    #: How many location pks go in one request of :meth:`in_area` (the list of pks is in the URL).
    in_area_batch_size = 50

    def in_area(
        self,
        bbox: tuple[float, float, float, float] | None = None,
        center: tuple[float, float] | None = None,
        radius: float | None = None,
        **filters: Any,
    ) -> Iterator[Deployment]:
        """Iterate over the deployments whose location is inside an area.

        A deployment has no coordinates of its own: they are its location's, and the deployment list gives
        only the location's pk. So this finds the locations in the area with
        :meth:`LocationsComponent.in_area <trapper_client.components.locations.LocationsComponent.in_area>`
        (reading every location the account can see, filtered on the client) and then asks for the
        deployments of those locations, ``in_area_batch_size`` pks per request. A deployment whose location
        has no readable coordinates is left out.

        Args:
            bbox: ``(min_lon, min_lat, max_lon, max_lat)``, edges included. ``min_lon > max_lon`` crosses
                the antimeridian.
            center: ``(longitude, latitude)`` of the circle, longitude first, like Trapper.
            radius: Radius of the circle in **metres**; needs ``center``.
            **filters: Any filter of :meth:`where` (``research_project``, ``sdate_from``, ``tags``, ...),
                applied to the deployments, not to the locations.

        Raises:
            ValueError: if the area is wrong (see :meth:`LocationsComponent.in_area`), before any request
                for deployments. A ``location`` filter cannot be combined with the area.

        Example:
            ``client.deployments.in_area(center=(-6.44, 37.05), radius=5000, research_project=3)``

        Returns:
            A lazy iterator over the matching :class:`Deployment` rows.
        """
        if "location" in filters:
            raise ValueError("in_area() chooses the locations itself: do not pass `location`")
        locations = LocationsComponent(self.client).in_area(bbox=bbox, center=center, radius=radius)
        size = max(1, int(self.in_area_batch_size))

        def deployments() -> Iterator[Deployment]:
            pks = sorted(location.pk for location in locations)  # read on the first row, not at the call
            for start in range(0, len(pks), size):
                yield from self.where(location=pks[start:start + size], **filters)

        return deployments()

    def create(
        self,
        deployment_code: str,
        research_project: int,
        start_date: str | datetime | None,
        validate: bool = True,
        **fields: Any,
    ) -> Deployment:
        """Create a deployment (**new API only**).

        Args:
            deployment_code: Code of the deployment; Trapper builds ``deployment_id`` from it and the location.
            research_project: Research project, as its pk or the object.
            start_date: Start, a ``datetime`` or ISO 8601 text. Without an offset it is the clock time at the
                location. Required by Trapper, though it may be ``None``.
            validate: Whether to give the answer as a :class:`Deployment`.
            **fields: ``location`` (pk or object) or ``location_id``, ``end_date``, ``camera_model``,
                ``bait_type``, ``feature_type``, ``tags``, ``managers``, ... as the API names them.

        Returns:
            The new deployment.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.BadRequestError: A value is refused; ``errors_for(field)`` says why.
            err.ForbiddenError: The account may not create deployments.

        Example::

            client.deployments.create("2024A", research_project=1, start_date="2024-03-01T10:00:00",
                                      location_id="don-01")
        """
        return self._create(
            {"deployment_code": deployment_code, "research_project": research_project,
             "start_date": start_date, **fields},
            validate,
        )

    def _deployment_upsert(
        self,
        deployment_code: str,
        research_project: int,
        location: int,
        fields: Dict[str, Any],
        change: bool,
        validate: bool,
    ) -> tuple[Deployment, bool]:
        require_new_api(self.client, "update_or_create" if change else "first_or_create")
        research_project = as_pk(research_project, ResearchProject, "research_project")
        location = as_pk(location, Location, "location")
        if location is None:
            raise ValueError("give the location of the deployment: with its code it is what identifies it")
        wanted = slugify(deployment_code)

        def lookup() -> Deployment | None:
            rows = self.where(
                research_project=research_project,
                location=location,
                filter_fn=lambda row: slugify(row.deployment_code or "") == wanted,
            )
            try:
                return rows.sole()
            except err.NotFoundError:
                return None

        def create() -> Deployment:
            if "start_date" not in fields:
                raise ValueError(f"deployment {deployment_code!r} does not exist: start_date is needed to create it")
            data = dict(fields)
            return self.create(
                deployment_code, research_project, data.pop("start_date"),
                validate=validate, location=location, **data,
            )

        return self._upsert(lookup, create, fields, change, validate)

    def first_or_create(
        self,
        deployment_code: str,
        research_project: int,
        location: int,
        validate: bool = True,
        **fields: Any,
    ) -> tuple[Deployment, bool]:
        """Give the deployment with a code at a location, creating it if there is none (**new API only**).

        Trapper tells deployments apart by their code and their location, compared slugified, and so does this. It is
        not atomic.

        Args:
            deployment_code: Code of the deployment.
            research_project: Research project, as its pk or the object.
            location: Location, as its pk or the object.
            validate: Whether to give the answer as a :class:`Deployment`.
            **fields: Those of :meth:`create`. ``start_date`` is needed to create it. When it exists they are not used.

        Returns:
            The deployment, and whether it has just been created.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.MultipleResultsError: Several deployments of the location have the code.
            ValueError: It has to be created and ``start_date`` is missing.

        Example::

            deployment, created = client.deployments.first_or_create("2024A", 1, location=3, start_date="2024-03-01T10:00:00")
        """
        return self._deployment_upsert(deployment_code, research_project, location, fields, False, validate)

    def update_or_create(
        self,
        deployment_code: str,
        research_project: int,
        location: int,
        validate: bool = True,
        **fields: Any,
    ) -> tuple[Deployment, bool]:
        """Create the deployment with a code at a location, or change the one that exists (**new API only**).

        Trapper tells deployments apart by their code and their location, compared slugified, and so does this. It is
        not atomic.

        Args:
            deployment_code: Code of the deployment.
            research_project: Research project, as its pk or the object.
            location: Location, as its pk or the object.
            validate: Whether to give the answer as a :class:`Deployment`.
            **fields: Those of :meth:`create`. ``start_date`` is needed to create it. When it exists they are all written to it.

        Returns:
            The deployment, and whether it has just been created.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.MultipleResultsError: Several deployments of the location have the code.
            ValueError: It has to be created and ``start_date`` is missing.

        Example::

            deployment, created = client.deployments.update_or_create("2024A", 1, location=3, start_date="2024-03-01T10:00:00")
        """
        return self._deployment_upsert(deployment_code, research_project, location, fields, True, validate)

    @takes_pk(pk=Deployment)
    def update(self, pk: int | Deployment, validate: bool = True, **fields: Any) -> Deployment:
        """Change the given fields of a deployment (**new API only**).

        Trapper rebuilds ``deployment_id`` as ``<deployment_code>-<location_id>`` on every change, so one that was
        imported with an ID of another form is renamed, whatever the field.

        Args:
            pk: Deployment, as its pk or the object.
            validate: Whether to give the answer as a :class:`Deployment`.
            **fields: Those of :meth:`create` but ``research_project``. ``tags`` and ``managers`` replace the
                lists.

        Returns:
            The deployment as it is now.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            ValueError: No field is given.

        Example::

            client.deployments.update(7, comments="battery changed", correct_setup=True)
        """
        return self._update(pk, fields, validate)

    @takes_pk(pk=Deployment)
    def delete(self, pk: int | Deployment, cascade: bool = False) -> str | None:
        """Delete a deployment (**new API only**).

        Args:
            pk: Deployment, as its pk or the object.
            cascade: Also delete its resources and the collections uploaded to it. This cannot be undone.

        Returns:
            ``None`` without ``cascade`` (it is deleted when this returns). With it, the id of the background
            task that deletes everything.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.ConflictError: It has resources and ``cascade`` is ``False``, or the cascade would delete
                approved work of volunteers.

        Example::

            client.deployments.delete(7)
        """
        require_new_api(self.client, "delete")
        response = self.client.delete(f"{self.endpoint}{pk}/", query={"cascade": "true"} if cascade else None)
        return response.json()["task_id"] if response.status_code == 202 else None

    @takes_pk(pk=Deployment)
    def shift_timestamps(
        self,
        pk: int | Deployment,
        offset: int | timedelta,
        media_type: Literal["I", "V", "A"] | None = None,
    ) -> Dict[str, Any]:
        """Add an offset to the recording times of a deployment's media (**new API only**).

        The media are moved when this returns; their classifications are re-dated and the sequences rebuilt later,
        in a background task. Calling it twice moves them twice.

        Args:
            pk: Deployment, as its pk or the object.
            offset: Seconds (negative moves them earlier) or a ``timedelta``, in whole seconds.
            media_type: Only the images (``"I"``), videos (``"V"``) or audio (``"A"``).

        Returns:
            ``{"task_id": ..., "message": ...}``; the message says how many media moved.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            ValueError: The offset is not a whole number of seconds.

        Example::

            client.deployments.shift_timestamps(7, timedelta(hours=-1))
        """
        require_new_api(self.client, "shift_timestamps")
        seconds = offset.total_seconds() if isinstance(offset, timedelta) else offset
        if seconds != int(seconds):
            raise ValueError("shift_timestamps(): the offset is a whole number of seconds")
        body: Dict[str, Any] = {"time_offset": int(seconds)}
        if media_type is not None:
            body["media_type"] = media_type
        return self.client.post(f"{self.endpoint}{pk}/shift-timestamps/", body=body).json()

    import_endpoint = "geomap/deployment/import/"
    #: Trapper v2 moved the import forms into the Django admin.

    def preview_import(
        self,
        file: str | Path,
        timezone: str,
        research_project: int | ResearchProject,
        update: bool = False,
        create_locations: bool = False,
        ignore_dst: bool = False,
    ) -> ImportPreview:
        """Say what ``import_deployments()`` would do with a CSV, without sending it.

        It checks the table as :func:`~trapper_client.validation.validate_deployments_csv` does, and compares it with the
        deployments and the locations that the research project has, as Trapper's importer does:

        * without ``update``, a ``deploymentID`` that exists already makes it refuse the whole table;
        * with ``update``, each ``_id`` must be a deployment of the project, and the row updates it (the preview does not
          compare the values, so it does not say which fields change or whether any does);
        * without ``create_locations``, each ``locationID`` must be a location of the project, and they must have the
          time zone and the ``ignore_DST`` of the import (the new API tells them; v1 does not, so that is not checked);
        * with ``create_locations``, a ``locationID`` that exists already makes it refuse the whole table.

        It reads the project's deployments and locations (one listing each) and writes nothing.

        Args:
            file: The CSV, as ``import_deployments()`` takes it.
            timezone: The time zone given to the import.
            research_project: The research project the import is for, as its pk or the object.
            update: As in ``import_deployments()``.
            create_locations: As in ``import_deployments()``.
            ignore_dst: As in ``import_deployments()``.

        Returns:
            An :class:`~trapper_client.import_preview.ImportPreview`: one :class:`~trapper_client.import_preview.RowPlan`
            per row (``create`` or ``update`` only if the whole table is ok; ``refused`` for a row with an error,
            ``blocked`` for the others) and the findings in ``report``. ``bool(preview)`` is whether Trapper would take
            the table.

        Raises:
            TypeError: ``research_project`` is not a primary key.

        Example::

            preview = client.deployments.preview_import("deployments.csv", "Europe/Madrid", research_project=7)
            print(preview)
        """
        pk = as_pk(research_project, ResearchProject, "research_project")
        if not isinstance(pk, int):
            raise TypeError("preview_import(): give the research project as its primary key or the object")
        # with update only the pk matters, so a deployment with no deployment_id still counts
        deployments = {row.pk: row.deployment_id or "" for row in self.where(research_project=pk, page_size=500)}
        locations = {row.location_id: (row.timezone, row.ignore_DST)
                     for row in self.client.locations.where(research_project=pk, page_size=500) if row.location_id}
        return preview_deployments_table(
            file, deployments=deployments, locations=locations, timezone=timezone, update=update,
            create_locations=create_locations, ignore_dst=ignore_dst)

    def import_deployments(
        self,
        file: str | Path,
        timezone: str,
        research_project: int | str,
        classification_project: int | str | None = None,
        update: bool = False,
        create_locations: bool = False,
        ignore_dst: bool = False,
        split: bool = False,
        delay: float = 1.0,
        chunk_size: int = DEFAULT_MAX_CHUNK_BYTES,
        retry_attempts: int = 3,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 10.0,
        retry_ambiguous: bool = False,
        raise_on_error: bool = True,
        progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
        check_table: bool = False,
        apply_capture_method: bool = False,
        import_timeout: float = 300.0,
    ) -> bool:
        """Import deployments from a CSV file.

        On the new API this posts the file to ``api/v2/deployments/import/`` with the token: no session login nor
        staff account is needed, and a refused table raises ``BadRequestError`` with one item per error in
        ``errors``. The rest of this description is about Trapper v1, whose deployments API is read-only, so this simulates the classic
        Trapper web UI's ``geomap/deployment/import/`` form instead — a plain
        Django ``FormView`` behind ``LoginRequiredMixin``, authenticated with
        cookies/CSRF rather than the API's token auth (see
        :meth:`~trapper_client.api_client_base.APIClientBase.session_login`).
        Requires ``user_name``/``user_password`` to be configured on the
        client, with ``user_name`` set to the account's *email* address
        (this server only accepts email as the login identifier).

        Because this is a server-rendered HTML view, not a JSON API, failure
        details (invalid columns, bad rows, ...) come back embedded in an
        HTML error page rather than structured data — this method does a
        best-effort extraction of the error text (see
        :meth:`~trapper_client.api_client_base.APIClientBase._extract_html_error_text`),
        including the per-row/per-field validation messages from the
        frictionless report the server embeds as JSON for CSV-structure
        failures (e.g. a ``deploymentID``/``locationID`` that already
        exists), when present. It still can't turn that into a structured
        report object the way :meth:`ClassificationsComponent.import_classifications`
        does for its proper REST endpoint — you get a joined string of messages.

        On Trapper v2 the form is the import action of the Django admin
        (``admin/geomap/deployment/import-deployments/``); the same arguments apply. The account must be a
        staff user with the add permission, and the server imports
        asynchronously, so ``True`` means the table was validated and queued.

        Warning:
            This is a workaround, not a stable integration: it depends on an
            unversioned HTML form (``geomap/deployment/import/``) rather than
            a documented API contract, so a Trapper change to that page
            (field names, added steps, a different success/failure response)
            can break it silently. Prefer
            :meth:`ClassificationsComponent.import_classifications` (a real,
            token-authenticated REST endpoint) as the model for what a
            properly supported import should look like, if the server ever
            exposes one for deployments too.

        Args:
            file: Path to the deployments CSV file (comma-separated).
            timezone: IANA timezone name used to process each deployment's
                ``start``/``end`` timestamps (e.g. ``"Europe/Madrid"``).
                Required by the server form (unlike locations, there is no
                default here).
            research_project: Research project PK to attach imported
                deployments to. The server's ``DeploymentImportForm`` declares
                this field ``required=False`` but its
                ``clean_research_project()`` rejects a missing value — it's
                required in practice, so this method requires it too rather
                than letting the server reject it with a 200 (form
                re-render), which is easy to mistake for success if you're
                only checking the status code.
            classification_project: Optional classification project PK to
                link all imported deployments to.
            update: Update existing deployments instead of creating new ones.
                Requires an ``_id`` column with existing PKs in the CSV.
            create_locations: Auto-create locations referenced by the CSV.
                Requires ``locationID``, ``longitude``, and ``latitude``
                columns in the CSV.
            ignore_dst: Whether camera traps at locations created by this
                import ignore Daylight Saving Time.
            split: Instead of uploading ``file`` in one request, split it
                into several smaller, self-contained CSV chunks (each
                repeating the header row) and import them one request at a
                time, sleeping ``delay`` seconds between uploads. There is no
                real chunked/resumable upload protocol on this endpoint (see
                :mod:`trapper_client.csv_chunking`) — this is a workaround
                for servers that reject or time out on very large single-file
                uploads, not a faster or more efficient way to import.

                Caution with ``create_locations=True``: each chunk is
                imported as an independent request, so if the same
                ``locationID`` appears in more than one chunk, the server
                will attempt to create that location again in each chunk
                that references it — it does not know about locations
                created by a previous chunk. Only combine ``split`` with
                ``create_locations`` if you know each ``locationID`` in the
                file falls within a single chunk, or pre-create the
                locations separately and import with
                ``create_locations=False`` instead.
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
            progress_callback: ``callback(event, data)`` with the standard events of
                :mod:`trapper_client.progress` (task ``"import"``, counted in ``"chunks"``: one when ``split=False``).
            raise_on_error: Whether to raise when the server doesn't confirm
                success (i.e. the response isn't the expected redirect). With
                ``split=True``, raises as soon as one chunk fails rather than
                uploading the rest.
            check_table: Check the CSV here first, with
                :func:`~trapper_client.validation.validate_deployments_csv`, and raise ``ValueError`` before sending
                anything if it has an error (a date that cannot be read, an end before the start, a repeated
                ``deploymentID``...). Overlapping deployments at one location are only a warning and do not stop it.
                It cannot know the project's locations; to check those too, call that function with ``locations=``.
            apply_capture_method: **New API only.** Trapper's importer ignores the ``captureMethod`` column, so
                every imported deployment is ``activityDetection``. With ``True``, the call waits for the import task
                and then sets the capture method of the deployments from that column (``activityDetection`` or
                ``timeLapse``; an empty cell leaves it as it is) with :meth:`update`, one request each. Such an update
                renames a deployment whose ``deploymentID`` does not end with ``-<locationID>``, so a table where that
                would happen is refused. With
                ``split=True`` it does so after each chunk. With ``raise_on_error=False``, a failure of the task or of
                an update, or a timeout, gives ``False``.
            import_timeout: Seconds to wait for each import task with ``apply_capture_method=True``. Ignored otherwise.

        Returns:
            ``True`` on success (the server responds with a redirect, as the
            classic UI does after a successful import — for every chunk, when
            ``split=True``). ``False`` when ``raise_on_error=False`` and the
            import (or, with ``split=True``, any one chunk of it) did not
            succeed.

        Raises:
            err.APIError: If the import fails and ``raise_on_error=True``.
            err.UnsupportedVersionError: ``apply_capture_method=True`` on Trapper v1 or on v2 without the new API.
            err.TaskFailedError: With ``apply_capture_method=True``, the import task failed.
            TimeoutError: With ``apply_capture_method=True``, the task had not ended after ``import_timeout``
                seconds. The import may still finish; the capture methods are not set.
            err.CaptureMethodError: The deployments were imported, but some capture methods could not be set;
                ``pending`` says which.
            ValueError: With ``apply_capture_method=True``, the CSV has no ``captureMethod`` column, a value
                that is neither of the two, or a row whose deployment would be renamed (nothing is sent). With ``check_table=True``, the CSV has an error. If session credentials are not configured (see
                :meth:`~trapper_client.api_client_base.APIClientBase.session_login`).

        Example::

            client.deployments.import_deployments(
                file="/tmp/deployments.csv",
                timezone="Europe/Madrid",
                research_project=7,
                create_locations=True,
            )

            # A very large CSV, uploaded in <=512 KiB chunks, 2s apart:
            client.deployments.import_deployments(
                file="/tmp/huge_deployments.csv",
                timezone="Europe/Madrid",
                research_project=7,
                split=True,
                delay=2,
            )
        """
        if check_table:
            validate_deployments_csv(file, create_locations=create_locations, update=update).raise_if_invalid()
        if apply_capture_method:
            require_new_api(self.client, "import_deployments(apply_capture_method=True)")
            read_capture_methods(file, update)  # a bad value is refused before anything is sent

        data: Dict[str, Any] = {
            "timezone": timezone,
            "research_project": research_project,
            "update": update,
            "create_locations": create_locations,
            "ignore_DST": ignore_dst,
        }
        if classification_project is not None:
            data["classification_project"] = classification_project

        retrying = retrying_for_chunk_upload(retry_attempts, retry_min_wait, retry_max_wait, retry_ambiguous)

        capture_timeout = import_timeout if apply_capture_method else None

        progress = Progress(progress_callback, "import", 1, "chunks")
        if not split:
            progress.start()
            ok = False
            try:
                ok = self._import_deployments_once(
                    data, csv_file=Path(file), raise_on_error=raise_on_error, retrying=retrying, capture_timeout=capture_timeout,
                )
                progress.advance(1, ok=ok)
                return ok
            finally:
                progress.finish(ok=ok)

        chunk_paths = split_csv_by_size(file, max_bytes=chunk_size)
        progress.start(total=len(chunk_paths))
        completed = False
        try:
            all_ok = True
            for i, chunk_path in enumerate(chunk_paths):
                ok = self._import_deployments_once(
                    data, csv_file=chunk_path, raise_on_error=raise_on_error, retrying=retrying, capture_timeout=capture_timeout,
                )
                all_ok = all_ok and ok
                progress.advance(1, chunk=i, ok=ok)
                if i < len(chunk_paths) - 1:
                    time.sleep(delay)
            completed = True
            return all_ok
        finally:
            progress.finish(ok=completed and all_ok)
            for chunk_path in chunk_paths:
                chunk_path.unlink(missing_ok=True)

    def _import_deployments_once(
        self,
        data: Dict[str, Any],
        csv_file: Path,
        raise_on_error: bool,
        retrying: Retrying,
        capture_timeout: float | None = None,
    ) -> bool:
        """Perform one import request for a single CSV file.

        With ``capture_timeout``, then wait for the import and set the capture methods of the file.
        """
        if is_ninja(self.client):
            if capture_timeout is None:
                return self._api_import(data, csv_file, csv_file.name, "text/csv", raise_on_error, retrying)
            rows = read_capture_methods(csv_file, bool(data["update"]))
            accepted: list = []
            if not self._api_import(data, csv_file, csv_file.name, "text/csv", raise_on_error, retrying, accepted):
                return False
            try:
                apply_capture_methods(
                    self, accepted[0], rows, int(data["research_project"]), capture_timeout)
            except (err.APIError, TimeoutError):
                if raise_on_error:
                    raise
                return False
            return True

        with ExitStack() as stack:
            fh = stack.enter_context(csv_file.open("rb"))
            files = {"csv_file": (csv_file.name, fh, "text/csv")}

            def _do_request():
                # Rewind before every attempt: a retry re-sends the same file
                # object, whose read position may have advanced past a
                # partial read from a prior attempt that timed out mid-upload.
                fh.seek(0)
                return self._import_post(data, files)

            response = retrying(_do_request)

        if self._import_accepted(response):
            return True

        if raise_on_error:
            raise self._import_error("Deployment", response)
        return False

    geojson_endpoint = versioned("api/deployments/geojson/", ninja="api/v2/deployments/geojson/")

    def geojson(
        self,
        classification_project: int | None = None,
        observation_type: str | list[str] | None = None,
        species: int | str | list[int | str] | None = None,
        start_date_gte: str | date | None = None,
        end_date_lte: str | date | None = None,
        refresh: bool = False,
        query: Dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Deployments as a GeoJSON ``FeatureCollection`` (**Trapper v2 only**).

        Replaces ``client.maps`` and ``client.locations_geojson``, which v2 removed. Each feature is a
        point whose ``properties`` follow the Camtrap DP shape (``deploymentID``, ``locationName``,
        ``deploymentStart``, ...). Only deployments the current user can access are returned.

        Args:
            classification_project: Keep deployments linked to this classification project, and
                scope ``observation_type`` / ``species`` to its classifications.
            observation_type: One value or a list (``"animal"``, ``["animal", "human"]``): keep
                deployments with at least one classification of that type.
            species: One species primary key or a list: keep deployments where it was classified.
            start_date_gte: Deployments that start on or after this date (``YYYY-MM-DD``).
            end_date_lte: Deployments that end on or before this date.
            refresh: Bypass the server's one-hour cache for this query and rebuild it.
            query: Extra query parameters.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            The GeoJSON payload as a ``dict``.

        Raises:
            err.UnsupportedVersionError: On Trapper v1 (use ``client.locations_geojson`` there).

        Example::

            fc = client.deployments.geojson(classification_project=2, species=[3, 7])
            for feature in fc["features"]:
                lon, lat = feature["geometry"]["coordinates"]
                print(feature["properties"]["deploymentID"], lon, lat)
        """
        self._require_version("v2", feature="deployments.geojson (api/deployments/geojson/)")

        def csv(value: Any) -> Any:
            return ",".join(str(v) for v in value) if isinstance(value, (list, tuple, set)) else value

        q = dict(query or {})
        q.update(kwargs)
        for key, value in {
            "classification_project": classification_project,
            "observation_type": csv(observation_type),
            "species": csv(species),
            "start_date_gte": start_date_gte.isoformat() if isinstance(start_date_gte, date) else start_date_gte,
            "end_date_lte": end_date_lte.isoformat() if isinstance(end_date_lte, date) else end_date_lte,
        }.items():
            if value is not None:
                q[key] = value
        if refresh:
            q["refresh"] = 1
        return self._unwrap_feature_collection(self.client.get(self.geojson_endpoint, query=self._ninja_names(q)))

    def where_by_collection_with_counts(
        self,
        collection_id: int,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        max_workers: int = 8,
        **kwargs: Any,
    ) -> list[tuple[Deployment, int]]:
        """Deployments with at least one resource in a collection, with their counts.

        Each deployment comes with how many resources it has there.

        Trapper v1 and v2's deployment API can't filter by collection, but their
        resource API can filter by collection AND deployment at once — so
        every candidate deployment (whatever :meth:`where` returns for
        ``query``/``kwargs``) is checked with one single-item resource
        request, ``max_workers`` of them at a time. The new API has a
        ``collections`` filter on the list: only the deployments with a
        resource in the collection are candidates, and each is asked for its count. Narrow the candidates
        (``research_project=...`` is the usual one): with no filter, every
        deployment on the server is checked.

        Args:
            collection_id: Collection primary key (the storage collection's
                own pk — ``collection_id`` in a classification project's
                collection list).
            query: Base query parameters for the candidate deployments.
            page_size: Page size used to list the candidates.
            max_workers: How many resource requests run in parallel.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``(deployment, resource count)`` pairs, in candidate order.
        """
        ninja = is_ninja(self.client)
        if ninja:
            # the new API filters the deployments by collection itself: only those with resources in it are checked
            kwargs = {**kwargs, "collections": collection_id}
        candidates = list(self.where(query=query, page_size=page_size, **kwargs))

        def resources_in_collection(deployment: Deployment) -> int:
            data = self.client.get(
                self.client.resources.endpoint if ninja else ResourcesComponent.endpoint,
                query={"collections": collection_id, ("deployment" if ninja else "deployments"): deployment.pk,
                       "page_size": 1},
            )
            return int((data.get("pagination") or {}).get("count") or 0)

        counts: dict[int, int] = {}
        for (position, _), count, error in run_concurrently(
            enumerate(candidates), lambda job: resources_in_collection(job[1]), max_workers,
        ):
            if error is not None:
                raise error
            counts[position] = count
        return [(deployment, counts[position]) for position, deployment in enumerate(candidates) if counts[position]]

    def where_by_collection(
        self,
        collection_id: int,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        max_workers: int = 8,
        **kwargs: Any,
    ) -> list[Deployment]:
        """Deployments with at least one resource in a collection.

        See :meth:`where_by_collection_with_counts`, which this wraps (and whose
        advice about narrowing the candidates applies here too).

        Returns:
            The matching deployments, in candidate order.
        """
        return [
            deployment
            for deployment, _ in self.where_by_collection_with_counts(
                collection_id, query=query, page_size=page_size, max_workers=max_workers, **kwargs,
            )
        ]

    def export_by_collection(
        self,
        collection_id: int,
        query: Dict[str, Any] | None = None,
        file: str | Path | None = None,
        max_workers: int = 8,
        **kwargs: Any,
    ) -> Path | list[DeploymentExport]:
        """Export the deployments with at least one resource in a collection.

        Exports the candidate deployments (``query``/``kwargs``, same as
        :meth:`where_by_collection`) and keeps only those :meth:`where_by_collection`
        finds in the collection.

        Args:
            collection_id: Collection primary key.
            query: Base query parameters for the candidate deployments.
            file: Output CSV file path. If ``None``, returns a list of models.
            max_workers: How many resource requests run in parallel.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``Path`` to the generated CSV when ``file`` is provided,
            otherwise ``list[DeploymentExport]``.
        """
        if is_ninja(self.client):
            rows = self.export(query=query, file=None, **{**kwargs, "collections": collection_id})
        else:
            in_collection = {
                deployment.pk
                for deployment in self.where_by_collection(collection_id, query=query, max_workers=max_workers, **kwargs)
            }
            rows = [row for row in self.export(query=query, file=None, **kwargs) if row.pk in in_collection]
        if file is None:
            return rows
        output_path = self.client._select_file(file)
        self.client._write_csv([csv_row(row) for row in rows], output_path)
        return output_path

    @takes_pk(deployment_pk=Deployment)
    def download_resources(
        self,
        deployment_pk: int | Deployment,
        directory: str | Path,
        kind: Literal["original", "preview", "thumbnail"] = "original",
        filter_fn: Callable[[Any], bool] | None = None,
        skip_existing: bool = True,
        on_error: Literal["continue", "raise"] = "continue",
        progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 10.0,
        max_workers: int = 1,
        manifest: bool | str | Path | None = None,
        **filters: Any,
    ) -> DownloadReport:
        """Download the files of the resources of a deployment into ``<directory>/<deployment_id>/``.

        The resources of the deployment are listed with ``resources.where(deployments=deployment_pk, **filters)`` and each one is
        saved with :meth:`ResourcesComponent.download` (see :meth:`ResourcesComponent.download_many` for the file names,
        the report and the errors): a file that is already in the folder is skipped, so a run can be repeated, and a
        failure does not stop the others. The credentials are those of :meth:`ResourcesComponent.download` (a token is
        enough on v2; v1 needs ``user_name``/``user_password``).

        Args:
            deployment_pk: Deployment primary key. (It is not called ``pk`` because ``pk`` is also a filter of the resource
                list, which this method passes on: ``pk=[1, 2]`` chooses resources.)
            directory: Where the folder of the deployment goes.
            kind: ``"original"``, ``"preview"`` or ``"thumbnail"``.
            filter_fn: ``predicate(resource) -> bool`` applied on the client to choose which resources, for what the
                server cannot filter (``lambda r: r.date_recorded.hour < 6``).
            skip_existing: Leave alone the files that are already there.
            on_error: ``"continue"`` (default) or ``"raise"`` at the first failure.
            progress_callback: ``callback(event, data)`` for each file (see :meth:`ResourcesComponent.download_many`).
            retry_attempts: Attempts per file (see :meth:`ResourcesComponent.download`).
            retry_min_wait: Minimum backoff in seconds.
            retry_max_wait: Maximum backoff in seconds.
            max_workers: How many files are downloaded at once (see :meth:`ResourcesComponent.download_many`).
            manifest: ``True`` (``<folder>/.trapper-download.jsonl``) or a path: keep a record of the run, to continue
                it if it is interrupted (see :meth:`ResourcesComponent.download_many`).
            **filters: Any filter of the resource list: ``resource_type``, ``status``, ``rdate_from``/``rdate_to``,
                ``rtime_from``/``rtime_to``, ``tags``, ``species``, ``observation_type``, ``timestamp_error``,
                ``search``, ... (see ``client.resources``).

        Returns:
            A :class:`~trapper_client.components._downloads.DownloadReport`.

        Example::

            report = client.deployments.download_resources(
                12, "downloads/", rdate_from="2024-03-01", rdate_to="2024-03-31", resource_type="I",
            )
            print(report)                     # 40 downloaded, 0 already there, 0 failed, in downloads/don01-2024a

        Raises:
            ValueError: ``deployments`` is in the filters (the method chooses the deployment itself).
        """
        if "deployments" in filters or "deployment" in filters:
            raise ValueError("download_resources() chooses the deployment itself: do not pass `deployment`/`deployments`")
        deployment = self.find(deployment_pk)
        folder = Path(directory) / safe_filename(deployment.deployment_id, fallback=f"deployment-{deployment_pk}")
        resources = self.client.resources
        for paging in ("page", "page_size"):  # the method reads the pages itself
            filters.pop(paging, None)
        total = None if filter_fn else resources.get(page_size=1, deployments=deployment_pk, **filters).pagination.count
        return resources.download_many(
            resources.where(deployments=deployment_pk, filter_fn=filter_fn, page_size=100, **filters), folder, kind=kind,
            skip_existing=skip_existing, on_error=on_error, progress_callback=progress_callback, total=total,
            retry_attempts=retry_attempts, retry_min_wait=retry_min_wait, retry_max_wait=retry_max_wait,
            max_workers=max_workers, manifest=manifest,
        )

    def wait_for_import(
        self,
        deployment_ids: Iterable[str],
        timeout: float = 60.0,
        interval: float = 2.0,
        raise_on_timeout: bool = True,
    ) -> bool:
        """Wait until the imported deployments are visible through the API.

        Trapper v2 imports asynchronously: ``import_deployments()`` returning ``True`` only means the table was
        validated and queued. Neither version offers an API to query the import task, so this
        checks the outcome instead: it polls the list endpoint until every ID is there.

        Args:
            deployment_ids: The deployment IDs the import should create (the ``deploymentID`` column).
            timeout: Seconds to wait in total.
            interval: Seconds between polls.
            raise_on_timeout: Raise ``TimeoutError`` instead of returning ``False``.

        Returns:
            ``True`` once all of them exist; ``False`` on timeout when ``raise_on_timeout=False``.

        Raises:
            TimeoutError: Some IDs were still missing after ``timeout`` seconds.

        Example::

            client.deployments.import_deployments(file="deployments.csv", research_project=1, timezone="Europe/Madrid")
            client.deployments.wait_for_import(["DON01-2024A"])
        """
        return self._wait_for_ids(deployment_ids, "deployment_id", timeout, interval, raise_on_timeout, "deployment ID")

    #: Above this many pending deployments, ``wait_for_update`` exports all of them at once.
    _SEARCHES_PER_POLL = 5

    def wait_for_update(
        self,
        changes: Mapping[str, Mapping[str, Any]],
        timeout: float = 60.0,
        interval: float = 2.0,
        raise_on_timeout: bool = True,
    ) -> bool:
        """Wait until an update import (``import_deployments(update=True)``) has been applied.

        ``import_deployments()`` returns ``True`` as soon as the table is validated and queued: the changes
        land a moment later, and :meth:`wait_for_import` cannot tell, because the IDs already exist. This
        polls the export until every deployment has the values you expect.

        Args:
            changes: ``{deployment_id: {field: expected value}}``, with the field names of
                :class:`~trapper_client.schemas.DeploymentExport` (``camera_height``, ``habitat``, ``tags``,
                ...). Numbers are compared with a tolerance. The ID is the stored one: Trapper slugifies the
                ``deploymentID`` of an import (``"Don 01"`` is stored as ``"don-01"``).
            timeout: Seconds to wait in total.
            interval: Seconds between polls.
            raise_on_timeout: Raise ``TimeoutError`` instead of returning ``False``.

        Returns:
            ``True`` once every deployment has every expected value; ``False`` on timeout when
            ``raise_on_timeout=False``.

        Raises:
            ValueError: If a field is not a field of ``DeploymentExport`` (before any request).
            TimeoutError: Some values were still different after ``timeout`` seconds.

        Example::

            client.deployments.import_deployments(file="edited.csv", research_project=1, timezone="Europe/Madrid", update=True)
            client.deployments.wait_for_update({"don01-2024a": {"camera_height": 1.25, "habitat": "dehesa"}})
        """
        known = DeploymentExport.model_fields
        for deployment_id, expected in changes.items():
            unknown = sorted(f for f in expected if f not in known)
            if unknown:
                raise ValueError(f"{deployment_id}: not a field of DeploymentExport: {', '.join(unknown)}")

        def same(actual: Any, wanted: Any) -> bool:
            if isinstance(actual, float) or isinstance(wanted, float):
                try:
                    return math.isclose(float(actual), float(wanted), rel_tol=1e-9, abs_tol=1e-9)
                except (TypeError, ValueError):
                    return False
            return actual == wanted

        pending = {str(i): dict(e) for i, e in changes.items()}
        deadline = time.monotonic() + timeout
        while True:
            # One export per pending deployment, or a single one of all of them when there are many: each poll is
            # then at most _SEARCHES_PER_POLL requests, however many deployments are waited for.
            searches = list(pending) if len(pending) <= self._SEARCHES_PER_POLL else [None]
            for search in searches:
                try:
                    rows = self.export(file=None, **({"search": search} if search else {}))
                except err.BadRequestError:       # Trapper answers an empty export with a 400
                    rows = []
                for row in rows:
                    expected = pending.get(row.deployment_id)
                    if expected is not None and all(same(getattr(row, f), v) for f, v in expected.items()):
                        del pending[row.deployment_id]
            if not pending:
                return True
            if time.monotonic() >= deadline:
                if raise_on_timeout:
                    raise TimeoutError(
                        f"{len(pending)} deployment(s) not updated after {timeout:g}s: {', '.join(list(pending)[:10])}"
                    )
                return False
            time.sleep(interval)
