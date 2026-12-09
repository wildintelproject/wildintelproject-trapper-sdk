# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schema for the Users Trapper endpoint."""
from typing import Optional

from pydantic import Field

from trapper_client._deprecated import deprecated_getattr

from .base import NullListsAreEmpty


class User(NullListsAreEmpty):
    """Schema for ``/accounts/api/users`` items.

    The new API gives the profile of one user (``find``) without ``email`` and with ``institution``, ``about_me`` and
    the names of the classification projects the user is in.
    """

    pk: int
    username: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    name: Optional[str] = None
    avatar: Optional[str] = None
    institution: Optional[str] = None  # new API: only in the profile of one user (``find``)
    about_me: Optional[str] = None  # new API: only in the profile of one user (``find``)
    classification_projects: list[str] = Field(default_factory=list)  # new API: only in the profile of one user (``find``)


__getattr__ = deprecated_getattr(__name__)
