# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for media exports in classification projects."""

from __future__ import annotations

import os
import mimetypes
import logging
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List

from pydantic import BaseModel

from urllib.parse import urljoin

from trapper_client import err
from trapper_client.api_query import APIQuery, LazyRows
from trapper_client.components._concurrency import run_concurrently
from trapper_client.progress import Progress
from trapper_client.components._classification_filters import check_page as _check_page, ClassificationFiltersMixin, true_false
from trapper_client.components.base import TrapperComponent, csv_row, is_ninja
from trapper_client.components.classification_projects import ClassificationProjectsComponent
from trapper_client.retry_utils import retrying_for_download
from trapper_client.schemas import Media, PaginatedResult
from trapper_client._pk import takes_pk
from trapper_client.schemas import ClassificationProject, Collection

logger = logging.getLogger(__name__)


class DownloadedFiles(list):
    """The paths of the files that were downloaded (it is a ``list``), and what happened to the rest.

    Attributes:
        failed: ``{media id: message}`` of the files that could not be downloaded, once their retries ran out.
        skipped: Paths that were already there (``skip_existing=True``).
        archive: Path of the ZIP made with ``compress=True``; ``None`` if none was made.
    """

    def __init__(self, downloaded=(), failed=None, skipped=None, archive=None):
        """Create the result of a download.

        Args:
            downloaded: Paths of the files saved.
            failed: Reason of each failure, by media pk.
            skipped: Paths of the files that were already there.
            archive: Path of the ZIP, if one was made.
        """
        super().__init__(downloaded)
        self.failed: Dict[int, str] = dict(failed or {})
        self.skipped: List[Path] = list(skipped or [])
        self.archive: Path | None = archive

    @property
    def ok(self) -> bool:
        """``True`` when nothing failed."""
        return not self.failed


