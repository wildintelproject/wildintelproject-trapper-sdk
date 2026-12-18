# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""TrapperClient — high-level client for the Trapper API.

Exposes domain components as attributes so operations are grouped
by resource type.

Usage::

    from trapper_client import TrapperClient

    client = TrapperClient(base_url="https://trapper.example.org", access_token="mytoken")

    # Locations
    for loc in client.locations.all():
        print(loc)

    # GeoJSON
    geojson = client.locations_geojson.get(collection_id=2)

    # Deployments filtered by collection
    for dep in client.deployments.where_by_collection(5, research_project=3):
        print(dep)

    # Resources of a storage collection
    for res in client.resources.where_by_collection(collection_id=3):
        print(res)

    # Research projects
    for proj in client.research_projects.all():
        print(proj)

    # Classification projects
    for proj in client.classification_projects.all():
        print(proj)

    # Classification media export rows for one project
    media_page = client.classification_media.get_project_media(project_id=7)
    print(media_page.pagination)

    # Classification observations export rows for one project
    obs_page = client.classification_results.get_project_results(project_id=7)
    print(obs_page.pagination)

    # Classification aggregated results
    agg_page = client.classification_results_agg.get_project_results_agg(project_id=7)
    print(agg_page.pagination)

    # Classification package metadata and URL
    package = client.classification_package.get_project_package(project_id=7)
    print(package)
