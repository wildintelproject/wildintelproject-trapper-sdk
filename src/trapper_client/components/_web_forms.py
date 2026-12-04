# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""The classic Django forms of Trapper, for the components that create or import through them."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Dict, Iterable

from urllib.parse import urlsplit

from trapper_client import err
from trapper_client._html_errors import tag_attributes

if TYPE_CHECKING:
    from trapper_client.trapper_client import TrapperClient


def _to_login(response: Any) -> bool:
    """Whether a redirect goes to a login page of Trapper or of its admin (a project slug may say "login" too)."""
    path = urlsplit(str(response.headers.get("location") or "")).path.lower()
    return re.search(r"/(?:accounts?|admin)/login/?$", path) is not None


def selected_option(html: str, select_name: str) -> str | None:
    """The value of the ``selected`` option of ``<select name=select_name>`` in a rendered form.

    Returns:
        The selected value, or ``None`` if there is none.
    """
    block = re.search(
        rf'<select[^>]*name="{re.escape(select_name)}"[^>]*>(.*?)</select>', html, re.DOTALL
    )
    if not block:
        return None
    for attributes in tag_attributes(block.group(1), "option"):
        if "selected" in attributes and attributes.get("value"):
            return attributes["value"]
    return None


class WebFormsMixin:
    """Post the create and import forms of Trapper's web views, and read their answers."""

    client: "TrapperClient"

    def _import_post(self, data: Dict[str, Any], files: Dict[str, Any]) -> Any:
        """POST a CSV/GPX import form: v1's web view, or v2's Django-admin action.

        The two versions use different URLs (``import_endpoint`` / ``import_endpoint_v2``) and v2's
        admin needs the CSRF token read from the form page.
        """
        if self.client.server_version == "v2":
            return self.client.session_post_multipart(
                self.import_endpoint_v2, data=data, files=files, csrf_from_page=True
            )
        return self.client.session_post_multipart(self.import_endpoint, data=data, files=files)

    def _owner_role_fields(
        self,
        form_endpoint: str,
        prefix: str,
        label: str,
        members: Iterable[tuple[int, int]] = (),
    ) -> Dict[str, Any]:
        """The role formset a create form always posts.

        It has the logged-in user as administrator and, after them, the ``members`` (``(user pk, role)`` pairs).

        The form page already says who the creator is (the owner is pre-selected in the first row
        of the formset ``prefix``), so read it from there instead of looking the user up through the
        API.

        Raises:
            ValueError: A member is the account that creates the project, who is already its
                administrator.
        """
        members = list(members)
        self.client.session_login()
        url = f"{self.client.base_url.rstrip('/')}/{form_endpoint.lstrip('/')}"
        page = self.client._web_client.get(url)
        if page.status_code != 200:
            raise err.APIError(
                f"Cannot open the {label} form (status {page.status_code}): the account "
                "may not be allowed to create it."
            )
        user = selected_option(page.text, f"{prefix}-0-user")
        role = selected_option(page.text, f"{prefix}-0-name")
        if user is None or role is None:
            raise err.APIError(
                f"The {label} form has no pre-selected owner role: Trapper changed the "
                "form and this workaround needs updating."
            )
        if any(str(pk) == str(user) for pk, _ in members):
            raise ValueError(
                f"user {user} is the account that creates the {label}, who is already its "
                "administrator: leave them out of the members"
            )
        fields: Dict[str, Any] = {
            f"{prefix}-TOTAL_FORMS": 1 + len(members),
            f"{prefix}-INITIAL_FORMS": 0,
            f"{prefix}-MIN_NUM_FORMS": 0,
            f"{prefix}-MAX_NUM_FORMS": 1000,
            f"{prefix}-0-id": "",
            f"{prefix}-0-user": user,
            f"{prefix}-0-name": role,
        }
        for row, (member_pk, member_role) in enumerate(members, start=1):
            fields[f"{prefix}-{row}-id"] = ""
            fields[f"{prefix}-{row}-user"] = member_pk
            fields[f"{prefix}-{row}-name"] = member_role
        return fields

    def _submit_create_form(
        self,
        form_endpoint: str,
        data: Dict[str, Any],
        label: str,
        raise_on_error: bool,
        field_prefix: str | None = None,
    ) -> Any | None:
        """POST a classic create form; return the server's response when it accepted it.

        Trapper answers ``302`` to the project list when it saves, and ``200`` with the form
        re-rendered (and the reasons in it) when it does not. A ``302`` to the login page is a
        refusal, not a success. ``field_prefix`` is the prefix of the form's fields when the page
        carries several forms, so that only its own errors are reported.
        """
        response = self.client.session_post_multipart(form_endpoint, data=data)
        if self._import_accepted(response):
            return response
        if not raise_on_error:
            return None
        if response.status_code == 302:
            raise err.APIError(
                f"{label} creation refused: the server redirected to its login page."
            )
        message = (
            field_prefix and self.client._extract_form_field_errors(response.text, field_prefix)
        ) or self.client._extract_html_error_text(response.text)
        raise err.APIError(f"{label} creation failed (status {response.status_code}): {message}")

    @staticmethod
    def _import_accepted(response: Any) -> bool:
        """Whether a classic-form import POST was accepted.

        The server answers ``302`` to the changelist on success. A ``302`` back to a login
        page means the session has no permission for the form (e.g. a non-staff user on
        Trapper v2's admin), which must not be mistaken for success.
        """
        if response.status_code != 302:
            return False
        return not _to_login(response)

    def _import_error(self, label: str, response: Any) -> err.APIError:
        """Build the ``APIError`` for a rejected import POST, naming the real cause."""
        if response.status_code == 302 and _to_login(response):
            return err.APIError(
                f"{label} import refused: the server redirected to its login page. The account "
                "is not allowed to use the import form (on Trapper v2 it needs a staff account "
                "with the add permission)."
            )
        message = self.client._extract_html_error_text(response.text)
        return err.APIError(f"{label} import failed (status {response.status_code}): {message}")
