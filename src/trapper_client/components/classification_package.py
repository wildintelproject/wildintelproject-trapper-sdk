# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for classification results data package endpoint."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Iterable

from urllib.parse import urlparse

from trapper_client import err
from trapper_client._redact import redact_text
from trapper_client.api_query import APIQuery
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client._stream import check_not_proxied, resolve_url, save_stream
from trapper_client.retry_utils import retrying_for_download
from trapper_client.schemas import DataPackage, ResultsDataPackageResponse
from trapper_client._pk import takes_pk
from trapper_client.schemas import ClassificationProject


#: The parameters Trapper reads (``ResultsDataPackageGeneratorParams``), by version.
_PACKAGE_PARAMS = frozenset({
    "clear_cache", "release", "get_released", "export_format", "export_filetype", "approved_only", "exclude_blank",
    "all_deployments", "filter_deployments", "include_events", "events_count_var", "trapper_url_token",
    "private_human", "private_vehicle", "private_species", "name", "version", "title", "description", "keywords",
    "licenses",
})

#: The names the new API's body uses where the old query used another.
_NINJA_RENAMED = {"export_format": "format", "export_filetype": "file_type"}

#: What the body of the new API takes: the old names are kept (the SDK renames two), and ``get_released`` stays so
#: that it fails with its own message.
_NINJA_PARAMS = _PACKAGE_PARAMS | {"format", "file_type", "split_custom_attrs"}

#: Parameters Trapper types as a list but reads as one text: they always fail (see ``_UNREADABLE``).
_UNREADABLE = {
    "keywords": "400 \"'a' is not of type 'array'\"",
    "licenses": "400 \"'str' object has no attribute 'name'\"",
    "private_species": "400 \"'is_in' cannot check for List(String) values\"",
}


