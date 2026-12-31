# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /storage/api/resources/ resource."""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, Literal, Mapping

import httpx

from trapper_client import _web_session
from trapper_client import err
from trapper_client.components._concurrency import run_concurrently
from trapper_client.components._downloads import DEFAULT_MANIFEST, DownloadManifest, DownloadReport, safe_filename
from trapper_client.progress import Progress
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client._stream import check_not_proxied, save_stream
from trapper_client.retry_utils import retrying_for_download
from trapper_client.schemas import PaginatedResult, Resource
from trapper_client.api_query import APIQuery, LazyRows
from trapper_client._pk import as_pk, takes_pk
from trapper_client.api_client_base import with_pk
from trapper_client.components._annotations import require_new_api
from trapper_client.components._geomap_writes import write_body
from trapper_client.schemas import ClassifiedResource, Collection, Location, User


class ResourcesComponent(TrapperComponent[Resource]):
    """Component for the ``/storage/api/resources`` endpoint.

    Retrieve, filter, and export resource data from Trapper.

    **Main endpoints:**

    - ``GET /storage/api/resources``: Paginated resource list
    - ``GET /storage/api/resources/{pk}``: Single resource
    - ``GET /storage/api/resources/collection/{collection_id}``: Resources by collection
    - ``GET /storage/api/resources/collection/{collection_id}/{id}``: Single resource within a collection
    - ``GET /storage/api/resources/location/{location_pk}``: Resources by location
    - ``GET /storage/api/resources/location/{location_pk}/{id}``: Single resource at a location

    **Available filter parameters:**

    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | Parameter                  | Type                        | Description                                                  |
    +============================+=============================+==============================================================+
    | ``pk``                     | comma-separated PKs         | Filter by specific resource PKs                              |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``resource_type``          | choice                      | Filter by resource type                                      |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``status``                 | choice                      | Filter by resource status                                    |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``rdate_from``, ``rdate_to``| date                       | ``date_recorded`` range                                      |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``udate_from``, ``udate_to``| date                       | ``date_uploaded`` range                                      |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``rtime_from``, ``rtime_to``| HH:MM                      | Time-of-day range on ``date_recorded``                       |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``owner``                  | boolean                     | ``true`` = only resources owned/managed by current user      |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``locations_map``          | list of PKs                 | Filter via ``deployment__location`` (v1 only)                |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``collections``            | list of PKs                 | Filter by one or more collection PKs                         |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``deployments``            | repeatable PKs              | Filter by deployment PKs                                     |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``tags``                   | list of PKs (new API: names)| Filter by tag; on the new API a comma is part of the name    |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``observation_type``       | string                      | v1, v2: search for ``observation_type:<value>``              |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``species``                | repeatable                  | v1, v2: search for ``species_id:<value>``                    |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``timestamp_error``        | boolean                     | ``true`` = resources outside deployment's date range         |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``search``                 | string                      | v1, v2: search of name and data vectors                      |
    +----------------------------+-----------------------------+--------------------------------------------------------------+

    The lists (``pk``, ``locations_map``, ``collections``, ``deployments``, ``tags``, ``species``) can be a list
    or a comma-separated string; the SDK sends each one the way Trapper reads it. A parameter Trapper does not
    apply is ignored by the server, and the SDK warns (:class:`~trapper_client.err.UnknownFilterWarning`).
    ``deployment__isnull`` makes Trapper answer ``500``: it is not a usable filter.

    On the new API ``observation_type``, ``species`` and ``search`` are gone (the resources no longer carry
    classification results; read them with ``client.classification_results``), ``owners`` and
    ``has_original_backup`` are added, and the date and time filters read the camera's own day and clock.
    :meth:`update` changes a resource.

    **Examples:**

    Lazy iteration with filters::

        for res in client.resources.where(status="Public", deployments=12):
            print(res)

    Single page::

        page = client.resources.get(page=1, page_size=100, resource_type="I")

    Single item::

        item = client.resources.find(123)

    All resources by collection (lazy)::

        for res in client.resources.where_by_collection(collection_id=5):
            print(res)

    All resources by location (lazy)::

        for res in client.resources.where_by_location(location_pk=42):
            print(res)

    Single resource within a collection::

        res = client.resources.find_by_collection(collection_id=5, resource_id=123)

    Export all resources to CSV::

        client.resources.export(file="/tmp/resources.csv", status="Public")
    """

    endpoint = versioned("storage/api/resources", ninja="api/v2/resources/")
    #: Ordered by a key that is not unique on the old routes (issue #132), also by collection (a collection of 540
    #: resources paged by 10 gave 517 different ones on v1). The list by location is not paged: one plain list.
    unstable_order = True
    unstable_sub_routes = ("collection/",)
    schema = Resource
    supports_find_many = True

    # What each version applies (checked live on v1 and v2): a parameter that is not here is ignored.
    _COMMON_FILTERS = frozenset({
        "pk", "resource_type", "status", "rdate_from", "rdate_to", "udate_from", "udate_to", "rtime_from",
        "rtime_to", "owner", "collections", "deployments", "tags", "observation_type", "species",
        "timestamp_error", "search", "name", "deployment", "mime_type", "file_size", "token",
        "file_checksum_hash",
    })
    known_filters = {
        "v1": _COMMON_FILTERS | {"locations_map"},
        # the new API answers 400 to any other parameter, and has dropped ``token``, ``file_size``, ``temperature``,
        # ``pressure`` and ``file_width`` (model fields that were filters)
        "ninja": frozenset({
            "id", "name", "is_mine", "managers", "resource_type", "status", "mime_type", "extra_mime_type",
            "file_checksum_hash", "is_blurred", "deployment", "deployments", "has_deployment", "collections",
            "tags", "is_within_deployment", "rdate_from", "rdate_to", "udate_from",
            "udate_to", "rtime_from", "rtime_to", "owners", "has_original_backup",
        }),
    }
    broken_filters = {"deployment__isnull": "answers 500 (a server error) whatever the value"}
    #: The new API dropped the copy of the classification results that resources carried, and the filters on it.
    ninja_broken_filters = {
        name: "answers 400: read the results with client.classification_results (filter name= for the file name)"
        for name in ("species", "observation_type", "search")
    }

    #: Filters that Trapper reads from repeated parameters (``collections=2&collections=3``) ...
    _REPEATED_FILTERS = frozenset({"collections", "deployments", "tags", "species", "owners"})
    #: ... and the ones it reads from one comma-separated string (``pk=1,2,3``).
    _COMMA_FILTERS = frozenset({"pk", "locations_map"})

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Send the list filters the way Trapper reads each one, whichever way the caller gave them.

        ``deployments="1,2"`` is ignored by Trapper (every resource comes back), ``collections="2,3"`` is a
        400, ``pk=[1, 2]`` keeps one pk and ``locations_map=[1, 2]`` finds nothing; the opposite forms work.
        A list, a tuple, a set or a comma-separated string is accepted for all of them.
        """
        repeated = self._REPEATED_FILTERS
        if "tags" in query and is_ninja(self.client):  # names there: a comma is part of the name
            repeated = repeated - {"tags"}
            if isinstance(query["tags"], (tuple, set, frozenset)):
                query = {**query, "tags": list(query["tags"])}
        return self._normalize_lists(query, repeated=repeated, comma=self._COMMA_FILTERS)

    @takes_pk(pk=(Resource, ClassifiedResource,))
    def update(self, pk: int | Resource | ClassifiedResource, validate: bool = True, **fields: Any) -> Resource:
        """Change the given fields of a resource (**new API only**).

        Only a superuser and the resource's owner and managers may do it.

        Args:
            pk: Resource, as its pk or the object.
            validate: Whether to give the answer as a :class:`Resource`.
            **fields: ``name``, ``description``, ``status`` (``"Private"``, ``"Public"`` or ``"Archived"``), ``tags``
                (names; the list replaces the current ones), ``managers`` (the same), ``owner`` (only a superuser or
                the owner), ``temperature``, ``file_width``, ``file_height``, ``file_duration``, ``file_fps``,
                ``mime_type`` and ``resource_type`` (``"I"``, ``"V"`` or ``"A"``; it must match ``mime_type``, so
                a correction sends both). ``None`` clears ``description``, ``temperature`` and the ``file_*``
                measures. The file itself, the deployment and the recording time cannot be changed.

        Returns:
            The resource as it is now.

        Raises:
            err.UnsupportedVersionError: On Trapper v1, or a server of the new API without this route.
            ValueError: No field is given.

        Example::

            client.resources.update(29, description="Lynx at the pond", tags=["lynx"], status="Public")
        """
        require_new_api(self.client, "update")
        if not fields:
            raise ValueError("update(): give at least one field to change")
        if fields.get("owner") is not None:
            fields["owner"] = as_pk(fields["owner"], User, "owner")
        response = self.client.patch(f"{self.endpoint}{pk}/", body=write_body(fields))
        return self._to_model(with_pk(response.json()), validate)

    #: The view that serves the files of a resource. v1 needs a web session; the new API takes the API credentials.
    media_endpoint = "storage/resource/media/{pk}/{field}/"
    #: What each ``kind`` of :meth:`download` is called in that view.
    media_fields = {"original": "file", "preview": "pfile", "thumbnail": "tfile"}

    @takes_pk(pk=(Resource, ClassifiedResource,))
    def download(
        self,
        pk: int | Resource | ClassifiedResource,
        file: str | Path,
        kind: Literal["original", "preview", "thumbnail"] = "original",
        retry_attempts: int = 3,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 10.0,
        progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
    ) -> Path:
        """Save the file of a resource (its image or video) to disk.

        The REST API only lists resources: their files are served by a view that answers ``404`` both when the
        file does not exist and when the account has no permission to see it. The new API (v2) accepts the
        client's credentials there (the access token). On v1 the view does not, so this logs in with
        ``user_name``/``user_password`` (the account's *email* on servers that log in by email) like the imports
        do. The file is streamed to disk.
        Network failures and ``502``/``503``/``504`` answers are retried with exponential backoff (tenacity);
        any other answer is an error. The file is written to a temporary ``.part`` file first, so a failed
        download never leaves a half-written file where ``file`` should be.

        Warning:
            Not a stable API contract: it depends on an unversioned web view (``storage/resource/media/``).

        Args:
            pk: Resource primary key.
            file: Where to save it. If it is an existing directory, the file is saved in it as
                ``<pk>-<kind>`` plus the extension of its content type.
            kind: ``"original"`` (the file as it was uploaded), ``"preview"`` or ``"thumbnail"``. Trapper
                generates the last two, and a resource may not have them.
            retry_attempts: Attempts in total, the first one included (``1`` disables the retries).
            retry_min_wait: Minimum backoff in seconds.
            retry_max_wait: Maximum backoff in seconds.
            progress_callback: Told how many bytes came (``task="download"``, ``unit="bytes"``, the ``Content-Length`` as
                ``total``); ``tqdm_progress()`` and ``rich_progress()`` draw a bar from it. A retry starts it again.

        Returns:
            The ``Path`` of the saved file.

        Raises:
            ValueError: If ``kind`` is not one of the three, or the credentials are missing (v1 needs
                ``user_name``/``user_password``).
            err.NotFoundError: The file does not exist, or the account cannot see the resource.
            err.APIError: Any other failure, including a server that answers ``200`` with an empty body and
                an ``X-Accel-Redirect`` header, which is a Trapper that is not behind the proxy that serves
                its files.

        Example::

            path = client.resources.download(29, "images/")                    # the original
            thumb = client.resources.download(29, "thumb.jpg", kind="thumbnail")
        """
        if kind not in self.media_fields:
            raise ValueError(f"kind must be one of {', '.join(self.media_fields)}, not {kind!r}")
        self._ensure_supported()
        with_api_credentials = is_ninja(self.client)
        if not with_api_credentials:
            self.client.session_login()

        url = f"{self.client.base_url.rstrip('/')}/{self.media_endpoint.format(pk=pk, field=self.media_fields[kind])}"
        if str(file).endswith(("/", os.sep)):
            Path(file).mkdir(parents=True, exist_ok=True)  # "downloads/" is a directory, there or not
        retrying = retrying_for_download(retry_attempts, retry_min_wait, retry_max_wait)
        if with_api_credentials:
            return retrying(self._download_once, url, pk, kind, Path(file), progress_callback)
        session = _web_session.epoch(self.client)
        try:
            return retrying(self._download_once, url, pk, kind, Path(file), progress_callback)
        except (err.NotFoundError, err.UnauthorizedError, err.ForbiddenError):
            if not _web_session.renew(self.client, since=session):  # an expired session gets 404 too
                raise
            return retrying(self._download_once, url, pk, kind, Path(file), progress_callback)

    def _download_once(self, url: str, pk: int, kind: str, target: Path,
                       progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None) -> Path:
        """One attempt at :meth:`download`: stream to ``<target>`` through a ``.part`` file."""
        if is_ninja(self.client):
            headers, auth = self.client._auth()
            request = self.client._client.stream("GET", url, headers=headers, auth=auth)
        else:
            request = self.client._web_client.stream("GET", url)
        with request as response:
            status = response.status_code
            if status != 200:
                self._raise_download_error(response, pk, kind)
            check_not_proxied(response, f"resource {pk}")
            if target.is_dir():
                extension = mimetypes.guess_extension((response.headers.get("content-type") or "").split(";")[0].strip()) or ""
                target = target / f"{pk}-{kind}{'.jpg' if extension == '.jpe' else extension}"
            return save_stream(response, target, progress_callback)

    @staticmethod
    def _raise_download_error(response: httpx.Response, pk: int, kind: str) -> None:
        status = response.status_code
        if status in (502, 503, 504):
            raise err.TransientDownloadError(f"resource {pk}: the server answered {status}")
        if status == 404:
            raise err.NotFoundError(
                f"resource {pk} ({kind}): not found. The file does not exist (a preview or thumbnail may not "
                "have been generated), or the account has no permission to see the resource: Trapper answers "
                "404 in both cases",
                **err.problem_fields(response),
            )
        if status in (301, 302, 303, 307, 308):
            raise err.UnauthorizedError(f"resource {pk}: redirected to {response.headers.get('location')}: the web session is not valid")
        error = err.HTTP_ERRORS_MAP.get(status, err.APIError)
        raise error(f"resource {pk} ({kind}): the server answered {status}", **err.problem_fields(response))

    # ── collection sub-endpoint ───────────────────────────────────────────────

    def _in_collection(self, collection_id: int, query: Dict[str, Any] | None, kwargs: Dict[str, Any] | None = None) -> tuple[str, Dict[str, Any] | None]:
        """The endpoint and query that list the resources of one collection.

        Trapper v1 and v2 have a route for it (``.../collection/<pk>``); the new API filters the list
        (``?collections=<pk>``).
        """
        if is_ninja(self.client):
            given = {**(query or {}), **(kwargs or {})}.get("collections")
            if given is not None and [str(pk) for pk in self._as_list(given)] != [str(collection_id)]:
                raise ValueError(f"collections={given!r} would replace collection {collection_id}: leave it out")
            return self.endpoint, {**(query or {}), "collections": collection_id}
        return f"{self.endpoint.rstrip('/')}/collection/{collection_id}", query

    @takes_pk(collection_id=Collection)
    def where_by_collection(
        self,
        collection_id: int | Collection,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[Resource | dict], bool] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> APIQuery[Resource]:
        """Return a lazy iterator over resources belonging to a collection.

        Fetches pages on demand from
        ``/storage/api/resources/collection/{collection_id}``.

        Args:
            collection_id: Primary key of the collection.
            query: Base query parameters.
            filter_fn: Optional client-side predicate applied to each item.
            page_size: Number of items requested per API page. Defaults to 50.
            validate: Whether to run Pydantic validation on each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            Lazy ``APIQuery`` iterator yielding ``Resource`` instances.

        Example::

            for res in client.resources.where_by_collection(5, status="Public"):
                print(res.pk, res.name)
        """
        endpoint, query = self._in_collection(collection_id, query, kwargs)

        return self.where(
            query=query,
            filter_fn=filter_fn,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )


    @takes_pk(collection_id=Collection)
    def get_by_collection(
        self,
        collection_id: int | Collection,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Resource]:
        """Fetch one page of resources belonging to a collection.

        Args:
            collection_id: Primary key of the collection.
            query: Base query parameters.
            page: Page number to request. Defaults to ``1``.
            page_size: Number of items per page. Defaults to 50.
            validate: Whether to run Pydantic validation on each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            ``PaginatedResult[Resource]`` for the requested page.

        Example::

            page = client.resources.get_by_collection(5, page=2, page_size=25)
            print(page.pagination.count, len(page.results))
        """
        endpoint, query = self._in_collection(collection_id, query, kwargs)
        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )

    @takes_pk(collection_id=Collection)
    def get_all_by_collection(
        self,
        collection_id: int | Collection,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Resource]:
        """Fetch all pages of resources belonging to a collection.

        Args:
            collection_id: Primary key of the collection.
            query: Base query parameters.
            page_size: Number of items per page requested from the API.
            validate: Whether to run Pydantic validation on each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            ``PaginatedResult[Resource]`` with all items merged from every page.

        Example::

            page = client.resources.get_all_by_collection(5)
            print(page.pagination.count, len(page.results))
        """
        endpoint, query = self._in_collection(collection_id, query, kwargs)
        return self.get_all(
            query=query,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )

    @takes_pk(collection_id=Collection, resource_id=(Resource, ClassifiedResource,))
    def find_by_collection(
        self,
        collection_id: int | Collection,
        resource_id: int | Resource | ClassifiedResource,
        validate: bool = True,
    ) -> Resource:
        """Retrieve a single resource by PK within a specific collection.

        Args:
            collection_id: Primary key of the collection.
            resource_id: Primary key of the resource.
            validate: Whether to return a validated ``Resource`` model.
                If ``False``, the raw response dict is returned instead.

        Returns:
            A ``Resource`` instance when ``validate=True``,
            otherwise the raw response dict.

        Example::

            res = client.resources.find_by_collection(collection_id=5, resource_id=123)
            print(res.pk, res.name)

        Raises:
            err.NotFoundError: The resource is not in the collection.
        """
        if is_ninja(self.client):
            resource = self.find(pk=resource_id, validate=validate)
            collections = resource.get("collections") if isinstance(resource, dict) else getattr(resource, "collections", None)
            if collection_id not in (collections or []):
                raise err.NotFoundError(f"resource {resource_id} is not in collection {collection_id}")
            return resource
        endpoint = f"{self.endpoint.rstrip('/')}/collection/{collection_id}/"

        return self.find(
            pk=resource_id,
            validate=validate,
            overwrite_endpoint=endpoint,
        )

    # ── location sub-endpoint ─────────────────────────────────────────────────

    def _in_location(self, location_pk: int, query: Dict[str, Any] | None, kwargs: Dict[str, Any] | None = None) -> tuple[str, Dict[str, Any] | None]:
        """The endpoint and query that list the resources of one location.

        Trapper v1 and v2 have a route for it (``.../location/<pk>``); the new API does not, and a resource has no
        location of its own: the resources are those of the deployments of the location (``?deployments=...``).
        """
        if is_ninja(self.client):
            deployments = [d.pk for d in self.client.deployments.where(location=location_pk, page_size=200)]
            query = dict(query or {})
            given = query.pop("deployments", None)
            if kwargs and "deployments" in kwargs:
                given = kwargs.pop("deployments")
            if given is not None:  # they narrow the location: never widen it
                wanted = {str(pk) for pk in self._as_list(given)}
                deployments = [pk for pk in deployments if str(pk) in wanted]
            return self.endpoint, {**query, "deployments": deployments or [0]}  # 0: no deployment, no rows
        return f"{self.endpoint.rstrip('/')}/location/{location_pk}", query

    @takes_pk(location_pk=Location)
    def where_by_location(
        self,
        location_pk: int | Location,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[Resource | dict], bool] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> APIQuery[Resource]:
        """Return a lazy iterator over resources at a specific location.

        Fetches pages on demand from
        ``/storage/api/resources/location/{location_pk}``.

        Args:
            location_pk: Primary key of the location.
            query: Base query parameters.
            filter_fn: Optional client-side predicate applied to each item.
            page_size: Number of items requested per API page. Defaults to 50.
            validate: Whether to run Pydantic validation on each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            Lazy ``APIQuery`` iterator yielding ``Resource`` instances.

        Example::

            for res in client.resources.where_by_location(42):
                print(res.pk, res.name)
        """
        def scoped() -> APIQuery[Resource]:
            filters = dict(kwargs)  # a copy: it is read again by every reading, and _in_location() takes from it
            endpoint, scoped_query = self._in_location(location_pk, query, filters)
            return self.where(
                query=scoped_query,
                filter_fn=filter_fn,
                page_size=page_size,
                validate=validate,
                overwrite_endpoint=endpoint,
                **filters
            )

        if is_ninja(self.client):
            return LazyRows(scoped)  # the deployments of the location are asked for on the first row, not now
        return scoped()

    @takes_pk(location_pk=Location)
    def get_by_location(
        self,
        location_pk: int | Location,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Resource]:
        """Fetch one page of resources at a specific location.

        Args:
            location_pk: Primary key of the location.
            query: Base query parameters.
            page: Page number to request. Defaults to ``1``.
            page_size: Number of items per page. Defaults to 50.
            validate: Whether to run Pydantic validation on each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            ``PaginatedResult[Resource]`` for the requested page.

        Example::

            page = client.resources.get_by_location(42, page_size=10)
            print(len(page.results))
        """
        endpoint, query = self._in_location(location_pk, query, kwargs)

        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )

    @takes_pk(location_pk=Location)
    def get_all_by_location(
        self,
        location_pk: int | Location,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Resource]:
        """Fetch all pages of resources at a specific location.

        Args:
            location_pk: Primary key of the location.
            query: Base query parameters.
            page_size: Number of items per page requested from the API.
            validate: Whether to run Pydantic validation on each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            ``PaginatedResult[Resource]`` with all items merged from every page.

        Example::

            page = client.resources.get_all_by_location(42)
            print(page.pagination.count)
        """
        endpoint, query = self._in_location(location_pk, query, kwargs)
        return self.get_all(
            query=query,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )

    @takes_pk(location_pk=Location, resource_id=(Resource, ClassifiedResource,))
    def find_by_location(
        self,
        location_pk: int | Location,
        resource_id: int | Resource | ClassifiedResource,
        validate: bool = True,
    ) -> Resource:
        """Retrieve a single resource by PK at a specific location.

        Args:
            location_pk: Primary key of the location.
            resource_id: Primary key of the resource.
            validate: Whether to return a validated ``Resource`` model.
                If ``False``, the raw response dict is returned instead.

        Returns:
            A ``Resource`` instance when ``validate=True``,
            otherwise the raw response dict.

        Example::

            res = client.resources.find_by_location(location_pk=42, resource_id=99)
            print(res.pk, res.name)

        Raises:
            err.NotFoundError: The resource is not at the location.
        """
        if is_ninja(self.client):
            resource = self.find(pk=resource_id, validate=validate)
            deployment = resource.get("deployment") if isinstance(resource, dict) else getattr(resource, "deployment", None)
            if deployment is None or deployment not in [d.pk for d in self.client.deployments.where(location=location_pk, page_size=200)]:
                raise err.NotFoundError(f"resource {resource_id} is not at location {location_pk}")
            return resource
        endpoint = f"{self.endpoint.rstrip('/')}/location/{location_pk}"

        return self.find(
            pk=resource_id,
            validate=validate,
            overwrite_endpoint=endpoint,
        )

    def download_many(
        self,
        resources: Iterable[Resource],
        directory: str | Path,
        kind: Literal["original", "preview", "thumbnail"] = "original",
        skip_existing: bool = True,
        on_error: Literal["continue", "raise"] = "continue",
        progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
        total: int | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 10.0,
        max_workers: int = 1,
        manifest: bool | str | Path | None = None,
    ) -> DownloadReport:
        """Download the files of some resources into one folder.

        Each one is saved as ``<name><extension>`` (the extension comes from the resource's ``mime``), with ``-<pk>`` added
        when two resources share a name. A preview or a thumbnail, which Trapper makes as JPEG, is
        ``<name>-preview.jpg`` or ``<name>-thumbnail.jpg``, so that they can share a folder with the originals.
        Trapper has no endpoint for this: it is :meth:`download` once per resource (so the same requirements apply:
        ``user_name``/``user_password``), with a report, and it carries on after a failure by default.

        Args:
            resources: The resources to download (a list, or the lazy ``where()`` iterator).
            directory: The folder; it is created.
            kind: ``"original"``, ``"preview"`` or ``"thumbnail"``.
            skip_existing: Leave alone a file that is already there, so that a run can be repeated after an
                interruption. A file that was cut never exists under its final name (it is a ``.part`` first).
            on_error: ``"continue"`` (default) records the failure in the report and goes on; ``"raise"`` stops at the
                first one.
            progress_callback: ``callback(event, data)``, called with ``"downloaded"``, ``"skipped"`` or ``"failed"`` and
                ``{"resource": ..., "path": ..., "index": n, "total": ...}`` (``"error"`` too, for a failure).
            total: How many resources there are, if known, for the callback.
            retry_attempts: Attempts for each file, the first one included (see :meth:`download`).
            retry_min_wait: Minimum backoff in seconds.
            retry_max_wait: Maximum backoff in seconds.
            manifest: Keep a record of the run, to continue it if it is interrupted: ``True`` for
                ``<directory>/.trapper-download.jsonl``, or the path of the file (see
                :class:`~trapper_client.components._downloads.DownloadManifest`). Each file is noted as ``pending``
                before it is downloaded, then ``done`` with its size, or ``failed``. With ``skip_existing`` a file
                is left alone only if the manifest says it is done and it has the size that was written, so a file
                that was changed or cut is downloaded again, and one that is not in the manifest is trusted by its
                name and noted. A failed or pending one is retried (with ``on_error="raise"`` the file that stopped
                the run is noted as failed; with several workers, the ones still running when it stopped stay
                pending). The list of resources is still the one you give: a repeated run reads it again. The entries
                are by resource, kind and path from the folder of the manifest, so one manifest can serve several
                folders. A manifest of another server is discarded. Use one manifest for one run at a time.
            max_workers: How many files are downloaded at once (``1``, the default, one after another). The
                names are chosen, and ``skip_existing`` checked, before any download starts, and
                ``progress_callback`` is called from the calling thread, so it needs no locking. With more than
                one worker the lists of the report are in the order the downloads finished, and ``"index"`` is
                the position of the resource in ``resources``. At most ``2 * max_workers`` resources are read
                ahead, so a lazy iterator is not loaded whole. An expired web session is renewed once.

        With a ``manifest`` and a ``list`` or ``tuple`` of resources, the manifest is checked against the files of **all**
        of them before the first is downloaded (``ValueError`` if it is the path of one, or inside it). With a lazy
        iterator the names are not known beforehand and it is found when its resource is reached, after the ones before
        it were downloaded (and noted in the manifest): pass a list to have it found first.

        Returns:
            A :class:`DownloadReport`.

        Raises:
            ValueError: ``kind`` or ``on_error`` is not valid, ``max_workers`` is below 1, ``manifest`` is a folder,
                an empty text, a file that is not a manifest, or the path of a file that is going to be downloaded,
                or the credentials are missing (v1 needs ``user_name``/``user_password``).
        """
        if kind not in self.media_fields:
            raise ValueError(f"kind must be one of {', '.join(self.media_fields)}, not {kind!r}")
        if on_error not in ("continue", "raise"):
            raise ValueError("on_error must be 'continue' or 'raise'")
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError(f"max_workers must be a whole number of 1 or more, not {max_workers!r}")
        if is_ninja(self.client):
            self.client._auth()  # fail before the first file when there are no credentials
        else:
            self.client.session_login()

        progress = Progress(progress_callback, "download", total, "files")
        progress.start()
        finished = False
        record: DownloadManifest | None = None
        try:
            folder = Path(directory)
            folder.mkdir(parents=True, exist_ok=True)
            if manifest is not None and manifest is not False:  # "" is not "no manifest": it is not a file
                where = folder / DEFAULT_MANIFEST if manifest is True else Path(manifest)
                record = DownloadManifest(where, self.client.base_url)
            report = DownloadReport(directory=folder, manifest=record.path if record else None)
            used: set[str] = set()

            def skip(resource: Resource, target: Path) -> bool:
                """Whether the file is there already: by the manifest when it knows it, else by its name."""
                if not skip_existing:
                    return False
                if record is not None:
                    known = record.verified(record.key(kind, resource.pk, target), target)
                    if known is not None:
                        return known
                    if record.claimed_by_other(record.key(kind, resource.pk, target), target):
                        return False  # it may hold the bytes of another resource: this one is downloaded over it
                    if target.is_file():  # a file from before the manifest: trusted by its name, and noted
                        record.done(record.key(kind, resource.pk, target), target)
                        return True
                    return False
                return target.is_file()  # a folder is not a file that is there: it reaches fetch(), which fails it

            def check_manifest_path(target: Path) -> None:
                if record is not None and record.collides(target):
                    record.refused = True   # and so it is not rewritten at the end over what is at its path
                    raise ValueError(f"manifest {record.path} is where the file {target.name} is downloaded: "
                                     "use another path for it")

            def notify(event: str, resource: Resource, index: int, **extra: Any) -> None:
                if progress_callback:
                    progress_callback(event, {"resource": resource, "index": index, "total": total, **extra})
                    progress.advance(status=event, resource=resource, index=index, **extra)

            def fetch(resource: Resource, target: Path) -> Path:
                if target.is_dir():  # download() would write inside it, and the folder would be taken for the file
                    raise IsADirectoryError(f"{target} is a folder: a file cannot be downloaded to that path")
                return self.download(resource.pk, target, kind=kind, retry_attempts=retry_attempts,
                                     retry_min_wait=retry_min_wait, retry_max_wait=retry_max_wait)

            def done(resource: Resource, index: int, target: Path, error: BaseException | None) -> None:
                if error is None:
                    report.downloaded.append(target)
                    if record is not None:
                        record.done(record.key(kind, resource.pk, target), target)
                    notify("downloaded", resource, index, path=target)
                else:
                    report.failed[resource.pk] = str(error)
                    if record is not None:
                        record.failed(record.key(kind, resource.pk, target), target, error)
                    notify("failed", resource, index, path=target, error=error)

            if record is not None and isinstance(resources, (list, tuple)):
                # The names are known, so the manifest is checked against all of them before the first download:
                # with a lazy iterator it is found when its resource is reached, after the ones before it were downloaded
                ahead: set[str] = set()
                for resource in resources:
                    check_manifest_path(folder / self._file_name(resource, kind, ahead))

            if max_workers == 1:
                for index, resource in enumerate(resources, start=1):
                    target = folder / self._file_name(resource, kind, used)
                    check_manifest_path(target)
                    if skip(resource, target):
                        report.skipped.append(target)
                        notify("skipped", resource, index, path=target)
                        continue
                    if record is not None:
                        record.start(record.key(kind, resource.pk, target), target)
                    try:
                        fetch(resource, target)
                    except Exception as exc:
                        if on_error == "raise":
                            if record is not None:  # it stops the run, but the manifest says what happened to it
                                record.failed(record.key(kind, resource.pk, target), target, exc)
                            raise
                        done(resource, index, target, exc)
                        continue
                    done(resource, index, target, None)
                finished = report.ok
                return report

            def pending() -> Iterator[tuple[Resource, int, Path]]:
                """The resources to fetch; one already there is reported as skipped as it is passed over."""
                for index, resource in enumerate(resources, start=1):
                    target = folder / self._file_name(resource, kind, used)
                    check_manifest_path(target)
                    if skip(resource, target):
                        report.skipped.append(target)
                        notify("skipped", resource, index, path=target)
                        continue
                    if record is not None:
                        record.start(record.key(kind, resource.pk, target), target)
                    yield resource, index, target

            for (resource, index, target), _, error in run_concurrently(
                pending(), lambda job: fetch(job[0], job[2]), max_workers, thread_name_prefix="trapper-download",
            ):
                if error is not None and on_error == "raise":
                    if record is not None:
                        record.failed(record.key(kind, resource.pk, target), target, error)
                    raise error
                done(resource, index, target, error)
            finished = report.ok
            return report
        finally:
            if record is not None:
                record.close()
            progress.finish(ok=finished)

    @staticmethod
    def _file_name(resource: Resource, kind: str, used: set[str]) -> str:
        """``<name><extension>`` for a resource, unique among ``used`` (it is added to it)."""
        if kind == "original":
            extension = mimetypes.guess_extension((resource.mime or "").split(";")[0].strip()) or ""
            extension = ".jpg" if extension == ".jpe" else extension
        else:
            extension = ".jpg"
        name = safe_filename(resource.name, fallback=f"resource-{resource.pk}")
        if kind != "original":
            own = Path(name).suffix
            if (mimetypes.types_map.get(own.lower()) or "").startswith(("image/", "video/", "audio/")):  # a media extension
                name = name[: -len(own)]
            name = f"{name}-{kind}"          # next to the original, not over it
        if extension and name.lower().endswith(extension.lower()):
            name, extension = name[: -len(extension)], name[-len(extension):]       # keep its own spelling
        candidate = f"{name}{extension}"
        if candidate.lower() in used:
            candidate = f"{name}-{resource.pk}{extension}"
            number = 2
            while candidate.lower() in used:      # "photo-2" of another resource may be that name already
                candidate = f"{name}-{resource.pk}-{number}{extension}"
                number += 1
        used.add(candidate.lower())
        return candidate
