# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Background tasks of Trapper (new API only)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import field_validator

from trapper_client.schemas.base import TrapperSchema, read_datetime, renamed_keys


class TaskStatus:
    """The states of a task, as Trapper writes them."""

    PENDING = "PENDING"
    STARTED = "STARTED"
    #: A task that reports how far it is: the counts so far are in ``Task.result``.
    PROGRESS = "PROGRESS"
    RETRY = "RETRY"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    REVOKED = "REVOKED"
    #: The outcome of a task is kept for a limited time; after it the task is this.
    EXPIRED = "EXPIRED"

    #: The states a task does not leave.
    ENDED = frozenset({SUCCESS, FAILURE, REVOKED, EXPIRED})


class Task(TrapperSchema):
    """A background task the user started: a classification import, the processing of a collection, a data package.

    ``pk`` is the ``task_id`` (the text the route that started the task answered).

    Attributes:
        task_id: The task's identifier.
        name: What it does (``collection_processing``, ``classification_import``, ``data_package``, or the name of the
            function for any other); ``None`` while it is ``PENDING`` or ``EXPIRED``.
        status: One of the :class:`TaskStatus` values.
        created_at: When it was queued.
        started_at: When it started to run.
        finished_at: When it ended (``SUCCESS``, ``FAILURE`` or ``REVOKED``).
        result: On ``SUCCESS``, what it returned (on ``PROGRESS``, the counts so far): a ``message`` and the task's own keys (a data package has
            ``package`` and ``download_url``).
        error: On ``FAILURE``, ``"<type>: <message>"``.
    """

    ninja_names = renamed_keys({"task_id": "pk"})

    pk: str
    task_id: str
    name: Optional[str] = None
    status: str
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    @field_validator("created_at", "started_at", "finished_at", mode="before")
    @classmethod
    def _dates_as_datetimes(cls, v):
        return read_datetime(v)

    @property
    def ended(self) -> bool:
        """Whether the task is over, well or not."""
        return self.status in TaskStatus.ENDED

    @property
    def succeeded(self) -> bool:
        """Whether the task ended as ``SUCCESS``."""
        return self.status == TaskStatus.SUCCESS
