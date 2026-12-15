# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Lazy, paged iteration over a list endpoint of Trapper (:class:`APIQuery`)."""

from __future__ import annotations

import re
import functools
import logging
from itertools import islice
from typing import TYPE_CHECKING, Callable, Iterator, Generic, Sequence, TypeVar, Any

from pydantic import BaseModel, TypeAdapter

from trapper_client import err
from trapper_client._redact import redact_text

if TYPE_CHECKING:
    from trapper_client.api_client_base import APIClientBase

TModel = TypeVar("TModel", bound=BaseModel)
logger = logging.getLogger(__name__)

#: The most rows Trapper (v1 and v2) puts in a page, whatever ``page_size`` asks for.
MAX_PAGE_SIZE = 500


def _is_not_found(exc: Exception) -> bool:
    return isinstance(exc, err.NotFoundError)


def warn_unstable_order(endpoint: str, pagination: dict[str, Any]) -> None:
    """Say that the rows of a list without a stable order did not fit in one page, so some may be missing."""
    import warnings

    warnings.warn(
        f"{endpoint}: {pagination.get('count', '?')} rows take {pagination.get('pages', '?')} pages of "
        f"{pagination.get('page_size', '?')}, and Trapper does not order this list: its pages may repeat some rows "
        "(dropped) and skip others. Narrow it with a filter (project, deployment, ...) to fit in one page.",
        err.UnstableOrderWarning,
        stacklevel=err.user_stacklevel(),
    )


@functools.lru_cache(maxsize=None)
def _adapter(schema: Any) -> TypeAdapter:
    """The ``TypeAdapter`` of a Union or ``Annotated`` schema, built once: building one costs far more than a row."""
    return TypeAdapter(schema)


def parse_row(row: Any, schema: Any, validate: bool) -> Any:
    """Parse one raw API row into ``schema``.

    ``schema`` is usually a Pydantic model, but may also be a ``Union`` or
    ``Annotated`` type (e.g. ``ClassificationRecordExport``), which has no
    ``model_validate``/``model_construct``: those rows are always validated
    through a ``TypeAdapter``, since only validation can pick the Union member.

    Args:
        row: Raw row payload from the API.
        schema: Pydantic model or type the row is parsed into.
        validate: Whether to run full Pydantic validation (models only).

    Returns:
        The parsed row (``row`` itself if it's already an instance of ``schema``).
    """
    if not (isinstance(schema, type) and issubclass(schema, BaseModel)):
        return _adapter(schema).validate_python(row)
    if isinstance(row, schema):
        return row
    if validate:
        return schema.model_validate(row)
    if isinstance(row, dict):
        return schema.model_construct(**row)
    return schema.model_construct(raw=row)


def both(first: Callable[[Any], bool] | None, second: Callable[[Any], bool] | None) -> Callable[[Any], bool] | None:
    """The condition that two ``filter_fn`` make together; either may be ``None``."""
    if first is None or second is None:
        return first or second
    return lambda item: first(item) and second(item)


