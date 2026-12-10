# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Annotate, approve and give feedback on classifications (the new API only)."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping

from trapper_client import err
from trapper_client._pk import as_pk, takes_pk
from trapper_client.api_client_base import with_pk
from trapper_client.components.base import is_ninja
from trapper_client.schemas import (
    AIClassification,
    BulkAnnotationResult,
    BulkDeleteResult,
    Classification,
    ClassificationPredictions,
    ClassificationProject,
    ClassificationRef,
    Observation,
    User,
    UserClassification,
)

Observations = Iterable[Observation | Mapping[str, Any]]

_CLASSIFICATION = "api/v2/classifications/{pk}/"
_PROJECT = "api/v2/classification-projects/{pk}/"


def require_new_api(client: Any, method: str) -> None:
    """Refuse a call Trapper v1 has no route for, before any request.

    Raises:
        UnsupportedVersionError: The server is not the new API.
    """
    if not is_ninja(client):
        raise err.UnsupportedVersionError(f"{method}() needs the new API of Trapper (v2): v1 has no route for it")


def observation_rows(observations: Observations, from_model: bool = False) -> List[Dict[str, Any]]:
    """Check the observations and write them as Trapper reads them.

    Raises:
        ValueError: One is not a valid :class:`~trapper_client.schemas.Observation`, or a person's annotation has the
            confidences of a model.

    Returns:
        The rows of the ``dynamic`` list.
    """
    models = [o if isinstance(o, Observation) else Observation.model_validate(dict(o)) for o in observations]
    if not from_model and any(o.confidence is not None or o.attr_confidence is not None for o in models):
        raise ValueError("confidence and attr_confidence are only for ai_classifications.annotate()")
    return [o.to_row() for o in models]


def annotation_body(
    observations: Observations | None,
    is_setup: bool | None,
    is_gold_standard: bool | None,
    static_attributes: Mapping[str, Any] | None,
    approve_ai: bool = False,
) -> Dict[str, Any]:
    """The body of an annotation, with only what was given.

    Raises:
        ValueError: There is nothing to save, or ``approve_ai`` comes with observations, which Trapper would ignore.

    Returns:
        The JSON body.
    """
    body: Dict[str, Any] = {}
    if observations is not None:
        if approve_ai:
            raise ValueError("approve_ai confirms the AI result: do not send observations with it")
        body["dynamic"] = observation_rows(observations)
    static = dict(static_attributes or {})
    if is_setup is not None:
        static["is_setup"] = is_setup
    if is_gold_standard is not None:
        static["is_gold_standard"] = is_gold_standard
    if static:
        body["static"] = static
    if approve_ai:
        body["approve_ai"] = True
    if not body:
        raise ValueError("Nothing to save: give observations, a static value or approve_ai=True")
    return body


def _pks(values: Iterable[int | Classification]) -> List[int]:
    pks = [as_pk(value, Classification, "classification_pks") for value in values]
    if not pks or None in pks:
        raise ValueError("classification_pks needs at least one classification, and no None")
    return pks


def warn_values(answer: Any) -> None:
    """Pass on the ``warnings`` of a saved annotation."""
    flagged = answer.get("warnings") if isinstance(answer, dict) else None
    if flagged:
        listed = ", ".join(f"{w['field']}: {w['message']}" for w in flagged[:10]) + (", ..." if len(flagged) > 10 else "")
        warnings.warn(f"Trapper saved it, but flags {listed}", err.AnnotationValueWarning,
                      stacklevel=err.user_stacklevel())


def _warn_skipped(action: str, skipped: list) -> None:
    if skipped:
        listed = ", ".join(f"{s.id} ({s.reason})" for s in skipped[:10]) + (", ..." if len(skipped) > 10 else "")
        warnings.warn(f"Trapper skipped {len(skipped)} resources when {action}: {listed}",
                      err.SkippedAnnotationsWarning, stacklevel=err.user_stacklevel())


