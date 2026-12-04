# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schema for the Sequences Trapper endpoint."""
from datetime import datetime
from typing import List, Optional

from pydantic import Field, field_validator
from trapper_client._deprecated import deprecated_getattr

from .base import NullListsAreEmpty, read_datetime


class Sequence(NullListsAreEmpty):
    """Schema for ``/media_classification/api/sequences`` items.

    A sequence groups resources recorded within a configurable time interval
    of each other into a single event (see camtrap-dp ``eventID``).
    """

    pk: int
    sequence_id: Optional[int] = None
    sequence_uuid: str
    resources: List[int] = Field(default_factory=list)
    created_at: datetime | str

    @field_validator("created_at", mode="before")
    @classmethod
    def _date_as_datetime(cls, v):
        # an empty one stays as it came: the field is required
        return read_datetime(v) or v

    @field_validator("resources", mode="before")
    @classmethod
    def _once_each(cls, v):
        """Trapper v2 repeats a resource once per classification of it (final, user, AI): keep the first."""
        if isinstance(v, list):
            return list(dict.fromkeys(v))
        return v


__getattr__ = deprecated_getattr(__name__)
