# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for AI classification Trapper endpoints."""
from datetime import datetime

from .base import NullListsAreEmpty, read_datetime, renamed_keys
from typing import Annotated, Any, Dict, List, Optional, Union

from pydantic import BaseModel, Discriminator, Field, Tag, field_validator

from .classifications import ClassificationResultRecordCamtrapDP, ClassificationResultRecordTrapper
from .user_classifications import UserObservationAttr
from trapper_client._deprecated import deprecated_getattr


class ResourceAI(BaseModel):
    """Resource entry embedded inside an AI classification record."""

    ninja_names = renamed_keys({"mime_type": "mime"})

    pk: int
    name: str | None = None
    resource_type: str | None = None
    thumbnail_url: str | None = None
    url: str | None = None
    mime: str | None = None
    date_recorded: datetime | str | None = None
    deployment: int | None = None
    deployment_id: str | None = None

    @field_validator("date_recorded", mode="before")
    @classmethod
    def _date_as_datetime(cls, v):
        return read_datetime(v)


class AIObservationAttr(UserObservationAttr):
    """One observation of an AI classification: see :class:`UserObservationAttr` (v1 and v2 read the same way).

    ``classification_confidence`` is the confidence of the model as a fraction (``"0.93"``) on both versions.
    """


class AIClassification(NullListsAreEmpty):
    """Schema for ``/media_classification/api/ai-classifications`` items.

    Trapper v2 does not send ``owner``, ``owner_profile``, ``classification`` or ``created_at``, and may send
    ``updated_at`` as ``null``; v1 does not send ``is_setup``, ``bboxes`` or ``classification_project``.
    """

    ninja_names = renamed_keys({'is_approved_result': 'approved', 'has_bboxes': 'bboxes'})

    @field_validator("updated_at", "created_at", mode="before")
    @classmethod
    def _dates_as_datetimes(cls, v):
        return read_datetime(v)

    pk: int
    owner: int | str | None = None
    owner_name: Optional[str] = None  # new API only: ``owner`` is the pk there
    owner_profile: Optional[str] = None
    classification: Optional[int] = None
    final_classification: Optional[int] = None  # new API only

    resource: ResourceAI
    collection: Optional[int] = None

    updated_at: datetime | str | None = None
    created_at: datetime | str | None = None
    approved: bool
    is_setup: Optional[bool] = None
    bboxes: Optional[bool] = None
    classification_project: Optional[str] = None
    project: Optional[int] = None  # new API only: the pk, with ``project_name``
    project_name: Optional[str] = None
    project_collection: Optional[int] = None

    static_attrs: Dict[str, Any] = Field(default_factory=dict)
    dynamic_attrs: List[AIObservationAttr] = Field(default_factory=list)

    detail_data: Optional[str] = None
    delete_data: Optional[str] = None
    ai_provider: int | str | None = None
    ai_provider_name: Optional[str] = None  # new API only
    ai_run: Optional[str] = None  # new API only


class AIClassificationRecordExportCamTrap(ClassificationResultRecordCamtrapDP):
    """Camtrap DP row of the AI results table (``camtrapdp=True``, the default).

    The table has the columns of the results table of ``client.classification_results``, and is read the same
    way. Only ``observationID`` differs: Trapper v1 leaves it empty in the AI table.
    """

    observationID: Optional[int] = None

    @field_validator("observationID", mode="before")
    @classmethod
    def _empty_observation_id(cls, v):
        if isinstance(v, str) and v.strip() == "":
            return None
        return v


class AIClassificationRecordExportTrapper(ClassificationResultRecordTrapper):
    """Trapper row of the AI results table (``camtrapdp=False``, with ``_id``).

    Read like the results table of ``client.classification_results``, boxes included (v1 writes a list of boxes,
    v2 one flat box).
    """


def _ai_record_kind(row: Any) -> str:
    """Only the Trapper format (``camtrapdp=False``) has an ``_id`` column."""
    if isinstance(row, dict):
        return "trapper" if "_id" in row else "camtrapdp"
    return "trapper" if isinstance(row, ClassificationResultRecordTrapper) else "camtrapdp"


AIClassificationRecordExport = Annotated[
    Union[
        Annotated[AIClassificationRecordExportCamTrap, Tag("camtrapdp")],
        Annotated[AIClassificationRecordExportTrapper, Tag("trapper")],
    ],
    Discriminator(_ai_record_kind),
]


__getattr__ = deprecated_getattr(__name__)