class ClassificationMediaComponent(ClassificationFiltersMixin, TrapperComponent[Media]):
    """Component for ``/media_classification/api/media`` resource.

    Retrieve, filter, and export classification media data from Trapper.

    **Main endpoints:**

    - ``GET /media_classification/api/media/{project_id}/``: media for one classification project

    **Available filter fields:**

    | Parameter                | Type                  | Description                                                         |
    |--------------------------|----------------------|---------------------------------------------------------------------|
    | owner                    | boolean              | true = resources where the user is owner or manager                 |
    | deployment               | list of PKs          | Filter by deployment PKs                                            |
    | collection               | list of PKs          | PK of the **link** between the project and the collection, not the collection's PK (see ``get_collection_media``)                                             |
    | locations_map            | comma-separated PKs  | Filter by location PKs                                              |
    | rdate_from / rdate_to    | date                 | date_recorded range                                                 |
    | rtime_from / rtime_to    | HH:MM                | Time-of-day range on date_recorded                                  |
    | ftype                    | choice               | Filter by resource type (IMAGE, VIDEO, etc.)                        |
    | classified               | boolean              | Classified by user                                                  |
    | classified_ai            | boolean              | Classified by AI                                                    |
    | approved                 | boolean              | Classification approved                                             |
    | bboxes                   | boolean              | Has bounding boxes                                                  |
    | species                  | list of PKs          | Filter by species PKs                                               |
    | observation_type         | choice               | Filter by observation type                                          |
    | sex                      | choice               | Filter by sex                                                       |
    | age                      | choice               | Filter by age                                                       |

    **Available extra params:**

    | Parameter          | Type   | Default | Description                                      |
    |--------------------|--------|---------|--------------------------------------------------|
    | trapper_url        | bool   | True    | Include absolute Trapper URLs for each media     |
    | trapper_url_token  | bool   | True    | Include access tokens in URLs                    |
    | private_human      | bool   | True    | Include human preview URL                        |
    | private_vehicle    | bool   | True    | Include vehicle preview URL                      |
    | private_species    | list   | []      | List of species to hide                          |

    **Examples:**

        # Get one page of media
        page = client.classification_media.get_project_media(project_id=7, page_size=200)

        # Iterate over all media in a project
        for row in client.classification_media.where_project_media(project_id=7, deployment=12):
            print(row)

        # Export all media to CSV
        client.classification_media.export_project_media(project_id=7, file="/tmp/media.csv")

        # Get media from a specific collection
        page = client.classification_media.get_collection_media(project_id=7, collection_id=5)

        # Iterate over media in a collection
        for row in client.classification_media.where_collection_media(project_id=7, collection_id=5):
            print(row)

        # Export collection media to CSV
        client.classification_media.export_collection_media(
            project_id=7, collection_id=5, file="/tmp/collection_media.csv"
        )

        # Download all media files from a project
        files = client.classification_media.download_project_media_files(
            project_id=7, output_dir="/tmp/media"
        )

        # Download all media files from a collection (parallel + compressed)
        files = client.classification_media.download_collection_media_files(
            project_id=7, collection_id=5, output_dir="/tmp/collection_media",
            parallel=True, compress=True,
        )
    """

    endpoint = "media_classification/api/media/{project_id}/"
    schema = Media

    #: The parameters of the table that are not filters (they decide which files are private).
    known_filters = ClassificationFiltersMixin._filters_for(
        frozenset({"trapper_url", "trapper_url_token", "private_human", "private_vehicle"})
    )
    broken_filters = {"private_species": "answers 500 with any value, an empty one included"}
    #: On the new API the table is ``GET /api/v2/classifications/export/media/?project=<pk>``, a CSV file, and it
    #: applies ``private_species``.
    ninja_broken_filters: Dict[str, str] = {}
    _NINJA_ENDPOINT = "api/v2/classifications/export/media/"

    #: The parameters Trapper reads with ``== "True"``: any other text, ``true`` included, is false.
    _TRUE_FALSE_PARAMS = ("trapper_url", "trapper_url_token", "private_human", "private_vehicle")

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Send the booleans of the table as the text ``True``/``False``, the only one Trapper reads as true.

        A Python ``True`` goes over HTTP as ``true``, and the server compares it with ``"True"``: it took it as
        false, so ``private_human=True`` showed the files of the humans. A boolean, or the text ``true``/``false``
        in any case, is accepted; anything else is a ``ValueError`` before the request.
        """
        query = super()._normalize_query(query)
        for name in self._TRUE_FALSE_PARAMS:
            if name in query:
                query = dict(query)
                query[name] = true_false(name, query[name])
        return query

    # ── the new API ───────────────────────────────────────────────────────────

    def _ninja_query(self, project_id: int, q: Dict[str, Any]) -> Dict[str, Any]:
        """``q`` as the media table of the new API takes it."""
        q = {k: v for k, v in q.items() if k not in ("trapper_url", "page", "page_size")}
        q = {"file_type": "csv", **q, "project": project_id}
        for name in self._TRUE_FALSE_PARAMS:
            if name in q:
                q[name] = str(q[name]).lower() == "true"
        return q

    def _ninja_rows(self, project_id: int, q: Dict[str, Any]) -> list[Dict[str, Any]]:
        """Every media row of a project on the new API: one CSV file, read in one request.

        ``trapper_url`` is not a parameter there (the URLs are always absolute); the others are the same.
        """
        rows = self._csv_rows(self._NINJA_ENDPOINT, self._ninja_query(project_id, q))
        for row in rows:  # the CSV gives text: the types of the legacy JSON
            for key in ("mediaID",):
                if row.get(key) is not None:
                    row[key] = int(row[key])
            for key in ("filePublic", "favorite"):
                if row.get(key) is not None:
                    row[key] = str(row[key]).lower() == "true"
        return rows

    def _ninja_page(self, project_id: int, q: Dict[str, Any], page: int, page_size: int, validate: bool):
        _check_page(page, page_size)
        rows = self._ninja_rows(project_id, q)
        pages = max(1, -(-len(rows) // page_size))
        chunk = rows[(page - 1) * page_size : page * page_size]
        data = {"pagination": {"page": page, "pages": pages, "page_size": page_size, "count": len(rows)},
                "results": chunk}
        return self._to_paginated(data, validate=validate)

    def _ninja_models(self, project_id: int, q: Dict[str, Any], validate: bool) -> list:
        return [self._to_model(row, validate=validate) for row in self._ninja_rows(project_id, q)]

    def _ninja_export(self, project_id: int, q: Dict[str, Any], file, validate: bool):
        if q.pop("raw", False):  # the CSV as Trapper sends it
            if file is None:
                raise ValueError("raw=True saves Trapper's CSV as it comes: give a file")
            return self.client.export_all(self._NINJA_ENDPOINT, query=self._ninja_query(project_id, q), file=file)
        items = self._ninja_models(project_id, q, validate)
        if file is None:
            return items
        output_path = self.client._select_file(file)
        self.client._write_csv([csv_row(item) for item in items], output_path)
        return output_path

    # ── internal helpers ──────────────────────────────────────────────────────

    def _resolve_endpoint(self, project_id: int) -> str:
        """Build the media endpoint for a given project pk.

        Args:
            project_id: Classification project primary key.

        Returns:
            Resolved endpoint string.
        """
        return self.endpoint.replace("{project_id}", str(project_id))

    def _resolve_collection_id(self, project_id: int, collection_id: int) -> int:
        """Resolve the intermediate collection pk used by the classification project.

        Iterates the project-collection links to find the link pk corresponding
        to the given storage collection pk.

        Args:
            project_id: Classification project primary key.
            collection_id: Storage collection primary key.

        Returns:
            The intermediate link pk.

        Raises:
            err.NotFoundError: The collection is not in the project.
        """
        classification_projects = ClassificationProjectsComponent(self.client)
        all_links = classification_projects.get_all_project_collections(project_id=project_id)
        for link in all_links.results:
            if link.collection_pk == collection_id:
                return link.pk
        raise err.NotFoundError(f"collection {collection_id} is not in classification project {project_id}")

    def _extract_media_id(self, media: Any) -> int | None:
        """Extract a media identifier from a dict or Pydantic model.

        Args:
            media: Raw row as ``dict`` or model-like object with ``model_dump``.

        Returns:
            Parsed media ID as ``int`` when present and valid, otherwise ``None``.
        """
        candidates = ("id", "resource_id", "resource", "mediaID", "media_id", "pk")

        if isinstance(media, dict):
            values = media
        elif hasattr(media, "model_dump"):
            values = media.model_dump(mode="python", warnings=False)
        else:
            return None

        for key in candidates:
            value = values.get(key)
            if value is not None:
                try:
                    return int(value)
                except (TypeError, ValueError):
                    continue
        return None

    def _extract_file_url(self, media: Any) -> str | None:
        """Extract the ready-to-download file URL from a media row.

        The media list endpoint already returns an absolute ``filePath`` URL
        with the resource's access token embedded in the query string (e.g.
        ``?rt=<token>``) whenever the server-side ``trapper_url``/
        ``trapper_url_token`` flags are enabled (the client's default query).
        Downloading via this URL is required for private resources: the
        underlying Django view that serves media files is a plain view, not
        part of the DRF API, so it ignores the ``Authorization`` header this
        client sends and instead checks that ``rt`` query token.

        Args:
            media: Raw row as ``dict`` or model-like object with ``model_dump``.

        Returns:
            The file URL if present, otherwise ``None``.
        """
        candidates = ("filePath", "url", "fileURL", "file_url")

        if isinstance(media, dict):
            values = media
        elif hasattr(media, "model_dump"):
            values = media.model_dump(mode="python", warnings=False)
        else:
            return None

        for key in candidates:
            value = values.get(key)
            if value:
                return str(value)
        return None

    def _media_rows(self, rows: list[Any]) -> list[tuple[int, str]]:
        """Build ``(media_id, file_url)`` pairs from raw media rows.

        Rows missing either a resolvable id or a download URL are skipped.

        Args:
            rows: Raw rows as returned by the media list endpoint.

        Returns:
            List of ``(media_id, file_url)`` pairs.
        """
        pairs = ((self._extract_media_id(row), self._extract_file_url(row)) for row in rows)
        return [(media_id, file_url) for media_id, file_url in pairs if media_id and file_url]

    def _compress_files(
        self,
        files: list[Path],
        archive_file: str | Path | None = None,
    ) -> Path:
        """Compress a list of files into a ZIP archive.

        Args:
            files: File paths to include in the archive.
            archive_file: Target ZIP path. If ``None``, a temp file is created.

        Returns:
            Path to the created ZIP archive.
        """
        if archive_file is None:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
            archive_path = Path(tmp.name)
            tmp.close()
        else:
            archive_path = Path(archive_file)

        archive_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in files:
                if file_path.exists() and file_path.is_file():
                    zf.write(file_path, arcname=file_path.name)
        return archive_path

    def _download_media_files(
        self,
        media_rows: list[tuple[int, str]],
        output_path: Path,
        parallel: bool = False,
        max_workers: int = 4,
        compress: bool = False,
        archive_file: str | Path | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 0.5,
        retry_max_wait: float = 8.0,
        on_error: str = "continue",
        skip_existing: bool = False,
        progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
    ) -> "DownloadedFiles":
        """Download a list of media files, with optional parallelism and compression.

        Args:
            media_rows: List of ``(media_id, file_url)`` pairs to download.
                ``file_url`` must be the absolute URL from the row's
                ``filePath`` field (see :meth:`_extract_file_url`).
            output_path: Directory where files will be saved.
            parallel: Whether to use threaded parallel downloads.
            max_workers: Maximum worker threads when ``parallel`` is enabled.
            compress: Whether to create a ZIP archive from downloaded files.
            archive_file: Target ZIP path when ``compress=True``.
            retry_attempts: Maximum number of attempts per file.
            retry_min_wait: Minimum exponential backoff delay in seconds.
            retry_max_wait: Maximum exponential backoff delay in seconds.
            on_error: ``"continue"`` (default) records a failure in ``.failed`` and goes on; ``"raise"`` stops at the
                first one.
            skip_existing: Leave alone a file that is already there, so that an interrupted run can be repeated.
            progress_callback: ``callback(event, data)`` with the standard events of :mod:`trapper_client.progress`
                (task ``"download"``, in ``"files"``; the total is the files still to download).

        Returns:
            A :class:`DownloadedFiles` (a list of the downloaded paths, with ``.failed``, ``.skipped`` and
            ``.archive``).
        """
        output_path.mkdir(parents=True, exist_ok=True)
        if on_error not in ("continue", "raise"):
            raise ValueError("on_error must be 'continue' or 'raise'")

        def _download_one(media_id: int, file_url: str) -> Path:
            return self.download_media_file(
                file_url=file_url,
                file=output_path / f"media_{media_id}",
                retry_attempts=retry_attempts,
                retry_min_wait=retry_min_wait,
                retry_max_wait=retry_max_wait,
            )

        downloaded: list[Path] = []
        failed: Dict[int, str] = {}
        skipped: list[Path] = []

        pending: list[tuple[int, str]] = []
        for media_id, file_url in dict(media_rows).items():  # once each: two threads would write the same file
            target = output_path / f"media_{media_id}"
            if skip_existing and target.exists():
                skipped.append(target)
            else:
                pending.append((media_id, file_url))

        progress = Progress(progress_callback, "download", len(pending), "files")
        progress.start()
        completed = False
        try:
            if parallel and len(pending) > 1:
                workers = max(1, min(max_workers, len(pending)))
                for (media_id, _), path, error in run_concurrently(
                    pending, lambda job: _download_one(*job), workers, thread_name_prefix="trapper-media",
                ):
                    if error is None:
                        downloaded.append(path)
                        progress.advance(status="downloaded", media_id=media_id, path=path)
                    elif on_error == "raise":
                        raise error
                    else:
                        failed[media_id] = str(error)
                        progress.advance(status="failed", media_id=media_id, error=error)
            else:
                for media_id, file_url in pending:
                    try:
                        downloaded.append(_download_one(media_id, file_url))
                    except Exception as exc:
                        if on_error == "raise":
                            raise
                        failed[media_id] = str(exc)
                        progress.advance(status="failed", media_id=media_id, error=exc)
                    else:
                        progress.advance(status="downloaded", media_id=media_id, path=downloaded[-1])
            completed = True
        finally:
            progress.finish(ok=completed and not failed)

        if failed:
            logger.warning(
                "%d of %d media files were not downloaded (media ids: %s): see .failed",
                len(failed), len(pending), ", ".join(str(k) for k in sorted(failed)[:10]),
            )

        archive = None
        if compress and (downloaded or skipped):  # the archive has what was there already too
            archive = self._compress_files(skipped + downloaded, archive_file=archive_file)

        return DownloadedFiles(downloaded, failed, skipped, archive)

    # ── project media ─────────────────────────────────────────────────────────

    @takes_pk(project_id=ClassificationProject)
    def get_project_media(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Media]:
        """Fetch one page of media rows for a classification project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page: Page number to fetch.
            page_size: Number of items per page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``PaginatedResult[Media]`` for the requested page.
        """
        if is_ninja(self.client):
            return self._ninja_page(project_id, self._merge_query(query, kwargs), page, page_size, validate)
        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._resolve_endpoint(project_id),
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def where_project_media(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        filter_fn: Callable[[Any], bool] | None = None,
        **kwargs: Any,
    ) -> APIQuery[Media]:
        """Return a lazy iterator over media rows for a classification project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            filter_fn: Client-side condition the rows must meet.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Lazy ``APIQuery[Media]`` iterator yielding media rows.
        """
        if is_ninja(self.client):
            q = self._merge_query(query, kwargs)
            return LazyRows(lambda: self._ninja_models(project_id, q, validate), filter_fn)
        return self.where(
            query=query,
            page_size=page_size,
            validate=validate,
            filter_fn=filter_fn,
            overwrite_endpoint=self._resolve_endpoint(project_id),
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def export_project_media(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        file: str | Path | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> Path | list[BaseModel]:
        """Export all media rows for a classification project to CSV or model list.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            file: Output CSV file path. If ``None``, returns a list of models.
            validate: Whether to validate rows with Pydantic before writing.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``Path`` to the generated CSV when ``file`` is provided,
            otherwise ``list[Media]``.
        """
        if is_ninja(self.client):
            raw = kwargs.pop("raw", False)  # not a filter of the server
            return self._ninja_export(project_id, {**self._merge_query(query, kwargs), "raw": raw}, file, validate)
        return self.export(
            query=query,
            file=file,
            validate=validate,
            overwrite_endpoint=self._resolve_endpoint(project_id),
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def get_project_media_by_id(
        self,
        project_id: int | ClassificationProject,
        media_id: int,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> Media | None:
        """Find one media record within a project by its media/resource ID.

        Iterates project media lazily and returns the first matching record.

        Args:
            project_id: Classification project primary key.
            media_id: Target media/resource identifier.
            query: Base query parameters.
            validate: Whether to validate the matching row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Matching ``Media`` if found, otherwise ``None``.
        """
        for row in self.where_project_media(
            project_id=project_id,
            query=query,
            page_size=200,
            validate=validate,
            **kwargs,
        ):
            if self._extract_media_id(row) == media_id:
                return row
        return None

    @takes_pk(project_id=ClassificationProject)
    def download_project_media_files(
        self,
        project_id: int | ClassificationProject,
        output_dir: str | Path | None = None,
        query: Dict[str, Any] | None = None,
        parallel: bool = False,
        max_workers: int = 4,
        compress: bool = False,
        archive_file: str | Path | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 0.5,
        retry_max_wait: float = 8.0,
        on_error: str = "continue",
        skip_existing: bool = False,
        progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
        **kwargs: Any,
    ) -> "DownloadedFiles":
        """Download all media files for one classification project.

        Args:
            project_id: Classification project primary key.
            output_dir: Directory where files are saved. Defaults to current dir.
            query: Base query parameters used to filter media rows.
            parallel: Whether to use threaded parallel downloads.
            max_workers: Maximum worker threads when ``parallel`` is enabled.
            compress: Whether to create a ZIP archive from downloaded files.
            archive_file: Target ZIP path when ``compress=True``.
            retry_attempts: Maximum number of attempts per file download.
            retry_min_wait: Minimum exponential backoff delay in seconds.
            retry_max_wait: Maximum exponential backoff delay in seconds.
            on_error: ``"continue"`` (default) records a failure in ``.failed`` and goes on; ``"raise"`` stops at the
                first one.
            skip_existing: Leave alone a file that is already there (a download is written to a ``.part`` file and only
                gets its name when it is complete, so an interrupted run can be repeated).
            progress_callback: ``callback(event, data)`` with the standard events of :mod:`trapper_client.progress`
                (task ``"download"``, in ``"files"``).
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            A :class:`DownloadedFiles`: the list of the downloaded paths, with ``.failed`` (``{media id: message}``),
            ``.skipped`` and ``.ok``.
        """
        q = self._merge_query(query, kwargs)
        if is_ninja(self.client):
            media_rows = self._media_rows(self._ninja_rows(project_id, q))
        else:
            data = self._get_all_or_empty(self._resolve_endpoint(project_id), q)
            result = self._to_paginated(data, validate=False)
            media_rows = self._media_rows(result.results)

        if archive_file is None and compress:
            archive_file = Path(output_dir or ".") / f"project_{project_id}_media.zip"

        return self._download_media_files(
            media_rows=media_rows,
            output_path=Path(output_dir or "."),
            parallel=parallel,
            max_workers=max_workers,
            compress=compress,
            archive_file=archive_file,
            retry_attempts=retry_attempts,
            retry_min_wait=retry_min_wait,
            retry_max_wait=retry_max_wait,
            on_error=on_error,
            skip_existing=skip_existing,
            progress_callback=progress_callback,
        )

    # ── collection media ──────────────────────────────────────────────────────

    @takes_pk(project_id=ClassificationProject, collection_id=Collection)
    def get_collection_media(
        self,
        project_id: int | ClassificationProject,
        collection_id: int | Collection,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[Media]:
        """Fetch one page of media rows for a collection within a project.

        Args:
            project_id: Classification project primary key.
            collection_id: Storage collection primary key.
            query: Base query parameters.
            page: Page number to fetch.
            page_size: Number of items per page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``PaginatedResult[Media]`` for the requested page.
        """
        if is_ninja(self.client):
            q = self._merge_query(query, kwargs)
            q["collection"] = collection_id  # the storage collection's pk, not the link's
            return self._ninja_page(project_id, q, page, page_size, validate)
        link_id = self._resolve_collection_id(project_id, collection_id)
        q = {**(query or {}), **kwargs, "collection": link_id}
        return self.get(
            query=q,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._resolve_endpoint(project_id),
        )

    @takes_pk(project_id=ClassificationProject, collection_id=Collection)
    def where_collection_media(
        self,
        project_id: int | ClassificationProject,
        collection_id: int | Collection,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        filter_fn: Callable[[Any], bool] | None = None,
        **kwargs: Any,
    ) -> APIQuery[Media]:
        """Return a lazy iterator over media rows for a collection within a project.

        Args:
            project_id: Classification project primary key.
            collection_id: Storage collection primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            filter_fn: Client-side condition the rows must meet.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Lazy ``APIQuery[Media]`` iterator yielding collection media rows.
        """
        if is_ninja(self.client):
            q = self._merge_query(query, kwargs)
            q["collection"] = collection_id
            return LazyRows(lambda: self._ninja_models(project_id, q, validate), filter_fn)
        link_id = self._resolve_collection_id(project_id, collection_id)
        q = {**(query or {}), **kwargs, "collection": link_id}
        return self.where(
            query=q,
            page_size=page_size,
            validate=validate,
            filter_fn=filter_fn,
            overwrite_endpoint=self._resolve_endpoint(project_id),
        )

    @takes_pk(project_id=ClassificationProject, collection_id=Collection)
    def export_collection_media(
        self,
        project_id: int | ClassificationProject,
        collection_id: int | Collection,
        query: Dict[str, Any] | None = None,
        file: str | Path | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> Path | list[BaseModel]:
        """Export all media rows for a collection within a project to CSV or model list.

        Args:
            project_id: Classification project primary key.
            collection_id: Storage collection primary key.
            query: Base query parameters.
            file: Output CSV file path. If ``None``, returns a list of models.
            validate: Whether to validate rows with Pydantic before writing.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``Path`` to the generated CSV when ``file`` is provided,
            otherwise ``list[Media]``.
        """
        if is_ninja(self.client):
            raw = kwargs.pop("raw", False)
            q = {**self._merge_query(query, kwargs), "collection": collection_id, "raw": raw}
            return self._ninja_export(project_id, q, file, validate)
        link_id = self._resolve_collection_id(project_id, collection_id)
        q = {**(query or {}), **kwargs, "collection": link_id}
        return self.export(
            query=q,
            file=file,
            validate=validate,
            overwrite_endpoint=self._resolve_endpoint(project_id),
        )

    @takes_pk(project_id=ClassificationProject, collection_id=Collection)
    def download_collection_media_files(
        self,
        project_id: int | ClassificationProject,
        collection_id: int | Collection,
        output_dir: str | Path | None = None,
        query: Dict[str, Any] | None = None,
        parallel: bool = False,
        max_workers: int = 4,
        compress: bool = False,
        archive_file: str | Path | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 0.5,
        retry_max_wait: float = 8.0,
        on_error: str = "continue",
        skip_existing: bool = False,
        progress_callback: Callable[[str, Dict[str, Any]], None] | None = None,
        **kwargs: Any,
    ) -> "DownloadedFiles":
        """Download all media files for one collection within a project.

        Args:
            project_id: Classification project primary key.
            collection_id: Storage collection primary key.
            output_dir: Directory where files are saved. Defaults to current dir.
            query: Base query parameters used to filter media rows.
            parallel: Whether to use threaded parallel downloads.
            max_workers: Maximum worker threads when ``parallel`` is enabled.
            compress: Whether to create a ZIP archive from downloaded files.
            archive_file: Target ZIP path when ``compress=True``.
            retry_attempts: Maximum number of attempts per file download.
            retry_min_wait: Minimum exponential backoff delay in seconds.
            retry_max_wait: Maximum exponential backoff delay in seconds.
            on_error: ``"continue"`` (default) records a failure in ``.failed`` and goes on; ``"raise"`` stops at the
                first one.
            skip_existing: Leave alone a file that is already there (a download is written to a ``.part`` file and only
                gets its name when it is complete, so an interrupted run can be repeated).
            progress_callback: ``callback(event, data)`` with the standard events of :mod:`trapper_client.progress`
                (task ``"download"``, in ``"files"``).
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            A :class:`DownloadedFiles`: the list of the downloaded paths, with ``.failed`` (``{media id: message}``),
            ``.skipped`` and ``.ok``.
        """
        q = self._merge_query(query, kwargs)
        if is_ninja(self.client):
            q["collection"] = collection_id
            media_rows = self._media_rows(self._ninja_rows(project_id, q))
        else:
            q["collection"] = self._resolve_collection_id(project_id, collection_id)
            data = self._get_all_or_empty(self._resolve_endpoint(project_id), q)
            result = self._to_paginated(data, validate=False)
            media_rows = self._media_rows(result.results)

        if archive_file is None and compress:
            archive_file = (
                Path(output_dir or ".")
                / f"project_{project_id}_collection_{collection_id}_media.zip"
            )

        return self._download_media_files(
            media_rows=media_rows,
            output_path=Path(output_dir or "."),
            parallel=parallel,
            max_workers=max_workers,
            compress=compress,
            archive_file=archive_file,
            retry_attempts=retry_attempts,
            retry_min_wait=retry_min_wait,
            retry_max_wait=retry_max_wait,
            on_error=on_error,
            skip_existing=skip_existing,
            progress_callback=progress_callback,
        )

    # ── file download ─────────────────────────────────────────────────────────

    def download_media_file(
        self,
        file_url: str,
        file: str | Path | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 0.5,
        retry_max_wait: float = 8.0,
    ) -> Path:
        """Download one media file with retry support.

        The file is streamed to disk into a temporary ``.part`` file that is moved to ``file`` when it is
        complete, so a download that fails never leaves a half-written file there. Network failures and
        ``502``/``503``/``504`` answers are retried with exponential backoff (tenacity); a ``404`` or any other
        answer is not, since another attempt cannot fix it.

        Args:
            file_url: Absolute download URL for the file, as returned in a
                media row's ``filePath`` field (see :meth:`_extract_file_url`).
                Downloading via this URL — instead of guessing the storage
                endpoint from a media id — is what makes this work for
                private resources too, since it already carries the
                resource's access token in the query string. Nothing else is
                sent: no API token and no session.
            file: Output file path. If ``None``, a temp file is created, with the extension of the type the server
                says the file is (``.jpg``, ``.mp4``...).
            retry_attempts: Attempts in total, the first one included (``1`` disables the retries).
            retry_min_wait: Minimum exponential backoff delay in seconds.
            retry_max_wait: Maximum exponential backoff delay in seconds.

        Returns:
            Path to the downloaded media file.

        Raises:
            err.NotFoundError: The file does not exist or the token is not valid (Trapper answers ``404``).
            err.APIError: Any other failure.
        """
        temporary = file is None
        if temporary:
            handle, name = tempfile.mkstemp(prefix="media_")
            os.close(handle)
            output_path = Path(name)
        else:
            output_path = self.client._select_file(file)
        retrying = retrying_for_download(retry_attempts, retry_min_wait, retry_max_wait)
        try:
            return retrying(self._download_once, file_url, output_path, temporary)
        except BaseException:
            if temporary:
                output_path.unlink(missing_ok=True)
            raise

    def _download_once(self, file_url: str, target: Path, add_suffix: bool = False) -> Path:
        """One attempt at :meth:`download_media_file`: stream to ``<target>.part`` and move it into place.

        With ``add_suffix`` the extension of the answer's content type is added to ``target``.
        """
        url = file_url
        if "://" not in file_url:  # a relative one is of the server
            url = urljoin(f"{self.client.base_url.rstrip('/')}/", file_url)
        with self.client._client.stream("GET", url) as response:
            status = response.status_code
            if status != 200:
                if status in (502, 503, 504):
                    raise err.TransientDownloadError(f"the server answered {status}")
                error = err.HTTP_ERRORS_MAP.get(status, err.APIError)
                raise error(
                    f"download of {file_url.split('?')[0]}: the server answered {status}",
                    **err.problem_fields(response),
                )
            if response.headers.get("x-accel-redirect") and response.headers.get("content-length") == "0":
                raise err.APIError(
                    "download: the server answered 200 with no body and an X-Accel-Redirect header: it is not behind "
                    "the proxy that serves Trapper's files, so the file cannot be downloaded"
                )
            part = target.with_name(target.name + ".part")
            try:
                with part.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        handle.write(chunk)
                final = target
                if add_suffix:
                    kind = str(response.headers.get("content-type") or "").split(";")[0].strip()
                    final = target.with_name(target.name + (mimetypes.guess_extension(kind) or ""))
                part.replace(final)
                if final != target:
                    target.unlink(missing_ok=True)  # the empty file that reserved the name
            except BaseException:
                part.unlink(missing_ok=True)
                raise
        return final