class APIQuery(Generic[TModel], Iterator[TModel | dict]):
    """Lazy iterator with transparent API pagination.

    Fetches pages on demand from an endpoint, optionally resolves endpoint
    placeholders (for example ``{project_id}``), and yields row items one by one.

    Args:
        client: API client instance exposing ``get``.
        endpoint: API endpoint path, optionally with ``{placeholder}`` segments.
        query: Base query parameters.
        schema: Optional Pydantic schema used to parse each page response.
        filter_fn: Optional client-side item predicate.
        page_size: Number of items requested per API page.
        validate: Whether to validate each row with ``schema`` (``False`` builds the model without validation).
        empty_if: Optional predicate on the error of a page request: when it is true the endpoint is taken to have
            no rows (an endpoint that answers ``400`` for an empty result) and the iteration just ends.
        unique_by: For an endpoint without a stable order, whose pages may repeat and skip rows: the field of a row
            (``"pk"``) by which repeated rows are dropped. When the rows take more than one page, an
            ``UnstableOrderWarning`` says that some may be missing.
    """

    def __init__(
        self,
        client: "APIClientBase",
        endpoint: str,
        query: dict[str, Any] | None = None,
        schema: type[TModel] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        page_size: int = 50,
        validate: bool = True,
        empty_if: Callable[[Exception], bool] | None = None,
        unique_by: str | None = None,
    ):
        """Prepare a lazy query over one list endpoint.

        Nothing is requested until the query is iterated. The arguments are described in the class docstring.
        """
        self.client = client
        self.endpoint = endpoint
        self.query = {} if query is None else query.copy()
        self.schema = schema
        self.filter_fn = filter_fn

        self._page_size = page_size
        self._page = 0
        self._pages = 1
        self._last_results: list[TModel | dict] = []
        self._last_index = 0
        self._exhausted = False
        #: Where a read by ``after`` goes on: ``None`` while reading by pages.
        self._by_after = False
        self._after: int | None = None
        self.validate = validate
        self.empty_if = empty_if
        self.unique_by = unique_by
        self._seen: set[Any] = set()
        #: Set by the component that built the query: makes a narrower one (see :meth:`where`).
        self._refine: Callable[..., "APIQuery[TModel]"] | None = None

    def __iter__(self) -> "APIQuery[TModel]":
        """Return the iterator itself.

        Returns:
            ``self``.
        """
        return self

    def __next__(self) -> TModel | dict:
        """Return the next available item, loading pages lazily.

        Returns:
            Next row as dict or parsed model.

        Raises:
            StopIteration: When no more items are available.
        """
        if self._exhausted:
            raise StopIteration

        while True:
            # Load next page if current buffer is exhausted
            if self._last_index >= len(self._last_results):
                # Past the last page only when the last one came back full: Trapper's cached ``count`` (and so
                # ``pages``) may be stale-low, with rows after the last "page" (see ``_maybe_more`` in the client).
                beyond = not self._by_after and self._page >= self._pages
                if self._by_after and self._after is None:
                    self._exhausted = True
                    raise StopIteration
                if beyond and not (self._page > 0 and len(self._last_results) >= min(self._page_size, MAX_PAGE_SIZE)):
                    self._exhausted = True
                    raise StopIteration

                requested = self._page + 1
                page_query = self.query.copy()
                if not self._by_after:
                    page_query["page"] = requested
                page_query["page_size"] = self._page_size

                endpoint_resolved = self._resolve(page_query)

                logger.debug(f"Loading page {requested} from {redact_text(endpoint_resolved)}")
                try:
                    response = self._request(endpoint_resolved, page_query)
                except Exception as exc:
                    if beyond and _is_not_found(exc):    # v1: a page past the last one is a 404
                        self._exhausted = True
                        raise StopIteration from None
                    if self.empty_if is not None and self.empty_if(exc):
                        self._exhausted = True
                        raise StopIteration from None
                    raise
                raw_results = response.get("results", [])
                if beyond and int((response.get("pagination") or {}).get("page") or requested) != requested:
                    self._exhausted = True
                    raise StopIteration

                if self.schema:
                    self._last_results = [parse_row(row, self.schema, self.validate) for row in raw_results]
                else:
                    self._last_results = raw_results

                pagination = response.get("pagination") or {"pages": 1}

                if not self._last_results:
                    self._exhausted = True
                    raise StopIteration

                first_page = self._page == 0
                if "next_after" in pagination:
                    self._by_after, self._after = True, pagination["next_after"]
                elif self._by_after:  # a read by ``after`` whose answer leaves it out: there is no more
                    self._after = None
                self._page = int(pagination.get("page") or requested)
                self._pages = int(pagination.get("pages") or 1)
                self._last_index = 0
                if first_page and self.unique_by and self._pages > 1:
                    warn_unstable_order(self.endpoint, pagination)

            # Fetch next raw item from buffer
            raw_item = self._last_results[self._last_index]
            self._last_index += 1

            if self.unique_by:
                key = raw_item.get(self.unique_by) if isinstance(raw_item, dict) else getattr(raw_item, self.unique_by, None)
                if key is not None:
                    if key in self._seen:
                        continue
                    self._seen.add(key)

            # Apply local filter if provided
            if not self.filter_fn or self.filter_fn(raw_item):
                return raw_item
            # Otherwise continue to fetch the next item

    def where(
        self,
        query: dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        **kwargs: Any,
    ) -> "APIQuery[TModel]":
        """A new query with these filters **and** the ones of this one.

        This query is not changed, and nothing is requested. The component checks the whole set of filters again,
        as in its own ``where()``.

        Args:
            query: More query parameters.
            filter_fn: One more client-side condition: the items must meet it and the earlier one.
            **kwargs: More filters; ``page_size`` and ``validate`` replace those of this query.

        Returns:
            The new query.

        Raises:
            ValueError: A filter is given again with another value.
            TypeError: The query was not made by a component's ``where()``.

        Example::

            deployments = client.deployments.where(research_project=1)
            mine = deployments.where(owner=True)
        """
        if self._refine is None:
            raise TypeError("this query cannot be narrowed with where(): give every filter to the first call")
        return self._refine(query, filter_fn, kwargs)

    def order_by(self, field: str, desc: bool = False) -> "APIQuery[TModel]":
        """A new query ordered by ``field``, with the same filters. The server orders; this query is not changed.

        A second ``order_by()`` replaces the first. A field the list cannot be ordered by is an error of the server
        when the query is read: ``400`` on the new API, ``500`` on Trapper v1. Rows that tie have a fixed order on
        the new API; on v1 they have none, and pages may then repeat or skip some of them.

        Args:
            field: Name of the field, such as ``"start_date"`` or ``"pk"``.
            desc: From the greatest to the smallest.

        Returns:
            The new query.

        Raises:
            TypeError: The query cannot be ordered (it reads a whole file, or a component did not make it).

        Example::

            client.deployments.where(research_project=1).order_by("start_date", desc=True).first()
        """
        if self._refine is None:
            raise TypeError("this query cannot be ordered")
        return self._refine(None, None, {}, order=(field, desc))

    def latest(self, field: str = "pk") -> "APIQuery[TModel]":
        """A new query from the newest to the oldest by ``field``.

        By default by ``pk``, which grows with each item created: not every list can be ordered by a creation date.

        Args:
            field: A field to order by, such as ``"start_date"``.

        Returns:
            The new query; see :meth:`order_by`.

        Example::

            client.deployments.where(location=3).latest("start_date").first()
        """
        return self.order_by(field, desc=True)

    def oldest(self, field: str = "pk") -> "APIQuery[TModel]":
        """A new query from the oldest to the newest by ``field``.

        By default by ``pk``, which grows with each item created: not every list can be ordered by a creation date.

        Args:
            field: A field to order by, such as ``"start_date"``.

        Returns:
            The new query; see :meth:`order_by`.

        Example::

            client.deployments.where(location=3).oldest("start_date").first()
        """
        return self.order_by(field)

    def when(
        self,
        condition: Any,
        then: Callable[["APIQuery[TModel]"], "APIQuery[TModel]"],
        otherwise: Callable[["APIQuery[TModel]"], "APIQuery[TModel]"] | None = None,
    ) -> "APIQuery[TModel]":
        """Apply a step to the query only when ``condition`` is true, without breaking the chain.

        Args:
            condition: Anything; its truth value is used.
            then: Given the query, returns the one to go on with when ``condition`` is true.
            otherwise: The same for when it is false; without it the query goes on as it is.

        Returns:
            The query to go on with.

        Raises:
            TypeError: A step returns ``None`` (a query is never changed in place, so its result is needed).

        Example::

            deployments.when(only_mine, lambda q: q.where(owner=True)).count()
        """
        step = then if condition else otherwise
        if step is None:
            return self
        result = step(self)
        if result is None:
            raise TypeError("when(): the step returned None; it must return a query")
        return result

    def union(self, *others: "APIQuery[TModel]") -> "UnionQuery[TModel]":
        """The rows of this query **or** those of the others, each row once.

        Trapper has no "or" between different filters, so each query is read on its own, one after the other, and a
        row that came before (by its ``pk``) is dropped. Nothing is requested until the result is iterated. The queries
        must be over the same endpoint (the same component).

        The rows of the first query come before those of the second: they are not sorted together. Every row of every
        query is read, also for ``count()``; ``order_by()`` and ``where()`` are not available on the result (narrow
        each query before joining them). ``first()``, ``exists()``, ``sole()``, ``take()``, ``chunk()``, ``pluck()`` and
        iteration work, and a row of both queries counts once.

        Args:
            *others: One or more queries to join to this one.

        Returns:
            The joined query.

        Raises:
            TypeError: One of them is not a query.
            ValueError: One is over another endpoint, or there is none to join.

        Example::

            near = client.locations.where(search="don")
            also = client.locations.where(search="sierra")
            for location in near.union(also):
                ...
        """
        return UnionQuery(self, *others)

    def pluck(self, field: str) -> list[Any]:
        """The values of one field of every item, in the order of the query. It leaves the query as it was.

        Every row is read.

        Args:
            field: Name of the field.

        Returns:
            One value per item.

        Raises:
            AttributeError: The items have no such field (``KeyError`` if they are dictionaries).

        Example::

            client.locations.where(research_project=1).pluck("location_id")
        """
        rows = self._restarted(MAX_PAGE_SIZE)
        return [item[field] if isinstance(item, dict) else getattr(item, field) for item in rows]

    def to_dataframe(self, library: str = "pandas", columns: Sequence[str] | None = None) -> Any:
        """Every item as a row of a data frame. It reads all the pages and leaves the query as it was.

        Needs ``pip install "wildintel-trapper-sdk[data]"`` (pandas) or ``[polars]``.

        Args:
            library: ``"pandas"`` or ``"polars"``.
            columns: The columns to keep, in this order; all of them by default.

        Returns:
            A ``pandas.DataFrame`` or a ``polars.DataFrame``.

        Raises:
            ImportError: The library is not installed.
            ValueError: ``library`` is not one of the two, or a column is not in the rows.

        Example::

            df = client.locations.where(research_project=1).to_dataframe(columns=["location_id", "name"])
        """
        from trapper_client.data import to_dataframe

        return to_dataframe(list(self._restarted(MAX_PAGE_SIZE)), library, columns)

    def to_geodataframe(self, longitude: str = "longitude", latitude: str = "latitude") -> Any:
        """Every item as a point of a GeoPandas ``GeoDataFrame`` (WGS 84). It reads all the pages.

        For items that have a place: locations, deployments. Needs ``pip install "wildintel-trapper-sdk[data]"``.

        Args:
            longitude: The column with the longitude.
            latitude: The column with the latitude.

        Returns:
            A ``GeoDataFrame``; an item with no valid place is kept with an empty geometry.

        Raises:
            ImportError: GeoPandas is not installed.
            ValueError: The items have no longitude and latitude.

        Example::

            places = client.locations.where(research_project=1).to_geodataframe()
        """
        from trapper_client.data import to_geodataframe

        return to_geodataframe(list(self._restarted(MAX_PAGE_SIZE)), longitude, latitude)

    def _request(self, endpoint: str, page_query: dict[str, Any]) -> dict[str, Any]:
        """One request of the iteration: the first one asks for ``after=0`` where the list can be read that way."""
        if self._by_after:
            return self.client.get(endpoint, {**page_query, "after": self._after}, raise_on_error=True)
        plain = {k: v for k, v in page_query.items() if k != "page"}
        reads_by_after = getattr(self.client, "_reads_by_after", None)  # a client of one's own may not have it
        if self._page > 0 or reads_by_after is None or reads_by_after(endpoint, plain) is not True:
            return self.client.get(endpoint, page_query, raise_on_error=True)
        return self.client._first_of_all(
            endpoint, plain, True,
            lambda q: self.client.get(endpoint, q if "after" in q else page_query, raise_on_error=True),
        )

    def _resolve(self, query: dict[str, Any]) -> str:
        """The endpoint with its placeholders like ``{id}`` filled in from ``query``, which loses those keys."""
        endpoint = self.endpoint
        for key in re.findall(r"\{([^}]+)\}", self.endpoint):
            if key not in query:
                raise ValueError(f"{self.endpoint} needs a value for {key!r}")
            endpoint = endpoint.replace("{" + key + "}", str(query.pop(key)))
        return endpoint

    def count(self, exact: bool = False) -> int:
        """How many items the query gives. It leaves the query as it was.

        Without a ``filter_fn`` it is the total that the server states, asked for with a single row. Trapper keeps
        that total in a cache, which may be behind its data: the new API is asked to rebuild it (``clear_cache``),
        but that does not reach every cached total. With ``exact=True``, with a ``filter_fn``, on queries over a
        whole file and on lists without a stable order, every row is read and counted.

        Args:
            exact: Count the rows themselves instead of asking for the total.

        Returns:
            The number of items.

        Example::

            client.deployments.where(research_project=1).count()
        """
        if not exact and self.filter_fn is None and not self.unique_by:
            total = self._server_total()
            if total is not None:
                return total
        return sum(1 for _ in self._restarted(MAX_PAGE_SIZE))

    def _server_total(self) -> int | None:
        """The ``count`` of the first page, or ``None`` when it cannot be trusted and the rows must be read."""

        # No order: it does not change the total, and with ``sort_by`` the new API does not rebuild its cached one.
        query = {k: v for k, v in self.query.items() if k not in ("sort_by", "reverse")}
        query.update(page=1, page_size=1)
        endpoint = self._resolve(query)
        extra = {"clear_cache": True} if getattr(self.client, "api_flavor", None) == "ninja" else {}
        try:
            try:
                response = self.client.get(endpoint, {**query, **extra}, raise_on_error=True)
            except err.BadRequestError as exc:
                if not (extra and exc.errors_for("clear_cache")):
                    raise
                response = self.client.get(endpoint, query, raise_on_error=True)  # a list without that cache
        except Exception as exc:
            if self.empty_if is not None and self.empty_if(exc):
                return 0
            raise
        total = (response.get("pagination") or {}).get("count")
        # A CSV answer is wrapped with the number of rows of this page as its count: with one row asked for, a
        # total of 0 or 1 says nothing, and reading so few rows costs little.
        return int(total) if total is not None and int(total) > 1 else None

    def take(self, number: int) -> list[TModel | dict]:
        """The first ``number`` items, or all of them if there are fewer.

        It reads from the beginning and leaves the query as it was.

        Args:
            number: How many items, ``0`` or more.

        Returns:
            A list of at most ``number`` items.

        Raises:
            ValueError: ``number`` is negative.

        Example::

            client.locations.where(research_project=1).take(10)
        """
        if number < 0:
            raise ValueError("take(): the number of items cannot be negative")
        if number == 0:
            return []
        return list(islice(self._restarted(min(number, MAX_PAGE_SIZE)), number))

    def chunk(self, size: int) -> Iterator[list[TModel | dict]]:
        """The items in lists of ``size`` (the last one may be shorter), read as the lists are asked for.

        It reads from the beginning and leaves the query as it was. Where the pages are numbered (Trapper v1, or an
        order other than by ``id``), deleting rows, or changing what the filters look at, while reading them makes
        some be skipped: collect first, then change.

        Args:
            size: Items per list, ``1`` or more.

        Returns:
            An iterator of lists; none if there are no items.

        Raises:
            ValueError: ``size`` is less than ``1`` (at the call, not on the first list).

        Example::

            for batch in client.resources.where(deployment=1).chunk(100):
                process(batch)
        """
        if size < 1:
            raise ValueError("chunk(): the size must be 1 or more")
        rows = self._restarted(min(size, MAX_PAGE_SIZE))
        return iter(lambda: list(islice(rows, size)), [])

    def _restarted(self, rows: int) -> "APIQuery[TModel]":
        """The same query from the beginning, asking for no more than ``rows`` at a time when that is enough."""
        # With a filter_fn the wanted row may be anywhere; a list without a stable order needs its big pages.
        small = self.filter_fn is None and not self.unique_by
        return APIQuery(
            client=self.client,
            endpoint=self.endpoint,
            query=self.query,
            schema=self.schema,
            filter_fn=self.filter_fn,
            page_size=rows if small else self._page_size,
            validate=self.validate,
            empty_if=self.empty_if,
            unique_by=self.unique_by,
        )

    def _described(self) -> str:
        """The filters of the query, for an error message."""
        filters = {k: v for k, v in self.query.items() if k not in ("page", "page_size", "sort_by")}
        return f"{self.endpoint or 'the query'}: no item matches" + (f" {filters}" if filters else "")

    def first(self, raise_if_missing: bool = True) -> TModel | dict | None:
        """Return the first item of the query.

        It reads from the beginning, whatever has been iterated before, and leaves the query as it was.

        Args:
            raise_if_missing: Whether to raise when there is no item; if ``False``, return ``None``. Other errors
                are raised either way.

        Returns:
            The item, or ``None`` if there is none and ``raise_if_missing`` is ``False``.

        Raises:
            err.NotFoundError: There is no item and ``raise_if_missing`` is ``True``.

        Example::

            client.deployments.where(research_project=1).first()
        """

        item = next(self._restarted(1), None)
        if item is None and raise_if_missing:
            raise err.NotFoundError(self._described())
        return item

    def exists(self) -> bool:
        """Whether the query gives any item. It reads from the beginning and leaves the query as it was.

        Returns:
            ``True`` if there is at least one.

        Example::

            client.deployments.where(research_project=1).exists()
        """
        return self.first(raise_if_missing=False) is not None

    def sole(self) -> TModel | dict:
        """Return the only item of the query, and require that there is exactly one.

        It reads from the beginning and leaves the query as it was.

        Returns:
            The item.

        Raises:
            err.NotFoundError: There is no item.
            err.MultipleResultsError: There is more than one.

        Example::

            client.locations.where(search="don-01").sole()
        """

        items = list(islice(self._restarted(2), 2))
        if len(items) == 1:
            return items[0]
        if not items:
            raise err.NotFoundError(self._described())
        raise err.MultipleResultsError(self._described().replace("no item matches", "more than one item matches"))

    def close(self) -> None:
        """Mark iterator as exhausted and clear internal buffers.

        Returns:
            ``None``.
        """
        self._exhausted = True
        self._last_results = []
        self._last_index = 0
        self._pages = 0
        self._page = -1

    def __enter__(self) -> "APIQuery[TModel]":
        """Enter context manager.

        Returns:
            ``self``.
        """
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        """Exit context manager and close iterator safely.

        Args:
            exc_type: Exception type, if raised in context.
            exc_value: Exception instance, if raised in context.
            traceback: Exception traceback, if raised in context.

        Returns:
            ``False`` to avoid suppressing exceptions.
        """
        try:
            self.close()
        except Exception:
            pass
        return False


