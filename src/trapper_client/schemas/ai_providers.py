# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""AI providers of Trapper (new API only)."""
from __future__ import annotations

from typing import Optional

from trapper_client.schemas.base import TrapperSchema, renamed_keys


class AIProvider(TrapperSchema):
    """An AI model, in one version, whose results can be recorded: the ``ai_provider`` of the AI classifications.

    Attributes:
        pk: Primary key (the ``id`` of the route): what ``ai_provider`` takes.
        name: Name of the model.
        version: Its version.
        description: What it is.
        provider_type: What it does (``detection``, ``classification``...).
        kind: ``"trapper"`` for a model of a TRAPPER AI service this instance is connected to, ``"external"`` for any
            other, whose results a script sends in.
        is_active: ``False`` for a model the AI service no longer offers: no new AI job uses it, and its earlier
            results stay.
        license: Licence of the weights (an SPDX identifier, for instance).
        source: Home page or repository of the model.
    """

    ninja_names = renamed_keys({"id": "pk"})

    pk: int
    name: str
    version: Optional[str] = None
    description: Optional[str] = None
    provider_type: Optional[str] = None
    kind: Optional[str] = None
    is_active: Optional[bool] = None
    license: Optional[str] = None
    source: Optional[str] = None
