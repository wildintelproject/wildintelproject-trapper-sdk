# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Schemas for User classification Trapper endpoints."""
from datetime import datetime

from .base import EmbeddedResource, NullListsAreEmpty, read_datetime, renamed_keys
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .provenance import ClassificationRef, Prediction
from .species import Species
from trapper_client._deprecated import deprecated_getattr


class ResourceUser(EmbeddedResource):
    """Resource entry embedded inside a User classification record."""


def _confidence(value: Any) -> Optional[str]:
    """A confidence as a fraction, with two decimals at least (``"0.93"``) and the ones it has beyond them.

    v1 sends two decimals, so nothing changes there; v2 sends a percentage (``49.6``) that must not be rounded to
    ``"0.50"``, or a threshold of 0.5 would keep a box that is below it.
    """
    if value is None or value == "":
        return None
    try:
        text = f"{float(value):.12f}".rstrip("0")
    except (TypeError, ValueError):
        return str(value)
    return text + "0" * (2 - len(text.split(".")[1])) if "." in text and len(text.split(".")[1]) < 2 else text


class UserObservationAttr(BaseModel):
    """One observation of a user (or AI) classification, the same on Trapper v1 and v2.

    v1 sends each attribute as text (``"species": "Red deer (Cervus elaphus)"``) and the confidence as
    ``classification_confidence: "0.93"``. v2 wraps each one as ``{"value": ...}`` and puts the confidence, as a
    percentage, next to the value it belongs to (``{"value": "animal", "confidence": 93.0}``). Both are read into
    the v1 form: text values, and the confidence as a fraction (0-1, the scale of the ``confidence`` filter).
    A missing species, which Trapper writes as the text ``"None"``, is ``None``.
    """

    observation_type: str
    species: Optional[str] = None
    count: Optional[str] = None
    classification_confidence: Optional[str] = None
    #: New API only: the species as an object (``species`` is then its latin name) and the other attributes as
    #: they are stored (``count`` stays the text of the number, as on v1 and v2).
    species_ref: Optional[Species] = None
    count_new: Optional[int] = None
    sex: Optional[str] = None
    age: Optional[str] = None
    behaviour: Optional[str] = None
    individual_id: Optional[str] = None
    bbox: Optional[List[float]] = None
    confidence: Optional[float] = None
    pk: Optional[int] = None
    attrs: Dict[str, Any] = Field(default_factory=dict)  # the classificator's custom attributes
    attr_confidence: Optional[Dict[str, Any]] = None  # new API: the confidence of the model in each custom attribute
    #: New API: how the observation is counted (``"group"``, ...), the first frame of a video it is in, and the distance.
    observation_level: Optional[str] = None
    first_frame_index: Optional[int] = None
    distance: Optional[float] = None
    #: New API only: where the observation comes from (see :class:`~trapper_client.schemas.Prediction`).
    derived_from: Optional[int] = None
    ai_run: Optional[str] = None
    ai_provider: Optional[int] = None
    ai_provider_name: Optional[str] = None
    predictions: List[Prediction] = Field(default_factory=list)

    @field_validator("observation_level", "first_frame_index", "distance", "attr_confidence", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return None if v == "" else v

    @model_validator(mode="before")
    @classmethod
    def _read_trapper_attrs(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        species = data.get("species")
        if isinstance(species, dict) and "latin_name" in species:  # the new API: an object, not text
            data["species_ref"] = species
            data["species"] = species.get("latin_name")
        if data.get("confidence") is not None and data.get("classification_confidence") in (None, ""):
            data["classification_confidence"] = data["confidence"]
        confidence = None
        for name in ("species", "observation_type"):
            value = data.get(name)
            if not isinstance(value, dict) or confidence is not None:
                continue
            if name == "species" and value.get("value") in (None, "", "None"):
                continue  # the confidence of no species says nothing about the row
            try:
                confidence = float(value.get("confidence")) / 100  # v2: a percentage
            except (TypeError, ValueError):
                pass
        for name, value in data.items():
            # ``attrs`` and ``attr_confidence`` are keyed by the name of a custom attribute, which may be "value"
            if name not in ("attrs", "attr_confidence") and isinstance(value, dict) and "value" in value:
                data[name] = value["value"]
        if isinstance(data.get("count"), int) and not isinstance(data.get("count"), bool):
            data["count"] = str(data["count"])
        if data.get("classification_confidence") in (None, "") and confidence is not None:
            data["classification_confidence"] = confidence
        if "classification_confidence" in data:
            data["classification_confidence"] = _confidence(data["classification_confidence"])
        if data.get("species") in ("None", ""):
            data["species"] = None
        return data


class UserClassification(NullListsAreEmpty):
    """Schema for ``/media_classification/api/user-classifications`` items.

    Fields that only one Trapper version sends are optional: ``owner_profile`` (``null`` on v2),
    ``classification`` and ``created_at`` (v1 only), ``is_setup``, ``is_feedback``, ``bboxes`` and
    ``classification_project`` (v2 only).
    """

    ninja_names = renamed_keys({'is_approved_result': 'approved', 'has_bboxes': 'bboxes'})

    @field_validator("updated_at", "created_at", mode="before")
    @classmethod
    def _dates_as_datetimes(cls, v):
        return read_datetime(v)

    pk: int
    owner: int | str
    owner_name: Optional[str] = None  # new API only: ``owner`` is the pk there
    owner_profile: Optional[str] = None
    classification: Optional[int] = None
    final_classification: Optional[int] = None  # new API only
    resource: ResourceUser

    collection: Optional[int] = None
    updated_at: datetime | str | None = None
    created_at: datetime | str | None = None
    approved: Optional[bool] = None
    is_setup: Optional[bool] = None
    is_feedback: Optional[bool] = None
    bboxes: Optional[bool] = None
    classification_project: Optional[str] = None
    project: Optional[int] = None  # new API only: the pk, with ``project_name``
    project_name: Optional[str] = None
    project_collection: Optional[int] = None

    static_attrs: Dict[str, Any] = Field(default_factory=dict)
    dynamic_attrs: List[UserObservationAttr] = Field(default_factory=list)

    detail_data: Optional[str] = None
    delete_data: Optional[str] = None
    ai_provider: int | str | None = None
    # new API only
    source_classification: Optional[ClassificationRef] = None
    confirms_source: Optional[bool] = None  # confirmed as it is: ``dynamic_attrs`` is empty, see the source's
    frames_url: Optional[str] = None


__getattr__ = deprecated_getattr(__name__)
