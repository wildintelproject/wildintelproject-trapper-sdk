# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the umap-based Maps data endpoint."""

from __future__ import annotations

from trapper_client.components.base import TrapperComponent
from trapper_client.schemas import Map


class MapsComponent(TrapperComponent[Map]):
    """Component for ``/geomap/api/maps``.

    Retrieve and filter the umap-based maps accessible to the current user.

    Main endpoints:
    - ``GET /geomap/api/maps``: List of maps (paginated)
    - ``GET /geomap/api/maps/{pk}``: Single map detail

    **Available filter fields:**

    | Parameter | Type    | Description                                              |
    |-----------|---------|-----------------------------------------------------------|
    | owner     | boolean | true = maps owned by the current user                     |
    | search    | string  | Free-text search across name, description, owner__username |

    Trapper ignores any other filter without an error; the SDK emits an ``UnknownFilterWarning``. A row has no
    ``name`` (Trapper does not send it): ``slug`` and ``detail_data`` identify the map.
    """

    endpoint = "geomap/api/maps"
    schema = Map
    supported_versions = ("v1",)  # removed in Trapper v2
    known_filters = {"v1": frozenset({"owner", "search", "pk"})}
