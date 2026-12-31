# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for resource-related Trapper endpoints."""
from datetime import datetime

from pydantic import Field, field_validator

from .base import TrapperSchema, read_datetime, renamed_keys
from .species import Species


class Resource(TrapperSchema):
    """Schema for ``/storage/api/resources`` items."""

    ninja_names = renamed_keys({'uploaded_at': 'date_uploaded', 'mime_type': 'mime', 'original_url': 'url_original', 'is_blurred': 'humans_blurred', 'is_within_deployment': 'date_recorded_correct', 'species_names': 'species', 'tag_names': 'tags'})

    pk: int
    name: str | None = None  # the /location/<pk> sub-endpoint omits it
    owner: int | str | None = None
    owner_name: str | None = None  # new API only: ``owner`` is the pk there
    owner_profile: str | None = None
    resource_type: str | None = None
    resource_type_label: str | None = None  # new API only
    deployment: int | str | None = None  # the pk of the deployment on the new API; its text id on the location route of v1
    deployment_id: str | None = None  # new API only: its readable id
    collections: list[int] = Field(default_factory=list)  # new API only: the pks of its collections
    managers: list[int] = Field(default_factory=list)  # new API only
    status: str | None = None  # new API only; ``status_label`` is the same text
    status_label: str | None = None
    description: str | None = None
    date_uploaded: datetime | str | None = None  # new API only
    file_size: int | None = None  # new API only
    file_checksum_hash: str | None = None  # new API only
    humans_blurred: bool | None = None  # new API only
    has_original_backup: bool | None = None  # new API only
    date_recorded: datetime | str | None = None

    # v1 and v2 only: the new API no longer copies classification results on a resource, so both are empty there
    observation_type: list[str | int] = Field(default_factory=list)
    species: list[Species | str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    url: str | None = None
    url_original: str | None = None
    mime: str | None = None
    preview_url: str | None = None
    thumbnail_url: str | None = None

    update_data: str | None = None
    detail_data: str | None = None
    delete_data: str | None = None

    date_recorded_correct: bool | None = None

    @field_validator("species", mode="before")
    @classmethod
    def _species_objects(cls, v):
        # a species of the new API names its pk ``id``; a row read without ``with_pk`` has no ``pk`` yet
        if not isinstance(v, list):
            return v
        return [{**item, "pk": item["id"]} if isinstance(item, dict) and "pk" not in item and "id" in item else item
                for item in v]

    @field_validator("date_recorded", "date_uploaded", mode="before")
    @classmethod
    def _date_as_datetime(cls, v):
        return read_datetime(v)