class AnnotationsMixin:
    """The annotation methods of ``client.classification_results``.

    All of them are **Trapper v2 only** and need an access token. A ``classification_pk`` is the pk of a resource's
    **final** classification (``Classification``). The permissions are Trapper's; on a citizen-science project the
    account must also have accepted the GDPR terms and the terms of service.
    """

    @takes_pk(classification_pk=Classification)
    def annotate(
        self,
        classification_pk: int | Classification,
        observations: Observations | None = None,
        *,
        is_setup: bool | None = None,
        is_gold_standard: bool | None = None,
        static_attributes: Mapping[str, Any] | None = None,
        approve_ai: bool = False,
    ) -> UserClassification:
        """Create or replace **your** annotation of one resource (**Trapper v2 only**).

        The observations replace those of your earlier annotation; without them only the static values change.

        Args:
            classification_pk: The resource's final classification.
            observations: The observed objects, :class:`~trapper_client.schemas.Observation` or dicts of its fields.
            is_setup: The record is part of the camera setup.
            is_gold_standard: The classification is reviewed as fully correct (experts only).
            static_attributes: The classificator's custom static attributes.
            approve_ai: Confirm the AI result instead of sending observations.

        Returns:
            Your annotation as Trapper saved it.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: Nothing to save, an observation is not valid, or ``approve_ai`` with observations.
            APIError: Trapper refuses it (the resource is approved, you may not annotate it...).
        """
        require_new_api(self.client, "annotate")
        body = annotation_body(observations, is_setup, is_gold_standard, static_attributes, approve_ai)
        response = self.client.post(_CLASSIFICATION.format(pk=classification_pk) + "annotation/", body=body)
        answer = response.json()
        warn_values(answer)
        return self._to_model(with_pk(answer), True, UserClassification)

    @takes_pk(project_pk=ClassificationProject)
    def annotate_many(
        self,
        project_pk: int | ClassificationProject,
        classification_pks: Iterable[int | Classification],
        observation: Observation | Mapping[str, Any] | None = None,
        *,
        is_setup: bool | None = None,
        is_gold_standard: bool | None = None,
        approve_ai: bool = False,
    ) -> BulkAnnotationResult:
        """Apply one annotation to a set of resources of a project (**Trapper v2 only**).

        The values of ``observation`` are written onto every object each resource already has.

        **Trapper answers with success even when it leaves resources alone**: they are in ``skipped``, and a
        :class:`~trapper_client.err.SkippedAnnotationsWarning` is emitted.

        Returns:
            The result, with the skipped resources.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: No classifications, nothing to save, or ``approve_ai`` with an observation.
            APIError: Trapper refuses it (none of the resources can be annotated...).
        """
        require_new_api(self.client, "annotate_many")
        rows = None if observation is None else [observation]
        body = {"classifications": _pks(classification_pks),
                **annotation_body(rows, is_setup, is_gold_standard, None, approve_ai)}
        response = self.client.post(_PROJECT.format(pk=project_pk) + "annotations/", body=body)
        answer = response.json()
        warn_values(answer)
        result = BulkAnnotationResult.model_validate(answer)
        _warn_skipped("annotating", result.skipped)
        return result

    @takes_pk(project_pk=ClassificationProject)
    def delete_annotations(
        self, project_pk: int | ClassificationProject, classification_pks: Iterable[int | Classification]
    ) -> BulkDeleteResult:
        """Delete **your** feedback, or else your annotation, of a set of resources (**Trapper v2 only**).

        Returns:
            The deleted and the skipped resources (a :class:`~trapper_client.err.SkippedAnnotationsWarning` is
            emitted for these).

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: No classifications.
            APIError: Trapper refuses it (every resource is approved...).
        """
        require_new_api(self.client, "delete_annotations")
        body = {"classifications": _pks(classification_pks)}
        response = self.client.delete(_PROJECT.format(pk=project_pk) + "annotations/", body=body)
        result = BulkDeleteResult.model_validate(response.json())
        _warn_skipped("deleting annotations", result.skipped)
        return result

    @takes_pk(classification_pk=Classification, user_pk=User)
    def delete_user_annotation(self, classification_pk: int | Classification, user_pk: int | User) -> None:
        """Delete the annotation one user made of a resource (**Trapper v2 only**; project owner and admins).

        If the approved result rests on it, the resource loses its approval.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            APIError: Trapper refuses it, or the user has no annotation there.
        """
        require_new_api(self.client, "delete_user_annotation")
        self.client.delete(_CLASSIFICATION.format(pk=classification_pk) + f"users/{user_pk}/annotation/")

    @takes_pk(classification_pk=Classification, user_pk=User)
    def approve(self, classification_pk: int | Classification, user_pk: int | User) -> None:
        """Make one user's annotation (their feedback, if any) the resource's result (**Trapper v2 only**).

        Only the project owner, its admins and superusers may. Trapper has no way to approve several at once.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            APIError: Trapper refuses it, or the user has neither feedback nor an annotation there.
        """
        require_new_api(self.client, "approve")
        self.client.post(_CLASSIFICATION.format(pk=classification_pk) + "approve/", body={"user": user_pk})

    @takes_pk(classification_pk=Classification)
    def give_feedback(
        self,
        classification_pk: int | Classification,
        observations: Observations | None = None,
        *,
        is_setup: bool | None = None,
        is_gold_standard: bool | None = None,
        static_attributes: Mapping[str, Any] | None = None,
    ) -> UserClassification:
        """Give your feedback on a resource whose classification is **approved** (**Trapper v2 only**).

        It is kept apart from your annotation and replaces your earlier feedback; the arguments are those of
        :meth:`annotate`.

        Returns:
            Your feedback as Trapper saved it.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: Nothing to save, or an observation is not valid.
            APIError: Trapper refuses it (the resource is not approved...).
        """
        require_new_api(self.client, "give_feedback")
        body = annotation_body(observations, is_setup, is_gold_standard, static_attributes)
        response = self.client.post(_CLASSIFICATION.format(pk=classification_pk) + "feedback/", body=body)
        answer = response.json()
        warn_values(answer)
        return self._to_model(with_pk(answer), True, UserClassification)

    @takes_pk(project_pk=ClassificationProject)
    def give_feedback_many(
        self,
        project_pk: int | ClassificationProject,
        classification_pks: Iterable[int | Classification],
        observation: Observation | Mapping[str, Any] | None = None,
        *,
        is_setup: bool | None = None,
        is_gold_standard: bool | None = None,
    ) -> None:
        """Give the same feedback on a set of **approved** resources (**Trapper v2 only**).

        Trapper refuses the whole set if one of them is not approved.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: No classifications, nothing to save, or the observation is not valid.
            APIError: Trapper refuses it.
        """
        require_new_api(self.client, "give_feedback_many")
        rows = None if observation is None else [observation]
        body = {"classifications": _pks(classification_pks),
                **annotation_body(rows, is_setup, is_gold_standard, None)}
        response = self.client.post(_PROJECT.format(pk=project_pk) + "feedback/", body=body)
        warn_values(response.json() if response.content else None)

    def predictions(self, classification_pk: int | UserClassification | AIClassification | ClassificationRef) -> ClassificationPredictions:
        """Who made each observation of a classification, and the models' predictions (**Trapper v2 only**).

        ``classification_pk`` is the pk of an **AI, user or feedback** classification, not of a final one: for a
        resource's result use ``ai_classifications`` or ``source_classification`` of the final record. The
        candidates of each prediction come filled.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            err.NotFoundError: There is no such classification, it is a final one, or you may not see it.
        """
        require_new_api(self.client, "predictions")
        pk = as_pk(classification_pk, (UserClassification, AIClassification, ClassificationRef), "classification_pk")
        response = self.client.get_one(_CLASSIFICATION.format(pk=pk) + "predictions/")
        return ClassificationPredictions.model_validate(with_pk(response))

    def download_frames(self, record: Classification | UserClassification | AIClassification, file: str | Path) -> Path:
        """Save the frames file of a classification: every box of every object (**Trapper v2 only**).

        It is zstd-compressed MessagePack, saved as it comes. A final classification gives its source's. It is
        read with the credentials of the client (no web session).

        Args:
            record: A final, user or AI classification as the SDK returned it (its ``frames_url`` is used).
            file: Where to save it.

        Returns:
            The ``Path`` of the saved file.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: The record has no frames (``frames_url`` is ``None``: neither a file nor a box).
            err.NotFoundError: A video whose frames file is missing.
            APIError: Trapper refuses it.
        """
        require_new_api(self.client, "download_frames")
        if not record.frames_url:
            raise ValueError(f"classification {record.pk} has no frames (frames_url is None)")
        response = self.client.make_request(record.frames_url.lstrip("/"), method="GET")
        target = Path(file)
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        part.write_bytes(response.content)
        part.replace(target)
        return target

    @takes_pk(classification_pk=Classification)
    def mark_favorite(self, classification_pk: int | Classification, is_favorite: bool = True) -> None:
        """Add a resource to your favourites, or remove it (**Trapper v2 only**).

        Not a toggle: ``is_favorite`` says what you want, so repeating the call is harmless, and removing a resource
        that is not a favourite is not an error.

        Args:
            classification_pk: The resource's final classification.
            is_favorite: ``True`` adds it to your favourites, ``False`` removes it.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: ``is_favorite`` is not a ``bool``.
            APIError: Trapper refuses it (you may not annotate that resource...).
        """
        require_new_api(self.client, "mark_favorite")
        if not isinstance(is_favorite, bool):
            raise ValueError(f"is_favorite must be True or False, not {is_favorite!r}")
        self.client.post(_CLASSIFICATION.format(pk=classification_pk) + "mark-as-favorite/", body={"is_favorite": is_favorite})

    @takes_pk(classification_pk=Classification)
    def request_new_species(self, classification_pk: int | Classification, species: str, comment: str) -> None:
        """Ask the admins of the resource's project to add a species its classificator lacks (**Trapper v2 only**).

        Every Admin of the project gets an in-app message and an e-mail with the species, your comment and a link
        to the resource. Trapper limits it for every caller (by default 10 an hour per user and 30 an hour per IP):
        over the limit it answers ``429`` before anything else, even for a resource that does not exist.

        Args:
            classification_pk: The resource's final classification.
            species: The species to add, as free text (at most 50 characters).
            comment: Your comment for the admins (at most 500 characters).

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: ``species`` or ``comment`` is not a string, or is longer than Trapper accepts.
            err.TooManyRequestsError: Over the rate limit.
            APIError: Trapper refuses it.
        """
        require_new_api(self.client, "request_new_species")
        for name, value, limit in (("species", species, 50), ("comment", comment, 500)):
            if not isinstance(value, str):
                raise ValueError(f"{name} must be text, not {value!r}")
            if len(value) > limit:
                raise ValueError(f"{name} is {len(value)} characters long: Trapper accepts at most {limit}")
        self.client.post(_CLASSIFICATION.format(pk=classification_pk) + "request-new-species/",
                         body={"species": species, "comment": comment})

    @takes_pk(classification_pk=Classification)
    def set_group_annotations(self, classification_pk: int | Classification, observations: Observations) -> int:
        """Replace your group-level annotations of a resource: counts not tied to one object (**Trapper v2 only**).

        An empty list clears them. Trapper refuses them (``400``) unless the classificator enables group-level annotations, an empty list too.

        Returns:
            The number of rows written.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: An observation is not valid.
            APIError: Trapper refuses it.
        """
        require_new_api(self.client, "set_group_annotations")
        body = {"dynamic": observation_rows(observations)}
        response = self.client.put(_CLASSIFICATION.format(pk=classification_pk) + "group-annotations/", body=body)
        answer = response.json()
        warn_values(answer)
        return answer["created"]
