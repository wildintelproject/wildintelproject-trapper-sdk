# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /api/locations/ resource."""

from __future__ import annotations

import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator

from tenacity import Retrying

from trapper_client import err
from trapper_client._pk import as_pk, takes_pk
from trapper_client.components._annotations import require_new_api
from trapper_client.components._geomap_writes import GeomapWritesMixin
from trapper_client.import_preview import ImportPreview, preview_locations_table
from trapper_client.validation import slugify, validate_locations_csv
from trapper_client.components._web_forms import WebFormsMixin
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client.geo import distance_m, in_bbox
from trapper_client.progress import Progress
from trapper_client.csv_chunking import DEFAULT_MAX_CHUNK_BYTES, split_csv_by_size
from trapper_client.retry_utils import retrying_for_chunk_upload
from trapper_client.schemas import Location, LocationExport, ResearchProject


class LocationsComponent(GeomapWritesMixin, WebFormsMixin, TrapperComponent[Location]):
    """The locations (camera sites) of Trapper (``client.locations``).

    - ``GET /geomap/api/locations`` (and ``/{pk}``): the **list**, paginated and filterable.
    - ``GET /geomap/api/locations/export/``: the export as CSV, with the same filters.

    On the new API (v2) the routes are under ``api/v2/locations/``.

    On the new API :meth:`create`, :meth:`update`, :meth:`delete` and :meth:`import_locations` use its
    routes, with the token. The API of Trapper v1 cannot create locations: ``import_locations()`` simulates the
    web form ``geomap/location/import/`` there, with a session login (see
    :meth:`~trapper_client.api_client_base.APIClientBase.session_login`), and the other three raise
    ``UnsupportedVersionError``.

    **Filters**:

    | Parameter | Type | Description |
    |---|---|---|
    | name | text | Part of the name, ignoring case |
    | description | text | Part of the description, ignoring case |
    | owner | boolean | true = only the locations of the current user |
    | owners | list of PKs | Owners of the locations |
    | research_project | list of PKs | Research projects |
    | locations_map | list of PKs | Locations of a map |
    | deployments | list of PKs | Locations that have those deployments |
    | search | text | Location ID, name, description, county, city or owner's username |

    **Example::**

        for loc in client.locations.where(research_project=1):
            print(loc.location_id)

        # Inside a circle (filtered on the client)
        for loc in client.locations.in_area(center=(-6.44, 37.05), radius=5000):
            print(loc.location_id)

        client.locations.export(query={"research_project": 5}, file="project5_locations.csv")
    """

    endpoint = versioned("/geomap/api/locations", ninja="api/v2/locations/")

    # Checked against live Trapper v1 and v2: a parameter that is not here is ignored by the server.
    _V2_FILTERS = frozenset({
        "pk", "name", "description", "owner", "owners", "research_project", "deployments", "search",
        "location_id", "is_public", "ignore_DST", "coordinate_uncertainty", "date_created", "managers",
        "in_bbox",  # v2 only: v1's list ignores it
    })
    # v1 has the map, the address fields and research_projects_member (the new API dropped it), and no in_bbox on the list; the new API (v2) is not checked here
    known_filters = {
        "v1": (_V2_FILTERS - {"in_bbox"}) | {"locations_map", "country", "state", "county", "city", "research_projects_member"},
    }
    export_endpoint = versioned("/geomap/api/locations/export/", ninja="api/v2/locations/export/")
    export_is_file_on_ninja = True
    schema = Location
    supports_find_many = True
    export_schema = LocationExport

    def in_area(
        self,
        bbox: tuple[float, float, float, float] | None = None,
        center: tuple[float, float] | None = None,
        radius: float | None = None,
        **filters: Any,
    ) -> Iterator[Location]:
        """Iterate over the locations inside an area, filtering on the client.

        Trapper's location list has no usable spatial filter: Trapper v1 **ignores** ``in_bbox`` and
        ``radius`` silently and returns every location, and v2 applies ``in_bbox`` but ignores ``radius``; the
        new API (ninja) applies both (``radius`` is ``longitude,latitude,metres``).
        So this fetches the locations that match ``filters`` and keeps those whose coordinates fall in the
        area (see :attr:`Location.longitude`). On v2 and the new API a box that does not cross the antimeridian is also
        sent to the server as ``in_bbox`` (and, on the new API, a circle as ``radius``), so that fewer pages are read; on v1 it reads every page: on a big
        server, narrow it down with ``filters`` such as ``research_project``. A location whose coordinates
        cannot be read is left out.

        Give a bounding box, a circle, or both (a location must then be inside both).

        Args:
            bbox: ``(min_lon, min_lat, max_lon, max_lat)``, edges included. ``min_lon > max_lon`` crosses
                the antimeridian.
            center: ``(longitude, latitude)`` of the circle, longitude first, like Trapper.
            radius: Radius of the circle in **metres**; needs ``center``.
            **filters: Any filter of :meth:`where` (``research_project``, ``owner``, ``search``, ...).

        Raises:
            ValueError: if no area is given, if ``center`` and ``radius`` are not given together, or if
                a coordinate is out of range or ``radius`` is negative.

        Example:
            ``client.locations.in_area(center=(-6.44, 37.05), radius=5000, research_project=3)``

        Returns:
            A lazy iterator over the matching :class:`Location` rows.
        """
        if bbox is None and center is None and radius is None:
            raise ValueError("give an area: bbox, or center and radius")
        if (center is None) != (radius is None):
            raise ValueError("center and radius go together")
        if bbox is not None:
            if len(bbox) != 4:
                raise ValueError("bbox is (min_lon, min_lat, max_lon, max_lat)")
            min_lon, min_lat, max_lon, max_lat = bbox
            if not (-180 <= min_lon <= 180 and -180 <= max_lon <= 180
                    and -90 <= min_lat <= 90 and -90 <= max_lat <= 90):
                raise ValueError("bbox out of range: longitude within ±180 and latitude within ±90")
            if min_lat > max_lat:
                raise ValueError("bbox: min_lat is greater than max_lat")
        if center is not None:
            if len(center) != 2 or not (-180 <= center[0] <= 180 and -90 <= center[1] <= 90):
                raise ValueError("center is (longitude, latitude), within ±180 and ±90")
            if not radius >= 0:  # also refuses NaN, which no distance exceeds
                raise ValueError("radius cannot be negative (nor NaN)")

        def inside(loc: Location) -> bool:
            lon, lat = loc.longitude, loc.latitude
            if lon is None or lat is None:
                return False
            if bbox is not None and not in_bbox(lon, lat, bbox):
                return False
            if center is not None and distance_m(center[0], center[1], lon, lat) > radius:
                return False
            return True

        if (
            bbox is not None
            and bbox[0] <= bbox[2]
            and "in_bbox" not in filters
            and self.client.server_version == "v2"
        ):
            filters["in_bbox"] = ",".join(repr(float(v)) for v in bbox)
        if center is not None and "radius" not in filters and is_ninja(self.client):
            # The new API filters by circle too, on the spheroid: ask for 1 % more, so that the client's own
            # distance (on a sphere) is the one that decides at the edge.
            filters["radius"] = f"{float(center[0])!r},{float(center[1])!r},{float(radius) * 1.01!r}"
        return iter(self.where(filter_fn=inside, **filters))

    def create(
        self,
        location_id: str,
        longitude: float,
        latitude: float,
        research_project: int,
        validate: bool = True,
        **fields: Any,
    ) -> Location:
        """Create a location (**new API only**).

        Args:
            location_id: Identifier, unique within the research project. Trapper stores it slugified.
            longitude: WGS 84 degrees.
            latitude: WGS 84 degrees.
            research_project: Research project, as its pk or the object.
            validate: Whether to give the answer as a :class:`Location`.
            **fields: ``name``, ``description``, ``coordinate_uncertainty``, ``timezone`` (inferred from the
                coordinates when left out), ``ignore_dst``, ``is_public``, ``managers``.

        Returns:
            The new location.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.BadRequestError: A value is refused; ``errors_for(field)`` says why.
            err.ForbiddenError: The account may not create locations.

        Example::

            client.locations.create("don-07", -6.44, 37.05, research_project=1, name="Marisma")
        """
        return self._create(
            {"location_id": location_id, "longitude": longitude, "latitude": latitude,
             "research_project": research_project, **fields},
            validate,
        )

    def _location_upsert(
        self, location_id: str, research_project: int, fields: Dict[str, Any], change: bool, validate: bool
    ) -> tuple[Location, bool]:
        require_new_api(self.client, "update_or_create" if change else "first_or_create")
        research_project = as_pk(research_project, ResearchProject, "research_project")
        wanted = slugify(location_id)

        def lookup() -> Location | None:
            rows = self.where(
                research_project=research_project,
                location_id=wanted,  # the server matches a part: the condition below is the exact one
                filter_fn=lambda row: row.location_id == wanted,
            )
            try:
                return rows.sole()
            except err.NotFoundError:
                return None

        def create() -> Location:
            missing = [name for name in ("longitude", "latitude") if name not in fields]
            if missing:
                raise ValueError(f"location {wanted!r} does not exist: {' and '.join(missing)} needed to create it")
            data = dict(fields)
            return self.create(
                location_id, data.pop("longitude"), data.pop("latitude"), research_project, validate=validate, **data
            )

        return self._upsert(lookup, create, fields, change, validate)

    def first_or_create(
        self,
        location_id: str,
        research_project: int,
        validate: bool = True,
        **fields: Any,
    ) -> tuple[Location, bool]:
        """Give the location with an identifier in a research project, creating it if there is none (**new API only**).

        The identifier is compared as Trapper stores it (``"Don 07"`` is ``"don-07"``). It is not atomic.

        Args:
            location_id: Identifier of the location.
            research_project: Research project, as its pk or the object.
            validate: Whether to give the answer as a :class:`Location`.
            **fields: Those of :meth:`create`. ``longitude`` and ``latitude`` are needed to create it. When it exists they are not used.

        Returns:
            The location, and whether it has just been created.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.MultipleResultsError: Several locations have the identifier.
            ValueError: It has to be created and ``longitude`` or ``latitude`` is missing.

        Example::

            location, created = client.locations.first_or_create("don-07", 1, longitude=-6.44, latitude=37.05)
        """
        return self._location_upsert(location_id, research_project, fields, False, validate)

    def update_or_create(
        self,
        location_id: str,
        research_project: int,
        validate: bool = True,
        **fields: Any,
    ) -> tuple[Location, bool]:
        """Create the location with an identifier in a research project, or change the one that exists (**new API only**).

        The identifier is compared as Trapper stores it (``"Don 07"`` is ``"don-07"``). It is not atomic.

        Args:
            location_id: Identifier of the location.
            research_project: Research project, as its pk or the object.
            validate: Whether to give the answer as a :class:`Location`.
            **fields: Those of :meth:`create`. ``longitude`` and ``latitude`` are needed to create it. When it exists they are all written to it.

        Returns:
            The location, and whether it has just been created.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.MultipleResultsError: Several locations have the identifier.
            ValueError: It has to be created and ``longitude`` or ``latitude`` is missing.

        Example::

            location, created = client.locations.update_or_create("don-07", 1, longitude=-6.44, latitude=37.05)
        """
        return self._location_upsert(location_id, research_project, fields, True, validate)

    @takes_pk(pk=Location)
    def update(self, pk: int | Location, validate: bool = True, **fields: Any) -> Location:
        """Change the given fields of a location (**new API only**).

        Args:
            pk: Location, as its pk or the object.
            validate: Whether to give the answer as a :class:`Location`.
            **fields: Those of :meth:`create` but ``research_project``. ``longitude`` and ``latitude`` go
                together. ``managers`` replaces the list. ``None`` clears a field; ``timezone=None`` infers it
                from the coordinates, as does moving the location without giving it.

        Returns:
            The location as it is now.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            ValueError: No field is given.

        Example::

            client.locations.update(7, name="Marisma sur", is_public=True)
        """
        return self._update(pk, fields, validate)

    @takes_pk(pk=Location)
    def delete(self, pk: int | Location) -> None:
        """Delete a location that no deployment uses (**new API only**).

        Args:
            pk: Location, as its pk or the object.

        Raises:
            err.UnsupportedVersionError: On Trapper v1.
            err.ConflictError: Deployments use the location, which is kept.

        Example::

            client.locations.delete(7)
        """
        require_new_api(self.client, "delete")
        self.client.delete(f"{self.endpoint}{pk}/")

    import_endpoint = "geomap/location/import/"
    #: Trapper v2 moved the import forms into the Django admin.

    def preview_import(self, file: str | Path, research_project: int | ResearchProject) -> ImportPreview:
        """Say what ``import_locations()`` would do with a CSV, without sending it.

        It checks the table as :func:`~trapper_client.validation.validate_locations_csv` does, and compares it with the
        locations that the research project has: Trapper's import only **creates** locations, and refuses the whole
        table if a ``locationID`` (compared in its stored form) exists already. It reads the project's locations (one
        listing) and writes nothing.

        Args:
            file: The CSV, as ``import_locations()`` takes it (a GPX file is not previewed).
            research_project: The research project the import is for, as its pk or the object.

        Returns:
            An :class:`~trapper_client.import_preview.ImportPreview`: one :class:`~trapper_client.import_preview.RowPlan`
            per row (``create`` only if the whole table is ok; ``refused`` for a row with an error, ``blocked`` for the
            others) and the findings in ``report``. ``bool(preview)`` is whether Trapper
            would take the table.

        Raises:
            TypeError: ``research_project`` is not a primary key.

        Example::

            preview = client.locations.preview_import("locations.csv", research_project=7)
            print(preview)
            if preview:
                client.locations.import_locations("locations.csv", research_project=7, timezone="Europe/Madrid")
        """
        pk = as_pk(research_project, ResearchProject, "research_project")
        if not isinstance(pk, int):
            raise TypeError("preview_import(): give the research project as its primary key or the object")
        existing = [row.location_id for row in self.where(research_project=pk, page_size=500) if row.location_id]
        return preview_locations_table(file, existing)

    def import_locations(
        self,
        file: str | Path | None,
        research_project: int | str,
        timezone: str,
        gpx_file: str | Path | None = None,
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
    ) -> bool:
        """Import locations from a CSV file or from a GPX file (one of the two: Trapper refuses both).

        On the new API this posts the file to ``api/v2/locations/import/`` with the token: no session login nor
        staff account is needed, and a refused table raises ``BadRequestError`` with one item per error in
        ``errors``. The rest of this description is about Trapper v1, whose locations API is read-only, so this simulates the classic
        Trapper web UI's ``geomap/location/import/`` form instead — a plain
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
        failures (e.g. a ``locationID`` that already exists), when present.
        It still can't turn that into a structured report object the way
        :meth:`ClassificationsComponent.import_classifications` does for its
        proper REST endpoint — you get a joined string of messages.

        On Trapper v2 the form is the import action of the Django admin
        (``admin/geomap/location/import-locations/``); the same arguments apply. The account must be a
        staff user with the add permission, and the server imports
        asynchronously, so ``True`` means the table was validated and queued.

        Warning:
            This is a workaround, not a stable integration: it depends on an
            unversioned HTML form (``geomap/location/import/``) rather than a
            documented API contract, so a Trapper change to that page (field
            names, added steps, a different success/failure response) can
            break it silently. Prefer
            :meth:`ClassificationsComponent.import_classifications` (a real,
            token-authenticated REST endpoint) as the model for what a
            properly supported import should look like, if the server ever
            exposes one for locations too.

        Args:
            file: Path to the locations CSV file (comma-separated); ``None`` to import ``gpx_file``.
            research_project: Research project PK to attach imported locations
                to. The server's ``LocationImportForm`` declares this field
                ``required=False`` but its ``clean_research_project()``
                rejects a missing value — it's required in practice, so this
                method requires it too rather than letting the server reject
                it with a 200 (form re-render), which is easy to mistake for
                success if you're only checking the status code.
            timezone: IANA timezone name applied to all imported locations
                (e.g. ``"Europe/Madrid"``). The server form declares this
                optional too, but the importer persists locations via
                ``Location.objects.bulk_create()`` — which skips normal model
                validation — so an omitted/blank timezone can silently create
                locations with an invalid ``timezone`` value instead of
                failing loudly. That bad value can then crash *any* later
                request that serializes those rows (list/filter endpoints,
                the web UI's own location list) with an unrelated-looking
                500, long after the import "succeeded". This method requires
                it to avoid creating that kind of latent, hard-to-diagnose
                server-side corruption.
            gpx_file: Path to a GPX file, instead of ``file`` (pass ``file=None``). It is not split.
            ignore_dst: Whether camera traps at these locations ignore
                Daylight Saving Time.
            split: Instead of uploading ``file`` in one request, split it
                into several smaller, self-contained CSV chunks (each
                repeating the header row) and import them one request at a
                time, sleeping ``delay`` seconds between uploads. There is no
                real chunked/resumable upload protocol on this endpoint (see
                :mod:`trapper_client.csv_chunking`) — this is a workaround
                for servers that reject or time out on very large single-file
                uploads, not a faster or more efficient way to import.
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
                :func:`~trapper_client.validation.validate_locations_csv`, and raise ``ValueError`` before sending
                anything if it has an error (coordinates out of range, a repeated ``locationID``...). Warnings do
                not stop it. To see the findings without importing, call that function.

        Returns:
            ``True`` on success (the server responds with a redirect, as the
            classic UI does after a successful import — for every chunk, when
            ``split=True``). ``False`` when ``raise_on_error=False`` and the
            import (or, with ``split=True``, any one chunk of it) did not
            succeed.

        Raises:
            err.APIError: If the import fails and ``raise_on_error=True``.
            ValueError: With ``check_table=True``, the CSV has an error. If session credentials are not configured (see
                :meth:`~trapper_client.api_client_base.APIClientBase.session_login`),
                or if ``split=True`` is combined with ``gpx_file``.

        Example::

            client.locations.import_locations(
                file="/tmp/locations.csv",
                research_project=7,
                timezone="Europe/Madrid",
            )

            # A very large CSV, uploaded in <=512 KiB chunks, 2s apart:
            client.locations.import_locations(
                file="/tmp/huge_locations.csv",
                research_project=7,
                timezone="Europe/Madrid",
                split=True,
                delay=2,
            )
        """
        if (file is None) == (gpx_file is None):
            raise ValueError("give one of file (a CSV) or gpx_file: Trapper takes exactly one (file=None with a gpx_file)")
        if split and gpx_file is not None:
            raise ValueError("split=True is not supported together with gpx_file")
        if check_table and file is not None:
            validate_locations_csv(file).raise_if_invalid()

        data: Dict[str, Any] = {
            "research_project": research_project,
            "timezone": timezone,
            "ignore_DST": ignore_dst,
        }

        retrying = retrying_for_chunk_upload(retry_attempts, retry_min_wait, retry_max_wait, retry_ambiguous)

        progress = Progress(progress_callback, "import", 1, "chunks")
        if not split:
            progress.start()
            ok = False
            try:
                ok = self._import_locations_once(
                    data, csv_file=None if file is None else Path(file), gpx_file=gpx_file,
                    raise_on_error=raise_on_error, retrying=retrying,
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
                ok = self._import_locations_once(
                    data, csv_file=chunk_path, gpx_file=None,
                    raise_on_error=raise_on_error, retrying=retrying,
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

    def _import_locations_once(
        self,
        data: Dict[str, Any],
        csv_file: Path | None,
        gpx_file: str | Path | None,
        raise_on_error: bool,
        retrying: Retrying,
    ) -> bool:
        """Perform one import request for a single CSV or GPX file."""
        if is_ninja(self.client):
            if gpx_file is not None:
                path = Path(gpx_file)
                # The server reads the file as GPX when its name says so.
                name = path.name if path.name.lower().endswith(".gpx") else f"{path.name}.gpx"
                content_type = "application/gpx+xml"
            else:
                assert csv_file is not None  # one of the two files is always given
                path, name, content_type = csv_file, csv_file.name, "text/csv"
            return self._api_import(data, path, name, content_type, raise_on_error, retrying)

        files: Dict[str, Any] = {}
        handles = []
        with ExitStack() as stack:
            if csv_file is not None:
                fh = stack.enter_context(csv_file.open("rb"))
                files["csv_file"] = (csv_file.name, fh, "text/csv")
                handles.append(fh)

            if gpx_file is not None:
                gpx_path = Path(gpx_file)
                gpx_fh = stack.enter_context(gpx_path.open("rb"))
                files["gpx_file"] = (gpx_path.name, gpx_fh, "application/gpx+xml")
                handles.append(gpx_fh)

            def _do_request():
                # Rewind before every attempt: a retry re-sends the same file
                # object(s), whose read position may have advanced past a
                # partial read from a prior attempt that timed out mid-upload.
                for handle in handles:
                    handle.seek(0)
                return self._import_post(data, files)

            response = retrying(_do_request)

        if self._import_accepted(response):
            return True

        if raise_on_error:
            raise self._import_error("Location", response)
        return False

    def wait_for_import(
        self,
        location_ids: Iterable[str],
        timeout: float = 60.0,
        interval: float = 2.0,
        raise_on_timeout: bool = True,
    ) -> bool:
        """Wait until the imported locations are visible through the API.

        Trapper v2 imports asynchronously: ``import_locations()`` returning ``True`` only means the table was
        validated and queued. Neither version offers an API to query the import task, so this
        checks the outcome instead: it polls the list endpoint until every ID is there.

        Args:
            location_ids: The location IDs the import should create (the ``locationID`` column).
            timeout: Seconds to wait in total.
            interval: Seconds between polls.
            raise_on_timeout: Raise ``TimeoutError`` instead of returning ``False``.

        Returns:
            ``True`` once all of them exist; ``False`` on timeout when ``raise_on_timeout=False``.

        Raises:
            TimeoutError: Some IDs were still missing after ``timeout`` seconds.

        Example::

            client.locations.import_locations(file="locations.csv", research_project=1, timezone="Europe/Madrid")
            client.locations.wait_for_import(["don-01"])
        """
        return self._wait_for_ids(location_ids, "location_id", timeout, interval, raise_on_timeout, "location ID")
