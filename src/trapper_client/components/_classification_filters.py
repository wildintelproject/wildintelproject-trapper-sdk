# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""The filters of the classification list, the results table and the media table (``ClassificationFilter``)."""
from __future__ import annotations

from typing import Any, Dict

from trapper_client import err
from trapper_client.api_query import APIQuery
from trapper_client.schemas import PaginatedResult

#: Filters that both Trapper versions apply (checked on v1 and v2, and on the three endpoints).
_COMMON = frozenset({
    "project", "owner", "deployment", "collection", "locations_map",
    "rdate_from", "rdate_to", "rtime_from", "rtime_to", "ftype",
    "classified", "classified_ai", "bboxes", "species", "observation_type", "sex", "age",
    # fields of the model: Trapper makes a filter of each
    "pk", "resource", "sequence", "date_recorded", "is_setup", "has_bboxes",
})

CLASSIFICATION_FILTERS = {
    # v1 calls "approved" ``status``; the new API (v2) is not checked here: it answers 400 to what it does not know
    "v1": _COMMON | {"status", "status_ai", "has_initial_data"},
}


#: What the new API stopped taking in the classification lists (it answers 400).
NINJA_REMOVED_FILTERS = {
    name: "answers 400: give detection_confidence_min/max or species_confidence_min/max instead"
    for name in ("confidence", "avg_confidence_min", "avg_confidence_max")
}


def true_false(name: str, value: Any) -> str:
    """A boolean parameter as Trapper reads it: it compares it with the text ``"True"``.

    A Python ``True`` goes over HTTP as ``true``, which Trapper took as false. A boolean, or the text
    ``true``/``false`` in any case, is accepted; anything else is a ``ValueError`` before the request.

    Returns:
        ``"True"`` or ``"False"``, the only texts Trapper reads.

    Raises:
        ValueError: ``value`` is not a boolean or ``"true"``/``"false"``.
    """
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return "True" if value.strip().lower() == "true" else "False"
    raise ValueError(f"{name} must be True or False, not {value!r}")


def check_page(page: int, page_size: int) -> None:
    """Pages of a table the SDK cuts itself start at 1 and have at least one row.

    Raises:
        ValueError: ``page`` or ``page_size`` is under 1.
    """
    if page < 1 or page_size < 1:
        raise ValueError(f"page and page_size must be 1 or more, not {page} and {page_size}")


def camtrapdp_param(query: Dict[str, Any]) -> Dict[str, Any]:
    """``camtrapdp`` of the results tables as Trapper reads it (``camtrapdp=True`` used to give Trapper's format).

    Returns:
        The query, with ``camtrapdp`` as the text ``"True"`` or ``"False"``. ``query`` itself is not modified.
    """
    if "camtrapdp" in query:
        query = dict(query)
        query["camtrapdp"] = true_false("camtrapdp", query["camtrapdp"])
    return query


class ClassificationFiltersMixin:
    """``known_filters`` and a portable ``approved`` for the components that use ``ClassificationFilter``.

    ``extra`` parameters of an endpoint (``camtrapdp``, ``private_human``, ...) are added by each component.
    """

    ninja_broken_filters = NINJA_REMOVED_FILTERS

    #: Parameters of the endpoint that are not filters.
    extra_params: frozenset = frozenset()

    #: The filters also depend on the project: Trapper adds one for each custom attribute of its classificator.
    unknown_filter_hint = "; or the name of an attribute of the project's classificator"

    @classmethod
    def _filters_for(cls, extra: frozenset) -> Dict[str, frozenset]:
        return {version: names | extra for version, names in CLASSIFICATION_FILTERS.items()}

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """``approved`` on Trapper v1, where the same filter is called ``status`` (v1 ignores ``approved``)."""
        query = camtrapdp_param(query)
        if "approved" in query and self.client.server_version == "v1":
            query = dict(query)
            query.setdefault("status", query.pop("approved"))
        return query

    def _is_empty_result(self, exc: Exception) -> bool:
        """The results table and the media table answer ``400 "Empty queryset ..."`` when no row matches.

        The same ``400`` is the answer to a missing permission, so the two cannot be told apart.
        """
        return isinstance(exc, err.BadRequestError) and "Empty queryset" in str(exc)


class RequireProjectMixin:
    """``deployment`` and ``collection`` of a classification list need ``project``.

    Trapper checks them against the project's own: without ``project`` it answers ``400 "Select a valid choice.
    19 is not one of the available choices"`` (v1 answers ``404 No ClassificationProject matches`` in the user and
    AI lists), which reads as if the deployment did not exist. The SDK raises a ``ValueError`` before the request.
    A project-scoped call (``overwrite_endpoint``, with the project in the URL) needs nothing.
    """

    #: A way out added to the message (``"or use where_project_results() ..."``).
    project_hint: str = ""

    def _require_project(self, query: Dict[str, Any] | None, kwargs: Dict[str, Any]) -> None:
        if kwargs.get("overwrite_endpoint") or getattr(self.client, "api_flavor", None) == "ninja":
            return  # the lists of the new API take them without project
        given = {**(query or {}), **kwargs}
        needing = [name for name in ("deployment", "collection") if name in given]
        if needing and given.get("project") in (None, ""):
            hint = f", {self.project_hint}" if self.project_hint else ""
            raise ValueError(
                f"{' and '.join(needing)} of {self.endpoint} need project=<pk>: Trapper checks them against the "
                f"project's own and otherwise answers an error that reads as if they did not exist. "
                f"Add project{hint}."
            )

    def get(self, query: Dict[str, Any] | None = None, *args: Any, **kwargs: Any) -> PaginatedResult:
        """One page of the list; see :meth:`TrapperComponent.get`. ``deployment`` and ``collection`` need ``project``."""
        self._require_project(query, kwargs)
        return super().get(query, *args, **kwargs)

    def where(self, query: Dict[str, Any] | None = None, *args: Any, **kwargs: Any) -> APIQuery:
        """Lazy iteration; see :meth:`TrapperComponent.where`. ``deployment`` and ``collection`` need ``project``."""
        self._require_project(query, kwargs)
        return super().where(query, *args, **kwargs)

    def get_all(self, query: Dict[str, Any] | None = None, *args: Any, **kwargs: Any) -> PaginatedResult:
        """Every page; see :meth:`TrapperComponent.get_all`. ``deployment`` and ``collection`` need ``project``."""
        self._require_project(query, kwargs)
        return super().get_all(query, *args, **kwargs)

    def export(self, query: Dict[str, Any] | None = None, *args: Any, **kwargs: Any) -> Any:
        """The export; see :meth:`TrapperComponent.export`. ``deployment`` and ``collection`` need ``project``."""
        self._require_project(query, kwargs)
        return super().export(query, *args, **kwargs)
