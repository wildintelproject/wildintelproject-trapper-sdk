# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for Classificators Trapper endpoint."""
from .base import NullListsAreEmpty, renamed_keys
from typing import Any, Dict, Optional

from pydantic import Field


from .species import Species
from trapper_client._deprecated import deprecated_getattr


class Classificator(NullListsAreEmpty):
    """Schema for ``/api/classificators/`` items.

    The new API (ninja) returns more of the classificator: the species it offers (``species``, empty
    meaning every species) and the ones Trapper watches (``tracked_species``) as ``Species`` objects, one
    boolean per standard attribute, ``custom_attributes``, ``description`` and ``created_date``, and
    ``owner`` as the primary key with ``owner_name`` next to it. On v1 and v2 these stay at their defaults.
    """

    ninja_names = renamed_keys({'created_at': 'created_date', 'updated_at': 'updated_date'})

    pk: int
    name: str
    owner: int | str
    owner_name: Optional[str] = None  # new API only
    owner_profile: Optional[str] = None  # null in Trapper v2
    updated_date: Optional[str] = None
    created_date: Optional[str] = None  # new API only

    predefined_attrs: Dict[str, Any] = Field(default_factory=dict)
    custom_attrs: Dict[str, Any] = Field(default_factory=dict)

    static_attrs_order: Optional[str] = None
    dynamic_attrs_order: Optional[str] = None
    description: Optional[str] = None

    species: list[Species] = Field(default_factory=list)  # new API only
    tracked_species: list[Species] = Field(default_factory=list)  # new API only
    observation_type: Optional[bool] = None  # the standard attributes: new API only
    is_setup: Optional[bool] = None
    sex: Optional[bool] = None
    age: Optional[bool] = None
    count: Optional[bool] = None
    count_new: Optional[bool] = None
    behaviour: Optional[bool] = None
    individual_id: Optional[bool] = None
    classification_confidence: Optional[bool] = None
    custom_attributes: Any = None
    group_level_annotations: Optional[bool] = None

    update_data: Optional[str] = None
    detail_data: Optional[str] = None
    delete_data: Optional[str] = None


__getattr__ = deprecated_getattr(__name__)
