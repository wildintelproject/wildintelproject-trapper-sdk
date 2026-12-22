# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Writes of locations and deployments on the new API (``api/v2/``)."""

from __future__ import annotations

import warnings
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, Mapping, Tuple

from tenacity import Retrying

from trapper_client.validation import slugify as slugify  # re-exported: the one copy lives in validation
from trapper_client import err
from trapper_client._pk import as_pk
from trapper_client.api_client_base import with_pk
from trapper_client.components._annotations import require_new_api
from trapper_client.schemas import Location, ResearchProject, User

if TYPE_CHECKING:
    from trapper_client.trapper_client import TrapperClient

#: Fields the models of the SDK name as Trapper v1 does, and what the write routes call them.
_WRITE_NAMES = {
    "ignore_DST": "ignore_dst",
    "correct_setup": "is_setup_correct",
    "correct_tstamp": "is_timestamp_correct",
}


def write_body(fields: Mapping[str, Any]) -> Dict[str, Any]:
    """The JSON body of a create or update call.

    Dates are written in ISO 8601, ``Decimal`` as text, and an object given as a key (research project, location,
    manager) as its ``pk``. ``None`` is kept: on an update it clears the field.

    Returns:
        The body, with the names of the new API.
    """
    body: Dict[str, Any] = {}
    for name, value in fields.items():
        if name == "research_project":
            value = as_pk(value, ResearchProject, name)
        elif name == "location":
            value = as_pk(value, Location, name)
        elif name == "managers" and value is not None:
            value = [as_pk(v, User, name) for v in value]
        elif isinstance(value, date):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = str(value)
        body[_WRITE_NAMES.get(name, name)] = value
    return body


class GeomapWritesMixin:
    """Create, change and import through ``api/v2/``."""

    client: "TrapperClient"

    def _create(self, fields: Mapping[str, Any], validate: bool) -> Any:
        require_new_api(self.client, "create")
        response = self.client.post(self.endpoint, body=write_body(fields))
        return self._to_model(with_pk(response.json()), validate)

    def _update(self, pk: int, fields: Mapping[str, Any], validate: bool) -> Any:
        require_new_api(self.client, "update")
        if not fields:
            raise ValueError("update(): give at least one field to change")
        response = self.client.patch(f"{self.endpoint}{pk}/", body=write_body(fields))
        return self._to_model(with_pk(response.json()), validate)

    def _upsert(
        self,
        lookup: Callable[[], Any],
        create: Callable[[], Any],
        fields: Mapping[str, Any],
        change: bool,
        validate: bool,
    ) -> Tuple[Any, bool]:
        """The item ``lookup`` finds (changed with ``fields`` if ``change``), or the one ``create`` makes."""
        found = lookup()
        if found is None:
            try:
                return create(), True
            except err.BadRequestError:
                found = lookup()  # someone else may have created it in between
                if found is None:
                    raise
        if change and fields:
            return self._update(found.pk, fields, validate), False
        return found, False

    def _api_import(
        self,
        data: Mapping[str, Any],
        file: Path,
        file_name: str,
        content_type: str,
        raise_on_error: bool,
        retrying: Retrying,
        accepted: list | None = None,
    ) -> bool:
        """POST one file to ``<endpoint>import/``; ``True`` when the server queued the import (``202``).

        ``accepted``, if given, gets the response of an accepted import (it has the task id).
        """
        # A multipart field is text: booleans as "true"/"false", and no field at all for None.
        form = {
            _WRITE_NAMES.get(k, k): str(v).lower() if isinstance(v, bool) else v
            for k, v in data.items()
            if v is not None
        }
        with file.open("rb") as fh:
            def _do_request():
                fh.seek(0)
                return self.client.post_multipart(
                    f"{self.endpoint}import/",
                    data=form,
                    files={"file": (file_name, fh, content_type)},
                    raise_on_error=raise_on_error,
                )

            response = retrying(_do_request)
        ok = 200 <= response.status_code < 300
        if ok:
            self._warn_ignored_columns(response)
        if ok and accepted is not None:
            accepted.append(response)
        return ok

    @staticmethod
    def _warn_ignored_columns(response: Any) -> None:
        """Warn about the columns of the file that Trapper's import does not read (``ignored_columns`` of the answer)."""
        try:
            ignored = response.json().get("ignored_columns")
        except (ValueError, AttributeError):
            return
        if ignored and isinstance(ignored, list):
            warnings.warn(f"Trapper does not read these columns of the file: {', '.join(map(str, ignored))}",
                          err.IgnoredColumnsWarning, stacklevel=err.user_stacklevel())
