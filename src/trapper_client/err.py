# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Exceptions for the Trapper API client."""
from __future__ import annotations

from trapper_client._redact import redact_json


class APIError(Exception):
    """General API error.

    When the server answers with an RFC 9457 problem (the new API of Trapper 2, ``/api/v2/``), the
    error also carries what it says, so the caller does not have to parse the message:

    Attributes:
        status: The HTTP status of the answer (``None`` when the error does not come from one).
        code: The machine-readable ``code`` of the problem (``validation_error``, ``not_found``, ...).
        title: The ``title`` of the problem (``Bad Request``).
        detail: The ``detail`` of the problem: what happened, in a sentence.
        errors: The ``errors`` of the problem, as the server sends them: a list of dicts with
            ``field``, ``location`` (``query``, ``body`` or ``file``), ``message`` and, for an
            uploaded table, ``row``. Empty when there are none.
    """

    def __init__(
        self,
        message: object = "",
        *,
        status: int | None = None,
        code: str | None = None,
        title: str | None = None,
        detail: str | None = None,
        errors: list | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: The text of the error.
            status: HTTP status code of the answer.
            code: ``code`` of the problem the new API sends (``validation_error``, ``permission_denied``...).
            title: ``title`` of the problem.
            detail: ``detail`` of the problem.
            errors: ``errors`` of the problem, as the server sends them.
        """
        super().__init__(message)
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.errors = list(errors or [])

    def errors_for(self, field: str) -> list:
        """The items of ``errors`` about one field.

        Returns:
            The items whose ``field`` is ``field`` (an empty list if there are none).
        """
        return [item for item in self.errors if isinstance(item, dict) and item.get("field") == field]


class UploaderError(APIError):
    """Base of the errors of the two uploaders, whichever :meth:`get_uploader` gives.

    ``status`` has the HTTP status when the server refused a request, and is ``None`` otherwise.
    """


class MultipleResultsError(APIError):
    """``sole()`` was asked for the only item that matches, and several do."""


class UnsupportedVersionError(APIError):
    """The feature is not available in the Trapper version the server runs."""
    pass


class CertificateVerificationError(OSError):
    """The certificate of the server is not trusted: pass the CA that signed it as ``verify_ssl="/path/ca.pem"``.

    It is an ``OSError``, as ``ssl.SSLCertVerificationError`` is, and not an ``APIError``: the server gave no answer, so
    ``raise_on_error=False`` does not hide it, and nothing retries it.
    """


class TaskFailedError(APIError):
    """A background task of Trapper ended without success (``FAILURE``, ``REVOKED`` or ``EXPIRED``), or an AI run
    ended as ``failed`` or ``canceled``.

    Attributes:
        task: The :class:`~trapper_client.schemas.Task` (or the :class:`~trapper_client.schemas.AIRun`), with its
            ``status`` and its ``error``.
    """

    def __init__(self, message: object = "", *, task: object = None, **fields: object) -> None:
        """Create the error.

        Args:
            message: The text of the error.
            task: The task that failed.
            **fields: As :class:`APIError`.
        """
        super().__init__(message, **fields)
        self.task = task


class CaptureMethodError(APIError):
    """Deployments were imported, but the capture method of some could not be set afterwards.

    Attributes:
        pending: ``{deploymentID: captureMethod}`` of those, as the CSV has them. Do not import them again:
            set them with ``deployments.update(pk, capture_method=...)``.
    """

    def __init__(self, message: object = "", *, pending: dict | None = None, **fields: object) -> None:
        """Create the error.

        Args:
            message: The text of the error.
            pending: The deployments that keep the wrong capture method.
            **fields: As :class:`APIError`.
        """
        super().__init__(message, **fields)
        self.pending = pending or {}


class UnknownFilterWarning(UserWarning):
    """A filter was sent that the server does not apply: Trapper ignores it silently and returns everything.

    The request is still made. Silence it with ``warnings.simplefilter("ignore", err.UnknownFilterWarning)``.
    """


class TransientDownloadError(APIError):
    """A file download was answered with a ``502``, ``503`` or ``504``: worth another attempt."""


class NotFoundError(APIError):
    """HTTP 404 Not Found."""
    pass


class UnauthorizedError(APIError):
    """HTTP 401 Unauthorized."""
    pass


class ForbiddenError(APIError):
    """HTTP 403 Forbidden."""
    pass


class BadRequestError(APIError):
    """HTTP 400 Bad Request."""
    pass


class TooManyRequestsError(APIError):
    """HTTP 429 Too Many Requests: a rate limit of the server (new-species requests, logins, volunteers' writes)."""
    pass


class ServerError(APIError):
    """HTTP 5xx Server Error."""
    pass


class ConflictError(APIError):
    """HTTP 409 Conflict."""
    pass


class UnprocessableEntityError(APIError):
    """HTTP 422 Unprocessable Entity."""
    pass


def is_problem(body: object) -> bool:
    """Whether a JSON body is an RFC 9457 problem as the new API of Trapper 2 sends it.

    Returns:
        ``True`` if ``body`` is a ``dict`` with an integer ``status`` and the keys ``title`` and ``detail``.
    """
    return (
        isinstance(body, dict)
        and isinstance(body.get("status"), int)
        and "title" in body
        and "detail" in body
        and isinstance(body.get("errors", []), list)
    )


def problem_text(body: dict) -> str:
    """The text of an RFC 9457 problem: its ``detail`` and one line per item of ``errors``.

    ``400 validation_error: One or more values are not valid. [query] foo: Unknown parameter.``

    Returns:
        The text, a sentence followed by one line per item.
    """
    body = redact_json(body)
    head = f"{body.get('status')} {body.get('code') or body.get('title')}: {body.get('detail')}"
    lines = []
    for item in body.get("errors") or []:
        if not isinstance(item, dict):
            lines.append(str(item))
            continue
        where = f"[{item['location']}] " if item.get("location") else ""
        row = f"row {item['row']}, " if item.get("row") is not None else ""
        lines.append(f"{where}{row}{item.get('field') or ''}: {item.get('message')}".replace(": None", ""))
    return head + "".join(f" {line}" for line in lines)


def problem_fields(response: object) -> dict:
    """The ``status``, ``code``, ``title``, ``detail`` and ``errors`` of an answer, to pass to an ``APIError``.

    Empty when the answer is not an RFC 9457 problem (the old API, an HTML page, a file), so
    ``raise error_class(message, **err.problem_fields(response))`` is always safe. A streamed
    response is read first (an error body is small).

    Returns:
        The keyword arguments for :class:`APIError`, or an empty ``dict`` if the answer is not a problem.
    """
    try:
        response.read()
        body = response.json()
    except Exception:
        return {}
    if not is_problem(body):
        return {}
    body = redact_json(body)
    return {
        "status": body.get("status"),
        "code": body.get("code"),
        "title": body.get("title"),
        "detail": body.get("detail"),
        "errors": body.get("errors") or [],
    }


HTTP_ERRORS_MAP = {
    400: BadRequestError,
    401: UnauthorizedError,
    403: ForbiddenError,
    404: NotFoundError,
    409: ConflictError,
    422: UnprocessableEntityError,
    429: TooManyRequestsError,
    500: ServerError,
    502: ServerError,
    503: ServerError,
    504: ServerError,
}


class UnstableOrderWarning(UserWarning):
    """A list without a stable order took more than one page: some rows may be missing (repeated ones are dropped)."""


class SkippedAnnotationsWarning(UserWarning):
    """A call on a set of resources left some alone: Trapper answers it with success all the same."""


class AnnotationValueWarning(UserWarning):
    """Trapper saved an annotation but flags a value, such as a species the classificator does not offer."""


def user_stacklevel() -> int:
    """The ``stacklevel`` of a warning that points at the user's code, the first frame outside ``trapper_client``.

    A fixed ``stacklevel`` breaks as soon as a call goes through one more SDK function (a mixin's ``get()``, a
    ``where()`` that calls ``get()``): the warning then names a line of the SDK. Call it right where
    ``warnings.warn`` is called.

    Returns:
        The ``stacklevel`` to pass to ``warnings.warn``.
    """
    import os
    import sys

    package = os.path.dirname(os.path.abspath(__file__)) + os.sep
    frame = sys._getframe(1)  # the function that warns: stacklevel 1
    level = 1
    while frame is not None and os.path.abspath(frame.f_code.co_filename).startswith(package):
        frame = frame.f_back
        level += 1
    return level
