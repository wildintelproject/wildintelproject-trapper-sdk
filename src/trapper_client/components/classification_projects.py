# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Component for the /api/cs/projects/ (classification projects) resource."""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable

from trapper_client import _web_session
from trapper_client import APIQuery, err
from trapper_client.api_query import LazyRows
from trapper_client.components._web_forms import WebFormsMixin
from trapper_client.components.base import TrapperComponent, is_ninja, versioned
from trapper_client.schemas import (
    ClassificationProject,
    ClassificationProjectCreate,
    PaginatedResult,
    ClassificationProjectCollection,
    ClassifiedResource,
)
from trapper_client._pk import as_pk, takes_pk
from trapper_client.schemas import Collection, Resource


class ClassificationProjectsComponent(WebFormsMixin, TrapperComponent[ClassificationProject]):
    """The classification projects of Trapper (``client.classification_projects``).

    - ``GET /media_classification/api/projects`` (and ``/{pk}``): the **list**, paginated and filterable.
    - ``GET /media_classification/api/project/{pk}/collections``: the collections of a classification project.
    - ``GET /media_classification/api/collection/{collection_id}/resources/``: the classified resources of one of
      those links. ``collection_id`` there is the pk of the **link** (what ``get_project_collections`` and
      ``find_project_collection`` return), not of the storage collection.

    On the new API (v2) the routes are under ``api/v2/classification-projects/``.

    **Filters**:

    | Parameter | Type | Description |
    |---|---|---|
    | owner | boolean | true = projects the user owns, manages or has any role in |
    | status | choice | Status of the project |
    | research_project | PK | Research project |
    | search | text | Name, owner's username or research project name |

    **Example::**

        for project in client.classification_projects.where(research_project=1):
            print(project.pk, project.name)

        client.classification_projects.export(file="projects.csv")
    """

    endpoint = versioned("/media_classification/api/projects", ninja="api/v2/classification-projects/")
    schema = ClassificationProject
    supports_find_many = True
    known_filters = {
        "ninja": frozenset({"status", "research_project", "search", "id", "owners"}),
    }
    endpoint_collections = versioned("/media_classification/api/project/{project_id}/collections",
                                     ninja="api/v2/classification-projects/{project_id}/collections/")

    def _collections_entrypoint(self, pk: int):
        return self.endpoint_collections.format(project_id=pk)

    @takes_pk(project_id=ClassificationProject)
    def get_project_collections(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ClassificationProjectCollection]:
        """Fetch one page of collections linked to a classification project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page: Page number to fetch.
            page_size: Number of items per page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Paginated result containing ``ClassificationProjectCollection`` items.
        """
        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._collections_entrypoint(project_id),
            overwrite_schema=ClassificationProjectCollection,
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def where_project_collections(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> APIQuery[ClassificationProjectCollection]:
        """Return a lazy iterator over collections linked to a project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Lazy ``APIQuery`` iterator yielding project collections.
        """
        return self.where(
            query=query,
            page_size=page_size,
            overwrite_endpoint=self._collections_entrypoint(project_id),
            overwrite_schema=ClassificationProjectCollection,
            validate=validate,
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject, pk=ClassificationProjectCollection)
    def find_project_collection(
        self,
        project_id: int | ClassificationProject,
        pk: int | ClassificationProjectCollection,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> ClassificationProjectCollection:
        """Retrieve one project-collection link by primary key.

        Args:
            project_id: Classification project primary key.
            pk: Project-collection link primary key. NOT collection pk
            query: Base query parameters.
            validate: Whether to validate the row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``ClassificationProjectCollection``
        """
        return self.find(
            pk=pk,
            overwrite_endpoint=self._collections_entrypoint(project_id),
            overwrite_schema=ClassificationProjectCollection,
            validate=validate,
            query=query,
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject)
    def get_all_project_collections(
        self,
        project_id: int | ClassificationProject,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ClassificationProjectCollection]:
        """Fetch all pages of collections linked to a classification project.

        Args:
            project_id: Classification project primary key.
            query: Base query parameters.
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            Paginated result containing merged ``ClassificationProjectCollection`` items.
        """
        return self.get_all(
            query=query,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._collections_entrypoint(project_id),
            overwrite_schema=ClassificationProjectCollection,
            **kwargs,
        )

    @takes_pk(project_id=ClassificationProject, collection_id=Collection)
    def find_collection_in_project(
            self,
            project_id: int | ClassificationProject,
            collection_id: int | Collection,
            **kwargs: Any,
    ) -> int | None:
        """Check whether a collection is linked to a classification project.

        Iterates the project-collection links lazily and returns the pk of the
        link record if found, or ``None`` if the collection is not linked to
        the project.

        Args:
            project_id: Classification project primary key.
            collection_id: Collection primary key to search for.
            **kwargs: Extra query parameters passed to the underlying request.

        Returns:
            The pk of the project-collection link if found, otherwise ``None``.

        Example::

            link_id = client.classification_projects.find_collection_in_project(
                project_id=7,
                collection_id=42,
            )
            if link_id:
                print(f"Collection 42 is linked via pk={link_id}")
            else:
                print("Collection 42 is not in this project")
        """
        for link in self.where_project_collections(project_id=project_id, **kwargs):
            if link.collection_pk == collection_id:
                return link.pk
        return None

    # ── write access (Trapper v1: the classic web forms) ──────────────────────

    create_endpoint = "media_classification/project/create/"
    add_collections_endpoint = "media_classification/project/collection/add/"
    remove_collection_endpoint = "media_classification/project/collection/delete/{link_id}/"
    _ROLES_PREFIX = "classification_project_roles"

    def create(
        self,
        project: ClassificationProjectCreate,
        *,
        raise_on_error: bool = True,
    ) -> ClassificationProject | None:
        """Create a classification project (**Trapper v1 only**).

        The REST API is read-only for classification projects, so this simulates the classic web
        form ``media_classification/project/create/`` with cookie/session authentication, as
        :meth:`~trapper_client.components.research_projects.ResearchProjectsComponent.create` does.
        The account that logs in becomes the owner and administrator. The project is empty: link
        its collections with :meth:`add_collections`.

        Warning:
            It depends on an unversioned HTML form, and needs ``user_name``/``user_password`` (the
            *email* on servers that log in by email): a token alone cannot authenticate it.

        Args:
            project: A :class:`~trapper_client.schemas.classifications.ClassificationProjectCreate`,
                which validates it before anything is sent. The research project must be one the
                account can edit.
            raise_on_error: Raise ``APIError`` when the server rejects the form (the default);
                with ``False`` return ``None`` instead.

        Returns:
            The created project, or ``None`` when it cannot be read back (or the server rejected
            the form and ``raise_on_error=False``). Keep it: Trapper v1 caches the project list, so a
            project just created may be missing from ``where()``/``get_all()`` for a while.

        Raises:
            TypeError: ``project`` is not a ``ClassificationProjectCreate``.
            err.UnsupportedVersionError: On Trapper v2.
            err.APIError: The server rejected the form (an unknown research project or classificator,
                no permission, ...) or redirected to its login page.

        Example::

            project = client.classification_projects.create(
                ClassificationProjectCreate(name="Doñana 2026", research_project=3, classificator=2)
            )
        """
        self._require_version("v1", feature="classification_projects.create()")
        if not isinstance(project, ClassificationProjectCreate):
            raise TypeError(
                f"create() takes a ClassificationProjectCreate, not {type(project).__name__}; "
                "build one with ClassificationProjectCreate(...) or "
                "ClassificationProjectCreate.model_validate(data)"
            )

        known = {p.pk for p in self.where(search=project.name, page_size=50) if p.name == project.name}
        data = project.to_form()
        data.update(
            self._owner_role_fields(
                self.create_endpoint, self._ROLES_PREFIX, "classification project", project.role_rows()
            )
        )
        if self._submit_create_form(self.create_endpoint, data, "Classification project", raise_on_error) is None:
            return None
        created = [
            p for p in self.where(search=project.name, page_size=50)
            if p.name == project.name and p.pk not in known
        ]
        return max(created, key=lambda p: p.pk, default=None)

    @takes_pk(project_id=ClassificationProject)
    def add_collections(
        self,
        project_id: int | ClassificationProject,
        collection_pks: Iterable[int | Collection],
    ) -> list[ClassificationProjectCollection]:
        """Link storage collections to a classification project (**Trapper v1 only**).

        Simulates the web action ``media_classification/project/collection/add/``. Trapper only
        takes collections that are already part of the project's *research project*, and where the
        account administers it; linking a collection to a research project is a web action the SDK
        does not cover. A collection that is already in the project is left as it is.

        Args:
            project_id: Classification project primary key.
            collection_pks: Primary keys of the *storage collections* (``Collection.pk``), not of
                the research-project or project links.

        Returns:
            The project's links for those collections.

        Raises:
            ValueError: A collection is not in the project's research project.
            err.UnsupportedVersionError: On Trapper v2.
            err.APIError: Trapper refused the action, or it left a collection unlinked.
        """
        self._require_version("v1", feature="classification_projects.add_collections()")
        wanted = list(dict.fromkeys(int(as_pk(pk, Collection, "collection_pks")) for pk in collection_pks))
        if not wanted:
            raise ValueError("collection_pks is empty")

        def links():
            return {l.collection_pk: l for l in self.where_project_collections(project_id=project_id)}

        present = links()
        missing = [pk for pk in wanted if pk not in present]
        if missing:
            project = self.find(project_id)
            research_id = self._research_project_id(project.research_project)
            research_links = {
                l.collection_pk: l.pk
                for l in self.client.research_projects.where_project_collections(project_id=research_id)
            }
            unknown = [pk for pk in missing if pk not in research_links]
            if unknown:
                raise ValueError(
                    f"collections {unknown} are not in the research project '{project.research_project}' "
                    f"(pk {research_id}); a classification project can only use the collections of its "
                    "research project"
                )
            response = self.client.session_post_multipart(
                self.add_collections_endpoint,
                data={
                    "project": project_id,
                    "rproject": research_id,
                    "collections_pks": ",".join(str(research_links[pk]) for pk in missing),
                },
            )
            self._check_json_action(response, "Adding collections to the classification project")
            present = links()
            still = [pk for pk in missing if pk not in present]
            if still:
                raise err.APIError(f"Trapper accepted the request but collections {still} are still not linked")
        return [present[pk] for pk in wanted]

    @takes_pk(project_id=ClassificationProject, collection_id=Collection)
    def remove_collection(self, project_id: int | ClassificationProject, collection_id: int | Collection) -> bool:
        """Unlink a collection from a classification project (**Trapper v1 only**).

        Simulates the web action ``media_classification/project/collection/delete/<pk>/``.

        Warning:
            It is irreversible, and the classifications made on that collection **in this project
            are deleted with the link** (the database cascades). The collection and its resources
            are not touched.

        Args:
            project_id: Classification project primary key.
            collection_id: Primary key of the *storage collection* to unlink.

        Returns:
            ``True`` once the collection is no longer linked; ``False`` if it never was.

        Raises:
            err.UnsupportedVersionError: On Trapper v2.
            err.APIError: Trapper did not remove it (typically: no permission to edit the project).
        """
        self._require_version("v1", feature="classification_projects.remove_collection()")
        link_id = self.find_collection_in_project(project_id=project_id, collection_id=collection_id)
        if link_id is None:
            return False
        self.client.session_login()
        url = f"{self.client.base_url.rstrip('/')}/{self.remove_collection_endpoint.format(link_id=link_id)}"
        response = _web_session.get(self.client, url)
        if response.status_code >= 400:  # the answer was thrown away: a refusal only showed as "still linked"
            raise err.HTTP_ERRORS_MAP.get(response.status_code, err.APIError)(
                f"Trapper refused to unlink collection {collection_id} from project {project_id} "
                f"(HTTP {response.status_code}): {self.client._short_text(response)}",
                **err.problem_fields(response),
            )
        if self.find_collection_in_project(project_id=project_id, collection_id=collection_id) is not None:
            raise err.APIError(
                f"Trapper did not unlink collection {collection_id} from project {project_id}: "
                "the account may not be allowed to edit the project"
            )
        return True

    def _research_project_id(self, name: str) -> int:
        """Primary key of a research project from its name (the project API gives only the name).

        Names are unique in Trapper, so an exact match identifies it.
        """
        matches = [p for p in self.client.research_projects.where(search=name, page_size=50) if p.name == name]
        if len(matches) != 1:
            raise err.APIError(f"Cannot tell which research project '{name}' is ({len(matches)} matches)")
        return matches[0].pk

    @staticmethod
    def _check_json_action(response: Any, label: str) -> None:
        """Raise unless a JSON web action (``{"success": ..., "msg": ...}``) succeeded."""
        try:
            body = response.json()
        except ValueError:
            raise err.APIError(f"{label} failed (status {response.status_code}): the answer is not JSON")
        if not body.get("success"):
            raise err.APIError(f"{label} failed: {body.get('msg') or 'no reason given'}")

    # ── classification resources sub-endpoint ────────────────────────────────

    endpoint_resources = "media_classification/api/collection/{collection_id}/resources/"

    def _resources_entrypoint(self, collection_id: int) -> str:
        return self.endpoint_resources.format(collection_id=collection_id)

    # The new API has no route for the resources of a project's collection (issue #195): they are the rows of the
    # classifications of that link, one per resource. There ``id`` is the classification's, so ``pk`` is sent as
    # ``resource``.
    _NINJA_CLASSIFICATIONS = "api/v2/classifications/"
    _NINJA_SEQUENCES = "api/v2/sequences/"

    def _ninja_resources_query(self, collection_id: int, query: Dict[str, Any] | None, kwargs: Dict[str, Any]) -> dict:
        q = {**(query or {}), **kwargs}
        if "pk" in q:
            q["resource"] = q.pop("pk")
        q = self._ninja_names(self._normalize_query(q))
        q.setdefault("sort_by", "date_recorded")  # the order of the old route
        q["project_collection"] = collection_id
        return q

    def _ninja_sequences(self, collection_id: int) -> Dict[int, int]:
        """``{resource pk: sequence_id}`` of the collection: the rows of the classifications do not say it."""
        data = self.client.get_all(
            self._NINJA_SEQUENCES, query={"project_collection": collection_id, "page_size": 500, "sort_by": "id"}
        )
        return {resource: row["sequence_id"] for row in data["results"] for resource in row.get("resources") or []}

    @staticmethod
    def _ninja_resource_row(row: Dict[str, Any], sequences: Dict[int, int]) -> Dict[str, Any]:
        """A row of the classifications as a row of the old resources route."""
        resource = row["resource"]
        return {
            **{key: resource.get(key) for key in ("name", "thumbnail_url", "url", "resource_type", "date_recorded")},
            "pk": resource["id"],
            "mime": resource.get("mime_type"),
            "sequence": sequences.get(resource["id"]),
            "classification_data": {
                "pk": row["id"],
                "url": None,
                "is_approved": row.get("is_approved"),
                "is_classified": row.get("is_classified"),
            },
        }

    def _ninja_resources(self, collection_id: int, data: Dict[str, Any], validate: bool):
        sequences = self._ninja_sequences(collection_id) if data["results"] else {}
        rows = [self._ninja_resource_row(row, sequences) for row in data["results"]]
        return self._to_paginated({**data, "results": rows}, validate=validate, schema=ClassifiedResource)

    def _ninja_all_resources(self, collection_id: int, q: Dict[str, Any], validate: bool):
        data = self.client.get_all(self._NINJA_CLASSIFICATIONS, query={**q, "page_size": 500})
        return self._ninja_resources(collection_id, data, validate)

    @takes_pk(collection_id=ClassificationProjectCollection)
    def get_collection_resources(
        self,
        collection_id: int | ClassificationProjectCollection,
        query: Dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ClassifiedResource]:
        """Fetch one page of classified resources within a project-collection link.

        Args:
            collection_id: Project-collection link primary key (see
                :meth:`get_project_collections`/:meth:`find_project_collection`).
            query: Base query parameters (accepts ``ClassificationFilter`` fields).
            page: Page number to fetch.
            page_size: Number of items per page.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``PaginatedResult[ClassifiedResource]`` for the requested page.
        """
        if is_ninja(self.client):
            q = self._ninja_resources_query(collection_id, query, kwargs)
            q.update(page=page, page_size=page_size)
            data = self.client.get(self._NINJA_CLASSIFICATIONS, query=q)
            return self._ninja_resources(collection_id, data, validate)
        return self.get(
            query=query,
            page=page,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._resources_entrypoint(collection_id),
            overwrite_schema=ClassifiedResource,
            **kwargs,
        )

    @takes_pk(collection_id=ClassificationProjectCollection)
    def where_collection_resources(
        self,
        collection_id: int | ClassificationProjectCollection,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        filter_fn: Callable[[Any], bool] | None = None,
        **kwargs: Any,
    ) -> APIQuery[ClassifiedResource]:
        """Return a lazy iterator over classified resources within a project-collection link.

        Args:
            collection_id: Project-collection link primary key.
            query: Base query parameters (accepts ``ClassificationFilter`` fields).
            page_size: Number of items requested per API page.
            validate: Whether to validate each row with Pydantic.
            filter_fn: Client-side condition the rows must meet.
            **kwargs: Extra query parameters merged into ``query``.

        On the new API the whole collection is read on the first row, so the query cannot be narrowed with server
        filters or ordered afterwards: give them here, or use ``filter_fn``.

        Returns:
            Lazy ``APIQuery[ClassifiedResource]`` iterator.
        """
        if is_ninja(self.client):
            q = self._ninja_resources_query(collection_id, query, kwargs)
            return LazyRows(lambda: self._ninja_all_resources(collection_id, q, validate).results, filter_fn)
        return self.where(
            query=query,
            page_size=page_size,
            validate=validate,
            filter_fn=filter_fn,
            overwrite_endpoint=self._resources_entrypoint(collection_id),
            overwrite_schema=ClassifiedResource,
            **kwargs,
        )

    @takes_pk(collection_id=ClassificationProjectCollection)
    def get_all_collection_resources(
        self,
        collection_id: int | ClassificationProjectCollection,
        query: Dict[str, Any] | None = None,
        page_size: int = 50,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ClassifiedResource]:
        """Fetch all pages of classified resources within a project-collection link.

        Args:
            collection_id: Project-collection link primary key.
            query: Base query parameters (accepts ``ClassificationFilter`` fields).
            page_size: Number of items per page requested from the API.
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``PaginatedResult[ClassifiedResource]`` with all items merged.
        """
        if is_ninja(self.client):
            q = self._ninja_resources_query(collection_id, query, kwargs)
            return self._ninja_all_resources(collection_id, q, validate)
        return self.get_all(
            query=query,
            page_size=page_size,
            validate=validate,
            overwrite_endpoint=self._resources_entrypoint(collection_id),
            overwrite_schema=ClassifiedResource,
            **kwargs,
        )

    @takes_pk(collection_id=ClassificationProjectCollection, resource_id=(Resource, ClassifiedResource,))
    def get_collection_resources_around(
        self,
        collection_id: int | ClassificationProjectCollection,
        resource_id: int | Resource | ClassifiedResource,
        size: int = 5,
        query: Dict[str, Any] | None = None,
        validate: bool = True,
        **kwargs: Any,
    ) -> PaginatedResult[ClassifiedResource]:
        """Fetch resources surrounding one resource within a project-collection link.

        Uses the server's windowed pagination (``current``/``size`` query
        params) instead of page-based pagination: returns up to ``size``
        resources on each side of ``resource_id`` (ordered by
        ``date_recorded``), which is how the classification UI implements
        "previous/next" navigation. The response's ``pagination`` block
        carries ``total``/``filtered`` counts instead of the usual
        ``page``/``pages``/``count`` fields.

        Args:
            collection_id: Project-collection link primary key.
            resource_id: Resource primary key to center the window on.
            size: Number of resources to fetch on each side of ``resource_id``.
            query: Base query parameters (accepts ``ClassificationFilter`` fields).
            validate: Whether to validate each row with Pydantic.
            **kwargs: Extra query parameters merged into ``query``.

        Returns:
            ``PaginatedResult[ClassifiedResource]`` with
            ``pagination.total`` and ``pagination.filtered`` populated.

        The new API has no such window: there the whole collection is read and the window is cut here.

        Raises:
            err.NotFoundError: The resource is not among those of the collection that meet the filters.

        Example::

            page = client.classification_projects.get_collection_resources_around(
                collection_id=12, resource_id=4831, size=5,
            )
            print(page.pagination.total, page.pagination.filtered)
        """
        if is_ninja(self.client):
            return self._ninja_around(collection_id, resource_id, size, query, kwargs, validate)
        q = self._merge_query(query, kwargs)
        q["current"] = resource_id
        q["size"] = size
        data = self.client.get(self._resources_entrypoint(collection_id), query=q)
        return self._to_paginated(data, validate=validate, schema=ClassifiedResource)

    def _ninja_around(self, collection_id, resource_id, size, query, kwargs, validate):
        q = self._ninja_resources_query(collection_id, query, kwargs)
        data = self.client.get_all(self._NINJA_CLASSIFICATIONS, query={**q, "page_size": 500})
        rows = data["results"]
        keys = [row["resource"]["id"] for row in rows]
        if resource_id not in keys:
            raise err.NotFoundError(f"resource {resource_id} is not among those of the collection link {collection_id}")
        at = keys.index(resource_id)
        total = len(rows)
        if set(q) - {"project_collection", "sort_by", "reverse"}:  # there are filters: the total is without them
            whole = self.client.get(
                self._NINJA_CLASSIFICATIONS,
                query={"project_collection": collection_id, "page": 1, "page_size": 1, "clear_cache": True},
            )
            total = whole["pagination"]["count"]
        window = {"pagination": {"total": total, "filtered": len(rows)},
                  "results": rows[max(0, at - size):at + size + 1]}
        return self._ninja_resources(collection_id, window, validate)
