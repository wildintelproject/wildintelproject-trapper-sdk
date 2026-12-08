# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for Classificators data endpoint."""

from __future__ import annotations


from trapper_client.components.base import TrapperComponent, versioned
from trapper_client.schemas import Classificator


class ClassificatorsComponent(TrapperComponent[Classificator]):
    """Component for ``/media_classification/api/classificators/``.

    Retrieve and filter classificators (AI/human classifier configurations) from Trapper.

    Main endpoints:
    - ``GET /media_classification/api/classificators``: List of classificators (paginated)
    - ``GET /media_classification/api/classificators/{pk}``: Single classificator detail

    **Available filter fields:**

    | Parameter  | Type    | Description                               |
    |------------|---------|-------------------------------------------|
    | owner      | boolean | true = classificators owned by the user   |
    | search     | string  | Search by name or description             |

    Returns a paginated list of classificators with support for filtering
    through query parameters.
    """

    endpoint = versioned("/media_classification/api/classificators", ninja="api/v2/classificators/")
    schema = Classificator
    supports_find_many = True
