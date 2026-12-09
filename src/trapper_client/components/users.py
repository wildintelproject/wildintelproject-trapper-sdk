# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the user accounts of Trapper."""

from __future__ import annotations

from typing import Any, Dict

from trapper_client import err
from trapper_client._pk import as_pk
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client.schemas import User


class UsersComponent(TrapperComponent[User]):
    """The user accounts of Trapper (``client.users``).

    They turn the user PKs of other components (``owner``, ``user``) into a username or a name.

    - ``GET /accounts/api/users`` (and ``/{pk}``) on Trapper v1: every account of the server, paginated, for any
      user with a token. A row has ``username``, ``first_name``, ``last_name``, ``email`` and ``name`` (the full name,
      or the username). v1 ignores every parameter (``search``, ``username``, ...) without an error and returns every
      user; the SDK emits an ``UnknownFilterWarning``. Filter on the client::

          ana = next(client.users.where(filter_fn=lambda u: u.username == "ana"))

    - ``GET /api/v2/users/`` on the new API: staff get every account; any other user must pass ``search`` (a part of the
      username) or ``username`` (the exact one) and gets at most 20 accounts, with ``email`` null. ``find(pk)`` reads
      ``/api/v2/users/<pk>/profile/``, the public profile of one user.
    """

    endpoint = versioned("accounts/api/users", ninja="api/v2/users/")
    schema = User
    supports_find_many = True
    known_filters = {"v1": frozenset()}

    def _rows_by_pk(self, keys: list[int], validate: bool, filters: Dict[str, Any]) -> Dict[int, User]:
        """Trapper v1 ignores every filter, and the new API lists no keys to a user who is not staff."""
        found: Dict[int, User] = {}
        if not is_ninja(self.client):
            if filters:
                raise TypeError(
                    f"users.find_many(): Trapper v1 ignores every filter of the users ({', '.join(sorted(filters))}): "
                    "filter the users returned instead"
                )
            self._keep_wanted(self.where(page_size=500, validate=validate), set(keys), found)
            return found
        try:
            return super()._rows_by_pk(keys, validate, filters)
        except err.BadRequestError as exc:
            if filters or not exc.errors_for("search"):
                raise
        for key in keys:  # not staff: the public profiles, one at a time
            user = self.find(key, validate=validate, raise_if_missing=False)
            if user is not None:
                found[key] = user
        return found

    def find(
        self,
        pk: int | str,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        raise_if_missing: bool = True,
        **kwargs: Any,
    ) -> User | None:
        """Retrieve one user by primary key.

        On the new API the user comes from the public profile (``users/<pk>/profile/``): it has no ``email``.

        Args:
            pk: The user's primary key. The ``User`` itself works too, as in every ``pk`` of the SDK (issue #75).
            query: Base query parameters.
            validate: Whether to validate the row with Pydantic.
            raise_if_missing: Whether to raise when there is no such user; if ``False``, return ``None``.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            The user, or ``None`` if there is none and ``raise_if_missing`` is ``False``.

        Raises:
            err.NotFoundError: There is no such user and ``raise_if_missing`` is ``True``.
            TypeError: ``pk`` is neither a primary key nor a ``User`` (before any request).
        """
        # Before the branch: the new API builds its URL here, so it must get the number, not the object. ``User`` and
        # not ``self.schema``: the pk is a user's whatever schema the component was widened with.
        pk = as_pk(pk, User, "pk", allow_text=True)
        if is_ninja(self.client):
            try:
                data = self.client.get_one(f"{self.endpoint.rstrip('/')}/{pk}/profile/", query=query, **kwargs)
            except err.NotFoundError:
                if raise_if_missing:
                    raise
                return None
            return self._to_model(data, validate=validate)
        return super().find(pk, query=query, validate=validate, raise_if_missing=raise_if_missing, **kwargs)
