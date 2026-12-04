# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for collection-related Trapper endpoints."""
from datetime import datetime
from typing import Optional

from pydantic import Field

from .base import TrapperSchema, renamed_keys


class Collection(TrapperSchema):
    """Schema for ``/storage/api/collections/`` items."""

    ninja_names = renamed_keys({'created_at': 'date_created', 'cs_upload_started_at': 'date_start_cs_collection_upload', 'cs_upload_completed_at': 'date_complete_cs_collection_upload'})

    pk: int
    name: str
    owner: int | str | None = None
    owner_name: Optional[str] = None  # new API only: ``owner`` is the pk there
    owner_profile: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    status_label: Optional[str] = None  # new API only
    managers: list[int] = Field(default_factory=list)  # new API only
    resources_count: Optional[int] = None  # new API only
    total_size: Optional[int] = None  # new API only: bytes
    date_created: datetime | str | None = None  # new API only
    period_begin: datetime | str | None = None  # new API only: the earliest recording
    period_end: datetime | str | None = None  # new API only: the latest recording
    research_projects: list[int] = Field(default_factory=list)  # new API only: the pks
    is_derived: Optional[bool] = None  # new API only
    update_data: Optional[str] = None
    detail_data: Optional[str] = None
    delete_data: Optional[str] = None
