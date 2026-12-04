# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Models of the annotation routes of the new API: what is sent, and the answers of the routes that work on a set."""

from __future__ import annotations

from typing import Any, Dict, List, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .species import Species

ObservationType = Literal["animal", "human", "vehicle", "blank", "unknown", "unclassified"]


class Observation(BaseModel):
    """One observed object, as it is sent to annotate a resource.

    A key that is not one of these fields is an error: Trapper ignores it, so a misspelt one would be lost without
    notice. The custom attributes of the project's classificator go in ``attributes``, by name.

    Trapper does **not** check that ``species`` is one of the classificator's: it accepts any species it has.
    """

    model_config = ConfigDict(extra="forbid")

    observation_type: ObservationType
    species: int | None = Field(None, description="The species' primary key; the ``Species`` itself works too.")
    count: int | None = None
    sex: str | None = None
    age: str | None = None
    behaviour: str | None = None
    count_new: int | None = None
    individual_id: str | None = None
    classification_confidence: float | None = None
    source_row_id: int | None = None
    frames: List[Dict[str, Any]] | None = None
    confidence: float | None = Field(None, ge=0, le=1, description="Only for the annotation of a model.")
    attr_confidence: Dict[str, float] | None = Field(None, description="Only for the annotation of a model.")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="The classificator's custom attributes.")

    @field_validator("species", mode="before")
    @classmethod
    def _species_pk(cls, value: Any) -> Any:
        return value.pk if isinstance(value, Species) else value

    @model_validator(mode="after")
    def _no_attribute_hides_a_field(self) -> "Observation":
        repeated = sorted(set(self.attributes) & set(type(self).model_fields))
        if repeated:
            raise ValueError(f"{repeated} are fields of Observation: do not send them in attributes")
        return self

    def to_row(self) -> Dict[str, Any]:
        """The row Trapper reads: the fields that are set, and the custom attributes next to them.

        Returns:
            The row of the ``dynamic`` list.
        """
        return {**self.model_dump(exclude_none=True, exclude={"attributes"}), **self.attributes}


class SkippedAnnotation(BaseModel):
    """A resource that a call on a set left alone, and why (``not_found`` or ``approved``)."""

    id: int
    reason: str


class BulkAnnotationResult(BaseModel):
    """The answer of annotating a set of resources."""

    skipped: List[SkippedAnnotation] = Field(default_factory=list)


class BulkDeleteResult(BaseModel):
    """The answer of deleting your annotations of a set of resources."""

    deleted: List[int] = Field(default_factory=list)
    skipped: List[SkippedAnnotation] = Field(default_factory=list)
