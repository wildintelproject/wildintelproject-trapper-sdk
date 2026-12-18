# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""The account of the user who logs in (new API only)."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import field_validator

from trapper_client.schemas.base import TrapperSchema, read_datetime


class UserProfile(TrapperSchema):
    """The profile of the account that the SDK logs in with: its fields and its consents.

    It is not :class:`~trapper_client.schemas.User`, which is the public profile of any user: this one has the
    consents and the default citizen-science project, and it is read from ``accounts/profile/``.

    Attributes:
        id: The primary key of the account (the ``user`` of its entries in ``project_roles``).
        username: The username.
        first_name: First name; may be empty.
        last_name: Last name; may be empty.
        phone_number: Phone number; empty when not set.
        avatar: Site-relative URL of the avatar image; an empty string when there is none.
        about_me: Free text about the user; may be empty.
        institution: The institution; may be empty.
        email: The e-mail address of the account (it cannot be changed through the API).
        gdpr: Whether the GDPR notice was accepted (it cannot be withdrawn through the API).
        gdpr_accepted_at: When it was last accepted, or ``None``.
        tos: Whether the terms of service were accepted (it cannot be withdrawn through the API).
        tos_accepted_at: When they were last accepted, or ``None``.
        default_cs_project: Slug of the default citizen-science project, or ``None``.
        is_cs_only: ``True`` for a citizen-science account.
    """

    id: int
    username: str
    first_name: str = ""
    last_name: str = ""
    phone_number: str = ""
    avatar: str = ""
    about_me: str = ""
    institution: str = ""
    email: Optional[str] = None
    gdpr: bool = False
    gdpr_accepted_at: Optional[datetime] = None
    tos: bool = False
    tos_accepted_at: Optional[datetime] = None
    default_cs_project: Optional[str] = None
    is_cs_only: bool = False

    @field_validator("gdpr_accepted_at", "tos_accepted_at", mode="before")
    @classmethod
    def _dates_as_datetimes(cls, v):
        return read_datetime(v)

    @field_validator("first_name", "last_name", "phone_number", "avatar", "about_me", "institution", mode="before")
    @classmethod
    def _no_text_is_empty(cls, v):
        return "" if v is None else v

    @property
    def consented(self) -> bool:
        """Whether both the GDPR notice and the terms of service were accepted (the gate of the citizen-science routes)."""
        return self.gdpr and self.tos


class Consent(TrapperSchema):
    """A consent document of the citizen-science application: the GDPR notice or the terms of service.

    Attributes:
        content: The document, as HTML; an empty string when there is none in the language asked for.
        version: Its version label; may be empty.
        updated_at: When it last changed; ``None`` when there is no document in that language.
    """

    content: str = ""
    version: str = ""
    updated_at: Optional[datetime] = None

    @field_validator("updated_at", mode="before")
    @classmethod
    def _date_as_datetime(cls, v):
        return read_datetime(v)
