# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Where the results come from (new API only): AI predictions, AI runs and the classification a row started from."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from .base import TrapperSchema, renamed_keys
from .species import Species


class ClassificationRef(BaseModel):
    """Another classification: its primary key, its kind (``AI``, ``USER``...), project and owner."""

    pk: int
    classification_type: str
    project: int
    owner: Optional[int] = None
    owner_name: Optional[str] = None


class PredictionCandidate(BaseModel):
    """One of a model's alternatives to its verdict."""

    label: str
    value: Optional[str] = None
    species: Optional[Species] = None
    confidence: Optional[float] = None


class Prediction(BaseModel):
    """One model's prediction of one attribute of an observation."""

    observation: int
    attribute_type: str
    label: str = ""
    value: Optional[str] = None
    numeric_value: Optional[float] = None
    species: Optional[Species] = None
    confidence: Optional[float] = None
    tier: Optional[str] = None
    is_winner: bool = False
    stage_order: Optional[int] = None
    ai_provider: Optional[int] = None
    ai_provider_name: Optional[str] = None
    ai_run: Optional[str] = None
    created_at: Optional[datetime] = None
    candidates: Optional[List[PredictionCandidate]] = None


class ObservationPredictions(BaseModel):
    """Who made one observation, and the predictions behind it."""

    pk: int
    derived_from: Optional[int] = None
    ai_run: Optional[str] = None
    ai_provider: Optional[int] = None
    ai_provider_name: Optional[str] = None
    predictions: List[Prediction] = Field(default_factory=list)


class ClassificationPredictions(BaseModel):
    """The predictions behind the observations of one classification."""

    classification: int
    dynamic_attrs: List[ObservationPredictions] = Field(default_factory=list)


class AIRunStage(BaseModel):
    """One model stage of an AI run, as recorded when it started."""

    order: int
    kind: str
    attribute_type: Optional[str] = None
    ai_provider: Optional[int] = None
    ai_provider_name: Optional[str] = None
    ai_provider_version: Optional[str] = None


class AIRunStatus:
    """The states of an AI run, as Trapper writes them."""

    SUBMITTED = "submitted"
    RUNNING = "running"
    IMPORTING = "importing"
    DONE = "done"
    #: The run is over, but part of it failed (see ``media_failed`` and ``error``).
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELED = "canceled"

    #: The states a run does not leave.
    ENDED = frozenset({DONE, PARTIAL, FAILED, CANCELED})


class AIRun(TrapperSchema):
    """One recorded execution of AI models on a project's media, or an import of earlier results.

    ``pk`` is the run's UUID, the ``ai_run`` of the classifications, observations and predictions.
    """

    ninja_names = renamed_keys({"id": "pk"})

    pk: str
    name: Optional[str] = None
    kind: str
    kind_label: Optional[str] = None
    status: str
    status_label: Optional[str] = None
    project: int
    project_name: Optional[str] = None
    pipeline: Optional[int] = None
    pipeline_name: Optional[str] = None
    collection: Optional[int] = None
    project_collection: Optional[int] = None
    collection_name: Optional[str] = None
    #: The one deployment the run covers (an upload's pipeline run, a calibration); ``None`` for a run over a whole
    #: collection, an import, and once the deployment is deleted.
    deployment: Optional[int] = None
    deployment_id: Optional[str] = None
    created_by: Optional[int] = None
    created_by_name: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    worker_started_at: Optional[datetime] = None
    worker_finished_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    queue_wait: Optional[int] = None
    worker_time: Optional[int] = None
    import_time: Optional[int] = None
    media_total: int = 0
    media_imported: int = 0
    media_failed: int = 0
    error: str = ""
    stages: List[AIRunStage] = Field(default_factory=list)

    @property
    def ended(self) -> bool:
        """Whether the run is over, well or not."""
        return self.status in AIRunStatus.ENDED

    @property
    def succeeded(self) -> bool:
        """Whether the run ended as ``done``: a ``partial`` one did not."""
        return self.status == AIRunStatus.DONE
