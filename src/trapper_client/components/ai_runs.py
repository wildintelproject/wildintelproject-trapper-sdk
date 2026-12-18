# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the AI runs of Trapper (new API only)."""

from __future__ import annotations

import time
from typing import Any, Dict

from trapper_client import err
from trapper_client._redact import redact_text
from trapper_client.components.base import TrapperComponent
from trapper_client.schemas import AIRun, AIRunStatus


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

    def wait(
        self,
        run: str | AIRun,
        timeout: float = 3600.0,
        interval: float = 5.0,
        raise_on_failure: bool = True,
        raise_on_timeout: bool = True,
    ) -> AIRun:
        """Wait until a run ends. The run is read again each time: an ``AIRun`` you pass is not trusted to be current.

        Args:
            run: The run or its ``pk`` (the ``ai_run`` of a classification).
            timeout: Seconds to keep polling. The last read is made when they are over, and a request that is under way
                is not cut: it has the client's own timeout.
            interval: Seconds between polls.
            raise_on_failure: Raise :class:`~trapper_client.err.TaskFailedError` when it ends as ``failed`` or
                ``canceled``; with ``False`` the run is returned and its ``status`` says.
            raise_on_timeout: Raise ``TimeoutError`` if it has not ended; with ``False`` the last state is returned.

        Returns:
            The :class:`~trapper_client.schemas.AIRun` once it ended: ``done``, or ``partial`` if part of it failed
            (``media_failed``, ``error``). On a timeout with ``raise_on_timeout=False``, as it was last read.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: ``run`` is not an ``AIRun`` or a non-empty ``str``.
            err.NotFoundError: There is no such run, or the account may not see it.
            err.TaskFailedError: It ended as ``failed`` or ``canceled``; its ``task`` is the run.
            TimeoutError: It had not ended after ``timeout`` seconds.

        Example::

            run = client.ai_runs.wait(run_id)
            print(run.status, run.media_imported, run.media_failed)
        """
        self._ensure_supported()
        pk = run.pk if isinstance(run, AIRun) else run
        if not isinstance(pk, str) or not pk.strip():
            raise ValueError("wait() takes an AI run or its pk: a classification that no run made has no ai_run")
        deadline = time.monotonic() + timeout
        while True:
            current = self.find(pk)
            if current.ended:
                break
            if time.monotonic() >= deadline:
                if raise_on_timeout:
                    raise TimeoutError(f"AI run {pk} is still {current.status} after {timeout:g} seconds")
                return current
            time.sleep(min(interval, max(deadline - time.monotonic(), 0)))
        if raise_on_failure and current.status in (AIRunStatus.FAILED, AIRunStatus.CANCELED):
            raise err.TaskFailedError(
                f"AI run {pk} ({redact_text(current.name or 'no name')}) ended as {current.status}"
                + (f": {redact_text(current.error)}" if current.error else ""), task=current)
        return current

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
