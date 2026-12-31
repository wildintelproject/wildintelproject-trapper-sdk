# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the AI classifications of Trapper."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping

from trapper_client import err
from trapper_client.api_client_base import with_pk
from trapper_client.components._annotations import (
    Observations, check_species_of, observation_rows, project_of, require_new_api, warn_values,
)
from trapper_client.components._classification_filters import NINJA_REMOVED_FILTERS, RequireProjectMixin, camtrapdp_param
from trapper_client.components.base import TrapperComponent, csv_row, is_ninja, versioned
from trapper_client.components.user_classifications import _LIST_COMMON
from trapper_client.schemas import AIClassification, AIClassificationRecordExport, AIProvider, Classification
from trapper_client._pk import takes_pk
from trapper_client.schemas import ClassificationProject


#: The filters each Trapper version applies to the AI list and to the AI results table (``AIClassificationFilter``).
AI_CLASSIFICATION_FILTERS = {
    "v1": _LIST_COMMON | {"confidence", "ai_provider", "camtrapdp"},
}


class AIClassificationsComponent(RequireProjectMixin, TrapperComponent[AIClassification]):
    """The classifications an AI model made (``client.ai_classifications``), before one is approved as the final one.

    - ``GET /media_classification/api/ai-classifications`` (and ``/{pk}``): the **list**, one row per AI
      classification the user can see. Trapper v2 does not send ``owner``, ``classification`` or ``created_at``.
    - ``GET /media_classification/api/ai-classifications/results/{project_id}/``: the **AI results table** of a
      project, one row per observation, with the columns of the results table of ``client.classification_results``
      (``export``). ``camtrapdp=False`` gives Trapper's format (with ``_id`` and ``bboxes``).

    The confidence of an observation (``classification_confidence``) is a fraction (``"0.93"``) on both versions,
    the scale of the confidence filters.

    **Filters** of the list and the table (Trapper ignores any other without an error; the SDK emits an
    ``UnknownFilterWarning``):

    | Parameter | Type | Version | Description |
    |---|---|---|---|
    | project | PK | both | Classification project. **Needed for deployment and collection** (``ValueError`` without it) |
    | deployment | list of PKs | both | Deployment PKs of the project |
    | collection | list of PKs | both | PK of the **link** between the project and the collection |
    | ai_provider | list of PKs | both | AI provider (model) PKs |
    | confidence | number 0-1 | v1, v2 | Some observation has at least this confidence |
    | detection_confidence_min / max | number 0-1 | new API | Score of an object the AI detected (not blanks) |
    | species_confidence_min / max | number 0-1 | new API | Score of the species verdict |
    | species_exact | boolean | new API | ``species`` without the taxa below it |
    | species_unresolved | boolean | new API | Animals not identified to species |
    | approved | boolean | both | It became the final classification. **v2: the table answers 500** (warning) |
    | bboxes | boolean | both | Has bounding boxes |
    | ftype | choice | both | Resource type (I, V, ...) |
    | species | list of PKs | both | Species PKs |
    | observation_type | choice | both | Observation type |
    | search | text | both | Species (Latin or English name), resource name or attribute (list only) |
    | owner, user, feedback | | v2 | As in the user list (new API: ``user`` is sent as ``owners``) |
    | locations_map, rdate_from/rdate_to, rtime_from/rtime_to | | v2 | Location, date and time of the resource |
    | sex, age, classified, classified_ai | | v2 | As in the user list |

    On the new API, ``with_candidates=True`` (list and ``find``) fills each prediction's ``candidates``, and ``ai_run``
    filters the list by run (see ``client.ai_runs``).

    v1 also applies one filter per custom attribute of the project's classificator, when ``project`` is given.

    **Extra parameter of the table:** ``camtrapdp`` (default ``True``): ``True`` = Camtrap DP rows, ``False`` =
    Trapper's format.
    """

    endpoint = versioned("/media_classification/api/ai-classifications", ninja="api/v2/ai-classifications/")
    export_endpoint = "/media_classification/api/ai-classifications/results/{project_id}/"
    schema = AIClassification
    supports_find_many = True
    #: Not ordered on the old routes (v1): pages repeat and skip rows (issue #136).
    unstable_order = True
    export_schema = AIClassificationRecordExport
    known_filters = AI_CLASSIFICATION_FILTERS
    ninja_broken_filters = NINJA_REMOVED_FILTERS
    #: The new API names ``user`` after the rows' ``owner``.
    _NINJA_RENAMES = {**TrapperComponent._NINJA_RENAMES, "user": ("owners", False)}
    unknown_filter_hint = "; or the name of an attribute of the project's classificator (v1, with project)"
    project_hint = "or use export(<project pk>) (the project is in its URL)"

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """``camtrapdp=True`` as Trapper reads it (``"True"``)."""
        return camtrapdp_param(query)

    def _is_empty_result(self, exc: Exception) -> bool:
        """The results table answers ``400 "Empty queryset ..."`` when no row matches (or with no permission)."""
        return isinstance(exc, err.BadRequestError) and "Empty queryset" in str(exc)

    #: On the new API the AI results are a CSV file, read in one request.
    _NINJA_RESULTS = "api/v2/ai-classifications/export/observations/"

    def _export_ninja(self, project_id, query, file, validate, raw, kwargs):
        """The AI results table on the new API: ``camtrapdp=False`` is its ``format=trapper``, and ``approved`` works there."""
        q = self._merge_query(query, kwargs)
        if "camtrapdp" in q:
            q["format"] = "camtrapdp" if str(q.pop("camtrapdp")).lower() == "true" else "trapper"
        q = {"file_type": "csv", **{k: v for k, v in q.items() if k not in ("page", "page_size")}, "project": project_id}
        if raw or not validate:
            if file is None and raw:
                raise ValueError("raw=True saves Trapper's CSV as it comes: give a file")
            return self.client.export_all(self._NINJA_RESULTS, query=q, file=file)
        items = [self._to_model(row, validate=True, schema=self.export_schema) for row in self._csv_rows(self._NINJA_RESULTS, q)]
        if file is None:
            return items
        output_path = self.client._select_file(file)
        self.client._write_csv([csv_row(item) for item in items], output_path)
        return output_path

    @takes_pk(classification_project_id=ClassificationProject)
    def export(
            self,
            classification_project_id: int | ClassificationProject,
            query: Dict[str, Any] | None = None,
            file: str | Path | None = None,
            validate: bool = True,
            raw: bool = False,
            **kwargs: Any,
    ) -> Path | list[AIClassificationRecordExport]:
        """Export the AI results table of a project (one row per observation) to a list or a CSV.

        The rows are read like the results table of ``client.classification_results``: Camtrap DP rows by default,
        Trapper rows (with ``_id``) with ``camtrapdp=False``. A project with no AI classifications (or none that
        match the filters) gives no rows: ``[]``, or an empty file.

        Args:
            classification_project_id: Classification project primary key.
            query: Base query parameters (filters, ``camtrapdp``).
            file: Output CSV path. If ``None``, returns a list of rows.
            validate: Whether to parse the rows. ``False`` saves Trapper's CSV as it comes, like ``raw``.
            raw: Save the CSV exactly as Trapper sends it. Needs ``file``.
            **kwargs: Extra query params merged into ``query``.

        Returns:
            ``Path`` when ``file`` is provided, otherwise a list of
            ``AIClassificationRecordExportCamTrap`` / ``AIClassificationRecordExportTrapper``.
        """
        if is_ninja(self.client):
            return self._export_ninja(classification_project_id, query, file, validate, raw, kwargs)
        endpoint = self.export_endpoint.format(project_id=classification_project_id)
        if not validate and not raw:
            # validate=False has always saved Trapper's CSV (to a default file when none was given): kept.
            q = self._merge_query(query, kwargs)
            try:
                return self.client.export_all(endpoint, query=q, file=file)
            except Exception as exc:
                if not self._is_empty_result(exc):
                    raise
                output_path = self.client._select_file(file)
                output_path.write_text("")
                return output_path
        return super().export(
            query=query, file=file, validate=validate, raw=raw, overwrite_endpoint=endpoint, **kwargs,
        )

    @takes_pk(classification_id=Classification, ai_provider_id=AIProvider)
    def annotate(
        self,
        classification_id: int | Classification,
        ai_provider_id: int | AIProvider,
        observations: Observations,
        *,
        is_setup: bool | None = None,
        static_attributes: Mapping[str, Any] | None = None,
        overwrite: bool = False,
        check_species: bool = False,
    ) -> AIClassification:
        """Record the annotation a model made of one resource (**Trapper v2 only**).

        The resource's result is neither linked to it nor approved. The AI observations export gives the
        ``attr_confidence`` of the species as ``classificationProbability``, when it is sent.

        Args:
            classification_id: The resource's final classification.
            ai_provider_id: The registered model it is credited to (``ai_provider`` of the AI classifications).
            observations: The observed objects; their ``confidence`` and ``attr_confidence`` go from 0 to 1.
            is_setup: The record is part of the camera setup.
            static_attributes: The classificator's custom static attributes.
            overwrite: Write although the resource has a result of this model already.
            check_species: Refuse, before saving, a species that the project's classificator does not list (see
                :func:`~trapper_client.components._annotations.check_species_of`).

        Returns:
            The AI classification as Trapper saved it.

        Raises:
            UnsupportedVersionError: On Trapper v1.
            ValueError: An observation is not valid, or (with ``check_species``) a species the classificator does not list.
            ConflictError: There is a result of this model already and ``overwrite`` is false.
            APIError: Trapper refuses it.
        """
        require_new_api(self.client, "annotate")
        body: Dict[str, Any] = {"ai_provider": ai_provider_id,
                                "dynamic": observation_rows(observations, from_model=True)}
        if check_species:
            check_species_of(self.client, project_of(self.client, classification_id), body["dynamic"])
        static = dict(static_attributes or {})
        if is_setup is not None:
            static["is_setup"] = is_setup
        if static:
            body["static"] = static
        if overwrite:
            body["overwrite"] = True
        response = self.client.post(f"api/v2/classifications/{classification_id}/ai-annotations/", body=body)
        answer = response.json()
        warn_values(answer)
        return self._to_model(with_pk(answer), True)
