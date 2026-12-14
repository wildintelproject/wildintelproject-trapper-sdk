# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the AI providers of Trapper (new API only)."""

from __future__ import annotations

from trapper_client.components.base import TrapperComponent
from trapper_client.schemas import AIProvider


class AIProvidersComponent(TrapperComponent[AIProvider]):
    """The AI models whose results the account may record (``client.ai_providers``, **Trapper v2 only**).

    ``GET /api/v2/ai-providers/`` (and ``/{id}/``): the providers that ``ai_classifications.annotate()`` accepts as
    its ``ai_provider_id``. A superuser reads every provider, anyone else the ones an administrator granted them; one
    the account may not use is a ``404``. A provider is an AI model in one version: a model of a TRAPPER AI service
    this instance is connected to (``kind="trapper"``) or any other whose results a script sends in
    (``kind="external"``).

    **Filters** (any other is a ``400``): ``is_active`` and ``provider_type`` (any letter case). Order with
    ``sort_by="name"`` or ``"id"``, and ``reverse``.

    Example::

        for provider in client.ai_providers.where(is_active=True):
            print(provider.pk, provider.name, provider.provider_type)
    """

    endpoint = "api/v2/ai-providers/"
    schema = AIProvider
    supported_versions = ("v2",)
