# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""HTTP client base of the SDK: requests, errors, pages, file downloads and the web session of Trapper."""

from __future__ import annotations

import threading
import csv
import io
import os
import re
import ssl
import tempfile

from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Mapping, Union
from urllib.parse import urlsplit
import httpx
import attr
from typing_extensions import Literal
from trapper_client import _codecs, _html_errors, _web_session, err
from trapper_client._stream import check_not_proxied, is_own_server, raise_for_download, resolve_url, save_stream
from trapper_client.retry_utils import retrying_for_download
from trapper_client._redact import protect_httpx_logs, redact_json, redact_query, redact_text
from trapper_client.api_query import MAX_PAGE_SIZE
import logging

logger = logging.getLogger(__name__)

protect_httpx_logs()

#: What ``verify_ssl`` takes: ``True`` (the certificates of the system), ``False`` (no check), the path of a CA
#: certificate, or an ``ssl.SSLContext`` you have made. ``None`` is ``True``.
VerifySSL = Union[bool, str, os.PathLike, ssl.SSLContext, None]


def ssl_verify(verify_ssl: VerifySSL) -> bool | ssl.SSLContext:
    """What to pass to httpx as ``verify=`` for a ``verify_ssl`` of the client.

    The path of a CA certificate becomes an ``ssl.SSLContext`` (httpx deprecates the path as ``verify=``), a new one each
    time, so that two clients do not share it.

    Raises:
        ValueError: ``verify_ssl`` is not a boolean, a path or an ``ssl.SSLContext``; or the path is not an existing
            file, or it holds no certificate.
    """
    if verify_ssl is None:
        return True
    if isinstance(verify_ssl, (bool, ssl.SSLContext)):
        return verify_ssl
    if not isinstance(verify_ssl, (str, os.PathLike)):
        raise ValueError(
            f"verify_ssl must be True, False, the path of a CA certificate or an ssl.SSLContext, not {verify_ssl!r}"
        )
    try:
        path = Path(verify_ssl).expanduser()
    except RuntimeError as exc:  # ``~`` of a user that has no home
        raise ValueError(f"verify_ssl: cannot expand {str(verify_ssl)!r} ({exc})") from exc
    if not path.is_file():
        raise ValueError(f"verify_ssl: the CA certificate {str(path)!r} is not an existing file")
    try:
        return ssl.create_default_context(cafile=str(path))
    except (ssl.SSLError, OSError) as exc:
        raise ValueError(f"verify_ssl: {str(path)!r} is not a CA certificate in PEM format ({exc})") from exc


def _untrusted_certificate(exc: httpx.ConnectError, host: str | None) -> err.CertificateVerificationError | None:
    """The error to raise when the connection failed because the certificate is not trusted; ``None`` if it did not."""
    seen: set[int] = set()
    cause: BaseException | None = exc
    while cause is not None and id(cause) not in seen and not isinstance(cause, ssl.SSLCertVerificationError):
        seen.add(id(cause))
        cause = cause.__cause__ or cause.__context__
    if not isinstance(cause, ssl.SSLCertVerificationError):
        return None
    reason = getattr(cause, "verify_message", None) or str(cause)
    return err.CertificateVerificationError(
        f"The certificate of {host} is not trusted ({reason}). Pass the CA that signed it as "
        'verify_ssl="/path/ca.pem", or verify_ssl=False for a test server (it turns the check off).'
    )


class _VerifyingClient(httpx.Client):
    """An ``httpx.Client`` that says what to do when the certificate of the server is not trusted."""

    def send(self, request, **kwargs):
        try:
            return super().send(request, **kwargs)
        except httpx.ConnectError as exc:
            refusal = _untrusted_certificate(exc, request.url.host)
            if refusal is None:
                raise
            raise refusal from exc


class VerifyingAsyncClient(httpx.AsyncClient):
    """The same for the uploaders, which are asynchronous."""

    async def send(self, request, **kwargs):
        try:
            return await super().send(request, **kwargs)
        except httpx.ConnectError as exc:
            refusal = _untrusted_certificate(exc, request.url.host)
            if refusal is None:
                raise
            raise refusal from exc


#: Accepted values for ``trapper_version``: ``"v1"``; and ``"v2"``, the new API of Trapper 2 (``/api/v2/...``, Django
#: Ninja), also spelled ``"ninja"``. A server of Trapper 2 that does not serve that API (the old routes, with Django
#: REST Framework) is not supported.
#: A release is one word, so that what a server sends cannot break a message into lines.
_RELEASE_WORD = re.compile(r"\S{1,64}")

TRAPPER_VERSIONS = ("auto", "v1", "v2", "ninja")

#: Route of the new API (``refactor-api-ninja``) that tests the credentials: ``200``/``401`` where the new API is
#: served, ``404`` on v1 and on the old v2.
NINJA_PROBE_ENDPOINT = "api/v2/probe/auth/"

#: Prefix of the routes of the new API, which all end with a slash (it answers ``301`` without one).
NINJA_PREFIX = "api/v2/"

#: Public route that reports the server's release (``{"version": "v1.7.4"}``, ``{"version": "2.0.0a"}``).
VERSION_ENDPOINT = "api/cs/version/"
NINJA_VERSION_ENDPOINT = "api/v2/cs/version/"  # the same public route, where the new API serves it

#: Route that exists only in Trapper v2 (``storage/api/upload-auth/``); fallback to tell versions apart.
UPLOAD_AUTH_ENDPOINT = "storage/api/upload-auth/"
NINJA_UPLOAD_AUTH_ENDPOINT = "api/v2/collections/upload-auth/"

_RELEASE_MAJOR = re.compile(r"^\s*v?(\d+)")


def with_pk(value: Any) -> Any:
    """Give every object of an answer of the new API a ``pk`` next to its ``id`` (recursively).

    The new API names the primary key of every row ``id`` (Trapper v1 and v2: ``pk``). The SDK keeps ``pk`` on its
    models, so the rows are read with both; ``id`` stays, and a row that already has a ``pk`` is left as it is.

    Returns:
        A copy of ``value`` where every dict with an ``id`` also has the same number as ``pk``.
    """
    if isinstance(value, list):
        return [with_pk(item) for item in value]
    if isinstance(value, dict):
        out = {k: with_pk(v) for k, v in value.items()}
        if "id" in out and "pk" not in out and isinstance(out["id"], int) and not isinstance(out["id"], bool):
            out["pk"] = out["id"]
        return out
    return value


