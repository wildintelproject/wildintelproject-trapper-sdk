# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /storage/api/resources/ resource."""

from __future__ import annotations

import mimetypes
import os
import re
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Literal

import httpx

from trapper_client import _web_session
from trapper_client import err
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client.retry_utils import retrying_for_download
from trapper_client.schemas import PaginatedResult, Resource
from trapper_client.api_query import APIQuery, LazyRows
from trapper_client._pk import takes_pk
from trapper_client.schemas import ClassifiedResource, Collection, Location  # noqa: F401  (pk parameters)


@dataclass
class DownloadReport:
    """What a :meth:`~ResourcesComponent.download_many` run did, file by file.

    Attributes:
        downloaded: Paths written in this run.
        skipped: Paths that were already there (``skip_existing``).
        failed: ``{resource pk: message}`` for the files that could not be downloaded.
        directory: Where the files went.
    """

    directory: Path
    downloaded: list[Path] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    failed: dict[int, str] = field(default_factory=dict)

    @property
    def total(self) -> int:
        """How many resources were looked at."""
        return len(self.downloaded) + len(self.skipped) + len(self.failed)

    @property
    def ok(self) -> bool:
        """``True`` when no file failed."""
        return not self.failed

    def __str__(self) -> str:
        """Summarize the download in a sentence.

        Returns:
            How many files were downloaded, were already there and failed, and where.
        """
        return (f"{len(self.downloaded)} downloaded, {len(self.skipped)} already there, "
                f"{len(self.failed)} failed, in {self.directory}")


_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def safe_filename(name: str, fallback: str = "resource") -> str:
    """A name that is safe as a file name: no path separators or characters Windows refuses, no dot-only names.

    Returns:
        ``name`` cleaned, or ``fallback`` if nothing is left of it.
    """
    cleaned = _UNSAFE.sub("_", str(name or "")).strip(" .")
    return cleaned or fallback