class LazyRows(APIQuery[TModel]):
    """A lazy query over rows that the server sends in one piece (a CSV file), not in pages.

    The new API of Trapper 2 gives its tables (the observations and the media of a project) as files. This query
    behaves as any :class:`APIQuery`: nothing is requested until it is iterated, it can be used in a ``with`` block
    and closed, and ``filter_fn`` is applied to each row. ``loader`` is called once, on the first row asked for.
    """

    def __init__(self, loader: Callable[[], list], filter_fn: Callable[[Any], bool] | None = None):
        """Prepare the query.

        Args:
            loader: Function that reads every row (one request); it is called on the first iteration.
            filter_fn: Keep only the rows for which it returns true.
        """
        super().__init__(client=None, endpoint="", filter_fn=filter_fn)
        self._loader = loader
        self._rows: Iterator | None = None

    def __next__(self) -> TModel | dict:
        """Return the next row, reading the file on the first call.

        Returns:
            The next row.

        Raises:
            StopIteration: When there are no more rows.
        """
        if self._exhausted:
            raise StopIteration
        if self._rows is None:
            self._rows = iter(self._loader())
        for row in self._rows:
            if not self.filter_fn or self.filter_fn(row):
                return row
        self._exhausted = True
        raise StopIteration

    def where(
        self,
        query: dict[str, Any] | None = None,
        filter_fn: Callable[[TModel | dict], bool] | None = None,
        **kwargs: Any,
    ) -> "LazyRows[TModel]":
        """A new query with one more client-side condition.

        The rows come in one file, so the server takes no more filters here: give them to the first call.

        Args:
            query: Not accepted.
            filter_fn: Condition the rows must meet, besides the earlier one.
            **kwargs: Not accepted.

        Returns:
            The new query.

        Raises:
            TypeError: A server filter is given.
        """
        if query or kwargs:
            raise TypeError("this query reads a whole file: only filter_fn can narrow it; give the filters to the first call")
        return LazyRows(self._loader, both(self.filter_fn, filter_fn))

    def order_by(self, field: str, desc: bool = False) -> "LazyRows[TModel]":
        """Not available: the rows come in one file, in the order Trapper writes them.

        Raises:
            TypeError: Always; sort the rows with ``sorted()``.
        """
        raise TypeError("this query reads a whole file, which cannot be ordered by the server: use sorted()")

    def _server_total(self) -> int | None:
        """The file states no total: its rows are counted."""
        return None

    def _restarted(self, rows: int) -> "LazyRows[TModel]":
        """The same query from the beginning; the file is read again, whole."""
        return LazyRows(self._loader, self.filter_fn)

    def close(self) -> None:
        """Mark the query as exhausted and drop the rows."""
        super().close()
        self._rows = iter(())


