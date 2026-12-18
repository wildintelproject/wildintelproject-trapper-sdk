# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the background tasks of Trapper (new API only)."""

from __future__ import annotations

import time
from typing import Any

from trapper_client import err
from trapper_client._redact import redact_text
from trapper_client.components.base import TrapperComponent
from trapper_client.schemas import Task, TaskStatus


def task_id_of(task: Any) -> str:
    """The identifier of a task from what the SDK gives for one.

    Args:
        task: The id itself, a :class:`~trapper_client.schemas.Task`, a dict with ``task_id`` (or with ``data.task_id``,
            as an import answers on Trapper v1), the answer of an import or a package, or an ``httpx.Response``.

    Raises:
        ValueError: There is no task id in it (Trapper has no ``task_id`` when it runs without Celery).
    """
    if hasattr(task, "json") and hasattr(task, "status_code"):
        task = task.json()
    if isinstance(task, str):
        return task
    if isinstance(task, dict):
        found = task.get("task_id") or (task.get("data") or {}).get("task_id")
    else:
        data = getattr(task, "data", None)
        found = getattr(task, "task_id", None) or getattr(data, "task_id", None) or (
            data.get("task_id") if isinstance(data, dict) else None)
    if not found:
        raise ValueError("there is no task id in this: Trapper gives none when it runs without Celery")
    return str(found)


class TasksComponent(TrapperComponent[Task]):
    """The background tasks the account started (``client.tasks``, **Trapper v2 only**).

    ``GET /api/v2/tasks/`` and ``/{task_id}/``: the classification imports, the processing of collections and the
    data packages that the routes queue (they answer with a ``task_id``), newest first. A task is the account's own;
    a superuser reads another user's with ``user=<pk>``. Filter with ``status`` and ``name``. The outcome of a task is kept for a
    limited time, after which it is ``EXPIRED``.

    Example::

        response = client.classification_results.import_classifications(project_id=7, file="table.csv")
        task = client.tasks.wait(response)            # polls until it ends; raises TaskFailedError if it fails
        print(task.result["message"])

        for task in client.tasks.where(status="FAILURE", name="data_package"):
            print(task.name, task.error)
    """

    endpoint = "api/v2/tasks/"
    schema = Task
    supported_versions = ("v2",)
    ninja_sort_by = None  # the route cannot be ordered by id; its own order is newest first

    def wait(
        self,
        task: Any,
        timeout: float = 300.0,
        interval: float = 1.0,
        raise_on_failure: bool = True,
        raise_on_timeout: bool = True,
    ) -> Task:
        """Wait until a task ends.

        Args:
            task: The task, or what started it: its id, a :class:`~trapper_client.schemas.Task`, the answer of an
                import or of a package built with ``wait=False``, or a response (see :func:`task_id_of`).
            timeout: Seconds to keep polling. The last read is made when they are over, and a request that is under way
                is not cut: it has the client's own timeout.
            interval: Seconds between polls.
            raise_on_failure: Raise :class:`~trapper_client.err.TaskFailedError` when it ends as ``FAILURE``,
                ``REVOKED`` or ``EXPIRED``; with ``False`` the task is returned and its ``status`` says.
            raise_on_timeout: Raise ``TimeoutError`` if it has not ended; with ``False`` the last state is returned.

        Returns:
            The :class:`~trapper_client.schemas.Task` once it ended (or, on a timeout with ``raise_on_timeout=False``,
            as it was last read).

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: There is no task id in ``task``.
            err.NotFoundError: There is no such task, or it is not the account's.
            err.TaskFailedError: It ended without success.
            TimeoutError: It had not ended after ``timeout`` seconds.
        """
        self._ensure_supported()
        task_id = task_id_of(task)
        deadline = time.monotonic() + timeout
        while True:
            current = self.find(task_id)
            if current.ended:
                break
            if time.monotonic() >= deadline:
                if raise_on_timeout:
                    raise TimeoutError(f"task {task_id} is still {current.status} after {timeout:g} seconds")
                return current
            time.sleep(min(interval, max(deadline - time.monotonic(), 0)))
        if raise_on_failure and current.status != TaskStatus.SUCCESS:
            raise err.TaskFailedError(
                f"task {task_id} ({redact_text(current.name or 'no name')}) ended as {current.status}"
                + (f": {redact_text(current.error)}" if current.error else ""), task=current)
        return current
