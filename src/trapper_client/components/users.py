# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the user accounts of Trapper."""

from __future__ import annotations

from typing import Any, Dict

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
    known_filters = {"v1": frozenset()}

    def find(self, pk: int | str, query: Dict[str, Any] | None = None, validate: bool = True, **kwargs: Any) -> User:
        """Retrieve one user by primary key.

        On the new API the user comes from the public profile (``users/<pk>/profile/``): it has no ``email``.

        Args:
            pk: The user's primary key. The ``User`` itself works too, as in every ``pk`` of the SDK (issue #75).
            query: Base query parameters.
            validate: Whether to validate the row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            The user.

        Raises:
            TypeError: ``pk`` is neither a primary key nor a ``User`` (before any request).
        """
        # Before the branch: the new API builds its URL here, so it must get the number, not the object. ``User`` and
        # not ``self.schema``: the pk is a user's whatever schema the component was widened with.
        pk = as_pk(pk, User, "pk", allow_text=True)
        if is_ninja(self.client):
            data = self.client.get_one(f"{self.endpoint.rstrip('/')}/{pk}/profile/", query=query, **kwargs)
            return self._to_model(data, validate=validate)
        return super().find(pk, query=query, validate=validate, **kwargs)