def _key_of(row: Any) -> Any:
    """The primary key of a row, to tell that two queries gave the same one."""
    key = row.get("pk", row.get("id")) if isinstance(row, dict) else getattr(row, "pk", None)
    if key is None:
        raise TypeError("union() needs rows with a pk to drop the repeated ones")
    return key


class UnionQuery(APIQuery[TModel]):
    """The rows of several queries over one endpoint, each row once (see :meth:`APIQuery.union`)."""

    def __init__(self, *parts: APIQuery[TModel]):
        """Join the queries.

        Args:
            *parts: At least two queries (a :class:`UnionQuery` among them is opened up) over the same endpoint.

        Raises:
            ValueError: Fewer than two, or over different endpoints.
            TypeError: One is not an :class:`APIQuery`.
        """
        flat: list[APIQuery[TModel]] = []
        for part in parts:
            if not isinstance(part, APIQuery):
                raise TypeError(f"union() joins queries, not {type(part).__name__}")
            flat.extend(part.parts if isinstance(part, UnionQuery) else [part])
        if len(flat) < 2:
            raise ValueError("union() needs another query to join")
        if len({q.endpoint for q in flat}) > 1:
            raise ValueError("union() joins queries over the same endpoint: " + ", ".join(sorted({q.endpoint for q in flat})))
        first = flat[0]
        super().__init__(client=first.client, endpoint=first.endpoint, schema=first.schema, page_size=first._page_size)
        self.parts = flat
        self._rows: Iterator | None = None
        self._known: set[Any] = set()

    def _read(self) -> Iterator:
        for part in self.parts:
            yield from part._restarted(part._page_size)

    def __next__(self) -> TModel | dict:
        """The next row not given before, reading the queries one after the other.

        Returns:
            The next row.

        Raises:
            StopIteration: When there are no more rows.
            TypeError: A row has no ``pk``.
        """
        if self._exhausted:
            raise StopIteration
        if self._rows is None:
            self._rows = self._read()
        for row in self._rows:
            key = _key_of(row)
            if key not in self._known:
                self._known.add(key)
                return row
        self._exhausted = True
        raise StopIteration

    def where(self, query: dict[str, Any] | None = None, filter_fn: Callable[[Any], bool] | None = None, **kwargs: Any) -> "UnionQuery[TModel]":
        """Not available: it would be unclear which of the joined queries it narrows.

        Raises:
            TypeError: Always; narrow each query before joining them.
        """
        raise TypeError("where() is not available on a union: narrow each query before joining them")

    def order_by(self, field: str, desc: bool = False) -> "UnionQuery[TModel]":
        """Not available: each query is read on its own, so the rows cannot be ordered by the server.

        Raises:
            TypeError: Always; sort the rows with ``sorted()``.
        """
        raise TypeError("a union reads each query on its own, so the server cannot order it: use sorted()")

    def _server_total(self) -> int | None:
        """A union states no total: its rows are counted."""
        return None

    def _restarted(self, rows: int) -> "UnionQuery[TModel]":
        """The same union from the beginning."""
        return UnionQuery(*self.parts)

    def close(self) -> None:
        """Mark the query as exhausted and drop what it kept."""
        super().close()
        self._rows = iter(())
        self._known = set()
