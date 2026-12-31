# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /research/api/projects resource."""

from __future__ import annotations

from typing import Any, Dict

from trapper_client.api_query import APIQuery
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client.enums import ResearchProjectStatus
from trapper_client.schemas import (
    PaginatedResult,
    ResearchProject,
    ResearchProjectCollection,
)
from trapper_client.components.research_project_collections  import (
    ResearchProjectsCollectionsComponent,
)
from trapper_client._pk import takes_pk
from trapper_client.schemas import Collection


_RP_FILTERS = frozenset({"owner", "keywords", "acronym", "search", "pk", "no-pagination"})


class ResearchProjectsComponent(TrapperComponent[ResearchProject]):
    """Component for the ``/research/api/projects`` resource.

    Available endpoints:
    - ``GET /research/api/projects``: paginated list of accessible research projects
    - ``GET /research/api/projects/{pk}``: single research project

    Related endpoints in the same API module:
    - ``GET /research/api/project/{project_id}/collections``: collections linked to a project
    - ``GET /research/api/project/{project_id}/collections/{pk}``: single project-collection link

    Filters for ``/research/api/projects``:
    - ``owner`` (bool): only projects owned/managed by current user
    - ``keywords`` (repeated int): filter by keyword IDs (on the new API, by their names)
    - ``acronym`` (str): exact acronym filter
    - ``search`` (str): text search in name, acronym, abstract, owner username
    - ``no-pagination`` (any value): disables pagination in backend

    The new API (ninja) adds ``name`` (exact, case-sensitive), ``status`` (``pending``, ``approved`` or
    ``rejected``, in any case; ``True`` and ``False`` read as approved and rejected), takes names in
    ``keywords`` (exact, repeatable; ``keyword`` is the same filter), and answers ``400`` to a parameter it does not know. On Trapper
    v1 and v2 a parameter that is not in the list is ignored silently (an ``UnknownFilterWarning``
    says so).

    Example::

        # List all accessible projects
        page = client.research_projects.get(page=1, page_size=50)
        print(page.pagination, len(page.results))

        # Filter by owner and acronym
        for proj in client.research_projects.where(owner=True, acronym="WINTEL"):
            print(proj)

        # Search by text
        for proj in client.research_projects.where(search="Donana"):
            print(proj)

        # Project collections (one page)
        cols = client.research_projects.get_project_collections(project_id=7)
        print(cols.pagination, len(cols.results))

        # Project collections (lazy iterator)
        for col in client.research_projects.where_project_collections(project_id=7):
            print(col)

        # Single linked collection
        col = client.research_projects.find_project_collection(project_id=7, pk=12)
        print(col)

        # Export to CSV
        client.research_projects.export(file="/tmp/research_projects.csv")
    """

    endpoint = versioned("research/api/projects", ninja="api/v2/research-projects/")
    schema = ResearchProject
    supports_find_many = True
    known_filters = {
        "v1": _RP_FILTERS,
        "ninja": frozenset({"id", "name", "acronym", "status", "keywords", "search", "is_mine", "owners"}),
    }

    def _normalize_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Send ``status`` the way the new API reads it: ``pending``, ``approved`` or ``rejected``.

        Raises:
            ValueError: ``status`` is not one of those (or ``True``/``False``/``None``).
        """
        if is_ninja(self.client) and query.get("status") is not None:
            query = {**query, "status": ResearchProjectStatus.parse(query["status"], "status").value}
        return query

    def __init__(self, client):
        """Create the component, with the ``collections`` sub-component.

        Args:
            client: Client that makes the requests.
        """
        super().__init__(client)
        self.collections = ResearchProjectsCollectionsComponent(client)

    @takes_pk(project_id=ResearchProject)
    def get_project_collections(
        self,
        project_id: int | ResearchProject,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ResearchProjectCollection]:
        """Fetch one page of collections linked to a research project.

        Args:
            project_id: Research project primary key.
            query: Base query parameters.
            page: Page number to fetch.
            page_size: Number of items per page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Paginated result containing ``ResearchProjectCollection`` items.
        """
        return self.collections.get_project(project_id=project_id, query=query, page=page, page_size=page_size,
                                            validate=validate, **kwargs)

    @takes_pk(project_id=ResearchProject)
    def where_project_collections(
        self,
        project_id: int | ResearchProject,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        **kwargs: Any,
    ) -> APIQuery:
        """Return a lazy iterator over collections linked to a project.

        Args:
            project_id: Research project primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Lazy ``APIQuery`` iterator yielding project collections.
        """
        return self.collections.where_project(project_id=project_id, query=query, page_size=page_size,**kwargs)

    @takes_pk(project_id=ResearchProject, pk=ResearchProjectCollection)
    def find_project_collection(
        self,
        project_id: int | ResearchProject,
        pk: int | ResearchProjectCollection,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> ResearchProjectCollection | Dict[str, Any]:
        """Retrieve one project-collection link by primary key.

        Args:
            project_id: Research project primary key.
            pk: Project-collection link primary key. NOT collection pk
            query: Base query parameters.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``ResearchProjectCollection`` when ``validate=True``.
            Otherwise, raw dict-like payload.
        """
        return self.collections.find_project(project_id=project_id, pk=pk, query=query, validate=validate,**kwargs)

    @takes_pk(project_id=ResearchProject)
    def get_all_project_collections(
        self,
        project_id: int | ResearchProject,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ResearchProjectCollection]:
        """Fetch all pages of collections linked to a research project.

        Args:
            project_id: Research project primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Paginated result containing merged ``ResearchProjectCollection`` items.
        """
        return self.collections.get_all_project(project_id=project_id, query=query, page_size=page_size,
                                                validate=validate,**kwargs)

    @takes_pk(project_id=ResearchProject, collection_id=Collection)
    def find_collection_in_project(
            self,
            project_id: int | ResearchProject,
            collection_id: int | Collection,
            **kwargs: Any,
    ) -> int | None:
        """Check whether a collection is linked to a research project.

        Iterates the project-collection links lazily and returns the pk of the
        link record if found, or ``None`` if the collection is not linked to
        the project.

        Args:
            project_id: Research project primary key.
            collection_id: Collection primary key to search for.
            **kwargs: Extra query parameters passed to the underlying request.

        Returns:
            The pk of the project-collection link if found, otherwise ``None``.

        Example::

            link_id = client.research_projects.find_collection_in_project(
                project_id=7,
                collection_id=42,
            )
            if link_id:
                print(f"Collection 42 is linked via pk={link_id}")
            else:
                print("Collection 42 is not in this project")
        """
        return self.collections.find_collection_in_project(
            project_id=project_id,
            collection_id=collection_id,
            **kwargs,
        )