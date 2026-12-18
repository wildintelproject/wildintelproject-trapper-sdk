# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the account of the user who logs in (new API only)."""

from __future__ import annotations

import mimetypes
import os
import re
from pathlib import Path
from typing import Any, Dict

from trapper_client.api_client_base import with_pk
from trapper_client.components._annotations import require_new_api
from trapper_client.schemas import Consent, UserProfile

PROFILE_ENDPOINT = "api/v2/accounts/profile/"
DEFAULT_PROJECT_ENDPOINT = "api/v2/accounts/default-cs-project/"
TOS_ENDPOINT = "api/v2/cs/tos/"
GDPR_ENDPOINT = "api/v2/cs/gdpr/"

#: A language code as ``Accept-Language`` takes it: ``es``, ``pt-BR``.
_LANGUAGE = re.compile(r"[A-Za-z]{1,8}(-[A-Za-z0-9]{1,8})*")

#: ``avatar`` of :meth:`AccountComponent.update` when it is left out (``None`` removes the avatar).
_KEEP = object()


class AccountComponent:
    """The account that the client logs in with (``client.account``, **Trapper v2 only**).

    ``GET`` and ``PATCH`` ``/api/v2/accounts/profile/``, ``PUT /api/v2/accounts/default-cs-project/`` and the two consent
    documents (``/api/v2/cs/tos/`` and ``/api/v2/cs/gdpr/``). It is the account's own data: the public profile of any
    user is ``client.users.find(pk)``. Trapper v1 has no such routes, and every method raises ``UnsupportedVersionError``
    there before any request to them (a client built with ``trapper_version="v1"`` sends nothing at all; one that detects
    the version reads it from the server first). On a client that detects the version, a call with arguments that are
    wrong in themselves is a ``ValueError`` before any request.

    The account is not deleted from here: ``DELETE accounts/profile/`` anonymises it for good, and it is left to the web.

    Example::

        profile = client.account.get()
        if not profile.consented:
            print(client.account.terms().version)        # read what is accepted
            client.account.accept_terms()                # the citizen-science routes answer 403 until then
        client.account.update(institution="University of Doñana", about_me="Camera trapping since 2019")
        client.account.set_default_cs_project("mamiferos-donana-sm")
    """

    def __init__(self, client: Any) -> None:
        self.client = client

    def _v1_refused(self, method: str) -> None:
        """Refuse a client that is v1 for sure (``trapper_version="v1"``) before anything else, without a request."""
        if self.client.trapper_version == "v1":
            require_new_api(self.client, method)

    def get(self, validate: bool = True) -> UserProfile | Dict[str, Any]:
        """Read the profile of the account.

        Args:
            validate: Return a :class:`~trapper_client.schemas.UserProfile`; with ``False``, the dict (with a ``pk`` next to ``id``, as the rest of the SDK gives it).

        Returns:
            The profile, with the consents (``gdpr``, ``tos`` and when they were accepted) and the default
            citizen-science project.

        Raises:
            err.UnsupportedVersionError: The server is not Trapper v2.
        """
        require_new_api(self.client, "account.get")
        return self._profile(self.client.get_one(PROFILE_ENDPOINT), validate)

    def update(
        self,
        *,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        phone_number: str | None = None,
        institution: str | None = None,
        about_me: str | None = None,
        avatar: Any = _KEEP,
        validate: bool = True,
    ) -> UserProfile | Dict[str, Any]:
        """Change fields of the profile; the ones left out stay as they are.

        Args:
            username: The new username: not blank, at most 30 characters, not used by another account.
            first_name: Not blank.
            last_name: Not blank.
            phone_number: 7 to 24 characters (digits, spaces and ``+-()``); ``""`` clears it.
            institution: At most 255 characters.
            about_me: Free text about you.
            avatar: The path of an image (at least 250×250 pixels, at most 1 MB) to upload as the new avatar, or ``None``
                to remove the one there is. Left out, it does not change.
            validate: As in :meth:`get`.

        Returns:
            The whole profile after the change.

        Raises:
            ValueError: There is nothing to change, or ``avatar`` is not the path of a file (before any request, also on a
                client that detects the version; a client built with ``trapper_version="v1"`` raises
                ``UnsupportedVersionError`` first).
            err.BadRequestError: Trapper refused a value (``errors_for(field)`` says which).
            err.UnsupportedVersionError: The server is not Trapper v2.
        """
        self._v1_refused("account.update")
        fields = {
            key: value
            for key, value in (
                ("username", username), ("first_name", first_name), ("last_name", last_name),
                ("phone_number", phone_number), ("institution", institution), ("about_me", about_me),
            )
            if value is not None
        }
        if avatar is _KEEP and not fields:
            raise ValueError("account.update(): there is nothing to change: pass a field or the avatar")
        if avatar is not _KEEP and avatar is not None:
            if not isinstance(avatar, (str, os.PathLike)) or not Path(avatar).is_file():
                raise ValueError(f"account.update(): avatar {avatar!r} is not the path of a file")
        require_new_api(self.client, "account.update")  # a client that detects the version asks the server here
        return self._patch(fields, avatar, validate)

    def accept_terms(self, *, gdpr: bool = True, tos: bool = True, validate: bool = True) -> UserProfile | Dict[str, Any]:
        """Accept the GDPR notice and the terms of service (what the citizen-science routes demand).

        A consent can be given, not withdrawn. Read the documents first with :meth:`gdpr_notice` and :meth:`terms`: this
        accepts them for the account.

        Args:
            gdpr: Accept the GDPR notice.
            tos: Accept the terms of service.
            validate: As in :meth:`get`.

        Returns:
            The profile, with ``gdpr_accepted_at`` and ``tos_accepted_at``.

        Raises:
            ValueError: Neither is asked for.
            err.UnsupportedVersionError: The server is not Trapper v2.
        """
        self._v1_refused("account.accept_terms")
        fields = {key: True for key, wanted in (("gdpr", gdpr), ("tos", tos)) if wanted}
        if not fields:
            raise ValueError("account.accept_terms(): ask for gdpr, tos or both")
        require_new_api(self.client, "account.accept_terms")
        return self._patch(fields, _KEEP, validate)

    def set_default_cs_project(self, project: Any) -> str | None:
        """Set, or clear, the default citizen-science project of the account.

        Args:
            project: The slug of the project, anything with a ``slug`` (a project of the SDK), or ``None`` to clear it.
                It must be a citizen-science project with a classificator that the account can see: a public one, or a
                private one in which it holds a role.

        Returns:
            The slug that is set now, or ``None``.

        Raises:
            err.BadRequestError: Trapper refused the project (``errors_for("default_cs_project")``), also one that does
                not exist.
            err.UnsupportedVersionError: The server is not Trapper v2.
        """
        self._v1_refused("account.set_default_cs_project")
        slug = getattr(project, "slug", project)
        if project is not None and (not isinstance(slug, str) or not slug.strip()):
            raise ValueError(f"account.set_default_cs_project(): the slug of a project or None, not {project!r}")
        require_new_api(self.client, "account.set_default_cs_project")
        answer = self.client.put(DEFAULT_PROJECT_ENDPOINT, body={"default_cs_project": slug}).json()
        return answer["default_cs_project"] if isinstance(answer, dict) and "default_cs_project" in answer else slug

    def terms(self, language: str | None = None, validate: bool = True) -> Consent | Dict[str, Any]:
        """The terms of service of the citizen-science application.

        Args:
            language: A language code (``"es"``, ``"pt-BR"``) for the document; the server's own when left out. A language with no
                document gives an empty ``content`` and ``version``.
            validate: As in :meth:`get`.

        Raises:
            err.UnsupportedVersionError: The server is not Trapper v2.
        """
        self._v1_refused("account.terms")
        return self._consent(TOS_ENDPOINT, language, validate)

    def gdpr_notice(self, language: str | None = None, validate: bool = True) -> Consent | Dict[str, Any]:
        """The GDPR notice of the citizen-science application (see :meth:`terms`).

        Raises:
            err.UnsupportedVersionError: The server is not Trapper v2.
        """
        self._v1_refused("account.gdpr_notice")
        return self._consent(GDPR_ENDPOINT, language, validate)

    # ── internals ─────────────────────────────────────────────────────────────

    @staticmethod
    def _profile(data: Any, validate: bool) -> UserProfile | Dict[str, Any]:
        data = with_pk(data)  # as get_one() does, so that ``pk`` is there after an update too
        return UserProfile.model_validate(data) if validate else data

    def _consent(self, endpoint: str, language: str | None, validate: bool) -> Consent | Dict[str, Any]:
        if language is not None and not _LANGUAGE.fullmatch(language):
            raise ValueError(f"account: language must be a code such as 'es' or 'pt-BR', not {language!r}")
        require_new_api(self.client, "account.terms/gdpr_notice")  # after the checks above: a client that detects asks here
        headers = {"Accept-Language": language} if language else None
        data = self._send("GET", endpoint, headers=headers).json()
        return Consent.model_validate(data) if validate else data

    def _patch(self, fields: Dict[str, Any], avatar: Any, validate: bool) -> UserProfile | Dict[str, Any]:
        if avatar is _KEEP or avatar is None:
            body = dict(fields)
            if avatar is None:
                body["avatar"] = None  # JSON null removes it
            data = self.client.patch(PROFILE_ENDPOINT, body=body).json()
            return self._profile(data, validate)
        path = Path(avatar)
        if not path.is_file():
            raise ValueError(f"account.update(): avatar {str(path)!r} is not a file")
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        with path.open("rb") as image:
            data = self._send(
                "PATCH", PROFILE_ENDPOINT, data={k: str(v).lower() if isinstance(v, bool) else v for k, v in fields.items()},
                files={"avatar": (path.name, image, content_type)},
            ).json()
        return self._profile(data, validate)

    def _send(self, method: str, endpoint: str, headers: Dict[str, str] | None = None, **kwargs: Any):
        """One request that is not JSON-bodied, with the credentials and the errors of the client."""
        url, auth_headers, auth = self.client._target(endpoint)
        response = self.client._client.request(
            method, url, headers={**auth_headers, **(headers or {})}, auth=auth, **kwargs,
        )
        if 200 <= response.status_code < 300:
            return response
        return self.client._handle_error(response, True)
