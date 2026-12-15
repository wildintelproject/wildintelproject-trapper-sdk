# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the AI runs of Trapper (new API only)."""

from __future__ import annotations

from typing import Any, Dict

from trapper_client.components.base import TrapperComponent
from trapper_client.schemas import AIRun


class AIRunsComponent(TrapperComponent[AIRun]):
    """The AI runs (``client.ai_runs``, **Trapper v2 only**): pipeline and enrichment runs, calibrations and imports.

    ``GET /api/v2/ai-runs/`` (and ``/{uuid}/``): the runs of the projects whose classifications the account may
    view, newest first. A run's ``pk`` is the ``ai_run`` of the AI classifications, observations and predictions.

    **Filters** (any other is a ``400``): ``project``, ``collection``, ``project_collection``, ``deployment``, ``kind``
    (``pipeline``, ``enrichment``, ``calibration``, ``imported``), ``status`` and ``id`` (UUIDs, comma-separated).
    Order with ``sort_by="created_at"`` or ``"finished_at"``, and ``reverse``.
    """

    endpoint = "api/v2/ai-runs/"
    schema = AIRun
    supported_versions = ("v2",)
    ninja_sort_by = None  # the route cannot be ordered by id; its own order is newest first

    def snapshot(self, run: str | AIRun) -> Dict[str, Any]:
        """The settings a run used, as stored when it started; their format follows the AI worker's job.

        Returns:
            The snapshot as Trapper stores it.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            err.NotFoundError: There is no such run.
            APIError: Trapper refuses it.
        """
        self._ensure_supported()
        pk = run.pk if isinstance(run, AIRun) else run
        return self.client.make_request(f"{self.endpoint}{pk}/snapshot/", method="GET").json()
