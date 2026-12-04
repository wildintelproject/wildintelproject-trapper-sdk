# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for research-project-related Trapper endpoints."""
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from .base import TrapperSchema, read_datetime, renamed_keys


class ResearchProjectRole(TrapperSchema):
    """Role entry inside ``ResearchProject.project_roles``.

    On Trapper v1 and v2 ``user`` is the display name and ``roles`` the role names. The new API (ninja) gives one role per
    user: ``id`` (of the role), ``user`` (the pk), ``user_name``, ``role`` (the stored value) and ``role_label``; the
    SDK also fills ``roles`` and ``roles_labels`` from them, so both read the same.
    """

    id: int | None = None  # new API only: the pk of the role assignment
    user: int | str | None = None
    user_name: str | None = None
    username: str | None = None
    profile: str | None = None
    role: int | None = None  # new API only
    role_label: str | None = None  # new API only
    roles: list[int | str] = Field(default_factory=list)
    roles_labels: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _one_role(cls, data):
        if isinstance(data, dict) and "roles" not in data and data.get("role") is not None:
            data = {**data, "roles": [data["role"]], "roles_labels": [data["role_label"]] if data.get("role_label") else []}
        return data


class ResearchProjectCollection(TrapperSchema):
    """Schema for ``/research/api/project/{project_pk}/collections`` items.

    On the new API (ninja) ``collection`` is the primary key of the collection (``collection_pk`` on
    v1 and v2), ``owner`` is the owner's primary key and ``owner_name`` the display name.
    """

    ninja_names = renamed_keys({'created_at': 'date_created'})

    pk: int
    collection: int | None = None
    collection_pk: int | None = None
    name: str | None = None
    owner: int | str | None = None
    owner_name: str | None = None
    owner_profile: str | None = None
    status: bool | int | str | None = None
    status_label: str | None = None
    date_created: datetime | str | None = None
    description: str | None = None
    detail_data: str | None = None
    delete_data: str | None = None

    @field_validator("date_created", mode="before")
    @classmethod
    def _date(cls, v):
        """The collection's creation date, as a timezone-aware ``datetime``."""
        return read_datetime(v)

    @model_validator(mode="before")
    @classmethod
    def _collection_pk(cls, data):
        """The new API calls the collection's pk ``collection``: copy it to ``collection_pk``."""
        if isinstance(data, dict) and data.get("collection_pk") is None and data.get("collection") is not None:
            data = {**data, "collection_pk": data["collection"]}
        return data


class ResearchProject(TrapperSchema):
    """Schema for ``/research/api/projects`` items.

    The new API (ninja) returns every field of the project, the stored code of each choice field
    with a ``<field>_label`` next to it, and ``owner`` as the primary key (``owner_name`` is the
    display name).
    """

    ninja_names = renamed_keys({'created_at': 'date_created', 'status_changed_at': 'status_date', 'keyword_names': 'keywords'})

    pk: int
    name: str | None = None
    owner: int | str | None = None
    owner_name: str | None = None
    owner_profile: str | None = None
    acronym: str | None = None

    keywords: list[str] = Field(default_factory=list)
    date_created: datetime | str | None = None
    project_roles: list[ResearchProjectRole] = Field(default_factory=list)

    description: str | None = None
    abstract: str | None = None
    methods: str | None = None
    sampling_design: int | None = None
    sampling_design_label: str | None = None
    sensor_method: int | None = None
    sensor_method_label: str | None = None
    animal_types: int | None = None
    animal_types_label: str | None = None
    bait_use: int | None = None
    bait_use_label: str | None = None
    event_interval: int | None = None
    is_citizen_science: bool | None = None
    status_date: datetime | str | None = None
    status_label: str | None = None

    update_data: str | None = None
    detail_data: str | None = None
    delete_data: str | None = None

    status: bool | int | str | None = None

    @field_validator("date_created", "status_date", mode="before")
    @classmethod
    def _date_as_datetime(cls, v):
        return read_datetime(v)