class ResourcesComponent(TrapperComponent[Resource]):
    """Component for the ``/storage/api/resources`` endpoint.

    Retrieve, filter, and export resource data from Trapper.

    **Main endpoints:**

    - ``GET /storage/api/resources``: Paginated resource list
    - ``GET /storage/api/resources/{pk}``: Single resource
    - ``GET /storage/api/resources/collection/{collection_pk}``: Resources by collection
    - ``GET /storage/api/resources/collection/{collection_pk}/{id}``: Single resource within a collection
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
    | ``observation_type``       | string                      | Full-text search for ``observation_type:<value>``            |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``species``                | repeatable                  | Full-text search for ``species_id:<value>``                  |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``timestamp_error``        | boolean                     | ``true`` = resources outside deployment's date range         |
    +----------------------------+-----------------------------+--------------------------------------------------------------+
    | ``search``                 | string                      | Full-text search across name and data vectors                |
    +----------------------------+-----------------------------+--------------------------------------------------------------+

    The lists (``pk``, ``locations_map``, ``collections``, ``deployments``, ``tags``, ``species``) can be a list
    or a comma-separated string; the SDK sends each one the way Trapper reads it. A parameter Trapper does not
    apply is ignored by the server, and the SDK warns (:class:`~trapper_client.err.UnknownFilterWarning`).
    ``deployment__isnull`` makes Trapper answer ``500``: it is not a usable filter.

    **Examples:**

    Lazy iteration with filters::

        for res in client.resources.where(status="Public", deployments=12):
            print(res)

    Single page::

        page = client.resources.get(page=1, page_size=100, resource_type="I")

    Single item::

        item = client.resources.find(123)

    All resources by collection (lazy)::

        for res in client.resources.where_by_collection(collection_pk=5):
            print(res)

    All resources by location (lazy)::

        for res in client.resources.where_by_location(location_pk=42):
            print(res)

    Single resource within a collection::

        res = client.resources.find_by_collection(collection_pk=5, resource_pk=123)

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
            "id", "name", "search", "is_mine", "managers", "resource_type", "status", "mime_type", "extra_mime_type",
            "file_checksum_hash", "is_blurred", "deployment", "deployments", "has_deployment", "collections",
            "tags", "species", "observation_type", "is_within_deployment", "rdate_from", "rdate_to", "udate_from",
            "udate_to", "rtime_from", "rtime_to",
        }),
    }
    broken_filters = {"deployment__isnull": "answers 500 (a server error) whatever the value"}

    #: Filters that Trapper reads from repeated parameters (``collections=2&collections=3``) ...
    _REPEATED_FILTERS = frozenset({"collections", "deployments", "tags", "species"})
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
            return retrying(self._download_once, url, pk, kind, Path(file))
        session = _web_session.epoch(self.client)
        try:
            return retrying(self._download_once, url, pk, kind, Path(file))
        except (err.NotFoundError, err.UnauthorizedError, err.ForbiddenError):
            if not _web_session.renew(self.client, since=session):  # an expired session gets 404 too
                raise
            return retrying(self._download_once, url, pk, kind, Path(file))

    def _download_once(self, url: str, pk: int, kind: str, target: Path) -> Path:
        """One attempt at :meth:`download`: stream to ``<target>.part`` and move it into place."""
        if is_ninja(self.client):
            headers, auth = self.client._auth()
            request = self.client._client.stream("GET", url, headers=headers, auth=auth)
        else:
            request = self.client._web_client.stream("GET", url)
        with request as response:
            status = response.status_code
            if status != 200:
                self._raise_download_error(response, pk, kind)
            if response.headers.get("x-accel-redirect") and response.headers.get("content-length") == "0":
                raise err.APIError(
                    f"resource {pk}: the server answered 200 with no body and an X-Accel-Redirect header: "
                    "it is not behind the proxy that serves Trapper's files, so the file cannot be downloaded"
                )
            if target.is_dir():
                extension = mimetypes.guess_extension((response.headers.get("content-type") or "").split(";")[0].strip()) or ""
                target = target / f"{pk}-{kind}{'.jpg' if extension == '.jpe' else extension}"
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            try:
                with part.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        handle.write(chunk)
                part.replace(target)
            except BaseException:
                part.unlink(missing_ok=True)
                raise
        return target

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

    def _in_collection(self, collection_pk: int, query: Dict[str, Any] | None, kwargs: Dict[str, Any] | None = None) -> tuple[str, Dict[str, Any] | None]:
        """The endpoint and query that list the resources of one collection.

        Trapper v1 and v2 have a route for it (``.../collection/<pk>``); the new API filters the list
        (``?collections=<pk>``).
        """
        if is_ninja(self.client):
            given = {**(query or {}), **(kwargs or {})}.get("collections")
            if given is not None and [str(pk) for pk in self._as_list(given)] != [str(collection_pk)]:
                raise ValueError(f"collections={given!r} would replace collection {collection_pk}: leave it out")
            return self.endpoint, {**(query or {}), "collections": collection_pk}
        return f"{self.endpoint.rstrip('/')}/collection/{collection_pk}", query

    @takes_pk(collection_pk=Collection)
    def where_by_collection(
        self,
        collection_pk: int | Collection,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[Resource | dict], bool] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> APIQuery[Resource]:
        """Return a lazy iterator over resources belonging to a collection.

        Fetches pages on demand from
        ``/storage/api/resources/collection/{collection_pk}``.

        Args:
            collection_pk: Primary key of the collection.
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
        endpoint, query = self._in_collection(collection_pk, query, kwargs)

        return self.where(
            query=query,
            filter_fn=filter_fn,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )


    @takes_pk(collection_pk=Collection)
    def get_by_collection(
        self,
        collection_pk: int | Collection,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Resource]:
        """Fetch one page of resources belonging to a collection.

        Args:
            collection_pk: Primary key of the collection.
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
        endpoint, query = self._in_collection(collection_pk, query, kwargs)
        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )

    @takes_pk(collection_pk=Collection)
    def get_all_by_collection(
        self,
        collection_pk: int | Collection,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Resource]:
        """Fetch all pages of resources belonging to a collection.

        Args:
            collection_pk: Primary key of the collection.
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
        endpoint, query = self._in_collection(collection_pk, query, kwargs)
        return self.get_all(
            query=query,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=endpoint,
            **kwargs
        )

    @takes_pk(collection_pk=Collection, resource_pk=(Resource, ClassifiedResource,))
    def find_by_collection(
        self,
        collection_pk: int | Collection,
        resource_pk: int | Resource | ClassifiedResource,
        validate: bool = True,
    ) -> Resource:
        """Retrieve a single resource by PK within a specific collection.

        Args:
            collection_pk: Primary key of the collection.
            resource_pk: Primary key of the resource.
            validate: Whether to return a validated ``Resource`` model.
                If ``False``, the raw response dict is returned instead.

        Returns:
            A ``Resource`` instance when ``validate=True``,
            otherwise the raw response dict.

        Example::

            res = client.resources.find_by_collection(collection_pk=5, resource_pk=123)
            print(res.pk, res.name)

        Raises:
            err.NotFoundError: The resource is not in the collection.
        """
        if is_ninja(self.client):
            resource = self.find(pk=resource_pk, validate=validate)
            collections = resource.get("collections") if isinstance(resource, dict) else getattr(resource, "collections", None)
            if collection_pk not in (collections or []):
                raise err.NotFoundError(f"resource {resource_pk} is not in collection {collection_pk}")
            return resource
        endpoint = f"{self.endpoint.rstrip('/')}/collection/{collection_pk}/"

        return self.find(
            pk=resource_pk,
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

    @takes_pk(location_pk=Location, resource_pk=(Resource, ClassifiedResource,))
    def find_by_location(
        self,
        location_pk: int | Location,
        resource_pk: int | Resource | ClassifiedResource,
        validate: bool = True,
    ) -> Resource:
        """Retrieve a single resource by PK at a specific location.

        Args:
            location_pk: Primary key of the location.
            resource_pk: Primary key of the resource.
            validate: Whether to return a validated ``Resource`` model.
                If ``False``, the raw response dict is returned instead.

        Returns:
            A ``Resource`` instance when ``validate=True``,
            otherwise the raw response dict.

        Example::

            res = client.resources.find_by_location(location_pk=42, resource_pk=99)
            print(res.pk, res.name)

        Raises:
            err.NotFoundError: The resource is not at the location.
        """
        if is_ninja(self.client):
            resource = self.find(pk=resource_pk, validate=validate)
            deployment = resource.get("deployment") if isinstance(resource, dict) else getattr(resource, "deployment", None)
            if deployment is None or deployment not in [d.pk for d in self.client.deployments.where(location=location_pk, page_size=200)]:
                raise err.NotFoundError(f"resource {resource_pk} is not at location {location_pk}")
            return resource
        endpoint = f"{self.endpoint.rstrip('/')}/location/{location_pk}"

        return self.find(
            pk=resource_pk,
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
            max_workers: How many files are downloaded at once (``1``, the default, one after another). The
                names are chosen, and ``skip_existing`` checked, before any download starts, and
                ``progress_callback`` is called from the calling thread, so it needs no locking. With more than
                one worker the lists of the report are in the order the downloads finished, and ``"index"`` is
                the position of the resource in ``resources``. At most ``2 * max_workers`` resources are read
                ahead, so a lazy iterator is not loaded whole. An expired web session is renewed once.

        Returns:
            A :class:`DownloadReport`.

        Raises:
            ValueError: ``kind`` or ``on_error`` is not valid, ``max_workers`` is below 1, or the credentials are
                missing (v1 needs ``user_name``/``user_password``).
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

        folder = Path(directory)
        folder.mkdir(parents=True, exist_ok=True)
        report = DownloadReport(directory=folder)
        used: set[str] = set()

        def notify(event: str, resource: Resource, index: int, **extra: Any) -> None:
            if progress_callback:
                progress_callback(event, {"resource": resource, "index": index, "total": total, **extra})

        def fetch(resource: Resource, target: Path) -> Path:
            return self.download(resource.pk, target, kind=kind, retry_attempts=retry_attempts,
                                 retry_min_wait=retry_min_wait, retry_max_wait=retry_max_wait)

        def done(resource: Resource, index: int, target: Path, error: BaseException | None) -> None:
            if error is None:
                report.downloaded.append(target)
                notify("downloaded", resource, index, path=target)
            else:
                report.failed[resource.pk] = str(error)
                notify("failed", resource, index, path=target, error=error)

        if max_workers == 1:
            for index, resource in enumerate(resources, start=1):
                target = folder / self._file_name(resource, kind, used)
                if skip_existing and target.exists():
                    report.skipped.append(target)
                    notify("skipped", resource, index, path=target)
                    continue
                try:
                    fetch(resource, target)
                except Exception as exc:
                    if on_error == "raise":
                        raise
                    done(resource, index, target, exc)
                    continue
                done(resource, index, target, None)
            return report

        running: dict[Future, tuple[Resource, int, Path]] = {}

        def collect(finished: set[Future]) -> None:
            for future in finished:
                resource, index, target = running.pop(future)
                error = future.exception()
                if error is None:
                    done(resource, index, target, None)
                elif on_error == "raise" or not isinstance(error, Exception):
                    raise error
                else:
                    done(resource, index, target, error)

        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="trapper-download") as pool:
            try:
                for index, resource in enumerate(resources, start=1):
                    target = folder / self._file_name(resource, kind, used)
                    if skip_existing and target.exists():
                        report.skipped.append(target)
                        notify("skipped", resource, index, path=target)
                        continue
                    running[pool.submit(fetch, resource, target)] = (resource, index, target)
                    while len(running) >= 2 * max_workers:  # a window, not the whole iterator
                        collect(wait(running, return_when=FIRST_COMPLETED).done)
                while running:
                    collect(wait(running, return_when=FIRST_COMPLETED).done)
            except BaseException:
                for future in running:
                    future.cancel()  # what has not started never will; what is running is waited for on exit
                raise
        return report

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
        used.add(candidate.lower())
        return candidate