@attr.s
class APIClientBase:
    """Base client for interacting with the Trapper API.

    Provides authentication, HTTP request handling, pagination, and processing of
    JSON or CSV responses (including CSV inside ZIP, gzip, or bzip2). CSV responses
    can be optionally normalized to JSON with pagination.

    Attributes:
        access_token: Authentication token used for API requests.
        user_name: Username for basic authentication.
        user_password: Password for basic authentication.
        verify_ssl: ``True`` to verify the server's certificate with the CA of the system (default; ``None`` is the
            same), ``False`` not to verify it (a test server only), the path of a CA certificate file (PEM) to trust, for a
            self-signed one or one of your institution, or an ``ssl.SSLContext`` of your own. Anything else, or a path that
            is not a file, raises ``ValueError`` when the client is built.
        base_url: Base URL of the Trapper server (required).
        timeout: Request timeout in seconds.
        trapper_version: Trapper server version: ``"v1"``, ``"v2"`` (the new API; also ``"ninja"``) or ``"auto"``
            (default). ``"ninja"`` is Trapper 2.x through its new API (``/api/v2/...``, the
            ``refactor-api-ninja`` branch). With ``"auto"`` the version is detected on first use (see
            :meth:`detect_server_version`) and cached.
    """

    access_token: str | None = attr.ib(repr=False, default=None)
    user_name: str | None = attr.ib(repr=False, default=None)
    user_password: str | None = attr.ib(repr=False, default=None)
    verify_ssl: VerifySSL = attr.ib(repr=False, default=True)
    base_url: str | None = attr.ib(repr=False, default=None)  # required: checked after init
    logger = attr.ib(repr=False, default=logger)
    timeout: int = attr.ib(default=30)
    trapper_version: str = attr.ib(
        default="auto",
        validator=attr.validators.in_(TRAPPER_VERSIONS),
    )
    _client: httpx.Client = attr.ib(init=False, repr=False)
    _web_client: httpx.Client = attr.ib(init=False, repr=False)
    name = "trapper_client"
    user_id: str = "me"

    def __attrs_post_init__(self):
        """Validate authentication configuration after attrs initialization.

        Returns:
            ``None``.

        Raises:
            ValueError: If ``base_url`` is missing, neither token nor user/password are configured, or ``verify_ssl``
                is a path that is not a CA certificate.
        """
        if not self.base_url:
            raise ValueError("base_url is required: the address of your Trapper server")
        if not self.access_token and not (self.user_name and self.user_password):
            raise ValueError("Token or user/password must be provided for authentication")
        # Token-authenticated REST calls. It must never hold the web session's cookies: with a
        # ``sessionid`` cookie present DRF authenticates by session and demands a CSRF token.
        verify = ssl_verify(self.verify_ssl)
        self._client = _VerifyingClient(verify=verify, timeout=self.timeout)
        # Cookie-authenticated calls to the classic web views (imports of locations/deployments).
        self._web_client = _VerifyingClient(verify=ssl_verify(self.verify_ssl), timeout=self.timeout)
        self._web_csrf_token: str | None = None
        self._web_lock = threading.RLock()  # one login at a time, whatever threads share this client
        self._web_epoch = 0  # how many logins this client has made: see _web_session.renew
        self._web_renew_failed: tuple[int, float, Exception] | None = None  # the last login that failed
        self._detected_version: str | None = None
        self._detected_flavor: str | None = None
        self._without_after: set[str] = set()  # listings that answered 400 to ``after``
        self._server_release: str | None = None
        self._release_probed = False

    def close(self) -> None:
        """Close the HTTP connections of the client (the token one and the web-session one).

        The client can be used as a context manager, which calls this on exit::

            with TrapperClient(base_url=..., access_token=...) as client:
                ...
        """
        self._client.close()
        self._web_client.close()

    def __enter__(self):
        """Enter the context manager.

        Returns:
            The client itself.
        """
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """Close the connections on leaving the ``with`` block.

        Args:
            exc_type: Exception type, if one was raised in the block.
            exc_value: The exception, if one was raised.
            traceback: Its traceback.
        """
        self.close()

    @property
    def server_release(self) -> str | None:
        """Exact release string reported by the server (e.g. ``"v1.7.4-2-g7540e9ed"``, ``"2.0.0a"``).

        Read from ``api/cs/version/`` once and cached, unless the server failed (``5xx``): then it is asked again
        the next time. ``None`` when the server does not expose it (old v1 builds); :attr:`server_version` still
        works then.
        """
        if not self._release_probed:
            self._read_release()
        return self._server_release

    @property
    def server_version(self) -> Literal["v1", "v2"]:
        """Trapper major version this client talks to (``"v1"`` or ``"v2"``).

        Returns ``trapper_version`` when it was set explicitly (``"ninja"`` is ``"v2"``: it is Trapper 2.x);
        otherwise detects the version once with :meth:`detect_server_version` and caches it.
        """
        if self.trapper_version == "ninja":
            return "v2"
        if self.trapper_version != "auto":
            return self.trapper_version
        if self._detected_version is None:
            self._detected_version = self.detect_server_version()
        return self._detected_version

    @property
    def api_flavor(self) -> Literal["legacy", "ninja"]:
        """Which API of the server the components use: ``"legacy"`` or ``"ninja"``.

        ``"legacy"`` is the routes of v1; ``"ninja"`` is the new ``/api/v2/...`` of Trapper 2, which is what ``"v2"`` means.

        ``trapper_version="v2"`` (or ``"ninja"``) forces the new one and ``"v1"`` the old one. With ``"auto"``, a v2
        server must serve ``GET api/v2/probe/auth/`` (``200`` or ``401``); one that does not is a version that is
        not supported (the old routes of Trapper 2, with DRF): it raises ``UnsupportedVersionError``, naming the version
        that the server reports. Detected once and cached.

        Raises:
            err.UnsupportedVersionError: The server does not serve the new API (the version it reports is not supported) and ``trapper_version`` is ``"auto"``.
            err.APIError: The probe of the new API answered a server error.
        """
        if self.trapper_version in ("ninja", "v2"):
            return "ninja"
        if self.trapper_version == "v1":
            return "legacy"
        if self.server_version != "v2":
            return "legacy"
        if self._detected_flavor is None:
            r = self._send_request(NINJA_PROBE_ENDPOINT, "GET", None, None)
            if r.status_code >= 500:  # a failing server says nothing about its version: do not guess
                raise err.APIError(
                    f"Could not detect the API of this server: GET {NINJA_PROBE_ENDPOINT} returned HTTP {r.status_code}."
                )
            if r.status_code not in (200, 401):
                reported = redact_text(self._server_release) if self._server_release else None  # read already: no request here
                which = f"Version {reported} of this server" if reported else "This server, whose version could not be read,"
                raise err.UnsupportedVersionError(
                    f"{which} is not supported: it does not serve the new API of Trapper 2 (GET {NINJA_PROBE_ENDPOINT} "
                    f"returned HTTP {r.status_code}). The SDK works with Trapper v1 and with the new API (/api/v2/)."
                )
            self._detected_flavor = "ninja"
        return self._detected_flavor

    def _known_ninja(self, endpoint: str = "") -> bool:
        """Whether the server is known to run the new API, without asking it (the answers have been read already)."""
        if endpoint.lstrip("/").startswith(NINJA_PREFIX):
            return True
        return self.trapper_version in ("ninja", "v2") or self._detected_flavor == "ninja"

    def _read_release(self) -> str | None:
        """Fetch ``api/cs/version/``; return the release string, or ``None`` if unusable.

        Only a ``200`` JSON object with a ``version`` that is one word of at most 64 characters counts (it is stripped). A 404, an HTML
        page (SPA fallback) or any other answer returns ``None`` so the caller can fall back. If the server
        failed (``5xx``) the ``None`` is not remembered, so a later call asks again.
        Network errors still propagate: an unreachable server is not a version question.
        """
        release = None
        failed = False
        for endpoint in (VERSION_ENDPOINT, NINJA_VERSION_ENDPOINT):
            r = self._send_request(endpoint, "GET", None, None)
            failed = failed or r.status_code >= 500
            if r.status_code == 200:
                try:
                    data = r.json()
                except ValueError:
                    data = None
                if isinstance(data, dict) and isinstance(data.get("version"), str) and _RELEASE_WORD.fullmatch(data["version"].strip()):
                    release = data["version"].strip()
                    break
        self._release_probed = release is not None or not failed
        self._server_release = release
        return release

    def detect_server_version(self) -> Literal["v1", "v2"]:
        """Tell Trapper v1 from v2.

        1. Reads the public ``GET api/cs/version/`` (``api/v2/cs/version/`` on the new API) and takes the
           major number of the release (``v1.7.4-2-g7540e9ed`` -> v1, ``2.0.0a`` -> v2).
        2. If neither is readable, falls back to ``GET storage/api/upload-auth/`` (``api/v2/collections/upload-auth/``
           on the new API), a route that exists only in v2: ``404`` on both -> **v1**; ``200`` / ``401`` / ``403`` -> **v2**.

        Returns:
            ``"v1"`` or ``"v2"``.

        Raises:
            err.APIError: If neither check is conclusive; set ``trapper_version`` explicitly.
        """
        release = self._read_release()
        m = _RELEASE_MAJOR.match(release) if release else None
        if m and int(m.group(1)) >= 1:
            return "v1" if int(m.group(1)) == 1 else "v2"
        return self._detect_by_upload_auth()

    def _detect_by_upload_auth(self) -> Literal["v1", "v2"]:
        checked = UPLOAD_AUTH_ENDPOINT
        r = self._send_request(checked, "GET", None, None)
        if r.status_code == 404:
            # the new API moved the route: a server that serves it there is v2 too
            checked = NINJA_UPLOAD_AUTH_ENDPOINT
            r = self._send_request(checked, "GET", None, None)
            if r.status_code == 404:
                return "v1"
        if r.status_code in (200, 401, 403):
            return "v2"
        raise err.APIError(
            f"Could not detect the Trapper version: GET {VERSION_ENDPOINT} gave no release and "
            f"GET {checked} returned HTTP {r.status_code}. "
            "Pass trapper_version='v1' or 'v2' explicitly."
        )

    def upload_auth(self) -> Dict[str, Any]:
        """Check that the token may upload packages, before any byte is sent (Trapper v2).

        Calls ``GET storage/api/upload-auth/``. Returns ``{"username": ...}`` when the
        credentials are valid **and** the account has been granted HTTP-uploader access.

        Raises:
            err.UnsupportedVersionError: On a Trapper v1 server (the route does not exist).
            err.UnauthorizedError: Unknown or missing credentials (401).
            err.ForbiddenError: Valid credentials but no uploader account (403).
        """
        if self.server_version != "v2":
            raise err.UnsupportedVersionError(
                "upload_auth() is only available in Trapper v2, "
                f"but this server runs Trapper {self.server_version}."
            )
        r = self.make_request(NINJA_UPLOAD_AUTH_ENDPOINT if self.api_flavor == "ninja" else UPLOAD_AUTH_ENDPOINT, "GET")
        return r.json()

    def make_request(
        self,
        endpoint: str,
        method: Literal["GET", "POST", "PATCH", "DELETE", "PUT"],
        query: Dict[str, Any] | None = None,
        body: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        """Send one HTTP request to the Trapper API.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            method: HTTP method.
            query: Query parameters.
            body: JSON request body.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Raw ``httpx.Response`` object.
        """
        self._validate_method(method)
        r = self._send_request(endpoint=endpoint, method=method, query=query, body=body)

        if 200 <= r.status_code < 300:
            return r

        return self._handle_error(r, raise_on_error)

    def get(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any] | None:
        """Perform a ``GET`` request and normalize response payload.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Base query parameters.
            raise_on_error: Whether to raise mapped API exceptions.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Normalized response as dictionary with pagination/results envelope.
            ``None`` when the server answers an error and ``raise_on_error`` is ``False``.
        """
        query = _fresh_count(endpoint, self._merge_query_params(query, kwargs))
        response = self.make_request(endpoint, method="GET", query=query, raise_on_error=raise_on_error)
        if _unraised_error(response, raise_on_error):
            return None
        return self._handle_success(response, endpoint)

    def get_one(
            self,
            endpoint: str,
            query: Dict[str, Any] | None = None,
            raise_on_error: bool = True,
            **kwargs: Any,
    ) -> Dict[str, Any] | None:
        """Perform a ``GET`` request and return the raw response dict without pagination wrapping.

        Use this for detail endpoints that return a single object directly,
        not a paginated list.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Base query parameters.
            raise_on_error: Whether to raise mapped API exceptions.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Raw response dictionary as returned by the API.
            ``None`` when the server answers an error and ``raise_on_error`` is ``False``.
        """
        query = self._merge_query_params(query, kwargs)
        response = self.make_request(endpoint, method="GET", query=query, raise_on_error=raise_on_error)
        if _unraised_error(response, raise_on_error):
            return None
        data = response.json()
        return with_pk(data) if self._known_ninja(endpoint) else data

    def find(
            self,
            endpoint: str,
            query: Dict[str, Any] | None = None,
            raise_on_error: bool = True,
            **kwargs: Any,
    ) -> Dict[str, Any]:
        """Alias of :meth:`get_one`."""
        return self.get_one(
            endpoint,
            query,
            raise_on_error,
            **kwargs,
        )

    def export(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
        file: str | Path | None = None,
        **kwargs: Any,
    ) -> Path | list[dict] | None:
        """Export one response page to CSV or return raw results as a list.

        If ``file`` is provided, the response is written to a CSV file and the
        path is returned. If ``file`` is ``None`` and the response is JSON,
        the raw ``results`` list is returned directly without writing any file.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Base query parameters.
            raise_on_error: Whether to raise mapped API exceptions.
            file: Output CSV file path. If ``None`` and response is JSON,
                returns the raw results list instead of writing a file.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``list[dict]`` with the rows (of the JSON or of the CSV) when ``file`` is ``None``;
            otherwise ``Path`` to the generated CSV file.
            ``None`` when the server answers an error and ``raise_on_error`` is ``False``.
        """
        query = _fresh_count(endpoint, self._merge_query_params(query, kwargs))
        response = self.make_request(endpoint, method="GET", query=query, raise_on_error=raise_on_error)
        if _unraised_error(response, raise_on_error):
            return None

        if self.is_json(response):
            data = self._handle_json_response(response, endpoint)
            rows = data.get("results", [])
            if file is None:
                return rows
            output_path = self._select_file(file)
            self._write_csv(rows, output_path)
            return output_path

        # a CSV file, as it comes
        csv_text = self._extract_csv_text(response)
        if file is None:
            reader = csv.DictReader(io.StringIO(csv_text, newline=""))
            return list(reader)

        output_path = self._select_file(file)
        output_path.write_text(csv_text, encoding="utf-8")

        return output_path

    def get_all(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Fetch and merge all pages from an endpoint.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Base query parameters.
            raise_on_error: Whether to raise mapped API exceptions.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Dictionary with merged ``results`` and final ``pagination``.
        """
        query = self._merge_query_params(query, kwargs)
        return self.get_all_pages(endpoint, query=query, raise_on_error=raise_on_error)

    def get_all_pages(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> Dict[str, Any] | None:
        """Retrieve all paginated results from an endpoint.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Base query parameters.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Dictionary with merged ``results`` and final ``pagination``.
            ``None`` when the server answers an error and ``raise_on_error`` is ``False``.
        """
        query = {} if query is None else query.copy()
        query.pop("page", None)

        data = self._first_of_all(
            endpoint, query, raise_on_error, lambda q: self.get(endpoint, query=q, raise_on_error=raise_on_error)
        )
        if data is None:
            return None
        results = {k: (v[:] if isinstance(v, list) else v) for k, v in data.items()}
        pagination = data.get("pagination", {"page": 1, "pages": 1})
        requests = 1
        for next_page in self._next_pages(endpoint, query, raise_on_error, data):
            requests += 1
            if next_page is None:
                return None  # part of the list would read as all of it
            for k, v in next_page.items():
                if isinstance(v, list) and isinstance(results.get(k), list):
                    results[k].extend(v)
                elif results.get(k) is None:
                    results[k] = v
            pagination = next_page.get("pagination", pagination)

        if "next_after" in pagination:  # read by ``after``: the server counted nothing, so say what was read
            rows = len(results.get("results") or [])
            pagination = {"page": requests, "pages": requests, "page_size": pagination.get("page_size"), "count": rows}
        results["pagination"] = pagination
        return results

    def _reads_by_after(self, endpoint: str, query: Dict[str, Any]) -> bool:
        """Whether every row of this listing can be asked for with ``after=<id>``.

        That is the new API's way to read a whole list (since Trapper ``f2f6b02a``): in ``id`` order, with no
        ``count`` and no page numbers, so that rows added or deleted meanwhile do not shift what comes next. It only
        replaces pages where they would be in the same order (``sort_by=id``, ascending).
        """
        return (
            endpoint.lstrip("/").startswith(NINJA_PREFIX)
            and endpoint not in self._without_after
            and query.get("sort_by") == "id"
            and str(query.get("reverse") or "false").lower() in ("false", "0")
            and "page" not in query
        )

    def _first_of_all(
        self,
        endpoint: str,
        query: Dict[str, Any],
        raise_on_error: bool,
        request: Callable[[Dict[str, Any]], Any],
    ) -> Any:
        """The first request of a full read: with ``after=0`` where it can be, as ``query`` says otherwise."""
        if not raise_on_error or not self._reads_by_after(endpoint, query):
            return request(query)
        try:
            return request({**query, "after": 0})
        except err.BadRequestError as exc:
            if not exc.errors_for("after"):
                raise
            self._without_after.add(endpoint)  # a listing, or a server, that only has pages
            return request(query)

    def _next_pages(
        self,
        endpoint: str,
        query: Dict[str, Any],
        raise_on_error: bool,
        first: Dict[str, Any],
    ) -> Iterator[Dict[str, Any] | None]:
        """Request the pages that follow ``first``.

        The ``pages`` of ``first`` are not trusted as the end: see :func:`_maybe_more`.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Query parameters of the request that gave ``first``; its ``page`` is overwritten.
            raise_on_error: Whether to raise mapped API exceptions.
            first: The page already read.

        Yields:
            Each following page, as :meth:`get` returns it; ``None`` for an error with ``raise_on_error=False``.
        """
        pagination = first.get("pagination", {"page": 1, "pages": 1})
        if "next_after" in pagination:
            yield from self._next_after(endpoint, query, raise_on_error, pagination["next_after"])
            return
        page = pagination.get("page") or 1
        pages = pagination.get("pages") or 1
        last_rows = len(first.get("results") or [])

        asked = query.get("page_size")
        while page < pages or _maybe_more(pagination, page, last_rows, asked):
            page += 1
            query["page"] = page
            beyond = page > pages
            try:
                next_page = self.get(endpoint, query=query, raise_on_error=True)
            except err.APIError as exc:
                if beyond and isinstance(exc, err.NotFoundError):  # v1 answers a page past the last one with 404
                    return
                if raise_on_error:
                    raise
                yield None
                return
            rows = next_page.get("results") if isinstance(next_page, dict) else None
            if beyond and (not rows or int((next_page.get("pagination") or {}).get("page") or page) != page):
                return
            last_rows = len(rows or [])
            yield next_page
            pagination = next_page.get("pagination", pagination)
            pages = pagination.get("pages") or pages  # it may change while the list is read

    def _next_after(
        self, endpoint: str, query: Dict[str, Any], raise_on_error: bool, after: int | None
    ) -> Iterator[Dict[str, Any] | None]:
        """The rest of a read by ``after``, until the server says there is no more."""
        while after is not None:
            try:
                answer = self.get(endpoint, query={**query, "after": after}, raise_on_error=True)
            except err.APIError:
                if raise_on_error:
                    raise
                yield None
                return
            yield answer
            after = (answer.get("pagination") or {}).get("next_after")  # absent on the last page, as null

    def export_all(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
        file: str | Path | None = None,
    ) -> Path | None:
        """Retrieve all pages from endpoint and save as CSV.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Base query parameters.
            raise_on_error: Whether to raise mapped API exceptions.
            file: Output CSV file path.

        Returns:
            Path to generated CSV file.
            ``None`` when the server answers an error and ``raise_on_error`` is ``False``.
        """
        query = {} if query is None else query.copy()
        query.pop("page", None)  # every page is read, as get_all_pages() does
        query = _fresh_count(endpoint, query) or {}
        response = self._first_of_all(
            endpoint, query, raise_on_error,
            lambda q: self.make_request(endpoint, method="GET", query=q or None, raise_on_error=raise_on_error),
        )
        if _unraised_error(response, raise_on_error):
            return None

        if self.is_json(response):
            data = self._handle_json_response(response, endpoint)
            rows = data.get("results", [])

            for next_page in self._next_pages(endpoint, query, raise_on_error, data):
                if next_page is None:
                    return None
                rows.extend(next_page.get("results") or [])

            output_path = self._select_file(file)
            self._write_csv(rows, output_path)
            return output_path

        csv_text = self._extract_csv_text(response)
        output_path = self._select_file(file)
        output_path.write_text(csv_text, encoding="utf-8")
        return output_path

    def post(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        body: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        """Perform a ``POST`` request.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Query parameters.
            body: JSON request body.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Raw ``httpx.Response``.
        """
        return self.make_request(endpoint, method="POST", query=query, body=body, raise_on_error=raise_on_error)

    def post_multipart(
        self,
        endpoint: str,
        data: Dict[str, Any] | None = None,
        files: Dict[str, Any] | None = None,
        query: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        """Perform a ``multipart/form-data`` ``POST`` request (e.g. file uploads).

        Unlike :meth:`post`, the body is not sent as JSON: ``data`` supplies
        the regular form fields and ``files`` the file part(s), matching what
        ``httpx.Client.request(data=..., files=...)`` expects.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            data: Form fields to send alongside the file(s).
            files: Mapping compatible with httpx's ``files`` parameter, e.g.
                ``{"file": (filename, file_obj, content_type)}``.
            query: Query parameters.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Raw ``httpx.Response``.
        """
        url, headers, auth = self._target(endpoint)

        self.logger.debug(f"POST(multipart) {redact_text(url)}")
        self.logger.debug(f"Query: {redact_query(query)}")

        response = self._client.request(
            method="POST",
            url=url,
            headers=headers,
            auth=auth,
            params=query,
            data=data,
            files=files,
        )

        if 200 <= response.status_code < 300:
            return response
        return self._handle_error(response, raise_on_error)

    # ── cookie/session auth (for classic, non-REST Django views) ──────────────

    def _csrf_token_from_html(self, html_text: str) -> str | None:
        """Scrape the CSRF token from a rendered Django form's hidden input."""
        return _html_errors.csrf_token_from_html(html_text)


    def _extract_frictionless_errors(
        self, html_text: str, max_errors: int = 20
    ) -> list[str] | None:
        """Extract per-row/per-field validation messages from an embedded frictionless report."""
        return _html_errors.extract_frictionless_errors(html_text, max_errors)

    def _extract_admin_import_errors(self, html_text: str, max_errors: int = 20) -> str | None:
        """Read the error panel of a failed import in Trapper v2's Django admin."""
        return _html_errors.extract_admin_import_errors(html_text, max_errors)

    def _extract_form_field_errors(self, html_text: str, prefix: str | None = None) -> str | None:
        """Field-level errors of a re-rendered Django form, as ``"field: message; ..."``."""
        return _html_errors.extract_form_field_errors(html_text, prefix)

    def _extract_html_error_text(self, html_text: str, max_len: int = 2000) -> str:
        """Best-effort extraction of a human-readable error from a Django page."""
        return _html_errors.extract_html_error_text(html_text, max_len)

    def _csrf_cookie_value(self) -> str:
        """Read the current CSRF token."""
        return _web_session.csrf_cookie_value(self)

    def session_login(self, force: bool = False) -> None:
        """Authenticate a cookie-based web session (django-allauth login form).

        Some Trapper features (e.g. the CSV/GPX bulk-import view under
        ``geomap/location/import/``) are plain server-rendered HTML views
        protected by ``LoginRequiredMixin``, not part of the token-authenticated
        REST API. This performs the same GET (fetch CSRF cookie) → POST (submit
        credentials) dance a browser does against django-allauth's login form,
        storing the resulting ``sessionid`` cookie on this client's shared
        ``httpx.Client`` for subsequent calls.

        Warning:
            Unlike the rest of this SDK — which targets a stable, versioned
            REST API — this simulates an unversioned, server-rendered HTML
            login form. It has no API contract behind it: a Trapper change to
            the login page (field names, extra required fields, added 2FA/
            CAPTCHA, a different auth flow) can break this silently, with no
            deprecation notice. It follows redirects on the initial GET and
            falls back to scraping the CSRF token from the rendered HTML when
            no ``csrftoken`` cookie comes back (covers reverse proxies,
            http->https bounces, and ``CSRF_USE_SESSIONS=True`` deployments)
            — but that's still a workaround, not a guarantee: verify it
            against your actual Trapper instance before relying on it, and
            expect to need small fixes if the server's login flow differs
            further from what's handled here.

        Idempotent: does nothing if a session cookie is already present, unless
        ``force=True``. A cookie may be of a session that has expired: the
        downloads, forms and imports of the SDK notice it when the server refuses
        them, log in again and retry once.

        Note: this server has ``ACCOUNT_LOGIN_METHODS = {"email"}`` configured,
        so ``user_name`` must be the account's email address — a plain
        username will not authenticate here even if it works for the REST API.

        Args:
            force: Re-authenticate even if a session cookie is already present.

        Raises:
            ValueError: If ``user_name``/``user_password`` are not configured
                (an access token alone cannot authenticate this HTML login form).
            err.APIError: If the login attempt does not result in an
                authenticated session (wrong credentials, changed login form, ...).
        """
        _web_session.login(self, force)

    def session_post_multipart(
        self,
        endpoint: str,
        data: Dict[str, Any] | None = None,
        files: Dict[str, Any] | None = None,
        csrf_from_page: bool = False,
    ) -> httpx.Response:
        """POST multipart/form-data to a classic (non-REST) Django view.

        Authenticates a cookie-based web session first (see
        :meth:`session_login`), since these views rely on Django's
        session/CSRF machinery instead of the API's token auth. Unlike
        :meth:`post_multipart`, the response is *not* JSON: these are
        server-rendered HTML views, so the caller must interpret the raw
        ``httpx.Response`` itself — typically a ``302`` redirect means
        success, while a ``200`` re-renders the form (or an error page) with
        validation errors embedded in the HTML.

        Warning:
            Same caveat as :meth:`session_login`: this targets an unversioned
            HTML view, not a documented API contract, and has not been
            validated against a live Trapper server. Treat it as a
            best-effort workaround, not a stable integration point.

        Args:
            endpoint: Endpoint relative to ``base_url``.
            data: Form fields, excluding ``csrfmiddlewaretoken`` (added automatically).
            files: Mapping compatible with httpx's ``files`` parameter.
            csrf_from_page: ``GET`` the endpoint first and use the ``csrfmiddlewaretoken``
                embedded in the form, as a browser does. Needed by recent Django
                versions (Trapper v2's admin), which reject the raw ``csrftoken`` cookie
                value because form tokens are masked. Falls back to the cookie when the
                page carries no token.

        Returns:
            Raw ``httpx.Response`` (redirects are not followed).
        """
        return _web_session.post_multipart(self, endpoint, data, files, csrf_from_page)

    def patch(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        body: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        """Perform a ``PATCH`` request.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Query parameters.
            body: JSON request body.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Raw ``httpx.Response``.
        """
        return self.make_request(endpoint, method="PATCH", query=query, body=body, raise_on_error=raise_on_error)

    def put(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        body: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        """Perform a ``PUT`` request.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Query parameters.
            body: JSON request body.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Raw ``httpx.Response``.
        """
        return self.make_request(endpoint, method="PUT", query=query, body=body, raise_on_error=raise_on_error)

    def delete(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        body: Dict[str, Any] | None = None,
        raise_on_error: bool = True,
    ) -> httpx.Response:
        """Perform a ``DELETE`` request.

        Args:
            endpoint: API endpoint relative to ``base_url``.
            query: Query parameters.
            body: Optional JSON request body.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Raw ``httpx.Response``.
        """
        return self.make_request(endpoint, method="DELETE", query=query, body=body, raise_on_error=raise_on_error)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _auth(self):
        """Build authentication headers/auth tuple for requests.

        Returns:
            Tuple ``(headers, auth)`` compatible with ``httpx``.

        Raises:
            ValueError: If no authentication method is configured.
        """
        if self.access_token:
            return {"Authorization": f"Token {self.access_token}"}, None
        elif self.user_name and self.user_password:
            return {}, (self.user_name, self.user_password)
        else:
            raise ValueError("Neither a token nor a user and password are configured")

    def _validate_method(self, method: str):
        """Validate that HTTP method is supported.

        Args:
            method: HTTP method string.

        Returns:
            ``None``.

        Raises:
            ValueError: If method is not supported.
        """
        allowed = {"GET", "POST", "PATCH", "DELETE", "PUT"}
        if method not in allowed:
            raise ValueError(f"Invalid method: {method}")

    def _target(self, endpoint: str) -> tuple[str, Dict[str, str], tuple | None]:
        """The URL of ``endpoint``, and the credentials to send with it.

        An absolute URL is used as it is. It only gets the credentials when it has the scheme, host and port of
        ``base_url``: the token must not reach another server, nor travel in clear.

        Returns:
            ``(url, headers, auth)``.
        """
        if not endpoint.lower().startswith(("http://", "https://")):
            path = endpoint.lstrip("/")
            missing = re.search(r"\{(\w+)\}", path)
            if missing:
                raise ValueError(f"{endpoint} needs a value for {missing.group(1)!r}: use the method that takes it")
            if path.startswith(NINJA_PREFIX) and not path.endswith("/"):
                path += "/"  # the new API answers 301 without the trailing slash
            return (f"{self.base_url.rstrip('/')}/{path}", *self._auth())
        if not is_own_server(self.base_url, endpoint):
            return endpoint, {}, None
        return (endpoint, *self._auth())

    def _send_request(
        self,
        endpoint: str,
        method: str,
        query: Dict[str, Any] | None,
        body: Dict[str, Any] | None,
    ) -> httpx.Response:
        """Send low-level HTTP request using the configured session.

        Args:
            endpoint: API endpoint relative to ``base_url``, or an already
                absolute URL (``http://`` / ``https://``) — used as-is
                without joining it to ``base_url``. Some Trapper responses
                (e.g. media ``filePath``) already return absolute download
                URLs with an access token embedded in the query string.
            method: HTTP method string.
            query: Query parameters.
            body: JSON request body.

        Returns:
            Raw ``httpx.Response``.
        """
        url, headers, auth = self._target(endpoint)

        self.logger.debug(f"{method} {redact_text(url)}")
        self.logger.debug(f"Query: {redact_query(query)}")
        self.logger.debug(f"Body keys: {sorted(body) if isinstance(body, dict) else type(body).__name__}")

        return self._client.request(
            method=method,
            url=url,
            headers=headers,
            auth=auth,
            params=query,
            json=body,
        )

    def download_to(
        self,
        url: str,
        file: str | Path,
        *,
        authenticate: bool = False,
        progress_callback: Callable[[str, Mapping[str, Any]], None] | None = None,
        retry_attempts: int = 3,
        retry_min_wait: float = 0.5,
        retry_max_wait: float = 8.0,
    ) -> Path:
        """Save a file served by the Trapper server to disk, streaming it, with the byte count.

        It is what the downloads of the SDK (a resource, a media file, a data package) do, for a URL you already have:
        the file is streamed to a ``.part`` file beside it and moved into place only when it is whole, so a failure leaves
        nothing at ``file``; network failures and ``502``/``503``/``504`` answers are retried with exponential backoff
        (tenacity); a ``404`` or any other answer is an error, since another attempt cannot fix it.

        Args:
            url: The URL, absolute or relative to the server. The links that Trapper gives for a file (``filePath`` of a
                media row, ``DataPackage.download_url``) carry their own token, so nothing is sent with them by default.
            file: Where to save it. An existing directory (or a path that ends in ``/``) saves it there under the name
                the URL ends in.
            authenticate: Send the client's credentials (the access token, or user and password) with the request. It is
                for the routes of the API that need them, and only for a URL of the server of this client: another host
                would get your token.
            progress_callback: Told how many bytes came (``task="download"``, ``unit="bytes"``, the ``Content-Length`` as
                ``total`` when the server sends one); ``tqdm_progress()`` and ``rich_progress()`` draw a bar from it. A
                retry starts it again.
            retry_attempts: Attempts in total, the first one included (``1`` disables the retries).
            retry_min_wait: Minimum backoff in seconds.
            retry_max_wait: Maximum backoff in seconds.

        Returns:
            The ``Path`` of the saved file.

        Raises:
            ValueError: ``authenticate=True`` for a URL that is not of the server of this client.
            err.NotFoundError: Trapper answers ``404`` (the link is no longer valid, or the account cannot see the file).
            err.APIError: Any other failure, including a server that answers ``200`` with an empty body and an
                ``X-Accel-Redirect`` header, which is a Trapper that is not behind the proxy that serves its files.

        Example::

            from trapper_client.progress import tqdm_progress

            client.download_to(package.download_url, "packages/", progress_callback=tqdm_progress())
        """
        target_url = resolve_url(self.base_url, url)
        if authenticate and not is_own_server(self.base_url, target_url):
            raise ValueError("authenticate=True is only for a URL of the server of this client (the same scheme, host "
                             "and port as base_url): the credentials are never sent to another server")
        target = Path(file)
        if str(file).endswith(("/", os.sep)):
            target.mkdir(parents=True, exist_ok=True)
        if target.is_dir():
            name = Path(urlsplit(target_url).path.rstrip("/")).name
            target = target / (re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(" .") or "download")
        retrying = retrying_for_download(retry_attempts, retry_min_wait, retry_max_wait)
        return retrying(self._download_url_once, target_url, target, authenticate, progress_callback)

    def _download_url_once(self, url: str, target: Path, authenticate: bool,
                           progress_callback: Callable[[str, Mapping[str, Any]], None] | None) -> Path:
        """One attempt at :meth:`download_to`."""
        options: Dict[str, Any] = {}
        if authenticate:
            options["headers"], options["auth"] = self._auth()
        with self._client.stream("GET", url, **options) as response:
            what = f"download of {url.split('?')[0]}"
            raise_for_download(response, what)
            check_not_proxied(response, what)
            return save_stream(response, target, progress_callback)

    def _select_file(self, file: str | Path | None) -> Path:
        """Resolve output file path and ensure parent directory exists.

        Args:
            file: Desired output path or ``None`` for temporary file.

        Returns:
            Resolved writable file path.
        """
        if file is None:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv")
            output_path = Path(tmp.name)
            tmp.close()
        else:
            output_path = Path(file)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        return output_path

    def is_csv(self, response: httpx.Response) -> bool:
        """Check whether response contains CSV payload."""
        return _codecs.is_csv(response)

    def is_zip(self, response: httpx.Response) -> bool:
        """Check whether response contains ZIP payload."""
        return _codecs.is_zip(response)

    def is_gzip(self, response: httpx.Response) -> bool:
        """Check whether response contains gzip payload."""
        return _codecs.is_gzip(response)

    def is_bzip2(self, response: httpx.Response) -> bool:
        """Check whether response contains bzip2 payload."""
        return _codecs.is_bzip2(response)

    def is_json(self, response: httpx.Response) -> bool:
        """Check whether response contains JSON payload."""
        return _codecs.is_json(response)

    def _handle_success(self, response: httpx.Response, endpoint: str = "") -> Dict[str, Any]:
        """Normalize successful response into a common dictionary structure.

        Args:
            response: HTTP response object.
            endpoint: Endpoint asked for; an ``api/v2/`` one is of the new API.

        Returns:
            Dictionary containing parsed data with pagination/results envelope.

        Raises:
            ValueError: If response content type is unsupported.
        """
        content_type = response.headers.get("Content-Type", "").lower()

        if "application/json" in content_type:
            return self._handle_json_response(response, endpoint)

        if self.is_csv(response) or self.is_zip(response) or self.is_gzip(response) or self.is_bzip2(response):
            return self._handle_csv_response(response)

        self.logger.warning(f"Received response with unsupported content type: {content_type}")
        raise ValueError(f"Unsupported content type: {content_type}")

    def _handle_json_response(self, response: httpx.Response, endpoint: str = "") -> Dict[str, Any]:
        """Normalize JSON response into pagination/results envelope.

        Args:
            response: HTTP response object.
            endpoint: Endpoint asked for; an ``api/v2/`` one is of the new API.

        Returns:
            Dictionary with ``pagination`` and ``results`` keys.
        """
        data = response.json()
        if self._known_ninja(endpoint):  # the only place where the rows of a list get their ``pk``
            data = with_pk(data)

        if isinstance(data, dict) and "pagination" in data and "results" in data:
            return data

        rows = data if isinstance(data, list) else [data]

        return {
            "pagination": {
                "page": 1,
                "page_size": len(rows),
                "pages": 1,
                "count": len(rows),
            },
            "results": rows,
        }

    def _handle_csv_response(self, response: httpx.Response) -> Dict[str, Any]:
        """Parse CSV-like response formats into pagination/results envelope.

        Args:
            response: HTTP response object.

        Returns:
            Dictionary with parsed CSV rows under ``results``.
        """
        csv_text = self._extract_csv_text(response)
        self.logger.debug(f"Extracted CSV text (first 500 chars): {redact_text(csv_text[:500])}")

        reader = csv.DictReader(io.StringIO(csv_text, newline=""))
        rows = list(reader)

        if rows:
            self.logger.debug(f"CSV response parsed into {len(rows)} rows. Sample row: {redact_text(rows[0])}")

        return {
            "pagination": {
                "page": 1,
                "page_size": len(rows),
                "pages": 1,
                "count": len(rows),
            },
            "results": rows,
        }

    def _write_csv(self, rows: list[dict], path: Path) -> None:
        """Write rows to CSV file."""
        _codecs.write_csv(rows, path)

    def _extract_csv_text(self, response: httpx.Response) -> str:
        """Extract CSV text from plain, ZIP, gzip or bzip2 responses."""
        return _codecs.extract_csv_text(response)

    def _handle_error(self, response: httpx.Response, raise_on_error: bool) -> httpx.Response:
        """Handle non-2xx responses and optionally raise mapped errors.

        Args:
            response: HTTP response object.
            raise_on_error: Whether to raise mapped API exceptions.

        Returns:
            Original response when ``raise_on_error=False``.

        Raises:
            err.APIError: Generic API error.
            Exception: Specific mapped HTTP exception from ``HTTP_ERRORS_MAP``.
        """
        problem = err.problem_fields(response)
        try:
            body = response.json()
        except ValueError:  # not JSON
            message = redact_text(self._short_text(response))
        else:
            body = redact_json(body)  # an error that echoes a token must not carry it to the log or the exception
            wrapped = body.get("_error") if isinstance(body, dict) else None
            message = wrapped.get("message", body) if isinstance(wrapped, dict) else body
            if problem:
                message = err.problem_text(body)

        self.logger.error(f"Request failed [{response.status_code}] {redact_text(message)}")

        if not raise_on_error:
            return response

        error_class = err.HTTP_ERRORS_MAP.get(response.status_code, err.APIError)
        raise error_class(message, **problem)

    @staticmethod
    def _short_text(response: httpx.Response, limit: int = 300) -> str:
        """A non-JSON error answer in a few words: an HTML page's ``<title>``, or the start of the text.

        Trapper answers a ``500`` (and some ``404``s) with a whole HTML page, several KB (v1's embeds its logo);
        logging and raising all of it buried the cause. The method and URL of the request are added.
        """
        text = response.text or ""
        title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        if title:
            short = f"an HTML page: {' '.join(title.group(1).split())}"
        else:
            short = " ".join(text.split())
            short = short if len(short) <= limit else short[:limit] + "..."
        try:
            request = response.request
            short += f" ({request.method} {redact_text(request.url)})"
        except RuntimeError:
            pass
        return short

    def _merge_query_params(
        self,
        query: Dict[str, Any] | None,
        extra: Dict[str, Any],
    ) -> Dict[str, Any] | None:
        """Merge base query parameters with extra values.

        Args:
            query: Base query parameters.
            extra: Extra query parameters.

        Returns:
            Merged dictionary, or ``None`` when empty.
        """
        merged = dict(query or {})
        merged.update(extra)
        return merged or None


def _fresh_count(endpoint: str, query: Dict[str, Any] | None) -> Dict[str, Any] | None:
    """Ask a list of Trapper v1 to count its rows again (``clear_cache``).

    Trapper keeps the count of a query for an hour and v1 **cuts the rows** to it, so a list asked again after items
    were added comes back short, with nothing saying so. It is only a partial fix: v1 drops the count of the query
    without its order, so a list asked with ``sort_by`` stays cut until the kept count expires. Not on the new API,
    which never cuts rows, nor on the data packages, where the parameter rebuilds the package.

    Returns:
        ``query`` with ``clear_cache``, unless it has one already or the route is one of those.
    """
    path = endpoint.split("://", 1)[-1]
    if NINJA_PREFIX in path or "/package" in path or (query and "clear_cache" in query):
        return query
    return {**(query or {}), "clear_cache": 1}


def _unraised_error(response: httpx.Response, raise_on_error: bool) -> bool:
    """Whether ``response`` is an error that was not raised: its body is not data."""
    return not raise_on_error and not 200 <= response.status_code < 300


def _maybe_more(pagination: Dict[str, Any], page: int, last_rows: int, asked: Any = None) -> bool:
    """Whether a full last page may have more rows after it.

    Trapper caches the ``count`` of a list (and the ``pages`` it gives) for up to an hour, by user and query, and does
    not refresh it when rows are added: the list then has rows past its last "page". A page that came back full is
    followed by one more request; a short or empty page, or a ``404``, ends the list.
    """
    # the page size asked for, as where() does (the server gives no more than its maximum); else the server's
    size = min(int(asked), MAX_PAGE_SIZE) if asked else pagination.get("page_size")
    return bool(size) and page >= int(pagination.get("pages") or 1) and last_rows >= int(size)