class ClassificationPackageComponent(TrapperComponent[ResultsDataPackageResponse]):
    """The **Camtrap DP data package** of a classification project (``client.classification_package``).

    - ``GET /media_classification/api/package/{project_id}/``: Trapper builds the package (a zip with
      ``datapackage.json`` and the ``deployments``, ``media`` and ``observations`` tables, plus ``events`` with
      ``include_events``), or takes it from its cache, and answers ``{"data": {"message", "errors", "package"}}``.
      ``package`` is the download URL: it carries its own token (``?rt=...``), works without the API token, and
      stays valid until the package is rebuilt. :meth:`download_package` saves it;
      :meth:`download_project_package` builds and saves it in one call.

    The package is built in the request (seconds for a small project). Trapper caches one per set of
    parameters: ``clear_cache=True`` rebuilds it.

    **New API** (Trapper ``0fa1787`` and later): ``POST /api/v2/classification-projects/{project_id}/packages/`` with
    the options as a JSON body. It answers ``200`` with the package when the account built one with the same options,
    or ``202`` with a task that builds it in the background. :meth:`get_project_package` waits for the task
    (``wait=False`` returns its ``task_id`` at once; ``client.tasks.wait()`` waits for it) and gives the same
    :class:`~trapper_client.schemas.ResultsDataPackageResponse`, with ``data.package`` the download address, so
    :meth:`download_package` and :meth:`download_project_package` work on both versions. The options are the ones above
    under the names ``export_format`` and ``export_filetype`` (the SDK sends them as ``format`` and ``file_type``);
    ``keywords``, ``licenses`` and ``private_species`` are real lists there. ``get_released`` is gone: read the
    released packages with :meth:`list_packages` (``is_released=True``). The packages the account may download are
    listed by :meth:`list_packages` and read one by one by :meth:`get_package`.

    **Parameters** (Trapper ignores any other without an error; the SDK emits an ``UnknownFilterWarning``):

    | Parameter | Type | Default | Description |
    |---|---|---|---|
    | clear_cache | bool | False | Rebuild instead of reusing the cached package |
    | release | bool | False | Mark the package as a release (see the warning below) |
    | get_released | bool | False | Return the latest release instead (see the warning below) |
    | export_format | str | ``"camtrapdp"`` | Or ``"trapper"`` (Trapper's columns; no events) |
    | export_filetype | str | ``"csv.gz"`` | Or ``"parquet"`` (anything else is a ``400``) |
    | split_custom_attrs | bool | False | **v2**, ``"trapper"`` format: one column per custom attribute (not importable) |
    | approved_only | bool | True | Only approved classifications |
    | exclude_blank | bool | False | Leave out blank observations |
    | all_deployments | bool | True | Every deployment of the project |
    | filter_deployments | str | | Only deployments whose ``deploymentID`` **contains** this text (not PKs) |
    | include_events | bool | False | Add the events (sequences) table |
    | events_count_var | str | ``"count"`` | Count variable of the events table |
    | trapper_url_token, private_human, private_vehicle | bool | True | As in ``classification_media`` |
    | name, version, title, description | str | | Package metadata (``version`` ``"1.0"``) |

    ``keywords``, ``licenses`` and ``private_species`` are lists for Trapper, but it reads one text per parameter and
    always fails on them: the SDK raises a ``ValueError`` instead. The package takes the research project's keywords
    and ``private`` licenses.

    ``release``/``get_released`` do not work together through the API: a release built here is stored as a cached
    package, which ``get_released`` does not look at; and ``get_released=True`` with no release builds a new package
    next to the cached one, after which Trapper answers ``400 "get() returned more than one UserDataPackage"`` for
    those parameters (``clear_cache`` included) until an admin deletes one.

    On **v1** the contributors of the package are the admins of the classification project: a project with no
    admin role fails (``[] should be non-empty at property 'contributors'``).

    Example::

        path = client.classification_package.download_project_package(
            7, "doñana.zip", clear_cache=True, approved_only=False, title="Doñana camera traps 2026",
        )
    """

    endpoint = versioned("media_classification/api/package/{project_id}/",
                         ninja="api/v2/classification-projects/{project_id}/packages/")
    schema = ResultsDataPackageResponse
    known_filters = {"v1": _PACKAGE_PARAMS, "v2": _PACKAGE_PARAMS, "ninja": _NINJA_PARAMS}

    def _check_params(self, q: Dict[str, Any]) -> None:
        unreadable = [name for name in _UNREADABLE if name in q]
        if unreadable:
            raise ValueError(
                "Trapper cannot read " + ", ".join(f"{n} (it answers {_UNREADABLE[n]})" for n in unreadable)
                + ": it types them as lists but reads one text per parameter. Leave them out; the package takes "
                "the research project's keywords and 'private' licenses."
            )

    @takes_pk(project_id=ClassificationProject)
    def get_project_package(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        raise_on_error: bool = True,
        wait: bool = True,
        timeout: float = 600.0,
        interval: float = 1.0,
        **kwargs: Any,
    ) -> ResultsDataPackageResponse | Dict[str, Any]:
        """Generate or fetch package metadata and download URL for one project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            validate: Whether to validate the payload with Pydantic. ``False`` builds the same model without validating
                it, so its nested values stay as the server sends them (plain dictionaries).
            raise_on_error: Whether to raise mapped API exceptions (e.g. a
                generation failure returned as a 400, or an invalid project).
            wait: New API: wait for the task that builds the package. With ``False`` the answer has ``data.task_id``
                and no ``data.package`` until ``client.tasks.wait()`` is done.
            timeout: New API: seconds to wait for the task.
            interval: New API: seconds between polls of the task.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``ResultsDataPackageResponse`` (built without validation when ``validate=False``). The raw dictionary only
            for a failed request with ``raise_on_error=False``.

        Raises:
            err.APIError: If the request fails (a 4xx/5xx response) and
                ``raise_on_error=True``. The exception message includes the
                server's actual ``data.message``/``data.errors`` when the
                response is JSON — but a genuine unhandled server-side
                exception (as opposed to a reported generation failure)
                returns Django's plain HTML error page instead, with no JSON
                body at all; this method detects that case and raises a
                clear error with a text snippet rather than crashing on
                ``response.json()``.

        Example::

            response = client.classification_package.get_project_package(
                project_id=7,
                clear_cache=True,
                approved_only=False,
                title="Doñana camera traps 2026",
            )
        """
        q = self._merge_query(query, kwargs)
        endpoint = self.endpoint.replace("{project_id}", str(int(project_id)))
        if is_ninja(self.client):
            return self._build_package(endpoint, q, validate, raise_on_error, wait, timeout, interval)
        self._check_params(q)

        # Use raw request here because APIClientBase.get wraps plain JSON into
        # pagination/results envelope, but this endpoint already has a fixed
        # JSON shape. raise_on_error=False here regardless of the caller's
        # setting: this endpoint's error body is
        # {"data": {"message", "errors", "package"}}, not the
        # {"_error": {"message": ...}} shape APIClientBase._handle_error
        # expects — letting it auto-raise would surface the raw dict repr
        # instead of the server's actual validation message. We parse the
        # real body ourselves below and raise a clean error from it instead.
        response = self.client.make_request(
            endpoint=endpoint, method="GET", query=q, raise_on_error=False,
        )

        if not (200 <= response.status_code < 300):
            if raise_on_error:
                detail = self._error_detail(response)
                error_cls = err.HTTP_ERRORS_MAP.get(response.status_code, err.APIError)
                raise error_cls(
                    f"Classification package request failed (status {response.status_code}): {detail}",
                    **err.problem_fields(response),
                )
            try:
                return response.json()
            except ValueError:
                return {"data": {"message": response.text[:2000], "errors": None, "package": None}}

        try:
            data = response.json()
        except ValueError as e:
            raise err.APIError(
                f"Classification package request returned status {response.status_code} but "
                f"the response body isn't JSON — this is unexpected for a success status; "
                f"check the server logs. Response snippet: {response.text[:1000]}"
            ) from e

        if validate:
            return ResultsDataPackageResponse.model_validate(data)
        if isinstance(data, dict):
            return ResultsDataPackageResponse.model_construct(**data)
        return data

    @staticmethod
    def _package_response(
        validate: bool, message: str | None, package: str | None = None, task_id: str | None = None,
        errors: Any = None, package_id: int | None = None,
    ) -> ResultsDataPackageResponse:
        """The answer in the form of v1, filled from what the new API gave."""
        fields = dict(message=message, errors=errors, package=package, task_id=task_id)
        if package_id is not None:
            fields["package_id"] = package_id  # the primary key of the package, for list_packages() and get_package()
        if validate:
            return ResultsDataPackageResponse.model_validate({"data": fields})
        return ResultsDataPackageResponse.model_construct(data=fields)  # a plain dict, as on v1

    def _build_package(
        self, endpoint: str, q: Dict[str, Any], validate: bool, raise_on_error: bool, wait: bool, timeout: float,
        interval: float,
    ) -> ResultsDataPackageResponse | Dict[str, Any]:
        """The new API: ``POST`` the options, then wait for the task unless the package was already built."""
        if "get_released" in q:
            raise ValueError("get_released is gone on the new API: read the released packages with "
                             "list_packages(project_id, is_released=True)")
        body = {_NINJA_RENAMED.get(name, name): value for name, value in q.items()}
        response = self.client.make_request(endpoint=endpoint, method="POST", body=body, raise_on_error=False)
        if not (200 <= response.status_code < 300):
            if raise_on_error:
                error_cls = err.HTTP_ERRORS_MAP.get(response.status_code, err.APIError)
                raise error_cls(
                    f"Classification package request failed (status {response.status_code}): "
                    f"{self._error_detail(response)}", **err.problem_fields(response))
            try:
                return response.json()
            except ValueError:
                return {"data": {"message": response.text[:2000], "errors": None, "package": None}}
        try:
            data = response.json()
        except ValueError as e:
            raise err.APIError(
                f"Classification package request returned status {response.status_code} but the response body "
                f"isn't JSON; check the server logs. Response snippet: {response.text[:1000]}"
            ) from e
        if response.status_code == 200:  # the package the account built with these options
            package = DataPackage.model_validate(data)
            return self._package_response(validate, "The package was already built.", package.download_url,
                                          package_id=package.pk)
        task_id = data["task_id"]
        if not wait:
            return self._package_response(validate, data.get("message"), task_id=task_id)
        try:
            task = self.client.tasks.wait(task_id, timeout=timeout, interval=interval)
        except err.TaskFailedError as exc:
            if raise_on_error:
                raise
            return self._package_response(validate, str(exc), task_id=task_id, errors=getattr(exc.task, "error", None))
        result = task.result or {}
        return self._package_response(validate, result.get("message"), result.get("download_url"), task_id,
                                      package_id=result.get("package"))

    @takes_pk(project_id=ClassificationProject)
    def list_packages(
        self, project_id: int | ClassificationProject, is_released: bool | None = None, is_mine: bool | None = None,
        page_size: int = 50, owners: int | Iterable[int] | None = None,
    ) -> APIQuery[DataPackage]:
        """The results data packages of a project that the account may download (**new API only**).

        The ones the account built, here or in the web application, and every released one; a superuser reads all of
        them. Newest first. Nothing is built.

        Args:
            project_id: Classification project primary key.
            is_released: ``True``: only the released ones; ``False``: only the others.
            is_mine: ``True``: only the account's own; ``False``: only those other users built.
            page_size: Rows per request.
            owners: Only the packages built by these users (PKs). Trapper ``2.0.0a6`` or later.

        Returns:
            A lazy query of :class:`~trapper_client.schemas.DataPackage`.

        Raises:
            UnsupportedVersionError: On Trapper v1.

        Example::

            for package in client.classification_package.list_packages(7, is_released=True):
                print(package.pk, package.created_at, package.download_url)
        """
        self._require_ninja("list_packages")
        query = {k: v for k, v in (("is_released", is_released), ("is_mine", is_mine)) if v is not None}
        if owners is not None:
            query["owners"] = self._as_list(owners)
        endpoint = self.endpoint.replace("{project_id}", str(int(project_id)))
        return APIQuery(self.client, endpoint, query, DataPackage, page_size=page_size)

    @takes_pk(project_id=ClassificationProject)
    def get_package(self, project_id: int | ClassificationProject, package_id: int) -> DataPackage:
        """One results data package of a project (**new API only**).

        Raises:
            UnsupportedVersionError: On Trapper v1.
            err.NotFoundError: There is no such package, or the account may not download it.
        """
        self._require_ninja("get_package")
        endpoint = self.endpoint.replace("{project_id}", str(int(project_id)))
        return DataPackage.model_validate(self.client.get_one(f"{endpoint.rstrip('/')}/{int(package_id)}"))

    def _require_ninja(self, method: str) -> None:
        if not is_ninja(self.client):
            raise err.UnsupportedVersionError(f"{method}() needs the new API of Trapper (v2): v1 has no such route")

    def _error_detail(self, response) -> str:
        """Best-effort extraction of an error detail from a failed request.

        The endpoint normally returns JSON (``{"data": {"message", "errors", ...}}``)
        even on failure, but a genuine *unhandled* server-side exception (as
        opposed to a reported generation failure the view catches) bypasses
        that and returns Django's plain HTML error page instead — calling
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
            return redact_text(f"non-JSON response (likely an unhandled server error): {response.text[:1000]}")

        if err.is_problem(payload):
            return err.problem_text(payload)

        block = payload.get("data", {}) if isinstance(payload, dict) else {}
        message = block.get("message") or "Classification package request failed"
        errors = block.get("errors")
        detail = f"{message}: {errors}" if errors else message
        if errors and "property 'contributors'" in str(errors):
            detail += (
                " (the contributors of the package are the admins of the classification project: give the project"
                " an admin role)"
            )
        if errors and "returned more than one UserDataPackage" in str(errors):
            detail += (
                " (Trapper has two cached packages for these parameters, usually after get_released=True on a "
                "project with no release; it fails for them until an admin deletes one in Django admin, User data "
                "packages)"
            )
        return detail

    def download_package(
        self,
        package: str | DataPackage | ResultsDataPackageResponse | Dict[str, Any],
        file: str | Path,
        retry_attempts: int = 3,
        retry_min_wait: float = 1.0,
        retry_max_wait: float = 10.0,
        progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
    ) -> Path:
        """Save a package Trapper built (the ``package`` URL of :meth:`get_project_package`) to a zip.

        The URL carries its own token, so no login is needed. It is streamed to a ``.part`` file beside it and moved into
        place; network failures and ``502``/``503``/``504`` answers are retried.

        Args:
            package: The response of :meth:`get_project_package`, a :class:`~trapper_client.schemas.DataPackage`
                (:meth:`list_packages`), or the download URL.
            file: Where to save the zip. An existing directory saves it as ``<package id>.zip``.
            retry_attempts: Attempts in total, the first one included.
            retry_min_wait: Minimum backoff in seconds.
            retry_max_wait: Maximum backoff in seconds.
            progress_callback: Told how many bytes came (``task="download"``, ``unit="bytes"``, the ``Content-Length`` as
                ``total``): a package is large, so ``tqdm_progress()`` or ``rich_progress()`` draw a bar from it. A retry
                starts it again.

        Returns:
            The ``Path`` of the zip.

        Raises:
            ValueError: The response has no package URL.
            err.NotFoundError: The URL is no longer valid (the package was rebuilt).
        """
        url = package
        if isinstance(package, DataPackage):
            url = package.download_url
        elif isinstance(package, ResultsDataPackageResponse):
            data = package.data  # a plain dict when the response was not validated
            url = data.get("package") if isinstance(data, dict) else getattr(data, "package", None)
        elif isinstance(package, dict):
            url = (package.get("data") or {}).get("package")
        if not url:
            raise ValueError("the response has no package URL (data.package): the package was not built")
        if str(file).endswith(("/", os.sep)):
            Path(file).mkdir(parents=True, exist_ok=True)  # "downloads/" is a directory, there or not
        target = Path(file)
        if target.is_dir():
            name = Path(urlparse(url).path.rstrip("/")).name or "package"
            target = target / (name if name.lower().endswith(".zip") else f"{name}.zip")
        retrying = retrying_for_download(retry_attempts, retry_min_wait, retry_max_wait)
        return retrying(self._download_once, url, target, progress_callback)

    def _download_once(self, url: str, target: Path,
                       progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None) -> Path:
        url = resolve_url(self.client.base_url, url)  # a relative one is of the server
        with self.client._client.stream("GET", url) as response:
            status = response.status_code
            if status in (502, 503, 504):
                raise err.TransientDownloadError(f"package: the server answered {status}")
            if status == 404:
                raise err.NotFoundError(
                    "package: not found; the URL is no longer valid once the package is rebuilt",
                    **err.problem_fields(response),
                )
            if status != 200:
                raise err.HTTP_ERRORS_MAP.get(status, err.APIError)(
                    f"package: the server answered {status}", **err.problem_fields(response)
                )
            check_not_proxied(response, "package")
            return save_stream(response, target, progress_callback)

    @takes_pk(project_id=ClassificationProject)
    def download_project_package(
        self, project_id: int | ClassificationProject, file: str | Path, query: Dict[str, Any] | None = None,
        retry_attempts: int = 3, retry_min_wait: float = 1.0, retry_max_wait: float = 10.0,
        progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None, **kwargs: Any,
    ) -> Path:
        """Build (or take from the cache) the package of a project and save it to a zip.

        Args:
            project_id: Classification project primary key.
            file: Where to save the zip (a directory saves it as ``<package id>.zip``).
            query: Parameters of :meth:`get_project_package`.
            retry_attempts: Attempts of the download, as in :meth:`download_package`.
            retry_min_wait: Shortest wait between them, in seconds.
            retry_max_wait: Longest wait between them, in seconds.
            progress_callback: Told how many bytes of the zip came, as in :meth:`download_package`.
            **kwargs: More parameters (``clear_cache=True``, ``approved_only=False``, ...).

        Returns:
            The ``Path`` of the zip.
        """
        response = self.get_project_package(project_id, query=query, **kwargs)
        return self.download_package(response, file, retry_attempts, retry_min_wait, retry_max_wait, progress_callback)

