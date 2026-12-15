# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Base class for all Trapper API components."""

from __future__ import annotations

import logging
import time
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, Generic, Iterable, Iterator, TypeVar

from pydantic import BaseModel

from trapper_client import err
from trapper_client._pk import as_pk
from trapper_client.api_query import APIQuery, both, parse_row, warn_unstable_order
from trapper_client.schemas import PaginatedResult, Pagination

if TYPE_CHECKING:
    from trapper_client.api_client_base import APIClientBase

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


def csv_row(item: Any) -> Dict[str, Any]:
    """The row of a validated export: the model's ``to_csv_row()`` if it has one, else its fields.

    Returns:
        ``{column: value}``.
    """
    to_csv_row = getattr(type(item), "to_csv_row", None)
    return to_csv_row(item) if to_csv_row else item.model_dump(mode="json")


class versioned:
    """A route that is different in the new API (``client.api_flavor == "ninja"``).

    ``endpoint = versioned("geomap/api/locations", ninja="api/v2/locations/")``: read on a component, it is the route
    for the API its client uses; read on the class, the old one. A route with no ``ninja`` value keeps the old one on
    the new API too (Trapper still serves the old routes there).
    """

    def __init__(self, legacy: str, ninja: str | None = None):
        """Describe a route that differs between Trapper v1 and the new API.

        Args:
            legacy: The route of Trapper v1.
            ninja: The route of the new API (v2); ``None`` if it is the same.
        """
        self.legacy = legacy
        self.ninja = ninja

    def __set_name__(self, owner: type, name: str) -> None:
        """Remember the name of the attribute the route is assigned to."""
        self.name = name

    def __get__(self, obj: Any, owner: type | None = None) -> str:
        """Return the route that fits the server of the component's client.

        Args:
            obj: The component, or ``None`` when read from the class.
            owner: The component class.

        Returns:
            The legacy route when read from the class or on Trapper v1; the new one on the new API.
        """
        if obj is None or self.ninja is None:
            return self.legacy
        client = getattr(obj, "client", None)
        if client is not None and getattr(client, "api_flavor", "legacy") == "ninja":
            return self.ninja
        return self.legacy


def is_ninja(client: Any) -> bool:
    """Whether ``client`` talks to the new API (a mock client is not).

    Returns:
        ``True`` if the client reads the new API (``api_flavor == "ninja"``).
    """
    return getattr(client, "api_flavor", None) == "ninja"