"""

import logging
from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, Type, Union

import attr
from pydantic import BaseModel

from trapper_client.api_client_base import APIClientBase
from trapper_client.api_query import APIQuery
from trapper_client.components.base import is_ninja
from trapper_client.components import (
    ClassificationProjectsComponent,
    ClassificationResultsComponent,
    ClassificationMediaComponent,
    ClassificationResultsAggComponent,
    ClassificationPackageComponent,
    AIClassificationsComponent,
    UserClassificationsComponent,
    ClassificationsMapComponent,
    ClassificatorsComponent,
    SpeciesComponent,
    MapsComponent,
    SequencesComponent,
    AIProvidersComponent,
    AIRunsComponent,
    TasksComponent,
    UsersComponent,
    AccountComponent,
    CollectionsComponent,
    DeploymentsComponent,
    LocationsComponent,
    LocationsGeoJsonComponent,
    ResearchProjectsComponent,
    ResourcesComponent,
)

if TYPE_CHECKING:  # the uploaders import optional packages (the ``upload`` extra) only when used
    from trapper_client.components.http_uploader import HTTPUploader
    from trapper_client.components.tus_uploader import TusUploader
    from trapper_client.uploader import UploaderProtocol
    from trapper_client.status import ServerStatus

logger = logging.getLogger(__name__)


@attr.s
class TrapperClient(APIClientBase):
    """High-level client for the Trapper API.

    All resource operations are available through typed component attributes:

    * :attr:`locations` — :class:`~trapper_client.components.LocationsComponent`
    * :attr:`locations_geojson` — :class:`~trapper_client.components.LocationsGeoJsonComponent`
    * :attr:`deployments` — :class:`~trapper_client.components.DeploymentsComponent`
    * :attr:`resources` — :class:`~trapper_client.components.ResourcesComponent`
    * :attr:`collections` — :class:`~trapper_client.components.CollectionsComponent`
    * :attr:`research_projects` — :class:`~trapper_client.components.ResearchProjectsComponent`
    * :attr:`classification_projects` — :class:`~trapper_client.components.ClassificationProjectsComponent`
    * :attr:`classification_media` — :class:`~trapper_client.components.ClassificationMediaComponent`
    * :attr:`classification_results` - :class:`~trapper_client.components.ClassificationResultsComponent`
    * :attr:`classification_results_agg` - :class:`~trapper_client.components.ClassificationResultsAggComponent`
    * :attr:`classification_package` - :class:`~trapper_client.components.ClassificationPackageComponent`
    * :attr:`ai_classifications` - :class:`~trapper_client.components.AIClassificationsComponent`
    * :attr:`user_classifications` — :class:`~trapper_client.components.UserClassificationsComponent`
    * :attr:`classifications_map` — :class:`~trapper_client.components.ClassificationsMapComponent`
    * :attr:`classificators` — :class:`~trapper_client.components.ClassificatorsComponent`
    * :attr:`species` — :class:`~trapper_client.components.SpeciesComponent`
    * :attr:`maps` — :class:`~trapper_client.components.MapsComponent`
    * :attr:`ai_runs` — :class:`~trapper_client.components.AIRunsComponent` (new API only)
    * :attr:`ai_providers` — :class:`~trapper_client.components.AIProvidersComponent` (new API only)
    * :attr:`tasks` — :class:`~trapper_client.components.TasksComponent` (new API only)
    * :attr:`sequences` — :class:`~trapper_client.components.SequencesComponent`
    * :attr:`users` — :class:`~trapper_client.components.UsersComponent`
    * :attr:`account` — :class:`~trapper_client.components.AccountComponent` (new API only)

    Also inherits all low-level helpers from :class:`~trapper_client.api_client_base.APIClientBase`
    (``get``, ``post``, ``patch``, ``put``, ``delete``, ``get_all``, ``export_all``, …) and
    the generic :meth:`where` method that returns a lazy :class:`~trapper_client.api_query.APIQuery`.

    Attributes:
        access_token: Authentication token (takes precedence over user/password).
        user_name: Username for basic authentication.
        user_password: Password for basic authentication.
        verify_ssl: ``True`` (default; ``None`` is the same), ``False`` (no check; a test server only), the path of a CA
            certificate (PEM) to trust, for a self-signed certificate or one of your institution, or an ``ssl.SSLContext``.
        base_url: Base URL of the Trapper instance (required).
        timeout: HTTP request timeout in seconds.

    Example::

        client = TrapperClient(base_url="https://trapper.example.org", access_token="abc123")

        # Lazy iteration
        for loc in client.locations.where():
            print(loc.pk, loc.name)

        # Filter deployments by research project
        for dep in client.deployments.where(research_project=1):
            print(dep.pk)

        # Export all locations to CSV
        path = client.locations.export(file="/tmp/locations.csv")
    """

    name = "trapper_client"

    def __attrs_post_init__(self):
        """Initialize base client state and bind resource components.

        Returns:
            ``None``.
        """
        super().__attrs_post_init__()
        self._init_components()

    def _init_components(self):
        """Instantiate and bind all resource components.

        Returns:
            ``None``.
        """
        self.locations: LocationsComponent = LocationsComponent(self)
        self.locations_geojson: LocationsGeoJsonComponent = LocationsGeoJsonComponent(self)
        self.deployments: DeploymentsComponent = DeploymentsComponent(self)
        self.resources: ResourcesComponent = ResourcesComponent(self)
        self.collections: CollectionsComponent = CollectionsComponent(self)
        self.research_projects: ResearchProjectsComponent = ResearchProjectsComponent(self)
        self.classification_projects: ClassificationProjectsComponent = ClassificationProjectsComponent(self)
        self.classification_media: ClassificationMediaComponent = ClassificationMediaComponent(self)
        self.classification_results: ClassificationResultsComponent = ClassificationResultsComponent(self)
        self.classification_results_agg: ClassificationResultsAggComponent = ClassificationResultsAggComponent(self)
        self.classification_package: ClassificationPackageComponent = ClassificationPackageComponent(self)
        self.ai_classifications: AIClassificationsComponent = AIClassificationsComponent(self)
        self.user_classifications: UserClassificationsComponent = UserClassificationsComponent(self)
        self.classifications_map: ClassificationsMapComponent = ClassificationsMapComponent(self)
        self.classificators: ClassificatorsComponent = ClassificatorsComponent(self)
        self.species: SpeciesComponent = SpeciesComponent(self)
        self.maps: MapsComponent = MapsComponent(self)
        self.sequences: SequencesComponent = SequencesComponent(self)
        self.ai_runs: AIRunsComponent = AIRunsComponent(self)
        self.ai_providers: AIProvidersComponent = AIProvidersComponent(self)
        self.tasks: TasksComponent = TasksComponent(self)
        self.users: UsersComponent = UsersComponent(self)
        self.account: AccountComponent = AccountComponent(self)

    # ── Uploader ──────────────────────────────────────────────────────────────

    def status(self, features: "Iterable[str] | None" = None) -> "ServerStatus":
        """Check the server: its version, whether the credentials work, and which features it offers.

        It does not raise for a server that is down, refuses the credentials or lacks a route: each is a value of the
        report. It asks for one row of each list (about twenty light requests), so call it once at the start of a
        script, not in a loop.

        Args:
            features: Names to check (see :data:`trapper_client.status.LIST_FEATURES` and ``SPECIAL_FEATURES``); all by
                default.

        Returns:
            A :class:`~trapper_client.status.ServerStatus`: ``version``, ``flavor``, ``release``, ``authenticated``,
            ``user`` and ``features`` (each ``available``, ``forbidden``, ``unavailable`` or ``unknown``). Print it
            for a table.

        Raises:
            ValueError: A name in ``features`` is not one of the features.

        Example::

            status = client.status()
            print(status)
            if not status.available("tasks", "ai_runs"):
                print("this server cannot follow tasks or AI runs")
        """
        from trapper_client.status import check_server

        return check_server(self, features)

    def get_uploader(self, **kwargs: Any) -> "UploaderProtocol":
        """Return the package uploader that matches the server's Trapper version.

        * v1 → :class:`~trapper_client.components.http_uploader.HTTPUploader`
          (custom chunked protocol; needs the ``upload`` extra: ``aiofiles`` and ``blake3``).
        * v2 → :class:`~trapper_client.components.tus_uploader.TusUploader`
          (tus 1.0 through tusd; resumable by design).

        Both expose ``upload(file_path, remote_path)`` and ``upload_file`` (async).
        Extra ``kwargs`` are passed to the uploader's constructor.

        Returns:
            An :class:`HTTPUploader` on Trapper v1 and a :class:`TusUploader` on v2.

        Raises:
            ImportError: The ``upload`` extra of the package is not installed.
        """
        if is_ninja(self):
            from trapper_client.components.tus_uploader import TusUploader
            return TusUploader(client=self, **kwargs)
        try:
            from trapper_client.components.http_uploader import HTTPUploader
        except ImportError as exc:
            raise ImportError(
                f"Uploading to Trapper v1 needs the 'upload' extra ({exc.name} is missing): "
                'pip install "wildintel-trapper-sdk[upload]"'
            ) from exc
        return HTTPUploader(client=self, **kwargs)

    # ── Generic helper ────────────────────────────────────────────────────────

    def where(
        self,
        endpoint: str,
        query: Dict[str, Any] | None = None,
        schema: Type[BaseModel] | None = None,
        filter_fn: Callable[[Union[BaseModel, dict]], bool] | None = None,
        page_size: int = 50,
        unique_by: str | None = None,
    ) -> APIQuery:
        """Return a lazy :class:`~trapper_client.api_query.APIQuery` iterator over any endpoint.

        Pages are fetched on demand; items are yielded one by one.

        Args:
            endpoint: API endpoint, for example ``"geomap/api/deployments"`` (``"api/v2/deployments/"`` on v2).
                Supports ``{placeholder}`` syntax.
            query: Query-string parameters.
            schema: Optional Pydantic model to parse each item.
            filter_fn: Optional ``(item) -> bool`` predicate for client-side filtering.
            page_size: Number of items requested per API page.
            unique_by: For a list without a stable order: the field that tells a repeated row (see ``APIQuery``).

        Returns:
            Lazy ``APIQuery`` iterator.

        Example::

            for item in client.where("geomap/api/deployments", query={"research_project": 7}):
                print(item)
        """
        return APIQuery(
            client=self,
            endpoint=endpoint,
            query=query,
            schema=schema,
            filter_fn=filter_fn,
            page_size=page_size,
            unique_by=unique_by,
        )
