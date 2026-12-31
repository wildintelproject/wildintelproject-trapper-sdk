# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schema for the Species taxonomy Trapper endpoint."""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator
from trapper_client._deprecated import deprecated_getattr


class Species(BaseModel):
    """Schema for ``/tables/api/species`` items.

    The server serializes the model's ``__str__()`` under the literal field
    name ``__str__`` (DRF's ``SpeciesSerializer``). That name is not usable
    as a Pydantic field, so it is exposed here as ``display_name`` via an
    alias. The new API no longer sends it: it is built from the two names, in the same form.
    """

    model_config = ConfigDict(populate_by_name=True)

    pk: int
    display_name: Optional[str] = Field(default=None, alias="__str__")
    taxon_id: Optional[str] = None  # new API only
    taxon_rank: Optional[str] = None  # new API only
    english_name: Optional[str] = None
    latin_name: Optional[str] = None
    taxon_class: Optional[str] = None  # Trapper v2 only
    order: Optional[str] = None  # Trapper v2 only
    family: Optional[str] = None
    genus: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _label(cls, data):
        # the new API dropped ``__str__``; only its rows have ``taxon_id``
        if isinstance(data, dict) and "taxon_id" in data and "__str__" not in data and "display_name" not in data:
            english, latin = data.get("english_name"), data.get("latin_name")
            if english and latin:
                data = {**data, "__str__": f"{english} ({latin})"}
            elif english or latin:
                data = {**data, "__str__": english or latin}
        return data


__getattr__ = deprecated_getattr(__name__)