class TrapperComponent(Generic[TModel]):
    """Base component for a Trapper API resource.

    Subclasses define:
    - ``endpoint``: relative API endpoint for the resource.
    - ``schema``: Pydantic model used to parse each item.

    The component provides two access patterns:
    - page-based access (``get``/``get_all``/``all``), returning ``PaginatedResult``
    - lazy iteration (``where``), returning ``APIQuery``

    It also provides single-item access via ``find`` and convenience write helpers.
    """

    endpoint: str = ""
    schema: type[TModel]
    export_schema: type[BaseModel] | None = None
    export_endpoint: str | None = None
    #: The new API serves ``export_endpoint`` as a file (``?file_type=csv``), not as a paginated list.
    export_is_file_on_ninja: bool = False
    #: Query the SDK adds to that export (the caller's own wins).
    export_ninja_query: Dict[str, Any] = {}
    #: Trapper major versions the resource exists in. Narrow it (e.g. ``("v1",)``) for
    #: resources a version dropped; every read method then fails fast with
    #: :class:`~trapper_client.err.UnsupportedVersionError` instead of a bare 404.
    supported_versions: tuple[str, ...] = ("v1", "v2")

    #: Whether the list can be asked for several rows by ``pk`` (:meth:`find_many`).
    supports_find_many: bool = False
    #: Keys sent in one request of :meth:`find_many`: many more make a URL the server refuses.
    FIND_MANY_BATCH = 100

    def __init__(self, client: "APIClientBase"):
        """Create the component.

        Args:
            client: Client that makes the requests.
        """
        self.client = client

    def _require_version(self, *versions: str, feature: str | None = None) -> None:
        """Raise ``UnsupportedVersionError`` unless the server runs one of ``versions``.

        Reading ``client.server_version`` may probe the server once (``trapper_version="auto"``),
        so only components or methods that really are version-specific call this.
        """
        current = self.client.server_version
        if current not in versions:
            name = feature or type(self).__name__
            raise err.UnsupportedVersionError(
                f"{name} is only available in Trapper {' / '.join(versions)}, "
                f"but this server runs Trapper {current}."
            )

    def _ensure_supported(self) -> None:
        """Version guard for the whole component; a no-op when it exists in every version."""
        if self.supported_versions != ("v1", "v2"):
            self._require_version(*self.supported_versions)

    @staticmethod
    def _unwrap_feature_collection(data: Any) -> Any:
        """Return the GeoJSON ``FeatureCollection`` from ``client.get``'s envelope.

        ``client.get`` wraps non-paginated bodies as ``{"pagination": ..., "results": [body]}``;
        anything that is not exactly that is returned unchanged.
        """
        results = data.get("results") if isinstance(data, dict) else None
        if (
            isinstance(results, list)
            and len(results) == 1
            and isinstance(results[0], dict)
            and results[0].get("type") == "FeatureCollection"
        ):
            return results[0]
        return data

    def _wait_for_ids(
        self,
        ids: Iterable[str],
        id_attr: str,
        timeout: float,
        interval: float,
        raise_on_timeout: bool,
        label: str,
    ) -> bool:
        """Poll the list API until every id in ``ids`` shows up (``search`` + exact match)."""
        pending = list(dict.fromkeys(str(i) for i in ids))
        deadline = time.monotonic() + timeout
        while True:
            pending = [
                i for i in pending
                if not any(getattr(row, id_attr, None) == i for row in self.where(search=i, page_size=20))
            ]
            if not pending:
                return True
            if time.monotonic() >= deadline:
                if raise_on_timeout:
                    raise TimeoutError(
                        f"{len(pending)} {label}(s) still missing after {timeout:g}s: {', '.join(pending[:10])}"
                    )
                return False
            time.sleep(interval)

    #: Query parameters that are never filters.
    _PAGING_PARAMS = frozenset({"page", "page_size", "sort_by", "reverse"})

    #: More of them on the new API: order, the matching PKs only, and the cache of a listing.
    _NINJA_PAGING_PARAMS = frozenset({"page", "page_size", "sort_by", "reverse", "all_filtered", "clear_cache"})

    #: The ``sort_by`` the SDK sends on the new API when none is given: a unique key, so that the pages of a list do
    #: not repeat or skip rows (the default order of several lists, by recording time, is not unique).
    ninja_sort_by: str | None = "id"

    #: What the new API calls the filters that Trapper v1 and v2 (and this SDK) call otherwise. The caller can use
    #: either name; the old one is sent as the new one. ``True`` as the third item means "the opposite value".
    _NINJA_RENAMES: Dict[str, tuple] = {
        "pk": ("id", False),
        "owner": ("is_mine", False),
        "classified": ("is_classified", False),
        "classified_ai": ("is_classified_ai", False),
        "ftype": ("resource_type", False),
        "approved": ("is_approved", False),
        "bboxes": ("has_bboxes", False),
        "feedback": ("is_feedback", False),
        "ignore_DST": ("ignore_dst", False),
        "humans_blurred": ("is_blurred", False),
        "deployment__isnull": ("has_deployment", True),
        "timestamp_error": ("is_within_deployment", True),
        "correct_setup": ("is_setup_correct", False),
        "correct_tstamp": ("is_timestamp_correct", False),
        "keyword": ("keywords", False),
        "keyword_names": ("keywords", False),
        "start_date_gte": ("sdate_from", False),
        "end_date_lte": ("edate_to", False),
        "all_dep": ("all_deployments", False),
        "filter_dep": ("filter_deployments", False),
        "count_var": ("events_count_var", False),
        "date_start_cs_collection_upload": ("cs_upload_started_at", False),
        "date_complete_cs_collection_upload": ("cs_upload_completed_at", False),
    }
    def _ninja_names(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Send the filters of the SDK with the names of the new API (``owner`` as ``is_mine``, ``pk`` as ``id``, ...)."""
        if not is_ninja(self.client):
            return query
        out: Dict[str, Any] = {}
        for key, value in query.items():
            new, invert = self._NINJA_RENAMES.get(key, (key, False))
            if new != key and new in query:
                continue  # given both ways: the new name wins
            if invert and isinstance(value, bool):
                value = not value
            elif invert and str(value).lower() in ("true", "false"):
                value = "false" if str(value).lower() == "true" else "true"
            if key == "sort_by":
                text = str(value)
                field = text.lstrip("-")
                if field in self._NINJA_SORT_NAMES:
                    value = text[: len(text) - len(field)] + self._NINJA_SORT_NAMES[field]
            out[new] = value
        return out

    #: The list has no unique order on the old routes, so its pages repeat some rows and skip others (issue #108,
    #: #132). ``where()``/``all()``/``get_all()`` then ask for pages of 500, the most Trapper sends (a list that fits
    #: is one request and complete); a longer one drops the repeated rows and emits an ``UnstableOrderWarning``. Also
    #: on the sub-routes in ``unstable_sub_routes``, which share the list's order; not on the new API, ordered by
    #: ``sort_by=pk``, nor on any other endpoint given with ``overwrite_endpoint``.
    unstable_order: bool = False

    #: Sub-routes of the list (relative to ``endpoint``, e.g. ``"collection/"``) that list the same rows in the same
    #: unstable order, so they get the same treatment.
    unstable_sub_routes: tuple[str, ...] = ()

    #: The most rows Trapper sends in one page (it caps ``page_size`` at 500).
    LIST_PAGE_SIZE = 500

    def _unstable(self, overwrite_endpoint: str | None) -> bool:
        if not self.unstable_order or is_ninja(self.client):
            return False
        if not overwrite_endpoint:
            return True
        base = self.endpoint.strip("/") + "/"
        return any(overwrite_endpoint.strip("/").startswith(base + sub) for sub in self.unstable_sub_routes)

    #: What the new API calls the fields of the SDK's models, to order by them.
    _NINJA_SORT_NAMES: Dict[str, str] = {
        "pk": "id",
        "date_created": "created_at",
        "ignore_DST": "ignore_dst",
        "correct_setup": "is_setup_correct",
        "correct_tstamp": "is_timestamp_correct",
    }

    def _order_params(self, field: str, desc: bool) -> Dict[str, Any]:
        """The query parameters that order a list by ``field``."""
        return {"sort_by": field, "reverse": True if desc else None}

    def _ninja_order(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """``sort_by=id`` on the new API, unless the caller ordered the list."""
        if self.ninja_sort_by and "sort_by" not in query and is_ninja(self.client):
            query = {**query, "sort_by": self.ninja_sort_by}
        return query

    #: The filters the list endpoint applies, by server version (``{"v1": {...}, "v2": {...}}``).
    #: Trapper ignores any other parameter without an error, so the SDK warns about it
    #: (:class:`~trapper_client.err.UnknownFilterWarning`). ``None`` means "not known": no check.
    known_filters: Dict[str, frozenset[str]] | None = None

    #: Filters that Trapper does apply but answers with an error (a ``500``), with the reason:
    #: ``{"name": "answers 500"}``. They get an :class:`~trapper_client.err.UnknownFilterWarning` too.
    broken_filters: Dict[str, str] = {}

    #: The same for the new API (``client.api_flavor == "ninja"``), where some were fixed and others broke.
    ninja_broken_filters: Dict[str, str] = {}

    def _broken_filters(self) -> Dict[str, str]:
        if not (self.broken_filters or self.ninja_broken_filters):
            return {}
        return self.ninja_broken_filters if is_ninja(self.client) else self.broken_filters

    #: Text added to the warning about an unknown filter, for a name the SDK cannot know in advance
    #: (``"or an attribute of the project's classificator"``).
    unknown_filter_hint: str = ""

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Hook: put the values of a query in the form the server reads (see ``ResourcesComponent``)."""
        return query

    def _is_empty_result(self, exc: Exception) -> bool:
        """Hook: is this error the way the endpoint says "no rows"? (some answer ``400`` instead of an empty list)."""
        return False

    @staticmethod
    def _empty_page(page_size: int = 50) -> Dict[str, Any]:
        """The answer of a list endpoint with no rows."""
        return {"pagination": {"page": 1, "page_size": page_size, "pages": 1, "count": 0}, "results": []}

    def _get_or_empty(self, endpoint: str, q: Dict[str, Any]) -> Dict[str, Any]:
        """``client.get``, with an endpoint's way of saying "no rows" (``_is_empty_result``) as an empty page."""
        try:
            return self.client.get(endpoint, query=q)
        except Exception as exc:
            if self._is_empty_result(exc):
                return self._empty_page(q.get("page_size", 50))
            raise

    def _csv_rows(self, endpoint: str, q: Dict[str, Any]) -> list[Dict[str, Any]]:
        """The rows of a CSV the server sends in one piece (the exports of the new API), a blank cell as ``None``."""
        import csv
        import io

        try:
            response = self.client.make_request(endpoint, method="GET", query=q)
        except Exception as exc:
            if self._is_empty_result(exc):
                return []
            raise
        text = self.client._extract_csv_text(response)
        return [
            {key: (value if value != "" else None) for key, value in row.items()}
            for row in csv.DictReader(io.StringIO(text, newline=""))
        ]

    def _get_all_or_empty(self, endpoint: str, q: Dict[str, Any]) -> Dict[str, Any]:
        """``client.get_all``, with an endpoint's way of saying "no rows" as an empty result."""
        try:
            return self.client.get_all(endpoint, query=q)
        except Exception as exc:
            if self._is_empty_result(exc):
                return self._empty_page(q.get("page_size", 50))
            raise

    @staticmethod
    def _as_list(value: Any) -> list[Any] | None:
        """The items of a list-like or comma-separated value, ``[value]`` for a single one, ``None`` for ``None``."""
        if isinstance(value, (list, tuple, set, frozenset)):
            items = list(value)
        elif isinstance(value, str):
            items = value.split(",")
        elif value is None:
            return None
        else:
            return [value]
        return [v.strip() if isinstance(v, str) else v for v in items if not (isinstance(v, str) and not v.strip())]

    def _normalize_lists(
        self, query: Dict[str, Any], repeated: Iterable[str] = (), comma: Iterable[str] = ()
    ) -> Dict[str, Any]:
        """Send list filters the way the server reads each one, whichever way the caller gave them.

        ``repeated`` ones go as a list (the HTTP client repeats the parameter: ``a=1&a=2``) and ``comma`` ones as
        a single comma-separated string. A list, a tuple, a set or a comma-separated string is accepted for both.
        """
        query = dict(query)
        for key in set(repeated) & query.keys():
            values = self._as_list(query[key])
            if values is not None:
                query[key] = values
        for key in set(comma) & query.keys():
            values = self._as_list(query[key])
            if values is not None:
                query[key] = ",".join(str(v) for v in values)
        return query

    #: Filters that take primary keys on v1 and names on the new API.
    _NINJA_NAME_FILTERS = ("tags", "keywords")

    def _warn_pks_as_names(self, query: Dict[str, Any]) -> None:
        """Warn about numbers in ``tags``/``keywords``: the new API would look for tags named ``"3"``, and find none."""
        given = [
            name for name in self._NINJA_NAME_FILTERS
            if any(isinstance(value, int) for value in self._as_list(query.get(name)) or ())
        ]
        if given and is_ninja(self.client):
            warnings.warn(
                f"{self.endpoint}: Trapper new API takes the names of {' and '.join(given)}, not their primary keys",
                err.UnknownFilterWarning,
                stacklevel=err.user_stacklevel(),
            )

    def _warn_unknown_filters(self, query: Dict[str, Any]) -> None:
        """Warn about the parameters of ``query`` that the server would ignore silently, or fail on."""
        self._warn_pks_as_names(query)
        broken_filters = self._broken_filters()
        broken = sorted(k for k in query if k in broken_filters)
        if broken:
            warnings.warn(
                f"{self.endpoint}: " + "; ".join(f"{k!r}: Trapper {broken_filters[k]}" for k in broken),
                err.UnknownFilterWarning,
                stacklevel=err.user_stacklevel(),
            )
        if not self.known_filters:
            return
        # Not every call has to learn the server version (that is a request): only a parameter that some
        # version does not apply needs it.
        common = frozenset.intersection(*self.known_filters.values()) | self._PAGING_PARAMS | set(broken_filters)
        if all(k in common for k in query):
            return
        ninja = is_ninja(self.client)
        # The new API has filters of its own: without a "ninja" list, nothing is checked there.
        known = self.known_filters.get("ninja") if ninja else self.known_filters.get(self.client.server_version)
        if known is None:
            return
        paging = self._NINJA_PAGING_PARAMS if ninja else self._PAGING_PARAMS
        unknown = sorted(
            k for k in query if k not in known and k not in paging and k not in broken_filters
        )
        if unknown:
            what = "answers 400 to" if ninja else "ignores"
            warnings.warn(
                f"{self.endpoint}: Trapper {'new API' if ninja else self.client.server_version} {what} "
                f"{', '.join(repr(k) for k in unknown)}"
                + ("; " if ninja else " and returns every item; ")
                + (f"the filters it applies are {', '.join(sorted(known))}{self.unknown_filter_hint}" if known
                   else "it applies no filter"),
                err.UnknownFilterWarning,
                stacklevel=err.user_stacklevel(),
            )

    def _merge_query(self, query: Dict[str, Any] | None, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Merge ``query`` and ``kwargs`` into one query-params dictionary.

        Args:
            query: Base query parameters.
            kwargs: Extra query parameters.

        Returns:
            Merged dictionary; empty when no params are present.
        """
        q = dict(query or {})
        q.update(kwargs)
        q = self._normalize_query(q)
        q = self._ninja_names(q)
        self._warn_unknown_filters(q)
        return q

    def _to_model(self, row: Any, validate: bool, schema: type[TModel] | None = None) -> TModel:
        """Convert one raw row into the configured schema type.

        Args:
            row: Raw row payload from API.
            validate: Whether to run full Pydantic validation.
            schema: Schema to use for parsing. Defaults to ``self.schema``.

        Returns:
            Parsed model instance.
        """
        return parse_row(row, schema or self.schema, validate)

    def _to_paginated(self, data: Dict[str, Any], validate: bool, schema: type[TModel] | None = None) -> PaginatedResult[TModel]:
        """Convert an API payload into ``PaginatedResult[TModel]``.

        Missing pagination fields are filled with sensible defaults.

        Args:
            data: API payload containing ``results`` and optional ``pagination``.
            validate: Whether to validate each row with Pydantic.
            schema: Schema to use for parsing rows. Defaults to ``self.schema``.

        Returns:
            ``PaginatedResult[TModel]`` with typed rows and normalized pagination.
        """
        rows = data.get("results", [])
        items = [self._to_model(row, validate=validate, schema=schema) for row in rows]

        raw_pagination = data.get("pagination", {})
        pagination = Pagination.model_validate(
            {
                "page": raw_pagination.get("page") or 1,
                "page_size": raw_pagination.get("page_size", len(items)),
                "pages": raw_pagination.get("pages") or 1,
                "count": raw_pagination.get("count", len(items)),
                "total": raw_pagination.get("total"),
                "filtered": raw_pagination.get("filtered"),
            }
        )
        return PaginatedResult[TModel](pagination=pagination, results=items)

    def get(
        self,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        overwrite_endpoint: str | None = None,
        overwrite_schema: type[TModel] | None = None,
        **kwargs: Any,
    ) -> PaginatedResult[TModel]:
        """Fetch one specific page for this resource.

        Args:
            overwrite_schema: Schema to use for parsing. Defaults to ``self.schema``.
            overwrite_endpoint: Endpoint to read instead of ``self.endpoint`` (a sub-route such as an export).
            query: Base query parameters.
            page: Page number to request. Defaults to ``1``.
            page_size: Number of items per page.
            validate: Whether to run Pydantic validation for each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            A ``PaginatedResult[TModel]`` containing only the requested page.
        """
        self._ensure_supported()
        q = self._merge_query(query, kwargs)
        q = self._ninja_order(dict(q or {}))
        q.setdefault("page", page)
        q.setdefault("page_size", page_size)
        endpoint = overwrite_endpoint or self.endpoint
        schema =  overwrite_schema or self.schema
        data = self._get_or_empty(endpoint, q)
        return self._to_paginated(data, validate=validate, schema=schema)

    def where(
        self,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        page_size: int = 50,
        validate: bool = True,
        overwrite_endpoint: str | None = None,
        overwrite_schema: type[TModel] | None = None,
        **kwargs: Any,
    ) -> APIQuery[TModel]:
        """Return a lazy iterator over this endpoint.

        The iterator fetches data page by page on demand. ``filter_fn`` is applied
        client-side to each yielded item.

        Returns:
            A lazy :class:`~trapper_client.api_query.APIQuery` over the rows; nothing is requested until it is iterated.
        """
        self._ensure_supported()
        given = {**(query or {}), **kwargs}  # as the caller wrote them, for a later .where()
        q = self._ninja_order(self._merge_query(query, kwargs))
        endpoint = overwrite_endpoint or self.endpoint
        schema =  overwrite_schema or self.schema
        unstable = self._unstable(overwrite_endpoint)

        built = APIQuery(
            client=self.client,
            endpoint=endpoint,
            query=q,
            filter_fn=filter_fn,
            page_size=max(page_size, self.LIST_PAGE_SIZE) if unstable else page_size,
            schema=schema,
            validate=validate,
            empty_if=self._is_empty_result,
            unique_by="pk" if unstable else None,
        )

        def refine(
            more_query: Dict[str, Any] | None,
            more_fn: Callable[[TModel | dict], bool] | None,
            more: Dict[str, Any],
            order: tuple[str, bool] | None = None,
        ) -> APIQuery[TModel]:
            more = dict(more)
            size, check = more.pop("page_size", page_size), more.pop("validate", validate)
            added = {**(more_query or {}), **more}
            self._reject_repeated(given, added)
            wanted = {**given, **added}
            if order is not None:  # an order replaces the one before; a filter never does
                wanted = {k: v for k, v in {**wanted, **self._order_params(*order)}.items() if v is not None}
            return self.where(
                query=wanted,
                filter_fn=both(filter_fn, more_fn),
                page_size=size,
                validate=check,
                overwrite_endpoint=overwrite_endpoint,
                overwrite_schema=overwrite_schema,
            )

        built._refine = refine
        return built

    def _reject_repeated(self, given: Dict[str, Any], added: Dict[str, Any]) -> None:
        """Refuse a filter that is given twice with two values: one would replace the other without a word.

        Raises:
            ValueError: ``added`` changes a filter of ``given``, under the same name or another name of it.
        """
        with warnings.catch_warnings():  # where() warns about unknown filters when it builds the query
            warnings.simplefilter("ignore")
            old, new = self._merge_query(given, {}), self._merge_query(added, {})
        repeated = sorted(name for name in old.keys() & new.keys() if old[name] != new[name])
        if repeated:
            raise ValueError(
                f"where(): {', '.join(repeated)} already has another value in this query; "
                "for several values give a list in one call, if the filter takes it"
            )

    def first(
        self,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        raise_if_missing: bool = True,
        validate: bool = True,
        **kwargs: Any,
    ) -> TModel | None:
        """Return the first item of :meth:`where` with the same filters.

        "First" follows the order of the list: by ``pk`` on the new API unless ``sort_by`` is given; on Trapper v1,
        whatever order the server gives.

        Args:
            query: Base query parameters.
            filter_fn: Client-side condition the item must meet. Pages are read until one does.
            raise_if_missing: Whether to raise when there is no item; if ``False``, return ``None``. Other errors
                (permissions, a refused filter, the network) are raised either way.
            validate: Whether to run full Pydantic validation.
            **kwargs: Filters, merged into ``query``.

        Returns:
            The item, or ``None`` if there is none and ``raise_if_missing`` is ``False``.

        Raises:
            err.NotFoundError: There is no item and ``raise_if_missing`` is ``True``.

        Example::

            dep = client.deployments.first(research_project=1)
            loc = client.locations.first(search="don-99", raise_if_missing=False)  # None if there is none
        """
        rows = self.where(query=query, filter_fn=filter_fn, validate=validate, **kwargs)
        return rows.first(raise_if_missing=raise_if_missing)

    def exists(
        self,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        **kwargs: Any,
    ) -> bool:
        """Whether :meth:`where` with the same filters gives any item.

        Args:
            query: Base query parameters.
            filter_fn: Client-side condition an item must meet. Pages are read until one does.
            **kwargs: Filters, merged into ``query``. To ask for one primary key, ``pk=7``.

        Returns:
            ``True`` if there is at least one item the account can see. Errors (permissions, a refused filter,
            the network) are raised, not answered with ``False``.

        Example::

            if not client.deployments.exists(research_project=1):
                print("no deployments yet")
        """
        # The row is not looked at, so it is only validated when filter_fn has to read it.
        return self.where(query=query, filter_fn=filter_fn, validate=filter_fn is not None, **kwargs).exists()

    def sole(
        self,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> TModel:
        """Return the only item of :meth:`where` with the same filters, and require that there is exactly one.

        Args:
            query: Base query parameters.
            filter_fn: Client-side condition the item must meet. Pages are read until a second one does, or to
                the end.
            validate: Whether to run full Pydantic validation.
            **kwargs: Filters, merged into ``query``.

        Returns:
            The item.

        Raises:
            err.NotFoundError: No item matches.
            err.MultipleResultsError: More than one does.

        Example::

            loc = client.locations.sole(search="don-01", filter_fn=lambda l: l.location_id == "don-01")
        """
        return self.where(query=query, filter_fn=filter_fn, validate=validate, **kwargs).sole()

    def count(
        self,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        exact: bool = False,
        **kwargs: Any,
    ) -> int:
        """How many items :meth:`where` with the same filters gives. See :meth:`APIQuery.count`.

        Args:
            query: Base query parameters.
            filter_fn: Count only the items that meet it (every row is then read).
            exact: Read and count the rows instead of asking for the server's total, which may be cached.
            **kwargs: Filters, merged into ``query``.

        Returns:
            The number of items.

        Example::

            client.deployments.count(research_project=1)
        """
        rows = self.where(query=query, filter_fn=filter_fn, validate=filter_fn is not None, **kwargs)
        return rows.count(exact=exact)

    def take(
        self,
        number: int,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> list[TModel]:
        """The first ``number`` items of :meth:`where` with the same filters. See :meth:`APIQuery.take`.

        Args:
            number: How many items, ``0`` or more.
            query: Base query parameters.
            filter_fn: Client-side condition the items must meet.
            validate: Whether to run full Pydantic validation.
            **kwargs: Filters, merged into ``query``.

        Returns:
            A list of at most ``number`` items.

        Example::

            client.locations.take(10, research_project=1)
        """
        return self.where(query=query, filter_fn=filter_fn, validate=validate, **kwargs).take(number)

    def chunk(
        self,
        size: int,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> Iterator[list[TModel]]:
        """The items of :meth:`where` in lists of ``size``. See :meth:`APIQuery.chunk`.

        Args:
            size: Items per list, ``1`` or more.
            query: Base query parameters.
            filter_fn: Client-side condition the items must meet.
            validate: Whether to run full Pydantic validation.
            **kwargs: Filters, merged into ``query``.

        Returns:
            An iterator of lists.

        Example::

            for batch in client.resources.chunk(100, deployment=1):
                process(batch)
        """
        return self.where(query=query, filter_fn=filter_fn, validate=validate, **kwargs).chunk(size)

    def order_by(self, field: str, desc: bool = False, **kwargs: Any) -> APIQuery[TModel]:
        """:meth:`where` with the filters of ``kwargs``, ordered by ``field``. See :meth:`APIQuery.order_by`.

        Args:
            field: Name of the field.
            desc: From the greatest to the smallest.
            **kwargs: Filters.

        Returns:
            The query.

        Example::

            client.locations.order_by("location_id", research_project=1)
        """
        return self.where(**kwargs).order_by(field, desc)

    def latest(self, field: str = "pk", **kwargs: Any) -> APIQuery[TModel]:
        """:meth:`where` from the newest to the oldest. See :meth:`APIQuery.latest`.

        Args:
            field: A field to order by; ``pk``, the order of creation, by default.
            **kwargs: Filters.

        Returns:
            The query.

        Example::

            client.deployments.latest("start_date", location=3).first()
        """
        return self.where(**kwargs).latest(field)

    def oldest(self, field: str = "pk", **kwargs: Any) -> APIQuery[TModel]:
        """:meth:`where` from the oldest to the newest. See :meth:`APIQuery.oldest`.

        Args:
            field: A field to order by; ``pk``, the order of creation, by default.
            **kwargs: Filters.

        Returns:
            The query.

        Example::

            client.deployments.oldest("start_date", location=3).first()
        """
        return self.where(**kwargs).oldest(field)

    def pluck(self, field: str, **kwargs: Any) -> list[Any]:
        """The values of one field of the items of :meth:`where`. See :meth:`APIQuery.pluck`.

        Args:
            field: Name of the field.
            **kwargs: Filters.

        Returns:
            One value per item.

        Example::

            client.locations.pluck("location_id", research_project=1)
        """
        return self.where(**kwargs).pluck(field)

    def all(
        self,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        page_size: int = 50,
        validate: bool = True,
        overwrite_endpoint: str | None = None,
        overwrite_schema: type[TModel] | None = None,
        **kwargs: Any,
    ) -> APIQuery[TModel]:
        """Alias for :meth:`where` — lazy iteration over every item on this endpoint.

        Several docstrings across the SDK already document ``client.<resource>.all()``
        as the idiomatic way to iterate all items; this method makes those examples work.

        Returns:
            The same lazy query as :meth:`where` with no extra filters.
        """
        return self.where(
            query=query,
            filter_fn=filter_fn,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=overwrite_endpoint,
            overwrite_schema=overwrite_schema,
            **kwargs,
        )

    def get_all(
        self,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        overwrite_endpoint: str | None = None,
        overwrite_schema: type[TModel] | None = None,
        **kwargs: Any,
    ) -> PaginatedResult[TModel]:
        """Fetch all available pages for this resource.

        Args:
            overwrite_schema: Schema to use for parsing. Defaults to ``self.schema``.
            overwrite_endpoint: Endpoint to read instead of ``self.endpoint`` (a sub-route such as an export).
            query: Base query parameters.
            page_size: Number of items per page requested from the API.
            validate: Whether to run Pydantic validation for each item.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            A single ``PaginatedResult[TModel]`` containing merged results.
        """
        self._ensure_supported()
        q = self._merge_query(query, kwargs)
        data = self._read_every_page(q, page_size, overwrite_endpoint)
        return self._to_paginated(data, validate=validate, schema=overwrite_schema or self.schema)

    def _read_every_page(self, q: Dict[str, Any], page_size: int, overwrite_endpoint: str | None) -> Dict[str, Any]:
        """Every row of the list, as Trapper sends them: ``get_all()`` and ``export()`` of the list read it this way.

        On the new API the list is ordered by ``sort_by=pk``; on a list without a stable order the pages are of 500
        and the repeated rows are dropped (``unstable_order``).
        """
        q = self._ninja_order(q)
        unstable = self._unstable(overwrite_endpoint)
        if unstable:
            page_size = max(int(q.get("page_size") or page_size), self.LIST_PAGE_SIZE)
            q["page_size"] = page_size
        q.setdefault("page_size", page_size)
        endpoint = overwrite_endpoint or self.endpoint
        data = self._get_all_or_empty(endpoint, q)
        if unstable and int((data.get("pagination") or {}).get("pages") or 1) > 1:
            warn_unstable_order(endpoint, data["pagination"])
            seen: set = set()
            rows = []
            for row in data.get("results", []):
                key = row.get("pk") if isinstance(row, dict) else getattr(row, "pk", None)
                if key is None or key not in seen:
                    seen.add(key)
                    rows.append(row)
            data = {**data, "results": rows}
        return data

    def export(
            self,
            query: Dict[str, Any] | None = None,
            file: str | Path | None = None,
            validate: bool = True,
            overwrite_endpoint: str | None = None,
            overwrite_schema: type[TModel] | None = None,
            raw: bool = False,
            **kwargs: Any,
    ) -> Path | list[BaseModel]:
        """Export resource data as CSV or as a list of parsed models.

        If ``export_endpoint`` is defined on the component, it is used instead of
        ``endpoint``. If ``export_schema`` is defined, it is used for parsing;
        otherwise ``schema`` is used as fallback.

        Args:
            overwrite_schema: Schema to use for parsing. Defaults to ``self.export_schema``.
            query: Base query parameters.
            file: Output CSV path. If ``None``, returns a list of models.
            validate: Whether to run full Pydantic validation on each item.
                      If ``False``, models are built without validation using
                      ``model_construct``.
            overwrite_endpoint: Override the export endpoint for this call.
            raw: Save the CSV exactly as Trapper sends it (its own header, column order and values)
                instead of parsing the rows and writing them sorted by column (with the schema's
                ``to_csv_row()`` names, if it has one). Needs ``file``; ``validate`` and ``overwrite_schema`` do not apply.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            ``Path`` to the generated CSV when ``file`` is provided,
            otherwise ``list[BaseModel]`` with parsed or constructed models.

        Raises:
            ValueError: If ``raw`` is ``True`` and ``file`` is ``None``.
        """
        self._ensure_supported()
        if raw and file is None:
            raise ValueError("raw=True saves Trapper's CSV as it comes: give a file")
        q = self._merge_query(query, kwargs)
        endpoint = overwrite_endpoint or self.export_endpoint or self.endpoint
        as_file = bool(self.export_is_file_on_ninja and is_ninja(self.client) and not overwrite_endpoint)
        if as_file:
            # without file_type the new API answers a gzip
            q = {"file_type": "csv", **self.export_ninja_query, **q}

        if raw:
            try:
                return self.client.export_all(endpoint, query=q, file=file)
            except Exception as exc:
                if not self._is_empty_result(exc):
                    raise
                output_path = self.client._select_file(file)
                output_path.write_text("")
                return output_path
        target_schema = overwrite_schema or self.export_schema or self.schema

        if as_file:
            raw_data = {"results": self._csv_rows(endpoint, q)}
        elif endpoint == self.endpoint and not overwrite_endpoint:
            # The list itself, read like get_all(): pages of 500, not the server's default of 10 (3623 requests for
            # the 36228 species of v2), and no repeated rows on a list without a stable order.
            raw_data = self._read_every_page(q, self.LIST_PAGE_SIZE, None)
        else:
            raw_data = self._get_all_or_empty(endpoint, q)
        rows_raw = raw_data.get("results", [])
        items = [self._to_model(row, validate=validate, schema=target_schema) for row in rows_raw]

        if file is None:
            return items

        output_path = self.client._select_file(file)
        rows = [csv_row(item) for item in items]
        self.client._write_csv(rows, output_path)
        return output_path

    def find(
            self,
            pk: int | str,
            query: Dict[str, Any] | None = None,
            validate: bool = True,
            overwrite_endpoint: str | None = None,
            overwrite_schema: type[TModel] | None = None,
            raise_if_missing: bool = True,
            **kwargs: Any,
    ) -> TModel | None:
        """Retrieve one item by primary key.

        Args:
            overwrite_schema: Schema to use for parsing. Defaults to ``self.schema``.
            overwrite_endpoint: Endpoint to read instead of ``self.endpoint`` (a sub-route such as an export).
            pk: Resource primary key.
            query: Base query parameters.
            validate: Whether to run full Pydantic validation.
                      If False, the model is constructed without validation.
            raise_if_missing: Whether to raise when there is no such item; if ``False``, return ``None``. Other
                      errors (permissions, the network) are raised either way.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            A typed model instance. If ``validate=True``, fields are fully
            validated. If ``validate=False``, the model is built directly
            from the raw payload without running Pydantic validators. ``None`` if there is no such item and
            ``raise_if_missing`` is ``False``.

        Raises:
            err.NotFoundError: There is no such item (``404``) and ``raise_if_missing`` is ``True``.
            KeyError: The server answers with an empty list for ``pk`` and ``raise_if_missing`` is ``True``.
        """
        self._ensure_supported()
        schema =  overwrite_schema or self.schema
        expected = schema if isinstance(schema, type) else self.schema  # an overwrite_schema may be a Union
        if isinstance(expected, type):
            pk = as_pk(pk, expected, "pk", allow_text=True)  # the object itself works too (issue #75)
        q = self._merge_query(query, kwargs)
        endpoint = overwrite_endpoint or self.endpoint

        try:
            data = self.client.get_one(f"{endpoint.rstrip('/')}/{pk}", query=q)
        except err.NotFoundError:
            if raise_if_missing:
                raise
            return None

        if isinstance(data, dict) and "results" in data:
            results = data.get("results", [])
            if not results:
                if not raise_if_missing:
                    return None
                raise KeyError(f"No results found for pk={pk}")
            data = results[0]

        return self._to_model(data, validate=validate, schema=schema)

    def find_many(
        self,
        pks: Iterable[int | TModel],
        raise_if_missing: bool = True,
        validate: bool = True,
        **kwargs: Any,
    ) -> list[TModel]:
        """Retrieve several items by primary key, with one request for each 100 of them.

        Args:
            pks: Primary keys, or objects of the component. Repeated ones are asked for once. The answer follows
                their order: give a list or a tuple, since a ``set`` has no order of its own.
            raise_if_missing: Whether to raise when some key has no item; if ``False``, give those found.
            validate: Whether to validate the rows with Pydantic.
            **kwargs: Extra filters, which the items must meet too.

        Returns:
            The items, in the order of ``pks``. No keys give an empty list, without any request.

        Raises:
            err.NotFoundError: Some key has no item (that the user can see and that meets the filters) and
                ``raise_if_missing`` is ``True``.
            TypeError: The component cannot do it, or ``pks`` is not a collection of keys.

        Example::

            deployments = client.deployments.find_many([1, 2, 3])
        """
        self._ensure_supported()
        if not self.supports_find_many:
            raise TypeError(f"{type(self).__name__} has no find_many(): its list cannot be asked for several keys")
        if isinstance(pks, (str, bytes)) or not isinstance(pks, Iterable):
            raise TypeError(f"find_many() takes a list of primary keys, not {type(pks).__name__}")
        query = kwargs.get("query") or {}
        if any(name in given for name in ("pk", "id") for given in (kwargs, query)):
            raise TypeError("find_many(): give the keys in pks only")
        reserved = ("page", "page_size", "overwrite_endpoint", "overwrite_schema")
        refused = sorted({name for name in reserved for given in (kwargs, query) if name in given})
        if refused:
            raise TypeError(
                f"find_many() takes filters only, not {', '.join(refused)}: it asks for the pages itself and reads "
                "the list of the component"
            )
        expected = self.schema if isinstance(self.schema, type) else ()
        keys = [as_pk(value, expected, "pks") for value in pks]
        if None in keys:
            raise TypeError("find_many(): None is not a primary key")
        keys = list(dict.fromkeys(keys))
        if not keys:
            return []

        found = self._rows_by_pk(keys, validate, kwargs)
        missing = [key for key in keys if key not in found]
        if missing and raise_if_missing:
            shown = ", ".join(map(str, missing[:10])) + (", ..." if len(missing) > 10 else "")
            raise err.NotFoundError(f"{self.endpoint}: no item with pk {shown} ({len(missing)} of {len(keys)} missing)")
        return [found[key] for key in keys if key in found]

    def _rows_by_pk(self, keys: list[int], validate: bool, filters: Dict[str, Any]) -> Dict[int, TModel]:
        """The items of ``keys`` that the list gives, by primary key."""
        found: Dict[int, TModel] = {}
        size = self.FIND_MANY_BATCH
        for start in range(0, len(keys), size):
            batch = keys[start:start + size]
            rows = self.where(pk=",".join(map(str, batch)), page_size=size, validate=validate, **filters)
            self._keep_wanted(rows, set(batch), found)
        return found

    @staticmethod
    def _keep_wanted(rows: Iterable[Any], wanted: set, found: Dict[int, Any]) -> None:
        """Add to ``found`` the rows with a wanted key, and stop reading when none is left."""
        left = set(wanted)
        for row in rows:
            key = row.get("pk", row.get("id")) if isinstance(row, dict) else getattr(row, "pk", None)
            if key in left:
                found[key] = row
                left.discard(key)
                if not left:
                    return

    def __repr__(self) -> str:
        """Return debug-friendly representation of the component.

        Returns:
            String with class name and configured endpoint.
        """
        return f"<{self.__class__.__name__} endpoint={self.endpoint!r}>"
