# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /research/api/project/{project_pk}/collections resource."""

from typing import Dict, Any, Callable

from trapper_client.api_query import APIQuery
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client.enums import CollectionStatus
from trapper_client.schemas import PaginatedResult, ResearchProjectCollection
from trapper_client._pk import takes_pk
from trapper_client.schemas import Collection, ResearchProject  # noqa: F401  (pk parameters)


_RP_COLLECTION_FILTERS = frozenset({"owner", "owners", "status", "search", "pk"})
_RP_COLLECTION_FILTERS_NINJA = frozenset({"is_mine", "owners", "status", "search", "id"})


class ResearchProjectsCollectionsComponent(TrapperComponent[ResearchProjectCollection]):
    """The collections linked to a research project (``client.research_projects.collections``).

    - ``GET /research/api/project/{project_pk}/collections`` (and ``/{pk}``): one row per link, paginated. A row's
      ``pk`` is the **link's** PK; ``collection_pk`` is the collection's. ``name``, ``owner``, ``status``,
      ``date_created`` and ``description`` are the collection's.

    The list is **empty, not a 403**, unless the research project is approved and the user is its owner or has a
    role in it (a superuser is not exempt): the owner of a project pending approval sees no collection.

    **Filters** (Trapper ignores any other without an error; the SDK emits an ``UnknownFilterWarning``):

    | Parameter | Type | Description |
    |---|---|---|
    | status | choice | The collection's status: ``Private``, ``OnDemand``, ``Public`` |
    | owner | boolean | true = collections the user owns or manages |
    | owners | list of PKs | Owners of the collections |
    | search | text | Collection name or owner's username |
    | pk | list of PKs | Links |

    ``status`` is accepted in any case. Trapper v1 takes **one** owner: more than one is a ``ValueError``.

    **Example::**

        for col in client.research_projects.collections.where_project(project_pk=7, status="Private"):
            print(col.pk, col.collection_pk, col.name)

        link_pk = client.research_projects.collections.find_collection_in_project(7, collection_pk=42)
    """

    endpoint = versioned("research/api/project/{project_pk}/collections",
                         ninja="api/v2/research-projects/{project_pk}/collections/")
    schema = ResearchProjectCollection
    known_filters = {
        "v1": _RP_COLLECTION_FILTERS,
        "ninja": _RP_COLLECTION_FILTERS_NINJA,
    }

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Send the filters the way Trapper reads each one.

        Trapper v1 keeps one value of ``pk=[1, 2]`` (``"1,2"`` works), finds nothing with ``status="private"`` and
        takes a single owner.

        Raises:
            ValueError: ``status`` is not a collection status, or more than one owner is given to Trapper v1.
        """
        query = self._normalize_lists(query, repeated={"owners"}, comma={"pk"})
        if query.get("status") is not None:
            query["status"] = CollectionStatus.parse(query["status"], "status").value
        if len(query.get("owners") or []) > 1 and not is_ninja(self.client):
            raise ValueError("Trapper v1 filters these collections by one owner: ask for each owner separately")
        return query

    @takes_pk(project_pk=ResearchProject)
    def where_project(
        self,
        project_pk: int | ResearchProject,
        query: Dict[str, Any] | None = None,
        filter_fn: Callable | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> APIQuery[ResearchProjectCollection]:
        """Lazy iterator over collections linked to a research project.

        Returns:
            A lazy query over the project's collection links.
        """
        entrypoint = self.endpoint.format(project_pk=project_pk)

        return self.where(
            query=query,
            filter_fn=filter_fn,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=entrypoint,
            **kwargs,
        )

    @takes_pk(project_pk=ResearchProject)
    def get_project(
        self,
        project_pk: int | ResearchProject,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ResearchProjectCollection]:
        """Fetch one page of collections for a research project.

        Returns:
            The requested page of collection links.
        """
        entrypoint = self.endpoint.format(project_pk=project_pk)

        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=entrypoint,
            **kwargs,
        )

    @takes_pk(project_pk=ResearchProject)
    def get_all_project(
        self,
        project_pk: int | ResearchProject,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ResearchProjectCollection]:
        """Fetch all collections for a research project.

        Returns:
            Every collection link of the project, merged into one result.
        """
        entrypoint = self.endpoint.format(project_pk=project_pk)

        return self.get_all(
            query=query,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=entrypoint,
            **kwargs,
        )

    @takes_pk(project_pk=ResearchProject, pk=ResearchProjectCollection)
    def find_project(
        self,
        project_pk: int | ResearchProject,
        pk: int | ResearchProjectCollection,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> ResearchProjectCollection:
        """Retrieve a single project-collection link by PK.

        Returns:
            The link; with ``validate=False`` the same model, built without validating the row.
        """
        entrypoint = self.endpoint.format(project_pk=project_pk)

        return self.find(
            pk=pk,
            validate=validate,
            query=query,
            overwrite_endpoint=entrypoint,
            **kwargs
        )

    @takes_pk(project_pk=ResearchProject, collection_pk=Collection)
    def find_collection_in_project(
        self,
        project_pk: int | ResearchProject,
        collection_pk: int | Collection,
        **kwargs: Any,
    ) -> int | None:
        """Check whether a collection is linked to a research project.

        Returns:
            The pk of the link, or ``None`` if the collection is not linked to the project.
        """
        for link in self.where_project(project_pk=project_pk, **kwargs):
            if link.collection_pk == collection_pk:
                return link.pk
        return None