# Trapper API: proposed issues

Draft issues for the Trapper project, found while building `wildintel-trapper-sdk`. Each one is
written to be copied to the tracker as it is: title, what happens today, what is proposed, and what
the SDK does in the meantime.

- **Tracked in** [#26](https://github.com/wildintelproject/wildintelproject-trapper-sdk/issues/26), an issue
  that stays open: Trapper's API is not ours, so nothing here is "fixed" by a pull request of this repository.
- **Checked against:**
  - **v1:** the Trapper v1 source (`development`, v1.7.3-63) and live v1.7.4 servers (image `trapper:latest`,
    `v1.7.4-2-g7540e9ed`).
  - **v2:** live 2.0.0a2 servers (image `trapper:2.0.0a2`, built 2026-09-30; the API reports `2.0.0a`), on the old
    routes.
  - **New API (ninja):** the image `trapper:refactor-api-ninja` built on 2026-11-27 (it reports `2.0.0a4`; the old
    DRF routes are removed in it), on `/api/v2/`, checked on 2026-11-29 and 30 (an earlier image, of 2026-11-18, was
    checked on 2026-11-25).
  - **The examples** were taken on 2026-11-30 from three local test instances seeded with the first test dataset
    (v1 1.7.4, v2 2.0.0a2, ninja of 27 Nov), with the same primary keys on the three; those that could not be re-run
    (they change data, or need data the instances lack) say when they were seen, or that they come from the source.
- **How it is laid out:** one section per API, *Trapper v1 API*, *Trapper v2 API* and *New API (ninja)*: what the API
  is, every entry point and whether the SDK uses it, then the issues found on it, with what the SDK can and does do.
  **Every issue is written in full in each section**, with what happens on that version, a real example (request and
  answer) and what is proposed, so that a section can be read, or an issue copied, on its own. The
  *Summary* at the end has every issue in one table (which versions have it, what the SDK does) and the e2e results
  with the test datasets. The numbers (*#12*) are the issues of this file, not of GitHub.
- Add new issues with the next number, keep the numbering, and move one to the *Done* list when Trapper fixes it.
  Mark what was not checked as *(unverified)*, and open the pull request with `Refs #26`, not `Closes`.

## Trapper v1 API

Trapper v1 (1.7.4, image `trapper:latest`) serves its API with **Django REST Framework** (DRF). It grew app by app, so
it has no single prefix:

- **The data API**, one router per app under `<app>/api/` (`geomap/api/`, `storage/api/`, `research/api/`,
  `media_classification/api/`, `tables/api/`, `accounts/api/`). Almost all of it is **read-only**: `ViewSet`s
  that list (`GET <list>`) and give one row (`GET <list>/<pk>`), filtered with django-filter, plus CSV exports and the
  results, media and package tables of a classification project. The only writes are the classification import
  (`media_classification/api/classifications/import/`) and starting the processing of a collection package
  (`storage/api/collection/process/`), whose files are sent first to the **HTTP uploader**, a separate service (see
  below). Anything else (creating research projects, classification projects,
  classificators, importing locations and deployments) is done in the **web forms**.
- **The citizen science app's API**, under `/api/` (`api/cs/`, `api/deployments/<slug>/`, `api/media-classifications/`,
  `api/teams/`, `api/accounts/`): the backend of the mobile and web app of citizen science (upload, classify, teams,
  the user's account). The SDK does not cover it: its `project_deployments` uses `api/deployments/<slug>/` on v2 only
  (on v1 it raises `UnsupportedVersionError`, although v1 1.7.4 serves the same routes).
- **Authentication**: a DRF token (`Authorization: Token <key>`) or the web session; the web forms need the session
  (log in by **e-mail**), and some writes refuse the token (#12).
- **Paging**: `{"pagination": {page, page_size, pages, count}, "results": [...]}`, 10 rows by default and `page_size`
  up to 500; not every list pages (see *Paging* below), the order of the paged lists is not stable (#71), and `count`
  comes from a cache that also cuts the rows (#74, #78).
- **Docs**: a Swagger page at `/docs/api/` (login needed), generated from the views.

128 entry points (67 of the data API, 59 of the citizen science app, 2 of the docs),
read from the URL resolver of a v1.7.4 server (see `TRAPPER_API_ENDPOINTS.md` for v2 and ninja). The methods are
those of the view; a router route also answers `OPTIONS` and `HEAD`, and every router has a root (`<app>/api/`) that
lists its routes. *SDK*: the component of `client.<name>` that calls it.

### Data API

| Path | Methods | View (in `trapper.apps`) | SDK |
|---|---|---|---|
| `/accounts/api/` | GET | `DRF APIRootView` |  |
| `/accounts/api/test/` | GET | `common.views_api.TestAPIView` |  |
| `/accounts/api/users` | GET | `accounts.views.api.UserViewSet` | users |
| `/accounts/api/users/<pk>` | GET | `accounts.views.api.UserViewSet` | users |
| `/accounts/api/users/login/` | POST | `accounts.views.api.TestUserLogin` |  |
| `/geomap/api/` | GET | `DRF APIRootView` |  |
| `/geomap/api/deployments` | GET | `geomap.views.api.DeploymentViewSet` | deployments |
| `/geomap/api/deployments/<pk>` | GET | `geomap.views.api.DeploymentViewSet` | deployments |
| `/geomap/api/deployments/export/` | GET | `geomap.views.api.DeploymentTableView` | deployments |
| `/geomap/api/locations` | GET | `geomap.views.api.LocationViewSet` | locations |
| `/geomap/api/locations/<pk>` | GET | `geomap.views.api.LocationViewSet` | locations |
| `/geomap/api/locations/export/` | GET | `geomap.views.api.LocationTableView` | locations |
| `/geomap/api/locations/geojson/` | GET | `geomap.views.api.LocationGeoViewSet` | locations, locations_geojson |
| `/geomap/api/maps` | GET | `geomap.views.api.MapViewSet` | maps |
| `/geomap/api/maps/<pk>` | GET | `geomap.views.api.MapViewSet` | maps |
| `/media_classification/api/` | GET | `DRF APIRootView` |  |
| `/media_classification/api/ai-classifications` | GET | `media_classification.views.api.AIClassificationViewSet` | ai_classifications |
| `/media_classification/api/ai-classifications/<pk>` | GET | `media_classification.views.api.AIClassificationViewSet` | ai_classifications |
| `/media_classification/api/ai-classifications/results/<project_pk>/` | GET | `media_classification.views.api.AIClassificationResultsView` | ai_classifications |
| `/media_classification/api/classifications` | GET | `media_classification.views.api.ClassificationViewSet` | classifications |
| `/media_classification/api/classifications/<pk>` | GET | `media_classification.views.api.ClassificationViewSet` | classifications |
| `/media_classification/api/classifications/import/` | POST | `media_classification.views.api.ClassificationImport` | classifications |
| `/media_classification/api/classifications/results/<project_pk>/` | GET | `media_classification.views.api.ClassificationResultsView` | classifications |
| `/media_classification/api/classifications/results/agg/<project_pk>/` | GET | `media_classification.views.api.ClassificationResultsAggView` | classification_results_agg, classifications |
| `/media_classification/api/classifications_map` | GET | `media_classification.views.api.ClassificationMapViewSet` | classifications_map |
| `/media_classification/api/classifications_map/<pk>` | GET | `media_classification.views.api.ClassificationMapViewSet` | classifications_map |
| `/media_classification/api/classificators` | GET | `media_classification.views.api.ClassificatorViewSet` | classificators |
| `/media_classification/api/classificators/<pk>` | GET | `media_classification.views.api.ClassificatorViewSet` | classificators |
| `/media_classification/api/classify/ai/callback/<ai_provider_token>/` | PUT | `media_classification.views.api.classify_ai_callback` |  |
| `/media_classification/api/classify/ai/classification_extra/<ai_provider_token>/<classification_job_id>/<resource_name>/` | GET | `media_classification.views.api.classify_ai_extra_resource` |  |
| `/media_classification/api/collection/<collection_pk>/resources` | GET | `media_classification.views.api.ClassificationResourcesViewSet` | classification_projects |
| `/media_classification/api/collection/<collection_pk>/resources/` | GET | `media_classification.views.api.ClassificationResourcesViewSet` | classification_projects |
| `/media_classification/api/collection/<collection_pk>/resources/<pk>` | GET | `media_classification.views.api.ClassificationResourcesViewSet` | classification_projects |
| `/media_classification/api/media/<project_pk>/` | GET | `media_classification.views.api.ClassificationProjectMediaTableView` | classification_media |
| `/media_classification/api/package/<project_pk>/` | GET | `media_classification.views.api.ResultsDataPackageAPIView` | classification_package |
| `/media_classification/api/project/<project_pk>/collections` | GET | `media_classification.views.api.ClassificationProjectCollectionViewSet` | classification_projects |
| `/media_classification/api/project/<project_pk>/collections/<pk>` | GET | `media_classification.views.api.ClassificationProjectCollectionViewSet` | classification_projects |
| `/media_classification/api/projects` | GET | `media_classification.views.api.ClassificationProjectViewSet` | classification_projects |
| `/media_classification/api/projects/<pk>` | GET | `media_classification.views.api.ClassificationProjectViewSet` | classification_projects |
| `/media_classification/api/sequences` | GET | `media_classification.views.api.SequenceViewSet` | sequences |
| `/media_classification/api/sequences/<pk>` | GET | `media_classification.views.api.SequenceViewSet` | sequences |
| `/media_classification/api/user-classifications` | GET | `media_classification.views.api.UserClassificationViewSet` | user_classifications |
| `/media_classification/api/user-classifications/<pk>` | GET | `media_classification.views.api.UserClassificationViewSet` | user_classifications |
| `/research/api/` | GET | `DRF APIRootView` |  |
| `/research/api/project/<project_pk>/collections` | GET | `research.views.api.ResearchProjectCollectionViewSet` | research_project_collections |
| `/research/api/project/<project_pk>/collections/<pk>` | GET | `research.views.api.ResearchProjectCollectionViewSet` | research_project_collections |
| `/research/api/projects` | GET | `research.views.api.ResearchProjectViewSet` | research_projects |
| `/research/api/projects/<pk>` | GET | `research.views.api.ResearchProjectViewSet` | research_projects |
| `/storage/api/` | GET | `DRF APIRootView` |  |
| `/storage/api/collection/process/` | POST | `storage.views.api.ProcessUploadedCollection` | collections |
| `/storage/api/collections` | GET | `storage.views.api.CollectionViewSet` | collections |
| `/storage/api/collections/<pk>` | GET | `storage.views.api.CollectionViewSet` | collections |
| `/storage/api/collections_append` | GET | `storage.views.api.CollectionAppendViewSet` | collections |
| `/storage/api/collections_append/<pk>` | GET | `storage.views.api.CollectionAppendViewSet` | collections |
| `/storage/api/collections_map` | GET | `storage.views.api.CollectionMapViewSet` | collections |
| `/storage/api/collections_map/<pk>` | GET | `storage.views.api.CollectionMapViewSet` | collections |
| `/storage/api/collections_ondemand` | GET | `storage.views.api.CollectionOnDemandViewSet` | collections |
| `/storage/api/collections_ondemand/<pk>` | GET | `storage.views.api.CollectionOnDemandViewSet` | collections |
| `/storage/api/resources` | GET | `storage.views.api.ResourceViewSet` | resources |
| `/storage/api/resources/<pk>` | GET | `storage.views.api.ResourceViewSet` | resources |
| `/storage/api/resources/collection/<collection_pk>` | GET | `storage.views.api.ResourceCollectionViewSet` | resources |
| `/storage/api/resources/collection/<collection_pk>/<pk>` | GET | `storage.views.api.ResourceCollectionViewSet` | resources |
| `/storage/api/resources/location/<location_pk>` | GET | `storage.views.api.ResourceLocationViewSet` | resources |
| `/storage/api/resources/location/<location_pk>/<pk>` | GET | `storage.views.api.ResourceLocationViewSet` | resources |
| `/tables/api/` | GET | `DRF APIRootView` |  |
| `/tables/api/species` | GET | `extra_tables.views.api.SpeciesViewSet` | species |
| `/tables/api/species/<pk>` | GET | `extra_tables.views.api.SpeciesViewSet` | species |

### Citizen science app API

| Path | Methods | View (in `trapper.apps`) | SDK |
|---|---|---|---|
| `/api/accounts/activate/<uidb64>/<token>/` | POST | `accounts.views_rest.ActivateAccountView` |  |
| `/api/accounts/avatar/<user_pk>/` | GET | `accounts.views_rest.UserAvatarView` |  |
| `/api/accounts/change-password/` | PUT | `accounts.views_rest.ChangePasswordView` |  |
| `/api/accounts/delete-user-account/` | DELETE | `accounts.views_rest.DeleteUserAccount` |  |
| `/api/accounts/login/` | POST | `accounts.views_rest.CustomLoginView` |  |
| `/api/accounts/logout/` | POST | `accounts.views_rest.CustomLogoutView` |  |
| `/api/accounts/password-reset/<uidb64>/<token>/` | POST | `accounts.views_rest.PasswordResetView` |  |
| `/api/accounts/profile/` | GET, PATCH | `accounts.views_rest.ProfileView` |  |
| `/api/accounts/profile/<user_pk>/` | GET | `accounts.views_rest.UserProfileView` |  |
| `/api/accounts/register/` | POST | `accounts.views_rest.RegisterView` |  |
| `/api/accounts/request-password-reset/` | POST | `accounts.views_rest.RequestPasswordResetView` |  |
| `/api/accounts/resend-activation/<uidb64>/` | POST | `accounts.views_rest.ResendAccountActivationView` |  |
| `/api/accounts/set-default-cs-project/` | PUT | `accounts.views_rest.SetDefaultCSProjectView` |  |
| `/api/cs/<cs_project_slug>/` | GET | `citizen_science.views_rest.CSProjectView` |  |
| `/api/cs/<cs_project_slug>/background-image/` | GET | `citizen_science.views_rest.CSProjectBackgroundImageView` |  |
| `/api/cs/<cs_project_slug>/complete-upload/` | POST | `citizen_science.views_rest.CSProjectCompleteUploadView` |  |
| `/api/cs/<cs_project_slug>/create-upload/` | POST | `citizen_science.views_rest.CSProjectCreateUploadView` |  |
| `/api/cs/<cs_project_slug>/dashboard/` | GET | `citizen_science.views_rest.CSDashboardView` |  |
| `/api/cs/<cs_project_slug>/media/` | GET | `citizen_science.views_rest.CSProjectMediaView` |  |
| `/api/cs/<cs_project_slug>/media/<media_pk>/` | GET | `citizen_science.views_rest.CSProjectMediaResourceView` |  |
| `/api/cs/<cs_project_slug>/media/scroll/` | GET | `citizen_science.views_rest.CSProjectMediaScrollView` |  |
| `/api/cs/<cs_project_slug>/upload-media/` | POST | `citizen_science.views_rest.CSProjectUploadMediaView` |  |
| `/api/cs/additional_styles/` | GET | `citizen_science.views_rest.CSAdditionalStylesView` |  |
| `/api/cs/background_image/` | GET | `citizen_science.views_rest.CSProjectBackgroundView` |  |
| `/api/cs/gdpr/` | GET | `citizen_science.views_rest.CSGDPRView` |  |
| `/api/cs/inbox/` | GET | `citizen_science.views_rest.CSInboxView` |  |
| `/api/cs/inbox/<message_id>/mark-as-received/` | PATCH | `citizen_science.views_rest.CSInboxMarkAsReceivedView` |  |
| `/api/cs/logo/` | GET | `citizen_science.views_rest.CSProjectLogoView` |  |
| `/api/cs/ping/` | GET | `citizen_science.views_rest.CSPingView` |  |
| `/api/cs/projects/` | GET | `citizen_science.views_rest.CSProjectsView` |  |
| `/api/cs/public_stats/` | GET | `citizen_science.views_rest.CSPublicStatsView` |  |
| `/api/cs/settings/` | GET | `citizen_science.views_rest.CSProjectSettingsView` |  |
| `/api/cs/sidebar_image/` | GET | `citizen_science.views_rest.CSProjectSidebarBackgroundView` |  |
| `/api/cs/tos/` | GET | `citizen_science.views_rest.CSTOSView` |  |
| `/api/cs/version/` | GET | `citizen_science.views_rest.CSAppVersionView` | client (version check) |
| `/api/deployments/<cs_project_slug>/` | GET | `geomap.views.views_rest.CSDeploymentsView` | — *(the SDK calls it on v2 only)* |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/` | DELETE, GET, PATCH | `geomap.views.views_rest.CSDeploymentView` | — *(the SDK calls it on v2 only)* |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/progress/` | GET | `geomap.views.views_rest.CSDeploymentProcessingProgressView` | — *(the SDK calls it on v2 only)* |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/update_timestamps/` | PUT | `geomap.views.views_rest.CSDeploymentUpdateTimestampsView` | — *(the SDK calls it on v2 only)* |
| `/api/deployments/<cs_project_slug>/locations/` | GET | `geomap.views.views_rest.CSLocationsView` | — *(the SDK calls it on v2 only)* |
| `/api/media-classifications/<cs_project_slug>/classify/` | POST | `media_classification.views_rest.GroupClassifyView` |  |
| `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/` | POST | `media_classification.views_rest.SingleClassifyView` |  |
| `/api/media-classifications/<cs_project_slug>/classify_video/<classification_pk>/` | POST | `media_classification.views_rest.SingleClassifyVideoView` |  |
| `/api/media-classifications/<cs_project_slug>/feedback/` | POST | `media_classification.views_rest.FeedbackGroupClassifyView` |  |
| `/api/media-classifications/<cs_project_slug>/feedback/<classification_pk>/` | POST | `media_classification.views_rest.FeedbackClassifyView` |  |
| `/api/media-classifications/<cs_project_slug>/mark-as-favorite/<classification_pk>/` | POST | `media_classification.views_rest.MarkClassifyAsFavoriteView` |  |
| `/api/media-classifications/<cs_project_slug>/request-new-species/<classification_pk>/` | POST | `media_classification.views_rest.RequestNewSpeciesForClassifyView` |  |
| `/api/media-classifications/<cs_project_slug>/sequences/` | GET | `media_classification.views_rest.SequencesView` |  |
| `/api/teams/` | GET | `teams.views_rest.TeamsListingView` |  |
| `/api/teams/<cs_project_slug>/<team_id>/` | DELETE, GET, PATCH | `teams.views_rest.TeamManageView` |  |
| `/api/teams/<cs_project_slug>/<team_id>/share_deployments/` | POST | `teams.views_rest.ShareDeploymentsView` |  |
| `/api/teams/<team_id>/members/<team_membership_id>/` | DELETE | `teams.views_rest.TeamMemberView` |  |
| `/api/teams/<team_id>/members/approve/` | GET | `teams.views_rest.MemberApproveInvitationView` |  |
| `/api/teams/<team_id>/members/invite/` | POST | `teams.views_rest.TeamLeaderInviteMemberView` |  |
| `/api/teams/<team_id>/members/leave/` | POST | `teams.views_rest.MemberLeaveTeamView` |  |
| `/api/teams/<team_id>/members/reject/` | GET | `teams.views_rest.MemberRejectInvitationView` |  |
| `/api/teams/available_for_sharing/` | GET | `teams.views_rest.TeamsForSharingView` |  |
| `/api/teams/create/` | POST | `teams.views_rest.TeamCreateView` |  |
| `/api/teams/members/search/` | GET | `teams.views_rest.TeamLeaderSearchNewMemberView` |  |

### API docs

| Path | Methods | View (in `trapper.apps`) | SDK |
|---|---|---|---|
| `/docs/api/` | GET | `drf_yasg.views.SchemaView` |  |
| `/docs/api/redoc/` | GET | `drf_yasg.views.SchemaView` |  |

### Paging

Checked on 2026-11-25 on a v1.7.4 server, asking each list for `page_size=2`, pages 1 and 2:

| Answer | Lists |
|---|---|
| **Paged** (`pagination` + `results`) | `geomap/api/locations`, `deployments`; `storage/api/resources`, `resources/collection/<pk>`, `collections`, `collections_ondemand`; `research/api/projects`, `project/<pk>/collections`; `media_classification/api/projects`, `project/<pk>/collections`, `collection/<pk>/resources`, `classifications`, `user-classifications`, `ai-classifications`, `classificators`; `tables/api/species`; `accounts/api/users` |
| **One plain list**, `page` and `page_size` ignored (#44, #77) | `storage/api/resources/location/<pk>`, `collections_map`, `collections_append`; `media_classification/api/classifications_map`, `sequences` |
| **GeoJSON**, everything | `geomap/api/locations/geojson/` |
| **CSV**, everything, paging ignored (#49) | `geomap/api/locations/export/`, `deployments/export/`; the tables `media_classification/api/classifications/results/<pk>/`, `ai-classifications/results/<pk>/`, `classifications/results/agg/<pk>/` (rows in a different order on each request) and `media/<pk>/` |

### Uploader (a separate service)

Not served by Django, so not in the tables above: nginx sends `/uploader/` to the container `trapper_uploader` (port
`8088`), which on v1 is the **HTTP uploader**, a FastAPI app in the Trapper image (`manage.py
start_uploader_server`, "Chunked HTTP File Upload Service"). It puts the files of a collection package (its YAML and
ZIP) in the account's folder, in chunks of 64 MB, checking the quota; it has its own login, which creates a Django
session, and needs the account to have an HTTP uploader account (granted in the admin).

| Path | Methods | What it does | SDK |
|---|---|---|---|
| `/uploader/auth/login` | POST | log in (user name and password): a Django session for the next calls | http_uploader |
| `/uploader/upload/init` | POST | start an upload: the path, size and number of chunks (checks the quota) | http_uploader |
| `/uploader/upload/chunk/<index>` | PUT | send one chunk | http_uploader |
| `/uploader/upload/complete` | POST | end the upload: checks the chunks' hashes and puts the file in place | http_uploader |

### Web routes the SDK uses on v1

Where the API has no way in, the SDK logs in with a web session and fills the web form (or, for the file of a
resource, follows the web URL the API gives):

| Path | SDK |
|---|---|
| `/geomap/deployment/import/` | deployments |
| `/geomap/location/import/` | locations |
| `/media_classification/classificator/create/` | classificators |
| `/media_classification/project/collection/add/` | classification_projects |
| `/media_classification/project/collection/delete/<pk>/` | classification_projects |
| `/media_classification/project/create/` | classification_projects |
| `/research/project/create/` | research_projects |
| `/storage/resource/media/<resource_pk>/<resource_field>/<token>/<filename>` | resources |

### Issues on v1

Every issue of this file, as it is on Trapper v1 (1.7.4): 78 open, 1 partly, 4 do not happen, 5 not checked. Each entry
is complete on its own, with an example taken from a live server (the test instances with dataset 1; the token header is
left out).

*On <version>*: **yes**, the problem is there; **partly**; **no**, it does not happen on this version; **solved**, fixed
on the new API; **worse**; **?**, not checked. *SDK can*: whether the SDK can make up for it on the client (*yes*,
*partly*, or *no* when only Trapper can fix it); *SDK does*: whether it does it today.

| # | Title | Area | On v1 | SDK can | SDK does |
|---|---|---|---|---|---|
| 1 | Add an endpoint to create research projects | research | yes | yes | ~~yes~~ **no, by decision** |
| 2 | Add update and delete endpoints for research projects | research | yes | yes | no, by decision |
| 3 | Return every research project field from the API | research | yes | partly | no |
| 4 | Let owners see their own pending research projects | research | yes | partly | partly |
| 5 | Answer rejected create/update requests with a JSON `400` | cross-cutting | yes | partly | partly |
| 6 | Manage research project roles and collections through the API | research | yes | yes | no |
| 7 | Add create endpoints for classification projects and classificators | media_classification | yes | yes | yes |
| 8 | Import locations and deployments through the API | geomap | yes | yes | yes |
| 9 | Expose the outcome of asynchronous imports | cross-cutting | yes | partly | partly |
| 10 | Answer an invalid classification import with a `400` and the report | media_classification | yes | partly | partly |
| 11 | Reject a blank `timezone` and `research_project` on import | geomap | yes | yes | yes |
| 12 | Accept token authentication for every write operation | cross-cutting | yes | yes | yes |
| 13 | Do not delete on a `GET` request | media_classification | yes | partly | partly |
| 14 | Return primary keys, not names, for the related objects of a classification project | media_classification | yes | yes | yes |
| 15 | Return the species and standard attributes of a classificator | media_classification | yes | partly | no |
| 16 | Reject unknown species when saving a classificator | media_classification | yes | yes | no |
| 17 | Approve or reject a pending research project through the API | research | yes | partly | no, by decision |
| 18 | Filter research projects by name, status and keyword, and reject unknown filters | research | yes | yes | partly |
| 19 | Expose the valid values of the research project choice fields | research | yes | yes | yes |
| 20 | Return the primary keys of the owner and the members of a research project | research | yes | partly | partly |
| 21 | Use one URL convention, and answer API paths with JSON | cross-cutting | yes | yes | yes |
| 22 | Create, update and delete locations through the API | geomap | yes | partly | partly |
| 23 | Return every field of a location, and its related objects as keys | geomap | yes | yes | no |
| 24 | Return the coordinates of a location as numbers | geomap | yes | yes | yes |
| 25 | Filter the list of locations by area | geomap | yes | yes | yes |
| 26 | Reject the filters and the ordering the list does not apply | cross-cutting | yes | partly | partly |
| 27 | Create, update and delete deployments through the API | geomap | yes | partly | partly |
| 28 | Return every field of a deployment, and its related objects as keys | geomap | yes | yes | no |
| 29 | Give `session`, `array` and the bait type their own columns in the deployment export | geomap | ? | yes | yes |
| 30 | Write the dates of a deployment in one format | geomap | yes | yes | yes |
| 31 | Answer an empty export with an empty CSV, not a `400` | cross-cutting | yes | partly | partly |
| 32 | Filter the list of deployments by collection | geomap | yes | yes | yes |
| 33 | Filter the list of deployments by area in every version | geomap | yes | yes | yes |
| 34 | Create, update and delete resources through the API | storage | yes | partly | no |
| 35 | Return every field of a resource, and its related objects as keys | storage | yes | partly | partly |
| 36 | Serve the files of a resource with the API token | storage | yes | yes | yes |
| 37 | Do not answer `deployment__isnull` with a `500` | storage | yes | yes | yes |
| 38 | Read every list filter of a resource the same way | storage | yes | yes | yes |
| 39 | Do not turn every model field of a resource into a filter | storage | yes | partly | no |
| 40 | Add an export endpoint for resources | storage | yes | yes | yes |
| 41 | Download a set of resources through the API, asynchronously and by filters | storage | yes | partly | partly |
| 42 | Create, update and delete collections, and add or remove their resources, through the API | storage | yes | partly | no |
| 43 | Return every field of a collection, and how many resources it has | storage | yes | partly | partly |
| 44 | Give the collection endpoints one shape | storage | yes | yes | yes |
| 45 | Reject a collection `status` that does not exist | storage | yes | yes | yes |
| 46 | Create a collection from a package through the API, and follow the task | storage | yes | partly | partly |
| 47 | Read the boolean parameters of the media table as booleans | media_classification | yes | yes | yes |
| 48 | Answer an empty media or results table with an empty list, not a `400` | media_classification | yes | partly | partly |
| 49 | Let the media table be read in pages | media_classification | yes | partly | partly |
| 50 | Say in the media table what each image shows, and fill `exifData` | media_classification | yes | yes | no |
| 51 | Filter by the collection's own pk, not by its link to the classification project | media_classification | yes | yes | yes |
| 52 | Make `private_species` of the media table work | media_classification | yes | yes | no |
| 53 | Create, update and approve classifications through the API | media_classification | yes | partly | partly |
| 54 | Return in the classification list the fields the results table has | media_classification | yes | yes | no |
| 55 | Document the format of the results table that can be imported, and what `observationID` is | media_classification | yes | yes | yes |
| 56 | Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row | media_classification | yes | yes | yes |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | media_classification | ? | no | no |
| 58 | Answer `classified` and `classified_ai` in the results and media tables | media_classification | no | yes | no |
| 59 | Call the filter for an approved classification the same in v1 and v2 | media_classification | yes | yes | yes |
| 60 | Make `approved` work in the AI results table of v2 | media_classification | no | yes | partly |
| 61 | Return the same fields in the AI classification list of v1 and v2 | media_classification | no | partly | partly |
| 62 | Use one scale for the confidence of an AI classification | media_classification | yes | yes | yes |
| 63 | Filter the user and AI lists by deployment or collection without the project | media_classification | yes | partly | partly |
| 64 | Apply the same filters to the user and AI lists in v1 and v2 | media_classification | yes | partly | partly |
| 65 | Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null` | cross-cutting | yes | yes | yes |
| 66 | Read the list parameters of the data package (`keywords`, `licenses`, `private_species`) | media_classification | yes | partly | partly |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | media_classification | ? | partly | partly |
| 68 | Do not fail the data package of a project with no admin | media_classification | yes | partly | partly |
| 69 | Limit the sequences to what the user can see, and fix their `search` | media_classification | yes | partly | partly |
| 70 | Do not show every account and its email to every user, and let the user list be filtered | accounts | yes | partly | partly |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | cross-cutting | yes | partly | partly |
| 73 | Link each collection of a package to its own classification project | storage | yes | yes | no |
| 74 | Do not drop rows from a list when its cached count is stale (v1) | media_classification | yes | partly | partly |
| 75 | Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2) | media_classification | partly | yes | yes |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | media_classification | yes | partly | partly |
| 77 | Page the lists of sequences, the classifications map and the resources of a location | cross-cutting | yes | partly | partly |
| 78 | Refresh the cached count of a list when rows are added | cross-cutting | yes | partly | partly |
| 79 | Page large lists with a cursor | cross-cutting | yes | partly | partly |
| 80 | Give clients a transition when routes are removed, and version the API | cross-cutting | yes | partly | partly |
| 81 | Do not put exception texts in error responses | cross-cutting | yes | no | no |
| 82 | Reject unknown values of the classification import flags | media_classification | ? | yes | yes |
| 83 | Say when `page_size` is capped | cross-cutting | yes | yes | yes |
| 84 | Publish the API schema without login | cross-cutting | yes | no | no |
| 85 | Check the species of an import against the project's classificator | media_classification | ? | partly | no |
| 86 | Expose AI providers, pipelines and runs through the API | media_classification | yes | no | no |
| 87 | Name the routes of the API consistently | cross-cutting | yes | yes | yes |
| 88 | Remove the operations that do nothing | citizen_science | no | no | no |
| 89 | Describe the error answers and the CSV answers in the API schema | cross-cutting | yes | no | no |

#### 1. Add an endpoint to create research projects

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `ResearchProjectViewSet` is a `PaginatedReadOnlyModelViewSet`. A research project can only be created
through the web form `research/project/create/`, so a script or integration cannot create one.

**Example (v1).**

```text
POST /research/api/projects
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST research/api/projects`, authenticated with a token, answering `201` with the project as `GET
research/api/projects/<pk>` shows it. As in the form, the authenticated user becomes the owner and a project
administrator, and a non-staff user's project stays *not approved* until an administrator approves it.

Fields: `name`, `acronym` (3 to 10 characters; both unique), `sampling_design`, `sensor_method`, `animal_types`,
`bait_use`, `event_interval`, `keywords`, `abstract`, `methods`, `description`, and `project_roles`. `keywords` is a
**list**: the web form takes a single string, and Trapper parses it with django-taggit, which splits on spaces when
there is no comma, so one keyword with a space (`camera trap`) is saved as two (`camera` and `trap`) unless it is
quoted. A list has no such trap.

**Members in the same request.** The web form takes the project's members together with the project (a `project_roles`
formset). Checked against a v1.7.4 server: it accepts any number of rows, each with a user and a role (`1` admin, `2`
expert, `3` collaborator); it refuses the same user twice with `This user already has a role in this project.`; and it
does not require the creator to be one of the members, nor any member at all. The endpoint should take the same list, so
that a project and its team are created in one call, and answer `400` for a repeated user:

```json
{"name": "Doñana mammals", "acronym": "DONMAM",
 "project_roles": [{"user": 7, "name": "expert"}, {"user": 9, "name": "collaborator"}]}
```

**In the SDK.** *Decision (2 Dec 2026): the SDK does not support creating research projects, in any Trapper version; `research_projects.create()` was removed from the SDK.* It used to simulate the form with a cookie session and a CSRF token. It needs
`user_name`/`user_password` (the *email* on servers that log in by email), so a token alone cannot create a project.
Members can be sent with it, but only when the project is created: there is no way to change them afterwards (see #6).

#### 2. Add update and delete endpoints for research projects

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** `research/project/update/<pk>/` and `research/project/delete/<pk>/` are web views only. The serializer
already tells the client whether the user may use them (`update_data`, `delete_data`), but there is no API call to use
them with.

**Example (v1).**

```text
PATCH /research/api/projects/1
→ 405 application/json  {"detail":"Method \"PATCH\" not allowed."}

DELETE /research/api/projects/1
→ 405 application/json  {"detail":"Method \"DELETE\" not allowed."}
```

**Proposal.** `PATCH`/`PUT`/`DELETE research/api/projects/<pk>`, honouring the existing role permissions (administrators
only).

**In the SDK.** None, and none planned: *decision (2 Dec 2026): the SDK does not update or delete research projects, in any Trapper version, as it does not create them.*

#### 3. Return every research project field from the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Open**

**Problem (v1).** `ResearchProjectSerializer.Meta.fields` is a hand-written list that stops at what the web grid needs.
These model fields are stored but never returned: `sampling_design`, `sensor_method`, `animal_types`, `bait_use`,
`event_interval`, `abstract`, `methods`, `description` and `is_citizen_science`. Today's output has only `pk`, `name`,
`owner`, `owner_profile`, `acronym`, `keywords`, `date_created`, `project_roles`, `update_data`, `detail_data`,
`delete_data` and `status`.

**Example (v1).**

```text
GET /research/api/projects/1
→ 200 application/json  keys: ['acronym', 'date_created', 'delete_data', 'detail_data', 'keywords', 'name', 'owner', 'owner_profile', 'pk', 'project_roles', 'status', 'update_data']
```

**Proposal.** Return them, with each choice field as its value and its label. Keep the grid-oriented fields
(`update_data`, ...) so nothing existing breaks.

**In the SDK.** None. A project created with those values cannot be read back through the API (only on the web page of
the project).

#### 4. Let owners see their own pending research projects

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**. A pending project (`PEND`, owner `rp_user`) made for the example

**Problem (v1).** `ResearchProject.objects.get_accessible()` ends in `.filter(status=True)`, so it hides every project
that is not approved, even from its owner. A non-staff account creates its project with `status=None` (waiting for an
administrator) and then cannot find it through the API.

**Example (v1).**

```text
GET /research/api/projects?search=Pending  (as rp_user)
→ 200 application/json  count 0: []
```

**Proposal.** Include, for the owner and the project's administrators, the projects that are not yet approved, and
return their `status` so a client can tell them apart.

**In the SDK.** None: `research_projects.create()`, which returned `None` when the new project could not be read back, was removed (decision of 2 Dec 2026: the SDK does not create research projects).

#### 5. Answer rejected create/update requests with a JSON `400`

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The web forms answer an invalid submission with `200` and the form re-rendered as HTML. The reason is
inside the markup (for a research project, `name: Research project with this Name already exists.` in a `help-block`;
the page banner only says "Error creating new project").

**Example (v1).**

```text
POST /research/project/create/   (web form, session + CSRF; name and acronym of a project that exists)
→ 200 text/html   (the form again, not an error status)
  <div class="alert alert-danger"> Error creating new project ...
  <span id="error_1_id_name" class="help-block"><strong>Research project with this Name already exists.</strong></span>
  <span id="error_1_id_acronym" class="help-block"><strong>Research project with this Acronym already exists.</strong></span>
  <span id="error_1_id_bait_use" class="help-block"><strong>This field is required.</strong></span>
  <span id="error_1_id_event_interval" class="help-block"><strong>This field is required.</strong></span>
```

**Proposal.** In the API endpoints from #1, #2, #6, #7, #8 answer `400` with the errors by field:

```json
{"name": ["Research project with this Name already exists."], "acronym": ["Ensure this value has at least 3 characters (it has 2)."]}
```

**In the SDK.** `APIClientBase._extract_html_error_text()` scrapes the `help-block` markup. It breaks when the template
changes.

#### 6. Manage research project roles and collections through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** Granting a role on a project, and linking or unlinking collections (`project/collection/add/` and its
delete views), only exist as web forms. The API reads both (`project_roles`, `research/api/project/<pk>/collections`)
but cannot change them.

**Example (v1).**

```text
POST /research/api/project/1/collections
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** Endpoints to add, change and remove the roles of a project, and to link or unlink a collection
(`POST`/`DELETE research/api/project/<pk>/collections`).

**In the SDK.** None.

#### 7. Add create endpoints for classification projects and classificators

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `ClassificationProjectViewSet`, `ClassificationProjectCollectionViewSet` and `ClassificatorViewSet`
are all read-only. Creating a classification project (`project/create/`), linking a collection to it
(`project/collection/add/`) and creating a classificator (`classificator/create/`) are web forms.

**Example (v1).**

```text
POST /media_classification/api/projects
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}

POST /media_classification/api/classificators
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST media_classification/api/projects`, `POST .../project/<pk>/collections` and `POST
media_classification/api/classificators`, answering `201`. A classificator is a taxonomy and attribute schema, so its
JSON representation (species, tracked species, the dynamic attributes and the form template) needs agreeing first.

**Notes.** Adding collections to a classification project (`project/collection/add/`) takes the primary keys of the
*research project's* collection links (`ResearchProjectCollection`), not of the storage collections, and the collections
must already be linked to the research project. An API should take the storage collection primary keys and say clearly
when one is not part of the research project.

**In the SDK.** `classification_projects.create()`, `.add_collections()` and `.remove_collection()`
simulate the forms. `classificators.create()` did too and was removed on 2 Dec 2026: the SDK does not create classificators in any version.

#### 8. Import locations and deployments through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The REST API is read-only for locations and deployments. They can be imported only through the web
import forms (`geomap/location/import/`, `geomap/deployment/import/`), which need a cookie session and a CSRF token.

**Example (v1).**

```text
POST /geomap/api/locations/import/
→ 404 text/html  (HTML page: Trapper)

GET /geomap/location/import/
→ 302 → /account/login/?next=/geomap/location/import/
```

**Proposal.** `POST geomap/api/locations/import/` and `POST geomap/api/deployments/import/`, with token authentication,
taking the same CSV (and GPX for locations) and fields as the forms, and answering `202` with something to follow the
import by (see #9).

**In the SDK.** `locations.import_locations()` and `deployments.import_deployments()` simulate the forms.

#### 9. Expose the outcome of asynchronous imports

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** Locations and deployments are imported by a celery task, and there is no endpoint to ask whether it
finished or failed. A failure is only visible in the task result table, and the request that queued it has already
answered success.

**Example (v1).**

```text
POST /geomap/location/import/   (web form, session + CSRF)
→ 302 → /geomap/location/list/   (flash: "...locations are being imported now")

(Not re-run: it would add rows to the test data.) There is no task id in the answer and no endpoint to ask for one: a failure is only in the
celery result table (django_celery_results.TaskResult, status FAILURE).
```

**Proposal.** Return a task id when the import is queued and offer `GET .../tasks/<id>/` with `state`, `progress` and
the per-row errors when it fails.

**In the SDK.** `wait_for_import()` polls the list API until the imported rows appear, and gives up after a timeout. It
cannot tell a failed import from a slow one.

#### 10. Answer an invalid classification import with a `400` and the report

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `POST media_classification/api/classifications/import/` answers a bare HTTP `500` when the table fails
validation: Trapper cannot serialize its own validation report. Seen on v1 and v2.

**Example (v1).**

```text
POST /media_classification/api/classifications/import/
→ 500 text/html  (HTML page: Ooops)
```

**Proposal.** Answer `400` with the validation report (the failing rows and why).

**In the SDK.** `import_classifications(check_table=True)` checks the table locally first (`_id` and
`classificationMethod` columns, `sex` only `female`/`male`), and the `APIError` for a `500` lists what to check.

#### 11. Reject a blank `timezone` and `research_project` on import

**Labels:** bug, geomap  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `LocationImportForm` declares `timezone` and `research_project` with `required=False`. A missing
`research_project` is rejected later by `clean_research_project()` with a `200` that looks like success. A blank
`timezone` is not rejected at all: the rows are saved with `bulk_create()`, which skips model validation, and the
corrupt value breaks later listings with a `500`, long after the import reported success.

**Example (v1).**

```text
LocationImportForm (geomap/forms.py, v1):
    timezone = forms.ChoiceField(..., required=False)
    research_project = forms.ModelChoiceField(..., required=False)

POST /geomap/location/import/  with a CSV and no timezone
→ 302 (success flash); the rows are saved with bulk_create() and a blank timezone,
  and later GET /geomap/api/locations answers 500.
```

**Proposal.** Declare both fields as required in the form, and validate the rows before `bulk_create()`.

**In the SDK.** `import_locations()` makes both arguments mandatory.

#### 12. Accept token authentication for every write operation

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** Everything that is a web form (#1 to #8) needs `user_name`/`user_password`, and on servers that log in
by email the user name has to be the email address. An integration cannot hold only a token.

**Example (v1).**

```text
GET /geomap/location/import/
→ 302 → /account/login/?next=/geomap/location/import/
```

**Proposal.** Give each write operation an API endpoint (the issues above), so that a token is enough.

**In the SDK.** `session_login()` and `session_post_multipart()`.

#### 13. Do not delete on a `GET` request

**Labels:** bug, security  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `BaseDeleteView` deletes the object on `GET` (`project/collection/delete/<pk>/`,
`project/delete/<pk>/`, and every view built on it). A `GET` that changes data can be triggered by a link, an image tag
or a prefetch, and is not protected by the CSRF token the `POST` variant carries. Deleting a project collection also
deletes the classifications made on it (`on_delete=CASCADE`).

**Example (v1).**

```text
GET /media_classification/project/collection/delete/<pk>/   (a plain link, no CSRF)
→ 302; the link of the collection with the project is deleted, and with it (on_delete=CASCADE)
  every classification made on that collection.

(From the source: BaseDeleteView.get() deletes. Not run on the test server, on purpose.)
```

**Proposal.** Delete only on `DELETE` (or `POST`) and answer `204`, with the reason in the body when it is refused (no
permission, protected objects) instead of a redirect with a flash message.

**In the SDK.** `remove_collection()` issues the `GET` and then checks through the API that the link is gone.

#### 14. Return primary keys, not names, for the related objects of a classification project

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `GET media_classification/api/projects/` returns `classificator` as a primary key but
`research_project` as the research project's *name*. A client cannot tell which research project it is without a second
lookup by name, and the add-collections form needs the primary key.

**Example (v1).**

```text
GET /media_classification/api/projects/1
→ 200 application/json
{"pk": 1, "name": "Mamíferos de Doñana y Sierra Morena", "classificator": 1, "research_project": "SDK test project", "owner": "sdktest"}
```

**Proposal.** Return both as primary keys (plus the name next to it if it is wanted, e.g. `research_project` and
`research_project_name`).

**In the SDK.** The research project's primary key is looked up by its name, which is unique.

#### 15. Return the species and standard attributes of a classificator

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Open**

**Problem (v1).** `GET media_classification/api/classificators/` returns the name, the owner, the
`predefined_attrs`/`custom_attrs` and the attribute order, but not what the creation form asks for: `species`,
`tracked_species`, `template` and the standard flags (`sex`, `age`, `count_new`, `behaviour`, `individual_id`,
`classification_confidence`). They can be set and not read back.

**Example (v1).**

```text
GET /media_classification/api/classificators/1
→ 200 application/json
{"pk":1,"name":"Mamíferos ibéricos","owner":"sdktest","owner_profile":"/accounts/profile/sdktest/","updated_date":"2026-11-25T13:54:28.330789Z","predefined_attrs":{},"static_attrs_order":"is_setup","custom_attrs":{},"dynamic_attrs_order":"observation_type,species,count,sex,age","description":"","update_data":"/media_classification/classificator/update/1/","detail_data":"/media_classification/classificator/detail/1/","delete_data":"/media_classification/classificator/delete/1/"}
```

**Proposal.** Return them. The attribute order only lists the enabled optional attributes, so the flags can be guessed
from it, but the species and the template cannot.

**In the SDK.** None.

#### 16. Reject unknown species when saving a classificator

**Labels:** bug, media_classification  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** `ClassificatorForm.clean()` turns the comma-separated species into
`Species.objects.filter(pk__in=...)`. A primary key that does not exist is dropped without an error, so a classificator
whose `species` are all unknown is saved with an empty list, which means *every species is valid*.

**Example (v1).**

```text
ClassificatorForm.clean() (media_classification/forms.py):
    species = Species.objects.filter(pk__in=[1130, 999999])   # 999999 does not exist
→ saved with species [1130]; with only unknown pks → saved with [] = "every species is valid".
```

**Proposal.** Compare the number of species found with the number asked for, and fail with the unknown keys. Same for
`tracked_species`.

**In the SDK.** None: the docs ask the user to check the keys with `client.species`.

#### 17. Approve or reject a pending research project through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Open**

**Problem (v1).** A project created by a non-staff account stays *not approved* (`status=None`) until an administrator
approves it, and that is only possible in the Django admin: the field is read by the API and set nowhere else (the
creation view sets it to approved for staff, and nothing else touches it). The administrators are notified by e-mail
with a link to the admin.

**Example (v1).**

```text
POST /research/api/projects/1/approve
→ 404 text/html  (HTML page: Trapper)
```

**Proposal.** An action for administrators, for example `POST research/api/projects/<pk>/approve` and `.../reject`, or
`status` as a writable field of the `PATCH` in #2. Approving already sends the notification to the owner (a signal on
the status change), so nothing else has to change.

**In the SDK.** None: an integration that creates projects for non-staff accounts cannot finish the job.

#### 18. Filter research projects by name, status and keyword, and reject unknown filters

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** `ResearchProjectFilter` accepts `owner`, `keywords` and `acronym`; search covers name, acronym,
abstract and owner but is a partial match. Checked against a v1.7.4 server:

- `name` and `status` are **not** filters, and are **ignored silently**: `?name=zzz` and `?status=false` return the same
  20 projects as no filter at all. A client that mistypes a filter name gets everything.

- `keywords` filters by the primary key of the tag, but no endpoint lists the keywords, so a client cannot know the key.
  An unknown key answers `400`, as it should.

The same happens on the other endpoints: `GET geomap/api/locations?unknown_filter=1` returns all 16 locations of the
test server, as no filter would.

**Example (v1).**

```text
GET /research/api/projects?name=zzz
→ 200 application/json  count 13

GET /research/api/projects?status=false
→ 200 application/json  count 13

GET /research/api/projects
→ 200 application/json  count 13
```

**Proposal.** Add `name` (exact) and `status` filters; accept keywords by name (`?keywords=mammals`) or add a keywords
endpoint; and answer `400` for a query parameter the endpoint does not know, as it does for a bad `keywords` value.

**In the SDK.** `search=` and a comparison of the name in the client.

#### 19. Expose the valid values of the research project choice fields

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `sampling_design`, `sensor_method`, `animal_types` and `bait_use` accept a closed list of values, but
nothing in the API lists them: there is no endpoint, and `OPTIONS research/api/projects` returns only the name,
description and parsers (the viewset is read-only, so it has no field metadata). Clients copy the lists from Trapper's
source code and can fall behind.

**Example (v1).**

```text
OPTIONS /research/api/projects
→ 200 application/json
{"name":"Research Project List","description":"Return list of research projects.\nList of projects is limited only to those which are accessible\nfor current user (if provided)","renders":["application/json"],"parses":["application/json","application/x-www-form-urlencoded","multipart/form-data"]}
```

**Proposal.** Once the endpoint of #1 exists, `OPTIONS` on it would describe the fields with their choices, which is
what Django REST Framework does by default for a writable serializer. Until then, a read-only listing would do.

**In the SDK.** The values are copied into `trapper_client.enums`.

#### 20. Return the primary keys of the owner and the members of a research project

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `GET research/api/projects` returns the owner as a display name (`"owner": "rp_staff"`) and a profile
URL, and each entry of `project_roles` as `user` (a display name), `username`, `profile` (a URL) and `roles` (labels, as
in `["Admin"]`). Checked against a v1.7.4 server: no primary key of a user, and no numeric value of a role. A client
cannot tell which user of `accounts/api/users` is the owner or a member without matching names, and cannot compare a
role with the values the form accepts (`1`, `2`, `3`).

**Example (v1).**

```text
GET /research/api/projects/1
→ 200 application/json
{"owner": "sdktest", "owner_profile": "/accounts/profile/sdktest/", "project_roles": [{"user": "ana", "username": "ana", "profile": "/accounts/profile/ana/", "roles": ["Expert"]}, {"user": "luis", "username": "luis", "profile": "/accounts/profile/luis/", "roles": ["Collaborator"]}, {"user": "rp_staff", "username": "rp_staff", "profile": "/accounts/profile/rp_staff/", "roles": ["Admin"]}, {"user": "rp_user", "username": "rp_user", "profile": "/accounts/profile/rp_user/", "roles": ["Collaborator"]}, {"user": "sdktest", "username": "sdktest", "profile": "/accounts/profile/sdktest/", "roles": ["Admin"]}]}
```

**Proposal.** Return the owner and every member with their primary key (`owner` as an object, or an `owner_id` next to
the name), and each role as its value and its label, as proposed for the choice fields in #3. This is what the create
and roles endpoints of #1 and #6 would take.

**In the SDK.** Members are matched by user name.

#### 21. Use one URL convention, and answer API paths with JSON

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The API mixes two conventions. Checked against a v1.7.4 server:

- `research/api/projects`, `research/api/projects/3`, `media_classification/api/projects` and
  `media_classification/api/classificators` answer `200`, while the same paths with a trailing slash answer `404`.

- `geomap/api/locations/geojson/` answers `200` and without the slash it answers `404`.

- A path that is not found under `/api/` answers an **HTML** page (`404 text/html`) for some routes and JSON for others.

A client has to know which convention each route uses, and cannot read the error of a wrong one.

**Example (v1).**

```text
GET /research/api/projects
→ 200 application/json  {"pagination":{"page":1,"page_size":10,"pages":2,"count":13},"results":[{"pk":10,"name":"e2e project 003f64","owner":"sdktest","owner_profile":"/accounts/profile/sdktest/","acronym":"e2e003f64","keywo…

GET /research/api/projects/
→ 404 text/html  (HTML page: Trapper)

GET /geomap/api/locations/geojson/
→ 200 application/json  {"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[-6.1,37.1]},"properties":{"pk":24,"location_id":"chk9-9baa","name":"c9"}},{"type":"Feature","geometr…

GET /geomap/api/locations/geojson
→ 404 application/json  {"detail":"Not found."}

GET /geomap/api/zzz
→ 404 text/html  (HTML page: Trapper)
```

**Proposal.** One convention for every route (the router's own is no trailing slash), accepting the other with a
redirect, and a JSON body for every error under the API, including `404`.

**In the SDK.** Each component spells its endpoint the way the server expects it.

#### 22. Create, update and delete locations through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `LocationViewSet` is a `PaginatedReadOnlyModelViewSet`: `OPTIONS geomap/api/locations` answers `Allow:
GET, HEAD, OPTIONS`. A location can only be created in bulk, by the CSV import form (#8), and can only be edited or
deleted in the web map (`update_data` points to `/geomap/map/?locations=16&edit=true`). The import creates locations; it
does not update the ones that exist: it only reads `locationID`, `longitude`, `latitude` and a few optional columns,
ignores `_id`, and rejects a `locationID` that exists in the research project. The **deployment** import does update,
with its `update` option and an `_id` column (*checked in the source, v1*), so the two imports behave differently.

**Example (v1).**

```text
OPTIONS /geomap/api/locations
→ 200  Allow: GET, HEAD, OPTIONS

POST /geomap/api/locations
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST geomap/api/locations`, and `PATCH`/`PUT`/`DELETE geomap/api/locations/<pk>`, with token
authentication and the permissions the web views already check (owner and managers). Fields: `location_id`, `name`,
`description`, `coordinates`, `timezone`, `ignore_DST`, `coordinate_uncertainty`, `is_public` and `research_project`.
Validate the `timezone` (see #11).

**In the SDK.** `locations.import_locations()` creates locations from a CSV, one row or many. There is no way to correct
or delete one.

#### 23. Return every field of a location, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** Checked against a v1.7.4 server, `GET geomap/api/locations` returns `city`, `coordinates`, `country`,
`county`, `date_created`, `description`, `is_public`, `location_id`, `name`, `owner`, `owner_profile`, `pk`,
`research_project`, `state`, `timezone` and the `update_data`/`delete_data` URLs. It leaves out `ignore_DST`,
`coordinate_uncertainty` and `managers`, which the model has and the CSV export (`geomap/api/locations/export/`) partly
carries (`ignoreDST`). Related objects are display values, not keys:

- `owner` is a user name (`"rp_staff"`);

- `research_project` is the **acronym** (`"c50e23d"`), while the CSV export gives its primary key (`1`) in
  `researchProject`: the same field in two shapes.

The same location comes in **three shapes**, and neither the JSON nor the export holds every field. Checked on v1.7.4
and on a v2 server: the JSON has the name, the owner, `is_public`, `date_created` and the place names that the export
does not have; the export has `ignoreDST`, `habitat`, the research project as a key and the coordinates as two numbers,
which the JSON does not.

**Cause.** In Trapper's source there is one serializer per shape, each with its own hand-written field list:
`LocationSerializer` (the JSON list and detail), `LocationGeoSerializer` (the GeoJSON, which only sends `pk`,
`location_id` and `name`) and `LocationTableSerializer` (the CSV). They are not derived from one another, so they drift
apart.

**Example (v1).**

```text
GET /geomap/api/locations/6
→ 200 application/json
{"pk":6,"name":"Sierra Morena - Arroyo Hondo","date_created":"2026-11-25T13:54:24.655438Z","description":null,"location_id":"sm-02","is_public":false,"coordinates":"-6.1995, 38.221","owner":"sdktest","owner_profile":"/accounts/profile/sdktest/","city":null,"county":null,"state":null,"country":null,"research_project":"SDKT","timezone":"Europe/Madrid","update_data":"/geomap/map/?locations=6&edit=true","delete_data":"/geomap/location/6/delete/"}

GET /geomap/api/locations/export/?pk=6
→ 200 text/csv
locationID,longitude,latitude,country,timezone,ignoreDST,habitat,comments,_id,researchProject
sm-02,-6.1995,38.221,,Europe/Madrid,False,,,6,1
```

**Proposal.** Return the missing fields, and the owner and the research project as primary keys (with the name or
acronym next to them if it is wanted). Same as #14 and #20 for classification and research projects. Make the JSON
detail the complete representation of a location, and build the other two from it (or from one shared field list) so
that the same piece of data cannot change value with the format.

**In the SDK.** `locations.export(file=None)` returns `ignore_dst`, `habitat` and `research_project_id`, so those can be
read from there; the SDK does not join the two shapes. `Location` gets `longitude` and `latitude` from the coordinates
string. `coordinate_uncertainty` and `managers` are in neither, and cannot be read.

#### 24. Return the coordinates of a location as numbers

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The list returns `"coordinates": "-6.44, 37.05"`, a single string with the longitude first. There is
no GeoJSON or pair of numbers, and nothing says which is the axis order.

**Example (v1).**

```text
GET /geomap/api/locations/6
→ 200 application/json
{"pk": 6, "location_id": "sm-02", "coordinates": "-6.1995, 38.221"}

GET /geomap/api/locations/geojson/?pk=6
→ 200 application/json
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[-6.1995,38.221]},"properties":{"pk":6,"location_id":"sm-02","name":"Sierra Morena - Arroyo Hondo"}}]}
```

**Proposal.** `longitude` and `latitude` as numbers in the list and the detail (or a GeoJSON `geometry`), in Trapper v1
and v2.

**In the SDK.** `Location.coordinates` is the raw string; the caller splits it. The GeoJSON endpoint is wrapped by
`client.locations_geojson` (Trapper v1 only).

#### 25. Filter the list of locations by area

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `LocationFilter` excludes `coordinates`, so the list has no complete spatial filter. Checked live:

| | `in_bbox` | `radius` |
|---|---|---|
| v1, `GET geomap/api/locations` | **ignored silently** (`0,0,1,1` returns 16 of 16) | **ignored silently** |
| v2, `GET geomap/api/locations` | applied, edges included (`-7,36,-5,38` returns 13 of 15) | **ignored silently** |
| v1, GeoJSON endpoint | applied | applied |

**Example (v1).**

```text
GET /geomap/api/locations?in_bbox=-7,36,-5,37.2
→ 200 application/json  count 23

GET /geomap/api/locations?radius=-6.44,37.05,1
→ 200 application/json  count 23

GET /geomap/api/locations
→ 200 application/json  count 23
```

**Proposal.** Apply `in_bbox` and `radius` on the list in every version, and keep them when the GeoJSON endpoint goes.

**In the SDK.** `client.locations.in_area(bbox=..., center=..., radius=...)` filters on the client, in both versions (on
v2 it also sends the box as `in_bbox`, to read fewer pages), and the SDK warns when a filter the list does not apply is
passed (see entry 26). `client.locations_geojson.get(in_bbox=..., radius=...)` still works on Trapper v1.

#### 26. Reject the filters and the ordering the list does not apply

**Labels:** enhancement, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The list endpoints answer `200` with **every** item when a query parameter is not a filter they know,
so a typo or a filter that exists only in the other version looks like a success. Checked live on the locations list in
v1 and v2: `?foo=bar`, `?ignoreDST=true`, `?radius=0,0,1` and `?country=ZZ` on v2 change nothing. `?ordering=-name` and
`?ordering=bogus` also change nothing: the list is not orderable, and says nothing. (A filter with an invalid value is
answered with a `400` and the field, as it should.)

**Example (v1).**

```text
GET /geomap/api/locations?foo=bar
→ 200 application/json  count 23

GET /geomap/api/locations?ordering=bogus
→ 200 application/json  count 23

GET /geomap/api/locations?is_public=maybe
→ 200 application/json
{"pagination":{"page":1,"page_size":10,"pages":3,"count":23},"results":[{"pk":24,"name":"c9","date_created":"2026-11-25T20:53:47.988704Z","description":null,"location_id":"chk9-9baa","is_public":false…
```

**Proposal.** Answer `400` with the names of the unknown parameters, or at least list the accepted filters in the
`OPTIONS` response, and either implement `ordering` or reject it.

**In the SDK.** For locations and deployments, `UnknownFilterWarning` names the filters the server would ignore; the
filters each version applies are listed in their guides (checked live on v1 and v2: `colls`, `collections`, `ordering`,
`radius`, `bait_use` and a typo are ignored on the deployment list too), and for resources (`ordering`, `in_bbox`,
`radius` and a typo; `locations_map` on v2) and collections (`ordering`, `description`, `date_created`, a typo;
`locations_map` on v2). The media table of a classification project (and the classification list and results) are
described in #47 to #51; the other endpoints are not checked yet.

#### 27. Create, update and delete deployments through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `DeploymentViewSet` is a read-only viewset: `OPTIONS geomap/api/deployments` and
`geomap/api/deployments/<pk>` answer `Allow: GET, HEAD, OPTIONS` on v1 and v2. A deployment can be created in bulk by
the CSV import form (#8), and created, edited or deleted one by one only in the web views
(`geomap/deployment/create|update|delete/<pk>/`). The import is the one way to **update** by script: with its `update`
option and an `_id` column it changes the deployments that exist (checked on v1 and v2: export, edit, import, and the
value changes). Two things make that fragile:

- It answers `True` before the change is applied, and nothing says when it has been (#9): a read just after still gives
  the old value.

- A number that is `0` is stored as `NULL`: importing `cameraHeight=0` as an update leaves the height empty (checked on
  v1 and v2), because the importer skips every falsy value (`if val:`).

**Example (v1).**

```text
OPTIONS /geomap/api/deployments/1
→ 200  Allow: GET, HEAD, OPTIONS

PATCH /geomap/api/deployments/1
→ 405 application/json  {"detail":"Method \"PATCH\" not allowed."}
```

**Proposal.** `POST geomap/api/deployments`, and `PATCH`/`PUT`/`DELETE geomap/api/deployments/<pk>`, with token
authentication and the permissions the web views already check, and a way to know when an import has finished (#9).
Apply an explicit `0` and an empty text as such.

**In the SDK.** `deployments.import_deployments(update=True)` with the CSV that `deployments.export(raw=True)` gives (it
keeps `_id`), and `deployments.wait_for_update()` to know when the new values are there. There is no way to create or
delete a single deployment, and a `0` cannot be written.

#### 28. Return every field of a deployment, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** Checked on v1 and v2, a deployment has two shapes and neither is complete. `GET
geomap/api/deployments` gives `pk`, `deployment_code`, `deployment_id`, `location`, `location_id`, `start_date`,
`end_date`, `owner`, `owner_profile`, `research_project`, `tags`, `correct_setup`, `correct_tstamp` and three action
URLs. `geomap/api/deployments/export/` gives 25 columns, among them the camera fields, `habitat`, `deploymentComments`,
`latitude` and `longitude`, but **not** the owner, the research project, `correct_setup` or `correct_tstamp`. From the
model, `view_quality`, `date_created`, `managers`, `capture_method`, `is_incomplete` and `status` are in neither
*(unverified on a server)*. As with locations (#23), each shape is built by its own serializer. Besides:

- The related objects come in different forms in the same row: `location` is a primary key, `location_id` the text key
  of that location, `research_project` an **acronym** and `owner` a **user name**, and the export has none of the three.

- The same flag has opposite meanings: `correct_tstamp` is `true` when the timestamps are right, and the export column
  `timestampIssues` is `true` when there are problems. The export negates it and the import negates it back (checked:
  importing `timestampIssues=true` sets `correct_tstamp` to `false`).

- The list has fields made for the web page: `detail_data`, `update_data`, `delete_data` and `owner_profile` are URLs of
  the web views on v1 and `null` on v2.

**Example (v1).**

```text
GET /geomap/api/deployments/1
→ 200 application/json  keys: ['correct_setup', 'correct_tstamp', 'delete_data', 'deployment_code', 'deployment_id', 'detail_data', 'end_date', 'location', 'location_id', 'owner', 'owner_profile', 'pk', 'research_project', 'start_date', 'tags', 'update_data']

GET /geomap/api/deployments/export/?pk=1
→ 200 text/csv  (25 columns)
deploymentID,locationID,locationName,latitude,longitude,coordinateUncertainty,deploymentStart,deploymentEnd,setupBy,cameraID,cameraModel,cameraDelay,cameraHeight,cameraDepth,cameraTilt,cameraHeading,detectionDistance,timestampIssues,baitUse,featureType,habitat,deploymentGroups,deploymentTags,deploymentComments,_id
```

**Proposal.** One serializer for the whole deployment, with the related objects as primary keys (and a name next to them
if it helps), and the others (CSV, GeoJSON) built from it. Name the timestamp flag the same way in both. Leave the
web-page fields out of the API.

**In the SDK.** The guide lists the fields of each shape and gives the join by `pk` that gets all of them; the fields
that are in neither cannot be read.

#### 29. Give `session`, `array` and the bait type their own columns in the deployment export

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Not checked**

**Problem (v1).** The v1 export has the same 25 columns as v2: `deploymentGroups` and `deploymentTags` exist, and
`session`, `array` and the bait type have no column of their own. Whether v1 packs them the same way (`session:S |
array:A`, the bait appended to the tags as `baitType:<value>`) was not checked with a deployment that has them: the test
deployments have none.

**Example (v1).**

```text
GET /geomap/api/deployments/export/?pk=1
→ 200 text/csv
deploymentID,locationID,locationName,latitude,longitude,coordinateUncertainty,deploymentStart,deploymentEnd,setupBy,cameraID,cameraModel,cameraDelay,cameraHeight,cameraDepth,cameraTilt,cameraHeading,detectionDistance,timestampIssues,baitUse,featureType,habitat,deploymentGroups,deploymentTags,deploymentComments,_id
don01-2024a,don-01,Doñana - Laguna del Sopetón,37.0521,-6.4412,10,2024-03-01T10:00:00+0100,2024-04-15T09:30:00+0200,"","","",,,,,,,false,false,"","",,"","",1
```

**Proposal.** Real `session`, `array` and `baitType` columns, accepted by the import too, and the tags alone in
`deploymentTags`.

**In the SDK.** `DeploymentExport` splits them: `session`, `array`, `tags` and `bait_type`.

#### 30. Write the dates of a deployment in one format

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The same instant is written in two ways. Checked on v1 and v2: the JSON list gives
`2024-01-01T00:00:00+01:00` and the export `2024-01-01T00:00:00+0100`, without the colon in the offset. The timezone
name is in neither shape (the offset comes from the deployment's own timezone, `start_date_tz`, in the source *(not
checked with a deployment in another timezone)*).

**Example (v1).**

```text
GET /geomap/api/deployments/1
→ 200 application/json
{"start_date": "2024-03-01T10:00:00+01:00", "end_date": "2024-04-15T09:30:00+02:00"}

GET /geomap/api/deployments/export/?pk=1
→ 200 text/csv  (1 rows)
deploymentStart,deploymentEnd
2024-03-01T10:00:00+0100,2024-04-15T09:30:00+0200
```

**Proposal.** ISO 8601 with the colon in the offset in both, and the timezone name as a field.

**In the SDK.** The dates of `Deployment` and `DeploymentExport` are read as timezone-aware `datetime`.

#### 31. Answer an empty export with an empty CSV, not a `400`

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `GET geomap/api/deployments/export/` and `geomap/api/locations/export/` answer `400 ["Empty queryset
or you have no permission to access the requested objects."]` when no row matches (checked on v1 and v2), while the list
with the same filter answers `200` with `count: 0`. A filter that matches nothing and a missing permission look the
same, and a caller must treat a `400` as a normal result.

**Example (v1).**

```text
GET /geomap/api/deployments?deployment_code=nothing
→ 200 application/json  count 0

GET /geomap/api/deployments/export/?deployment_code=nothing
→ 400 application/json
["Empty queryset or you have no permission to access the requested objects."]
```

**Proposal.** Answer `200` with the header row only, and `403` for a missing permission.

**In the SDK.** The guide warns about the `BadRequestError`, and `deployments.wait_for_update()` counts it as "not there
yet".

#### 32. Filter the list of deployments by collection

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The list of deployments has no collection filter in the servers checked (v1.7.4 and a v2 build):
`?collections=2`, `?collection=2` and `?colls=2` are ignored and every deployment comes back, although a deployment's
media belong to collections. The development source (`v1.7.3-63`) declares a `collections` filter
(`CollectionDeploymentFilter`) in `DeploymentFilter` that the servers tested do not have, and it was **not** tried
*(unverified)*.

**Example (v1).**

```text
GET /geomap/api/deployments?collection=2
→ 200 application/json  count 22

GET /geomap/api/deployments
→ 200 application/json  count 22
```

**Proposal.** Ship that filter and apply it to the list and to the export.

**In the SDK.** `deployments.by_collection()`, `by_collection_with_counts()` and `export_by_collection()` ask the
resources API, one request per candidate deployment.

#### 33. Filter the list of deployments by area in every version

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** A deployment has no coordinates in the JSON, only its location's pk. The list applies `in_bbox` on v2
(`-7,36,-5,38` returns 13 of 15) and **ignores it on v1** (the same request returns every deployment); `radius` is
ignored by both. The export has `latitude` and `longitude` but no spatial filter on v1.

**Example (v1).**

```text
GET /geomap/api/deployments?in_bbox=-7,36,-5,37.2
→ 200 application/json  count 22

GET /geomap/api/deployments
→ 200 application/json  count 22
```

**Proposal.** Accept `in_bbox` and `radius` on the list and the export in every version (see #25 for locations).

**In the SDK.** `deployments.in_area()` finds the locations in the area and asks for their deployments; the SDK warns
when a filter the list does not apply is passed (see entry 26).

#### 34. Create, update and delete resources through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Open**

**Problem (v1).** `ResourceViewSet` is a read-only viewset: `OPTIONS storage/api/resources` answers `Allow: GET, HEAD,
OPTIONS` on v1 and v2. A resource is created by an upload (its own endpoints and the uploader), and can only be edited
or deleted in the web views: the list gives their URLs in `update_data` and `delete_data` (v1; `null` on v2). There is
no way to correct the name, the tags or the date of a resource by script, or to delete one.

**Example (v1).**

```text
OPTIONS /storage/api/resources/1
→ 200  Allow: GET, HEAD, OPTIONS

DELETE /storage/api/resources/1
→ 405 application/json  {"detail":"Method \"DELETE\" not allowed."}
```

**Proposal.** `PATCH`/`PUT`/`DELETE storage/api/resources/<pk>`, with token authentication and the permissions the web
views already check. Delete on `DELETE`, not on a `GET` (see #13).

**In the SDK.** None: resources can be read and downloaded, not changed.

#### 35. Return every field of a resource, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `GET storage/api/resources` gives 18 keys (checked on v1 and v2): `pk`, `name`, `owner`,
`owner_profile`, `resource_type`, `date_recorded`, `observation_type`, `species`, `tags`, `url`, `url_original`, `mime`,
`preview_url`, `thumbnail_url`, `update_data`, `detail_data`, `delete_data` and `date_recorded_correct`. It does **not**
say which deployment a resource belongs to, which collections it is in, its `status`, when it was uploaded, or its size
and checksum, although the model has them and the list can be filtered by deployment, collection and status. The related
objects that do come are names (`owner`, `tags`), and `observation_type` and `species` are lists of strings *(not seen
with data: no resource of the test servers is classified)*. As with locations (#23), the keys the web page needs
(`update_data`, `detail_data`, `delete_data`, `owner_profile`) are in the API: URLs on v1 and `null` on v2.

**Example (v1).**

```text
GET /storage/api/resources/1
→ 200 application/json
{"pk":1,"name":"don01-2024a_0004","owner":"sdktest","owner_profile":"/accounts/profile/sdktest/","resource_type":"I","date_recorded":"2024-03-19T13:30:31+01:00","observation_type":[],"species":[],"tags":[],"url":"/storage/resource/media/1/pfile/","url_original":"/storage/resource/media/1/file/","mime":"image/jpeg","preview_url":"/storage/resource/media/1/pfile/","thumbnail_url":"/storage/resource/media/1/tfile/","update_data":"/storage/resource/update/1/","detail_data":"/storage/resource/detail/1/","delete_data":"/storage/resource/delete/1/","date_recorded_correct":true}
```

**Proposal.** One serializer with the whole resource, the related objects as primary keys (`deployment`, `collections`,
`owner`), and the other shapes built from it. Leave the web-page fields out.

**In the SDK.** `resources.where(deployments=...)` and `where_by_collection()` go the other way: from a deployment or a
collection to its resources. The deployment of one resource cannot be read.

#### 36. Serve the files of a resource with the API token

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The resources API lists resources but does not serve their files. They come from a web view,
`storage/resource/media/<pk>/file/` (and `pfile`, `tfile`), which does not take the API token: with a token, or with no
login at all, it answers `404`, and it answers `404` too when the account has no permission (the view raises `Http404`
instead of `403`), so a missing file and a forbidden one look alike. With a web session it serves the file (checked on
v1 and v2: the original JPEG). `url` is the preview, which does not exist if it was not generated (`404`), and
`preview_url` and `thumbnail_url` fall back to a placeholder that is a static file. Behind no proxy, a development v1
answers `200` with an empty body and an `X-Accel-Redirect` header.

There is a way in without a session, but it is not in the resources API. The view accepts the resource's own token as
`?rt=<token>`, and **the media table of a classification project** (`GET media_classification/api/media/<project_pk>/`)
gives it in the URL of every file: an anonymous `GET` of that URL answers `200` with the file (checked on v1 and v2). So
the token exists and works, but:

- it is only given for the resources of a classification project (the table lists the **final classifications** of the
  project), and the resources API, which is where a caller starts, does not have it;

- it is the resource's `token`, the same one in every table and valid until someone regenerates it with a web action
  *(from the source)*: a link that is leaked keeps working, and the API has no way to revoke or expire it.

**Example (v1).**

```text
GET /storage/resource/media/1/file/
→ 404 text/html  (HTML page: Trapper)

GET /storage/resource/media/1/file/  (no credentials)
→ 404 text/html  (HTML page: Trapper)

GET /media_classification/api/media/1/?deployment=1
→ 200 text/csv  (4 rows)
mediaID,filePath
1,http://localhost:11080/storage/resource/media/1/file/?rt=PloOTdXfQX1WcpbSttiLMA7rqiAaq4R_uINXgqcpB4Q
2,http://localhost:11080/storage/resource/media/2/file/?rt=ZxLeJsOQv68kDqRQqgETeXhVoZK1JyVX6_Pop33d2rk
3,http://localhost:11080/storage/resource/media/3/file/?rt=DdOMul8Ft6ooYG-u5vqTyqRyVYNvmUlMRgyneRchIg4
```

**Proposal.** `GET storage/api/resources/<pk>/file` (and `/preview`, `/thumbnail`), with token authentication, `401`,
`403` and `404` told apart, and the file in the body whatever serves it, for any resource and not only those of a
classification project. Or, at least, give the download URL of a resource in the resources API.

**In the SDK.** For the resources of a classification project, `classification_media.download_project_media_files()`
uses those URLs: only a token, in parallel, with a ZIP if wanted. For any other, `resources.download()` logs in with a
web session (`user_name`/`user_password`), streams the file to disk and retries network failures with tenacity.

#### 37. Do not answer `deployment__isnull` with a `500`

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `ResourceFilter` declares `deployment__isnull = django_filters.BooleanFilter()` and `GET
storage/api/resources?deployment__isnull=true` (or `false`) answers `500` with an **HTML** page, on v1 and v2 (an empty
value is fine). The resources without a deployment cannot be listed.

**Example (v1).**

```text
GET /storage/api/resources?deployment__isnull=true
→ 500 text/html  (HTML page: Ooops)
```

**Proposal.** Fix the filter (it is probably missing its `field_name` and `lookup_expr`, *not checked*), so that it
lists the resources with no deployment, and answer a server error with JSON.

**In the SDK.** `UnknownFilterWarning` names it, and the guide no longer lists it.

#### 38. Read every list filter of a resource the same way

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The list filters take their lists in two ways and fail quietly with the other one (checked on v1 and
v2): `deployments` and `collections` read repeated parameters, `pk` and `locations_map` one string with commas.
`?deployments=1,2` is **ignored** and returns every resource (29 of 29), `?collections=2,3` is a `400`, `?pk=1&pk=2`
keeps one pk, and `?locations_map=1&locations_map=2` finds nothing.

**Example (v1).**

```text
GET /storage/api/resources?deployments=1,2
→ 200 application/json  count 36

GET /storage/api/resources?deployments=1&deployments=2
→ 200 application/json  count 7

GET /storage/api/resources
→ 200 application/json  count 36

GET /storage/api/resources?collections=1,2
→ 400 application/json
{"collections":["Select a valid choice. 1,2 is not one of the available choices."]}
```

**Proposal.** One convention (repeated parameters or commas) for all of them, and a `400` for a value that cannot be
read instead of ignoring it.

**In the SDK.** The list filters accept a list or a comma-separated string and are sent the way Trapper reads each one;
the SDK warns about `locations_map` on v2.

#### 39. Do not turn every model field of a resource into a filter

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Open**

**Problem (v1).** `ResourceFilter` excludes some fields and exposes the rest as filters, so the list accepts `token`,
`file_checksum_hash`, `file_size`, `mime_type` and `deployment` (checked: each one is applied on v1 and v2). `token` is
the secret that gives access to a resource with `?rt=`, and the list filters on it. Meanwhile the useful ones are not
documented.

**Example (v1).**

```text
GET /storage/api/resources?file_size=322
→ 200 application/json  count 18

GET /storage/api/resources?token=x
→ 200 application/json  count 0
```

**Proposal.** List the filters that are meant to exist, drop `token` and `file_checksum_hash`, and answer `400` to the
rest of the parameters (see entry 26).

**In the SDK.** The guide lists the filters each version applies.

#### 40. Add an export endpoint for resources

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** Locations and deployments have `.../export/` (a CSV), and resources do not:
`storage/api/resources/export` and `.../export/` answer `404` on v1 and v2.

**Example (v1).**

```text
GET /storage/api/resources/export/
→ 404 text/html  (HTML page: Trapper)
```

**Proposal.** `GET storage/api/resources/export/`, with the same filters as the list and the same columns as the list,
plus the ones entry 35 asks for.

**In the SDK.** `resources.export()` builds the CSV from the JSON list, so it reads every page.

#### 41. Download a set of resources through the API, asynchronously and by filters

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The files of several resources, those of a deployment, of a collection or of a filtered search, cannot
be asked for together. Two ways exist and neither is an API for resources:

- **The media table of a classification project** (`media_classification/api/media/<project_pk>/`, with the filters of
  the classifications list: deployment, collection, dates, species, ...) gives a URL with the resource's token for each
  file, which can be downloaded with no session (see entry 36). It works for **the resources of a classification project
  only**, and a caller must fetch the table and then make one request per file.

- **Trapper v1's web page** has *Generate data package* for the resources marked in the list (`POST
  storage/resource/data-package/`, with `resources_pks`, `package_name` and `metadata`). Checked on v1 with two
  resources: it answers `{"success": true, "msg": "...your data package is being generated now."}`, a celery task builds
  a ZIP, and the ZIP is served at `/accounts/data-package/<pk>/` with a web session (its files are `<pk>_<name>.<ext>`,
  plus a `00_METADATA.csv` with `metadata`, *from the source*). But it takes a **list of primary keys**, not filters; it
  refuses the whole package above `DATA_PACKAGE_MAX_SIZE`, 10 MB by default (*from the source*: about two hundred
  camera-trap photos); the answer **does not say which package it is** (no id, no task id) and the packages of an
  account are listed only on its profile page *(from the source)*; it takes no token; and **on v2 it does not exist**
  (`404`).

So for a resource that is in no classification project, or for a plain selection, the only way is one request per file
with a web session.

**Example (v1).**

```text
POST /storage/resource/data-package/
→ 403 text/html  (HTML page: Trapper)
```

**Proposal.** An API endpoint, in v1 and v2, that takes the filters of the resource list (`deployments`, `collections`,
`rdate_from`, `tags`, ... or a list of pks), starts the packaging as a background task and answers with a task id; `GET
.../tasks/<id>/` with its state (see #9), and a download link that takes the token once it is ready. No fixed small cap
(or one the answer states), and a `404` that tells a missing file from a permission (entry 36).

**In the SDK.** For the resources of a classification project, `classification_media.download_project_media_files()` and
`download_collection_media_files()`: only a token, in parallel (`parallel=True`), with a ZIP (`compress=True`), choosing
with the filters of the media table. For any deployment or collection, `deployments.download_resources()` and
`collections.download_resources()` (and `resources.download_many()`): one file at a time with a web session, choosing
with the filters of the resource list or a `filter_fn`, skipping what is already on disk, and reporting what failed;
sequential, so slow for thousands of files.

#### 42. Create, update and delete collections, and add or remove their resources, through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Open**

**Problem (v1).** `CollectionViewSet` is read-only: `OPTIONS storage/api/collections` answers `Allow: GET, HEAD,
OPTIONS` on v1 and v2. Creating an empty collection, editing it, deleting it, and adding or removing resources are web
views: `collection/create/`, `collection/update/<pk>/`, `collection/delete/<pk>`, `collection/append/` and
`collection/resource-delete/<pk>/` *(from the source, not tried on a server)*. The delete is a `BaseDeleteView`, which
deletes on a `GET` (see #13). The only way to create a collection **with** data is a package (entry 46).

**Example (v1).**

```text
OPTIONS /storage/api/collections/1
→ 200  Allow: GET, HEAD, OPTIONS

POST /storage/api/collections
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST storage/api/collections`, `PATCH`/`PUT`/`DELETE storage/api/collections/<pk>`, and `POST`/`DELETE
storage/api/collections/<pk>/resources`, with token authentication and the permissions the web views check. Fields:
`name`, `description`, `status`, `managers`.

**In the SDK.** None for these. A collection with resources can be created from a package (`get_uploader()` and
`collections.trigger_collection()`, see entry 46).

#### 43. Return every field of a collection, and how many resources it has

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `GET storage/api/collections` gives nine keys (checked on v1 and v2): `pk`, `name`, `owner`,
`owner_profile`, `status`, `description`, `update_data`, `detail_data` and `delete_data`. The model has more, and the
list filters on some of them (`period_begin`, `period_end`, `cs_deployment`, `is_complete_cs_collection`, `managers`,
`members`, all applied on v1 and v2), but none is returned: not `date_created`, `period_begin`, `period_end`, `bbox`,
`managers`, `members` or the **number of resources**, which takes a request to `storage/api/resources/collection/<pk>`
to know. The last four keys are for the web page: URLs on v1 and `null` on v2, and on v1 `delete_data` has no trailing
slash (`/storage/collection/delete/2`) unlike the others.

**Example (v1).**

```text
GET /storage/api/collections/1
→ 200 application/json
{"pk":1,"name":"Doñana primavera 2024","owner":"sdktest","owner_profile":"/accounts/profile/sdktest/","status":"Private","description":"","update_data":"/storage/collection/update/1/","detail_data":"/storage/collection/detail/1/","delete_data":"/storage/collection/delete/1"}
```

**Proposal.** Return the fields of the model, the related objects as primary keys, and a `resources_count`, and leave
the web-page fields out.

**In the SDK.** The number of resources is `resources.get_by_collection(pk, page_size=1).pagination.count`; the other
fields cannot be read.

#### 44. Give the collection endpoints one shape

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** Three endpoints list collections and answer in three forms (checked on v1 and v2).
`storage/api/collections` and `collections_ondemand` are paginated with the nine fields; `collections_map` has the same
fields but is **one plain list** and ignores `page_size`; `collections_append` is a plain list of only `pk` and `name`.
`collections_map/<pk>` answers the detail too, and `collections/<pk>/` with a trailing slash is a `404` (see
#21).

**Example (v1).**

```text
GET /storage/api/collections
→ 200 application/json  paged, count 8, row keys: ['delete_data', 'description', 'detail_data', 'name', 'owner', 'owner_profile', 'pk', 'status', 'update_data']

GET /storage/api/collections_map
→ 200 application/json  a plain list of 8; first: {"pk": 8, "name": "chk13-collection", "owner": "sdktest", "owner_profile": "/accounts/profile/sdktest/", "status": "Private", "description": "", "update_data": "/storage/collection/update/8/", "detail

GET /storage/api/collections_append
→ 200 application/json  a plain list of 8; first: {"pk": 8, "name": "chk13-collection"}

GET /storage/api/collections_ondemand
→ 200 application/json  paged, count 0, row keys: []
```

**Proposal.** One shape (the paginated one) for all, `fields` to choose what a caller needs, and the same endpoints in
v1 and v2.

**In the SDK.** `where_map()`, `get_append()` and the others wrap the plain list as one page, and `where_ondemand()`
raises `UnsupportedVersionError` on v2.

#### 45. Reject a collection `status` that does not exist

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `status` is a plain `django_filters.Filter()` on the collection list: it compares the text as it is,
in upper and lower case, and a value that does not exist is an **empty result with a `200`**, not an error (checked on
v1 and v2: `?status=private` and `?status=Bogus` give 0 collections, `?status=Private` gives them). The valid values
(`Private`, `OnDemand`, `Public`, `Archived`) are listed nowhere in the API. And `pk` reads a list as one string with
commas (`?pk=2,1`) and keeps one pk when it is repeated (`?pk=2&pk=1`), unlike `owners` and `research_projects`; see
#38.

**Example (v1).**

```text
GET /storage/api/collections?status=Bogus
→ 200 application/json  count 0

GET /storage/api/collections?status=private
→ 200 application/json  count 0

GET /storage/api/collections?status=Private
→ 200 application/json  count 8
```

**Proposal.** A `ChoiceFilter` for `status` (a `400` with the valid ones), and one convention for the lists.

**In the SDK.** `CollectionStatus` resolves `status` in any case and raises `ValueError` listing the valid values; `pk`,
`owners`, `research_projects` and `locations_map` accept a list or a comma-separated string and are sent the way Trapper
reads each one; `UnknownFilterWarning` names what the list ignores (`locations_map` is ignored on v2).

#### 46. Create a collection from a package through the API, and follow the task

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** A collection with its resources is created from a package: a YAML and a ZIP uploaded to the account's
`collections/` folder, and `POST storage/api/collection/process/` to process them (checked on v1 and v2). The answer is
`200` with a `task_id` and the collection appears seconds later, but:

- **Nothing says when the task ends or how**: no endpoint for its state (#9). A file that is skipped (an identical one,
  or an extension Trapper does not accept) goes only to a `.log` next to the ZIP *(from the source)*.

-  On v2 the **first call can answer `404`** ("The requested files were not found in your upload directory") because the
  uploaded files are moved into place a moment after the upload ends (seen once in a handful of runs). v1 answers the
  same with another message.

- The request names the files by their names in a folder of the account: no way to say which upload they are. The YAML
  needs a **classification** project (`project_id`) and deployments that exist, with the same timezone; a problem is a
  `400` with the details in `data.errors`, but the format itself is in `collection_schema.yaml`, not in the API.

**Example (v1).**

```text
POST /storage/api/collection/process/
→ 404 application/json
{"data":{"message":"The requested files are not available on the FTP server.","errors":null,"task_id":null}}
```

**Proposal.** `GET .../tasks/<id>/` with the state and the per-file errors, an upload that is complete (and visible)
when its last request answers, and the schema of the YAML served by the API.

**In the SDK.** The task cannot be followed: the SDK waits until the collection is listed.

#### 47. Read the boolean parameters of the media table as booleans

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `GET media_classification/api/media/<project_pk>/` reads `trapper_url`, `trapper_url_token`,
`private_human` and `private_vehicle` with `query_params.get(name, "True") == "True"`: only the exact text `True` is
true, and `true`, `1` or any other text is **false, with no error** (checked on v1 and v2, project 2, which has two
images of humans: by default 26 files are public and 2 private, with `private_human=True` the same, and with
`private_human=true` or `False` all 28 are public; `trapper_url_token=false` takes the token out of every URL). Every
other boolean filter of the API accepts `true`/`false`, and a client that sends a boolean the usual way (Python's `True`
is sent as `true`) gets the **opposite** of what it asked: `private_human=True` shows the files of the humans.

**Example (v1).**

```text
GET /media_classification/api/media/1/?private_human=True
→ 200 text/csv  (26 rows: filePublic true 24, false 2)

GET /media_classification/api/media/1/?private_human=true
→ 200 text/csv  (26 rows: filePublic true 26, false 0)
```

**Proposal.** Read them like the filters of the same endpoint (`true`/`false`, any case), answer `400` for a value that
is neither, and drop `trapper_url` or make it work.

**In the SDK.** `private_human`, `private_vehicle`, `trapper_url` and `trapper_url_token` are sent as the text
`True`/`False` whatever boolean (or `true`/`false` text) the caller gives, and anything else is a `ValueError`.

#### 48. Answer an empty media or results table with an empty list, not a `400`

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `media_classification/api/media/<project_pk>/` and
`media_classification/api/classifications/results/<project_pk>/` answer `400 ["Empty queryset or you have no permission
to access the requested objects."]` when the filters leave no row (checked on v1 and v2: `?rdate_from=2030-01-01`),
while the list of classifications with the same filter answers `200` with `count: 0`. It is the same problem as #31, in
two more endpoints: a filter that matches nothing and a missing permission look alike.

**Example (v1).**

```text
GET /media_classification/api/classifications?project=1&rdate_from=2030-01-01
→ 200 application/json  count 0

GET /media_classification/api/media/1/?rdate_from=2030-01-01
→ 400 application/json
["Empty queryset or you have no permission to access the requested objects."]
```

**Proposal.** As in #31: `200` with the header row only, and `403` for a missing permission.

**In the SDK.** The results and media components read this `400` as an empty result (`get_*`, `where_*`, `export_*` and
the downloads), which hides a missing permission too: the two cannot be told apart.

#### 49. Let the media table be read in pages

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The media table is built in memory and sent as **one gzip CSV with every row**: `page` and `page_size`
are ignored, and `page=2` answers the same rows as `page=1` (checked on v1 with the first dataset: 26 rows with
`page_size=5`). **The other tables do the same**: the results (`classifications/results/<project_pk>/`, see #55), the AI
results (`ai-classifications/results/<project_pk>/`) and the trap rates (`classifications/results/agg/<pk>/`, whose rows
also come in a different order on each request). The request for a project with many resources takes as long as the
whole table, with no way to ask for a part of it, and the client cannot tell how big the answer will be beforehand. The
list of classifications, which has the same filters, is paginated. `wildintel-zooniverse` says in its code that for a
very large collection (R0038, about 876,000 images) one request takes longer than the client's timeout, so it asks one
deployment at a time *(its own comment, not checked here)*.

**Example (v1).**

```text
GET /media_classification/api/media/1/?page_size=5&page=2
→ 200 text/csv  (26 rows)
```

**Proposal.** Paginate it like the other lists (with `count`), or document a limit and give a `Link`/`next` header.

**In the SDK.** Filtering by `deployment` and by `collection` makes the answer smaller, one deployment at a time. The
guide says that paging is ignored. *(Not checked: how long a table of tens of thousands of rows takes.)*

#### 50. Say in the media table what each image shows, and fill `exifData`

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** A row of the media table has eleven columns (`mediaID`, `deploymentID`, `captureMethod`, `timestamp`,
`filePath`, `filePublic`, `fileName`, `fileMediatype`, `exifData`, `favorite`, `mediaComments`; the same on v1 and v2)
and nothing about what is in the file: not the observation type, the species, the count or a bounding box. Yet the table
is filtered by them (`species`, `observation_type`, `sex`, `age`) and `private_human` uses the observation type to hide
a file. To know what an image shows, a client asks the results table (`classifications/results/<pk>/`) and joins the two
by `mediaID`. And `exifData` is always empty: in the source the column is created with `None` for every row.

**Example (v1).**

```text
GET /media_classification/api/media/1/?deployment=1
→ 200 text/csv
mediaID,deploymentID,captureMethod,timestamp,filePath,filePublic,fileName,fileMediatype,exifData,favorite,mediaComments
1,don01-2024a,activityDetection,2024-03-19T13:30:31+0100,http://localhost:11080/storage/resource/media/1/file/?rt=PloOTdXfQX1WcpbSttiLMA7rqiAaq4R_uINXgqcpB4Q,true,don01-2024a_0004,image/jpeg,,false,""
```

**Proposal.** An option to add `observationType` and `scientificName` to the media rows, or one table with the media and
its observations, and either fill `exifData` or drop the column.

**In the SDK.** The guide has the join by `mediaID` (the media table with `where_project_media()`, and the results with
`where_project_results()`).

#### 51. Filter by the collection's own pk, not by its link to the classification project

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**. With dataset 1 the link pks equal the collection pks, so the example shows the two fields; the
mismatch was seen on another project

**Problem (v1).** The `collection` filter of the classification endpoints (the list, the results table and the media
table) takes the pk of the **link between the project and the collection** (`ClassificationProjectCollection`), not the
pk of the storage collection that a user knows, and no endpoint says so. Checked on v1: a project with links 3 and 4, to
the collections 2 and 3: `?collection=2` is a `400` ("Select a valid choice. 2 is not one of the available choices"),
and `?collection=3`, which a user takes for collection 3, answers the files of **link 3, that is of collection 2** (20
rows instead of 8), with no error. On the v2 test data both pks are equal, so the mistake does not show there. Without
`project` in the query, the list answers the same `400` for `deployment` and `collection` (the choices are those of the
project), which reads as if the pk did not exist.

**Example (v1).**

```text
GET /media_classification/api/project/1/collections
→ 200 application/json
{"pagination":{"page":1,"page_size":10,"pages":1,"count":2},"results":[{"pk":1,"collection_pk":1,"name":"Doñana primavera 2024","status":"Private","is_active":true,"detail_data":"/storage/collection/detail/1/","classify_data":"/media_classification/classify/1/1/","approved_count":16,"classified_count":18,"total_count":18},{"pk":2,"collection_pk":2,"name":"Sierra Morena primavera 2024","status":"Pr…
```

**Proposal.** Accept the collection's pk, which is what the rest of the API calls `collection`, and put the project in
the message of the `400`.

**In the SDK.** `where_collection_media()` and `get_collection_media()` translate the collection's pk into its link;
`where_project_media(collection=...)` and `where_project_results(collection=...)` take the link's pk as they are given.

#### 52. Make `private_species` of the media table work

**Labels:** bug, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** `private_species` is meant to hide the files of some species, like `private_human` and
`private_vehicle`, and the view reads it with `query_params.getlist("private_species", [])`. But `GET
media_classification/api/media/<project_pk>/` answers **`500`** for any value (checked on v1 and v2, project 2:
`?private_species=1`, `=1&private_species=2`, `=999999` and an empty `?private_species=`), while the same request
without it answers the table. The cause was not found: the values arrive as text and are compared with the `speciesID`
column of the table (`is_in(private_species)`), which could be the mismatch *(a guess, not checked)*. A caller has no
way to hide a species.

**Example (v1).**

```text
GET /media_classification/api/media/1/?private_species=3140
→ 500 text/html  (HTML page: Ooops)
```

**Proposal.** Convert the values to the type of the column, reject a value that is not a species pk with a `400`, and
answer the table.

**In the SDK.** The guide says not to use it. To hide a species, filter the rows on the client with the results table
(the observation type and the species of each `mediaID`) and leave those files out of the download.

#### 53. Create, update and approve classifications through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The classification list and the user classification list answer `Allow: GET, HEAD, OPTIONS` on v1 and
v2, and the only write in all of `media_classification/api` is `POST classifications/import/`. To classify a resource,
correct a species or approve a result there are the web views (`classify/<pk>/`) and nothing else. The one
script-friendly way to change what exists is the import: export the results table with `camtrapdp=False`, edit it and
import it with its `_id` column. That has limits: it only **updates** classifications that already exist (an `_id` that
is not one of the project's is rejected), it runs in the background with no way to follow it (#9), and an invalid table
is a bare `500` (#10). A script that classifies, for example a model that proposes a species, has to build a CSV for it.

**Example (v1).**

```text
OPTIONS /media_classification/api/classifications/1
→ 200  Allow: GET, HEAD, OPTIONS

PATCH /media_classification/api/classifications/1
→ 405 application/json  {"detail":"Method \"PATCH\" not allowed."}
```

**Proposal.** `POST`/`PATCH` on a classification (its observations and its approval), with the permissions of the web
view, and a `400` with the errors in JSON.

**In the SDK.** `classification_results.import_classifications()`: the guide describes the export, edit and import
cycle. It cannot create a classification for a resource that has none.

#### 54. Return in the classification list the fields the results table has

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** A row of the list has in `dynamic_attrs` the attributes of the project's classificator
(`observation_type`, `species`, `count` and, when the classificator has them, `sex` and `age`), each one as `{"value":
<text>}`: the count is the text `"1"` and the species a name (`"Red deer (Cervus elaphus)"`), not a primary key. What
the results table carries besides is missing: `lifeStage`, `behavior`, `individualID`, the classification method, who
and when, the probability and the comments (the boxes are a separate `bboxes`). The row has no primary key of the
project either, only its name in `classification_project`, and its `collection` is the pk of the link with the project
(#51). A client that wants to show or edit a classification has to ask the results table and join it with the list by
`_id` (which is the `pk` of the list row, checked) or by `mediaID`.

**Example (v1).**

```text
GET /media_classification/api/classifications/2
→ 200 application/json
{"pk":2,"resource":{"pk":2,"name":"don01-2024a_0003","resource_type":"I","thumbnail_url":"/storage/resource/media/2/tfile/","url":"/storage/resource/media/2/pfile/","mime":"image/jpeg","date_recorded":"2024-03-22T21:33:29+01:00","deployment":1,"deployment_id":"don01-2024a"},"collection":1,"updated_at":"2026-11-25T13:55:08.890752Z","is_setup":false,"static_attrs":{},"dynamic_attrs":[{"observation_type":{"value":"animal"},"species":{"value":"Iberian lynx (Lynx pardinus)"},"count":{"value":"2"},"sex":{"value":"female"},"age":{"value":"adult"}}],"status":true,"status_ai":false,"classified":true,"classified_ai":true,"classification_project":"Mamíferos de Doñana y Sierra Morena","detail_data":"/storage/resource/detail/2/","delete_data":"/media_classification/classification/delete/2/","classify_data":"/media_classification/classify/2/","update_data":"/storage/resource/update/2/","bboxes":true}

GET /media_classification/api/classifications/results/1/?camtrapdp=False
→ 200 text/csv  (32 columns)
observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,classificationProbability,observationTags,observationComments,countNew,englishName,bboxes,_id
```

**Proposal.** The attributes as typed values (the count a number, the species with its pk), the fields the results table
has, and the pk of the project.

**In the SDK.** The guide says which one to use for what: the results table to know what an image shows.

#### 55. Document the format of the results table that can be imported, and what `observationID` is

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** `GET classifications/results/<project_pk>/` answers two formats (checked on v1 and v2: the same
columns on both). With `camtrapdp=True`, **the default**, there are 28 columns and no `_id`; with `camtrapdp=False`
there are 32: `_id`, `countNew`, `englishName` and `bboxes` are added. The import requires `_id`, so the table you get
by default cannot be imported again, and nothing in the API says that the other format is the one for that. The table
has two identifiers and they are not explained: `_id` is the pk of the final classification (it equals the `pk` of the
list row, checked: 5 and 5 on v1, 6 and 6 on v2), and `observationID` is **only the position of the row in the table
that was asked** (in the source it is a counter from 1 that is reset after the rows are sorted; checked on v2: the same
observation is 4 in the whole table and 1 with `sex=male`, while its `_id` stays 6; on v1 it is also 4 with
`camtrapdp=False` and 28 with `camtrapdp=True`). It is not a key, it changes with every filter and format, and the list
does not have it. `_id` is the classification's, not the observation's: **two observations of one image share it**
(checked on v1 and v2: a rabbit and a lynx in one image are two rows with `_id` 6), so an observation has no identifier
at all. The table also ignores `page` and `page_size`, like the media table (#49): `page_size=5` and `page=2` return the
same 28 rows.

**Example (v1).**

```text
GET /media_classification/api/classifications/results/1/?camtrapdp=True
→ 200 text/csv  (28 columns)
observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,classificationProbability,observationTags,observationComments

GET /media_classification/api/classifications/results/1/?camtrapdp=False
→ 200 text/csv  (32 columns)
observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,classificationProbability,observationTags,observationComments,countNew,englishName,bboxes,_id
```

**Proposal.** Say which format is the one to import (or give a single format that serves to read and to import), explain
the two identifiers (or do not put a row counter in a column called `observationID`), and paginate it.

**In the SDK.** `ClassificationResultRecordCamtrapDP` and `ClassificationResultRecordTrapper` are the two formats, and
the guide says to use `camtrapdp=False` for the cycle of exporting, editing and importing.

#### 56. Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The boxes of an observation are stored differently: Trapper v1 keeps a **list of boxes** (`[[x, y, w,
h], [x, y, w, h]]`), v2 **one box**, `[x, y, w, h]`, "for the first occurrence of given object" (the comment of its
model). `GET classifications/results/<project_pk>/` reads each its own way, and a row with the other shape makes the
default format (`camtrapdp=True`) answer **`500` for the whole project**: v2 with `[[x, y, w, h]]` (a polars
`ComputeError: error deserializing JSON ... as numeric` in `_process_bboxes`) and v1 with `[x, y, w, h]` (checked on
both, writing rows from a shell, which skips the forms; whether the web form, the import or the AI worker check the
shape was not checked). The `camtrapdp=False` format passes the text as it is stored and keeps working. In the default
format v1 gives **one row per box, each with `count` 1** (an observation of `count` 2 with two boxes is two rows), and
v2 one row per observation: the same data, a different table.

**Example (v1).**

```text
GET /media_classification/api/ai-classifications/results/1/
→ 200 text/csv  (2 rows)
mediaID,bboxX,bboxY,bboxWidth,bboxHeight
1,0.1,0.1,0.3,0.3
2,0.5,0.5,0.2,0.2

GET /media_classification/api/classifications/results/1/?camtrapdp=False
→ 200 text/csv  (26 rows)
_id,bboxes
1,[]
2,[]
3,[]
```

**Proposal.** One shape, documented, in both versions; reject a wrong one when it is saved; and give the row with a bad
value as an error of its own instead of a `500` for every other row of the project.

**In the SDK.** The guide has the table of boxes per version. `ClassificationResultRecordTrapper` reads both shapes (the
v1 list and the v2 box) as a list of `BBox`, and the row class is picked by the `_id` column, so a row it cannot read is
an error and not a row of the wrong class.

#### 57. Do not fetch the Camtrap DP schema from the internet in every classification import

**Labels:** bug, api  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v1:** **Not checked**

**Problem (v1).** Not checked on v1. The classification import validates the table against the Camtrap DP schema too;
whether v1 downloads it from GitHub on every import, as v2 does, was not checked.

**Proposal.** Ship the schema with Trapper (or cache it), and answer the failure through the task state (#9).

**In the SDK.** None: the import returns the message and the `task_id`, and the failure can only be seen in the task
result, or because the classifications did not change.

#### 58. Answer `classified` and `classified_ai` in the results and media tables

**Labels:** bug, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Does not happen**

**Problem (v1).** It does not happen on v1: `classified` and `classified_ai` are answered by the list and by the results
and media tables.

**Example (v1).**

```text
GET /media_classification/api/classifications/results/1/?classified=true
→ 200 text/csv

GET /media_classification/api/classifications?classified=true
→ 200 application/json  count 25
```

**Proposal.** Add the annotations to the two views, or take the filters out of those endpoints.

**In the SDK.** The guides say it. *(No workaround: filter on the client with the list, which has them.)*

#### 59. Call the filter for an approved classification the same in v1 and v2

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The filter for "approved" is `approved` on v2 and `status` on v1, in the list, the results table and
the media table (checked in the three, on both versions: `approved=true` gives 24 of 28 on v2 and the 28 on v1,
`status=true` the reverse). The version that does not know a name ignores it **without an error** and returns everything
(#38), and the field of the row is `approved` in v2 and `status` in v1 too. A script written for one version silently
stops filtering on the other.

**Example (v1).**

```text
GET /media_classification/api/classifications?approved=true
→ 200 application/json  count 36

GET /media_classification/api/classifications?status=true
→ 200 application/json  count 22

GET /media_classification/api/classifications
→ 200 application/json  count 36
```

**Proposal.** The same name in both, and the old one kept as an alias for a while.

**In the SDK.** `approved=True` is sent as `status` on v1, so the one name works on both; `status` on v2 and any other
name the server version ignores are warned about (`UnknownFilterWarning`).

#### 60. Make `approved` work in the AI results table of v2

**Labels:** bug, api  
**Fixed by the SDK:** partly (it could do it fully)  
**On v1:** **Does not happen**

**Problem (v1).** It does not happen on v1: the AI results table answers `approved`.

**Example (v1).**

```text
GET /media_classification/api/ai-classifications/results/1/?approved=false
→ 200 text/csv
```

**Proposal.** Add the annotation to `AIClassificationResultsView`, or filter on `is_approved` of the derived final one.

**In the SDK.** `export(approved=...)` on v2 emits an `UnknownFilterWarning` before the request. *(No workaround for the
filter itself: filter the list.)*

#### 61. Return the same fields in the AI classification list of v1 and v2

**Labels:** api, consistency  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Does not happen**

**Problem (v1).** It does not happen on v1: the AI list has `owner`, `owner_profile`, `classification` and `created_at`
(it is v2 that dropped them).

**Example (v1).**

```text
GET /media_classification/api/ai-classifications
→ 200 application/json  keys: ['ai_provider', 'approved', 'classification', 'collection', 'created_at', 'delete_data', 'detail_data', 'dynamic_attrs', 'owner', 'owner_profile', 'pk', 'resource', 'static_attrs', 'updated_at']
```

**Proposal.** Return the same fields in both (`owner` = who requested the run, `created_at`).

**In the SDK.** Those fields are optional (`None` on v2).

#### 62. Use one scale for the confidence of an AI classification

**Labels:** api, consistency  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The `confidence` filter reads a fraction (`confidence=0.9`, both versions; `90` gives nothing). The
list gives it as a fraction in v1 (`"classification_confidence": "0.93"`, a string) and as a percentage in v2, inside
each attribute (`"species": {"value": "...", "confidence": 93.0}`), with no `classification_confidence`.

**Example (v1).**

```text
GET /media_classification/api/ai-classifications
→ 200 application/json
{"dynamic_attrs": [{"observation_type": "animal", "species": "European rabbit (Oryctolagus cuniculus)", "count": "1", "sex": "unknown", "age": "unknown", "classification_confidence": "0.93"}]}

GET /media_classification/api/ai-classifications?confidence=0.9
→ 200 application/json  count 1

GET /media_classification/api/ai-classifications?confidence=90
→ 200 application/json  count 0
```

**Proposal.** One scale (a fraction, as the filter and the Camtrap DP `classificationProbability`) and a number, not a
string.

**In the SDK.** `classification_confidence` is the fraction as text (`"0.93"`) on both versions.

#### 63. Filter the user and AI lists by deployment or collection without the project

**Labels:** api, usability  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `deployment` and `collection` of the user and AI lists are checked against the deployments and
collections of `project`. Without `project`, v1 answers `404 No ClassificationProject matches the given query` and v2
`400 Select a valid choice. 3 is not one of the available choices` — both read as if the deployment did not exist. The
final classification list (`classifications`) does the same.

**Example (v1).**

```text
GET /media_classification/api/user-classifications?deployment=3
→ 404 application/json
{"detail":"No ClassificationProject matches the given query."}

GET /media_classification/api/user-classifications?deployment=3&project=1
→ 200 application/json  count 3
```

**Proposal.** Check them against what the user can see when there is no `project`, or answer a `400` that names
`project`.

**In the SDK.** A `ValueError` that asks for `project`, before the request.

#### 64. Apply the same filters to the user and AI lists in v1 and v2

**Labels:** api, consistency  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** In v1 the AI list applies only `project`, `deployment`, `collection`, `ftype`, `species`,
`observation_type`, `bboxes`, `approved`, `confidence` and `ai_provider` (and custom attributes); `owner`, `user`,
`feedback`, `locations_map`, `rdate_*`, `rtime_*`, `sex` and `age` are ignored **without an error**
(`rdate_from=2030-01-01` returns every row). The v1 user list has no `sex`, `age`, `classified` or `classified_ai`. v2
applies all of them.

**Example (v1).**

```text
GET /media_classification/api/ai-classifications?rdate_from=2030-01-01
→ 200 application/json  count 2

GET /media_classification/api/user-classifications?rdate_from=2030-01-01
→ 200 application/json  count 0
```

**Proposal.** The same filters in both (v2's set), or a `400` for an unknown one.

**In the SDK.** `UnknownFilterWarning` for a filter the server's version does not apply.

#### 65. Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null`

**Labels:** api, cross-cutting  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The results tables read `camtrapdp` with `== "True"`: `camtrapdp=true` (what most HTTP clients send
for a boolean, the SDK included) gives Trapper's format. The same as the media table (entry 47). And the user and AI
lists write a missing species as the text `"None"` (`str(None)`), in v1 and v2.

**Example (v1).**

```text
GET /media_classification/api/classifications/results/1/?camtrapdp=true
→ 200 text/csv  (32 columns: observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,indi…)

GET /media_classification/api/classifications/results/1/?camtrapdp=True
→ 200 text/csv  (28 columns: observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,indi…)
```

**Proposal.** Read booleans with the same parser as the filters (`true`/`false`/`1`/`0`), and send `null` for no
species.

**In the SDK.** `camtrapdp` is sent as `True`/`False`; `"None"` is read as `None`.

#### 66. Read the list parameters of the data package (`keywords`, `licenses`, `private_species`)

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `ResultsDataPackageGeneratorParams` types `keywords`, `licenses` and `private_species` as `List`, but
`AbstractParams.from_query_params` reads one text per parameter (`query_params.get`) and `List("a")` fails, so the text
is kept. Every request with them fails (checked, v1 and v2): `keywords=a` → `400 'a' is not of type 'array'`,
`licenses=x` → `400 'str' object has no attribute 'name'`, `private_species=3` → `400 'is_in' cannot check for
List(String) values`. The package can only have the research project's keywords and `private` licenses.

**Example (v1).**

```text
GET /media_classification/api/package/1/?keywords=a
→ 400 application/json
{"data":{"message":"Bad request","errors":"[package-error] The data package has an error: descriptor is not valid (The data package has an error: 'a' is not of type 'array' at property 'keywords')","package":null}}

GET /media_classification/api/package/1/?private_species=3
→ 400 application/json
{"data":{"message":"Bad request","errors":"'is_in' cannot check for List(String) values in Int32 data","package":null}}
```

**Proposal.** Read them with `query_params.getlist` (repeated parameters, or comma-separated), and `licenses` as names
of licenses.

**In the SDK.** A `ValueError` that says so, before the request.

#### 67. Make `release` and `get_released` of the data package work, and never cache two packages for one key

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Not checked**

**Problem (v1).** Not checked on v1. The API builds and caches packages the same way (`UserDataPackage`); whether
`get_released` and the cache key behave as on v2 was not tried.

**Proposal.** `get_released` with no release: say so (`404`) instead of building one; use `filter(...).first()` (or a
unique constraint) for the cache; let the API release a package as `CLASSIFICATION_RESULTS`.

**In the SDK.** The error says what happened and that an admin has to delete one; the docs warn.

#### 68. Do not fail the data package of a project with no admin

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** On v1 the package's `contributors` are the admins of the classification project
(`classification_project_roles` with role admin). A project with none answers `400 [package-error] ... [] should be
non-empty at property 'contributors'`, which does not say what to do. Also, the download URL answers `200` with an empty
body and `X-Accel-Redirect` when Trapper is not behind its nginx.

**Example (v1).**

```text
GET /media_classification/api/package/<pk>/   (a classification project with no admin role)
→ 400 application/json
{"data": {"message": "Bad request", "errors": "[package-error] ... [] should be non-empty at property 'contributors'",
          "package": null}}
```

**Proposal.** Fall back to the project's owner (or the research project's), or answer a `400` that names the cause.

**In the SDK.** The error adds "give the project an admin role"; the download says when there is no proxy.

#### 69. Limit the sequences to what the user can see, and fix their `search`

**Labels:** bug, security, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `SequenceViewSet.get_queryset` returns `Sequence.objects.all()`: any user with a token sees every
sequence of the server and the PKs of their resources (checked, v1 and v2, with a user with no role: 14 and 23
sequences). Its `search_fields` has `name`, which a sequence does not have: `?search=` answers `500`. `deployment` reads
only comma-separated PKs (a repeated parameter keeps one), unlike the other list filters.

**Example (v1).**

```text
GET /media_classification/api/sequences  (as plainuser)
→ 200 application/json  plain list of 36

GET /media_classification/api/sequences?search=x
→ 500 text/html  (HTML page: Ooops)
```

**Proposal.** Filter by the classification projects the user can see; drop `name` from `search_fields`; accept repeated
`deployment`; `distinct()` the resources.

**In the SDK.** `search` is warned about; `deployment` is sent comma-separated; `resources` without repeats.

#### 70. Do not show every account and its email to every user, and let the user list be filtered

**Labels:** security, privacy, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `UserViewSet` returns `User.objects.all()` with `email` to any authenticated user (checked, v1 and v2,
with a user with no role: the 5 accounts and their emails). It has no filter and no `search`: every parameter is ignored
without an error, so finding one user means reading them all.

**Example (v1).**

```text
GET /accounts/api/users  (as plainuser)
→ 200 application/json  6 rows; first: {"pk": 2, "username": "rp_staff", "first_name": "Rp Staff", "last_name": "", "email": "rp_staff@example.org", "name": "rp_staff"}

GET /accounts/api/users?username=ana  (as plainuser)
→ 200 application/json  count 6
```

**Proposal.** Show the email only to the user itself and to admins (or the members of shared projects); add `username`
and `search` filters.

**In the SDK.** `UnknownFilterWarning` for any filter; the docs show a client-side lookup.

#### 71. Order every list by a unique key, so that its pages do not repeat or skip rows

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The final classification list (`media_classification/api/classifications`) has no ordering: the view
does not order it, the model has no `ordering`, and `ordering=` is ignored. Postgres gives each page in its own order,
so paging repeats some rows and skips others (checked: v1 55 rows paged by 10 → 54 different; v2 43 by 3 → 38).
`page_size` is capped at 500. With the second test dataset (more than 500 rows) also the user classification list (v1
600 rows paged by 10 → 596 different; v2 → 562), the AI classification list on v1 (54 → 53), the resource list on v1
(640 → 629) and the resources of a collection (`storage/api/resources/collection/<pk>`, 540 rows paged by 10: v1 517
different, v2 530).

**Example (v1).**

```text
GET /media_classification/api/classifications   (dataset 1, 36 rows, read in pages of 3)
→ 36 rows, 36 different this time

With the second dataset (600 user classifications, pages of 10):
GET /media_classification/api/user-classifications?page=1..60&page_size=10
→ 600 rows read, 596 different: 4 rows came twice and 4 others never came. (Checked on 25 Nov.)
```

**Proposal.** Order every list by a unique key, or add `pk` as the last key of its ordering. The new API's `sort_by`
already lets a client do it (`?sort_by=pk` pages without repeats).

**In the SDK.** These lists (classifications, resources and the resources of a collection, species, user and AI
classifications) are read in pages of 500 (one request when it fits), also by `export()`; a longer one drops the
repeated rows and warns (`UnstableOrderWarning`): the rows a page skipped cannot be read.

#### 73. Link each collection of a package to its own classification project

**Labels:** bug  
**Fixed by the SDK:** no (it could do it fully)  
**On v1:** **Open**

**Problem (v1).** A collection package (YAML) may define several collections, each with its own `project_id`. The
validation (`collection_upload.py`, `clean_project`) keeps a single `self.classification_project`, overwritten for each
collection, and the import then links **every** collection to the project of the last one (checked on v1 and v2: two
collections with `project_id` A and B both ended linked to B, with all 640 classifications in B).

**Example (v1).**

```text
collections.yaml (one package, two collections):
  collections:
    - name: A
      project_id: 1
    - name: B
      project_id: 2
POST /storage/api/collection/process/
→ 200 {"data": {"message": "...", "task_id": "..."}}; both A and B end up linked to project 2.
  (Checked on 25 Nov with dataset 2: 640 classifications, all in the second project.)
```

**Proposal.** Keep the project per collection definition.

**In the SDK.** The docstring of `collections.trigger_collection()` says to put one collection per package.

#### 74. Do not drop rows from a list when its cached count is stale (v1)

**Labels:** bug, cache  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** A classification project created through the web form (`media_classification/project/create/`) can be
missing from `media_classification/api/projects` right after, and older ones too: the list returns as many rows as its
cached `count` says (#78), so when projects are added the oldest fall out of it for up to an hour (first seen as 1
project listed of 6, all 6 after `cache.clear()`; re-checked on 2026-11-25: 18 projects, 16 listed, the two oldest
missing). A script that creates a project and looks it up in the list does not find it, and creates it again. It is not
particular to this list: every paged list of v1 does it (#78).

**Example (v1).**

```text
GET /media_classification/api/projects   (18 projects in the database, count cached at 16)
→ 200 {"pagination": {"count": 16, ...}, ...}: 16 projects; the two oldest are missing until the cache expires
  (after cache.clear(): 18). (Checked on 25 Nov.)
```

**Proposal.** Slice the page with the real queryset, not the cached count, and bump the cache version when a row is
created (as the collection upload does). See #78.

**In the SDK.** `classification_projects.create()` returns the project it created; the docs say not to look it up in the
list right after. A project already cut from the list cannot be read through it until the cache expires.

#### 75. Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2)

**Labels:** bug, data integrity  
**Fixed by the SDK:** yes  
**On v1:** **Partly**

**Problem (v1).** The import (`tasks/classification_import.py`) still says the v1 shape in its comment (`[[0.1, 0.2,
0.3, 0.4], [0.5, 0.6, 0.7, 0.8]]`), declares the column as a bare `ArrayField` and stores whatever `json.loads` gives. A
single row imported in the v1 shape makes **every** export of the project fail: the results
(`classifications/results/<pk>/`) answer `500` (`polars ComputeError: error deserializing value "Array([...])" as
numeric`) and the data package `400`, for every user, and no API can repair the row. A cell that is not JSON is dropped
without a word (v1 and v2).

**Proposal.** Validate the shape of each cell on import (and reject the row, or split a list of boxes into
observations), fix the comment, and make the export skip or report a bad row instead of failing the project.

**In the SDK.** `classification_results.import_classifications()` checks the `bboxes` column before sending
(`check_table=True`): one flat box per row on v2, a list of boxes on v1, valid JSON on both; otherwise `ValueError`
naming the rows.

#### 76. Let the experts and collaborators of a classification project import their classifications, or say why not

**Labels:** api, permissions, errors  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The classification import (`media_classification/api/classifications/import/`) offers in its `project`
field only the projects the account **administers**. An expert or a collaborator of the project (checked on v1 and v2
with the first test dataset: `ana`, expert, and `luis`, collaborator) gets `400 {"project": ["Select a valid choice.
That choice is not one of the available choices."]}`, the same answer as for a project that does not exist: nothing says
that it is a permission, and there is no other way to send their classifications through the API.

**Example (v1).**

```text
POST /media_classification/api/classifications/import/  (as ana)
→ 400 application/json
{"data":{"message":"Bad request","errors":{"project":["Select a valid choice. That choice is not one of the available choices."]},"task_id":null}}
```

**Proposal.** Accept the import from experts and collaborators for their own classifications (approval stays with the
admins), or answer `403` with a message that names the role needed.

**In the SDK.** `import_classifications()` adds to that error that Trapper accepts the import only from an admin of the
project. *(No workaround for the permission itself: an admin has to import, or give the role.)*

#### 77. Page the lists of sequences, the classifications map and the resources of a location

**Labels:** api, performance  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** `media_classification/api/sequences`, `media_classification/api/classifications_map` and
`storage/api/resources/location/<pk>` ignore `page` and `page_size` and answer **one plain list** with every row
(checked on v1 and v2 with the second test dataset: 216 sequences, 642 classifications, 95 resources of one location,
with `page_size=3`). The other lists (and `resources/collection/<pk>`) answer `{"pagination", "results"}`. The size of
the answer grows with the data of the whole server (the sequences are not limited to the user, see #69).

**Example (v1).**

```text
GET /media_classification/api/sequences?page_size=3
→ 200 application/json  a plain list of 36; first: {"pk": 24, "sequence_id": 1, "sequence_uuid": "035a5878-3472-4700-8e3f-0b058f651fee", "resources": [22], "created_at": "2026-11-25T13:55:00.184080Z"}

GET /media_classification/api/classifications_map?page_size=3
→ 200 application/json  a plain list of 36; first: {"pk": 27, "resource": {"pk": 27, "name": "e2e-pkg-b8185b6d_0", "resource_type": "I", "thumbnail_url": "/storage/resource/media/27/tfile/", "date_recorded": "2024-03-01T10:00:00+01:00", "deployment": 

GET /storage/api/resources/location/1?page_size=3
→ 200 application/json  a plain list of 7; first: {"pk": 1, "resource_type": "I", "deployment": "don01-2024a", "date_recorded": "2024-03-19T13:30:31+01:00", "tags": [], "preview_url": "/storage/resource/media/1/pfile/", "thumbnail_url": "/storage/res
```

**Proposal.** Use the same paginator as the other lists.

**In the SDK.** The plain list is read as one page (`get()`, `get_all()` and `where()` give every row); the `page_size`
asked for cannot be honoured, and the e2e tests skip the paging check on them.

#### 78. Refresh the cached count of a list when rows are added

**Labels:** bug, cache, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The paginator of the lists (`TrapperPaginator`, `common/views_api.py`) caches the `count` of each
query, per user, for an hour (`cache_count`, `CACHE_COUNT_TIMEOUT`), and nothing invalidates it when rows are added:
only the per-project version some views bump. On v1 the same paginator also **cuts the rows with that count** (Django's
`Paginator.page()` slices with `count`, and v1 does not override it), so after rows are added the list keeps returning
the old number of rows and **the oldest ones disappear** from it for up to an hour; asking for a page past `pages`
answers `404` (checked on v1.7.4: 18 classification projects in the database, 16 listed, the two oldest missing, among
them the dataset's own project; a location added to 21 left the list at 21 rows, the new one in and an old one out). See
#74 for what that did to the classification project list.

**Example (v1).**

```text
GET /geomap/api/locations   (21 locations in the database, count cached at 20 before the last one)
→ 200 {"pagination": {"count": 20, "pages": 2, ...}}: 20 rows; one of them is the new one and an old one is gone.
  (Checked on 25 Nov.)

Today (cache expired): GET /geomap/api/locations → count 23, rows read 23.
```

**Proposal.** Bump a version per model (or per list) when a row is created or deleted, as the project version does, or
do not cache counts this small; and slice the page with the real queryset, not the cached count (as v2 does).

**In the SDK.** Nothing can bring the cut rows back: a longer page or a page past `pages` gives the same rows or a `404`
(the count is cached for the query, whatever `page_size`). The SDK keeps reading while the last page is full (#78 on
v2), which does not help on v1. After creating a row, use what the create call returns, not the list.

#### 79. Page large lists with a cursor

**Labels:** enhancement, api, performance  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** Every list is paged by page number (`?page=N&page_size=M`, `TrapperPaginator`), which becomes `LIMIT M
OFFSET (N-1)*M` in the database. For a large list that has three costs:

- **One request per 500 rows** (`page_size` is capped at 500, #83): 100,000 classifications are 200 requests.
- **Deeper pages are slower**: the database reads and skips every row before the offset, so the cost grows with the page
  number.
- **Rows repeat or go missing** when the order is not unique (#71) or when rows are added or deleted while a client
  reads (every later page shifts), and the `count` each page reports is cached and can be stale (#74, #78).

The test data of v1 is small (the largest list has a few hundred rows), so the depth effect is not visible there; it is
visible on v2 (below), and real projects have 10⁵-10⁶ classifications (`wildintel-zooniverse` notes that one request for
a collection of about 876,000 images takes longer than its client's timeout and asks one deployment at a time).

**Example (v1).**

```text
GET /media_classification/api/user-classifications?page=1..60&page_size=10   (dataset 2: 600 rows)
→ 600 rows read, 596 different: 4 rows came twice and 4 never came (#71). (Checked on 25 Nov.)
```

**Proposal.** A cursor for the lists that can be large (classifications, user and AI classifications, resources,
species, sequences): `?after=<pk>&limit=<n>` (or an opaque `cursor`), answered with the rows of `pk > after` in `pk`
order and a `next` link to the following page, or none at the end. It costs the same at any depth, it cannot repeat or
skip a row when rows are added or deleted while a client reads, and it needs no `count` (#78). Keep `page` for the web
grids if they need it, and give the limit a documented maximum (#83).

**In the SDK.** Lists that can be long are read in pages of 500 (one request when the list fits) and the repeated rows
of an unstable order are dropped with an `UnstableOrderWarning` (#71); on the new API it sends `sort_by=pk`. The rows a
page skipped cannot be read, and the number of requests cannot be reduced.

#### 80. Give clients a transition when routes are removed, and version the API

**Labels:** api, compatibility  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v1:** **Open**

**Problem (v1).** The v1 API has no version in its paths (`geomap/api/...`, `storage/api/...`,
`media_classification/api/...`) and no deprecation mechanism: nothing in a response says that a route is going away. The
server's version is only in a route of the citizen-science app (`/api/cs/version/`). When v2 removed routes (below) a v1
client had no warning.

**Example (v1).**

```text
GET /api/cs/version/
→ 200 application/json
{"version":"v1.7.4-2-g7540e9ed"}

GET /geomap/api/locations/geojson/
→ 200 application/json
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Po…
```

**Proposal.** A versioning policy written down and applied: (1) say what `v2` in `/api/v2/` stands for, the version of
the API contract or of Trapper, and what the next breaking change will be called; (2) once released, change `/api/v2/`
only by adding (new routes, new optional fields); (3) before removing or renaming a route, serve both for a stated
period, mark the old one with `Deprecation` and `Sunset` headers and a link to the replacement, and list it in a
changelog of the API; (4) keep one stable route that tells a client the version of the server and of the API (the old
`/api/cs/version/`, or a `GET /api/` that answers `{"trapper": ..., "api": ...}`) at the same path in every version.

**In the SDK.** It detects the version at run time (`api/cs/version/`, then `storage/api/upload-auth/`, then
`api/v2/probe/auth/`) and keeps one table of routes per version, so it can follow changes once it knows them; it raises
`UnsupportedVersionError` for a route a version removed. It cannot know of a removal in advance.

#### 81. Do not put exception texts in error responses

**Labels:** bug, api, errors  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v1:** **Open**

**Problem (v1).** Some `400`s carry the text of an internal exception, which tells the client nothing it can act on and
shows how the server is built. The data package passes on the polars and frictionless errors as they are (#66), and
other views do the same.

**Example (v1).**

```text
GET /media_classification/api/package/1/?private_species=3
→ 400 application/json
{"data":{"message":"Bad request","errors":"'is_in' cannot check for List(String) values in Int32 data","package":null}}
```

**Proposal.** Catch the exceptions of the package builder and of the table views, log them with a request id, and answer
a message written for the client (`"keywords must be a list"`, `"no approved classification matches"`, `"two cached
packages for this request; ask an administrator"`) with a stable error code; never the text of a Python or polars
exception.

**In the SDK.** For the cases it knows (#66, #67, #68) the SDK adds an explanation to the error or refuses the parameter
before sending it; the others reach the caller as they come.

#### 82. Reject unknown values of the classification import flags

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v1:** **Not checked**

**Problem (v1).** Not checked on v1: an invalid table answers a bare `500` there (#10), so a request with a bad flag
cannot be told apart, and a valid one would change the test data.

**Proposal.** Read the flags with the same boolean parser as the filters and answer `400` naming the field for a value
that is not a boolean (as `?is_public=maybe` already does on the lists).

**In the SDK.** `import_classifications()` takes Python booleans and sends them in the form Trapper reads, so a wrong
value cannot be sent by mistake.

#### 83. Say when `page_size` is capped

**Labels:** api, usability  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** A `page_size` above 500 is cut to 500 without an error; the answer's `pagination.page_size` says 500,
which is the only sign. A client that asks for 5,000 rows and reads one page gets 500 and may think that is all (on v1's
small species table the effect does not show: it has 9 rows).

**Example (v1).**

```text
GET /tables/api/species?page_size=5000
→ 200 {"pagination": {"page": 1, "page_size": 500, "pages": 1, "count": 9}, ...}   (9 rows)
```

**Proposal.** Document the maximum in every list (in the OpenAPI schema as `maximum: 500`), and either answer `400` for
a larger value or keep capping it but say so (the `page_size` of the answer already shows the value used; a `Warning`
header or a note in the docs is enough).

**In the SDK.** It never asks for more than 500 and reads the rest in further pages.

#### 84. Publish the API schema without login

**Labels:** api, documentation  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v1:** **Open**

**Problem (v1).** The Swagger page and its schema (`/docs/api/`, `?format=openapi`) answer `401` without a login. A
developer cannot read the API before having an account on that server, and a client generator cannot fetch the schema
without credentials.

**Example (v1).**

```text
GET /docs/api/?format=openapi   (no credentials)
→ 401 application/openapi+json

GET /docs/api/?format=openapi   (with a token)
→ 200 application/openapi+json
```

**Proposal.** Serve the schema and its docs page to anonymous users (it describes the API, it does not expose data), and
publish the schema of each release with Trapper's documentation, so that clients can be generated and checked against it
before connecting to a server.

**In the SDK.** None: the SDK's tables of routes and schemas are written by hand from the servers.

#### 85. Check the species of an import against the project's classificator

**Labels:** bug, data integrity  
**Fixed by the SDK:** no (it could do it partly)  
**On v1:** **Not checked**

**Problem (v1).** Not checked on v1: an invalid table answers a bare `500` there (#10), so the validation report cannot
be read, and importing a valid table with a species outside the classificator would change the test data.

**Proposal.** Validate `scientificName` against the species of the project's classificator (and its tracked species), as
the web form does, and name them in the error. If a species outside it must be importable (an AI model with more
classes, for example), make that an explicit option of the import.

**In the SDK.** None. The SDK could check the names before sending if the classificator's species were readable through
the API, which they are not (#15).

#### 86. Expose AI providers, pipelines and runs through the API

**Labels:** enhancement, api, ai  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v1:** **Open**

**Problem (v1).** AI is run from the web interface: a classification job is sent to the AI provider, and the worker
sends the results back to `media_classification/api/classify/ai/callback/<token>/`. Through the API a client can read
the AI classifications and filter them by `ai_provider`, but it cannot list the providers (the pk has to be known),
start a job, or see whether one is running or failed.

**Example (v1).**

```text
GET /media_classification/api/ai-providers
→ 404 text/html

GET /media_classification/api/ai-classifications?ai_provider=1
→ 200 (the AI rows of provider 1; no route says what provider 1 is)
```

**Proposal.** Read routes for the AI providers and models (`GET /api/v2/ai/providers/`, with each model's name, version
and classes) and the pipelines (`GET /api/v2/ai/pipelines/`); `POST /api/v2/ai/runs/` to start a run on a project (and a
filter of its media), `GET /api/v2/ai/runs/<pk>/` for its state, batches and errors, and `POST .../cancel/`. Each AI
classification should then say which run, model and version produced it (see #61).

**In the SDK.** The SDK reads the AI classifications and filters them by `ai_provider` (a pk it cannot list); it cannot
start or follow an AI run.

#### 87. Name the routes of the API consistently

**Labels:** api, consistency  
**Fixed by the SDK:** yes  
**On v1:** **Open**

**Problem (v1).** The routes of v1 follow no common rule: plural and singular for the same thing
(`research/api/projects` but `research/api/project/<pk>/collections`), underscores and nothing
(`storage/api/collections_map`, `collections_append`, `classifications_map`, but `ai-classifications`), the tables of a
project under the classifications (`media_classification/api/classifications/results/<project_pk>/`) or not
(`media_classification/api/media/<project_pk>/`, `.../package/<project_pk>/`), and verbs in the paths of the citizen
science API (`/api/media-classifications/<slug>/classify/<pk>/delete/`). The trailing slash is #21.

**Example (v1).**

```text
GET /research/api/projects                              (plural)
GET /research/api/project/1/collections                 (singular)
GET /storage/api/collections_map                        (underscore)
GET /media_classification/api/ai-classifications        (hyphen)
GET /media_classification/api/classifications/results/1/   vs   GET /media_classification/api/media/1/
(from the schema of the v1 server, /docs/api/?format=openapi)
```

**Proposal.** Agree on a few rules and apply them to the whole of `/api/v2/` before it is released (after that, renaming
breaks clients, #80): (1) plural nouns, `kebab-case`, the same name for the same thing (`research-projects/` and
`classification-projects/`); (2) sub-resources under their parent and keyed by their own pk
(`classification-projects/<pk>/collections/<collection_pk>/`, #51); (3) the tables of a project under the project
(`classification-projects/<pk>/results/`, `.../media/`, `.../package/`); (4) actions as HTTP methods on the resource
(`DELETE .../classifications/<pk>/` instead of `.../classify/<pk>/delete/`, `POST teams/` instead of `teams/create/`),
and a verb only for a real action that is not a create, update or delete (`.../approve/`).

**In the SDK.** Each component knows the routes of each version, so a client of the SDK does not see the names; the
SDK's tables of routes grow with every inconsistency.

#### 88. Remove the operations that do nothing

**Labels:** api, cleanup  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v1:** **Does not happen**

**Problem (v1).** It does not happen on v1: the calibration routes of citizen science are new in v2.

**Proposal.** Serve only the operations that mean something: `GET`/`POST` on the collection route (`.../calibration/`,
with the deployment as a filter) and `GET`/`PUT`/`DELETE` on the item route (`.../calibration/<pk>/`), so that a `PUT`
without a pk or a `DELETE` of the collection cannot be sent, and the schema does not list operations that cannot work.

**In the SDK.** The SDK does not cover the citizen science API.

#### 89. Describe the error answers and the CSV answers in the API schema

**Labels:** api, documentation  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v1:** **Open**

**Problem (v1).** The Swagger 2.0 schema of v1 (`/docs/api/?format=openapi`) documents **no error answer** for any of
its 119 operations (only the `200`), and says `produces: application/json` for the whole API, while the exports, the
results and media tables answer CSV (sometimes gzipped) and the import answers its own envelope. A generated client
expects JSON from a table and has no type for an error.

**Example (v1).**

```text
GET /docs/api/?format=openapi   (with a token)
→ swagger 2.0, 119 operations, 0 with a 4xx answer documented, "produces": ["application/json"]
```

**Proposal.** Declare in the schema, for every operation, the error answers it can give (`400`, `401`, `403`, `404`,
`409`) with the one error shape (#5), and for the tables and exports their real media type (`text/csv`, gzip) and their
columns; then a generated client knows what it will receive, and the docs page shows it.

**In the SDK.** The SDK's error classes and its CSV row models are written by hand from what the servers answered.

---

## Trapper v2 API

Trapper v2 (2.0.0a2, image `trapper:2.0.0a2`; the API reports `2.0.0a`) keeps the v1 API: the same Django REST
Framework routers under `<app>/api/` and the same citizen science API under `/api/`, with the same authentication
(a DRF token or the web session; the web login takes the user name or the e-mail), the same paging and the same
`/docs/api/`. What changes:

- **Gone**: the GeoJSON of locations (`geomap/api/locations/geojson/`), the umap maps (`geomap/api/maps`), the
  on-demand collections and the v1 photo upload of citizen science; the SDK raises `UnsupportedVersionError` for them.
- **New**: `storage/api/upload-auth/` (may this account upload packages), `api/deployments/geojson/` (the
  deployments as GeoJSON, with a bounding box), the AI calibration and distance estimation of citizen science, and
  more citizen science classification routes (approve, delete, frames, group annotations).
- **Writes**: the location and deployment imports moved from the web forms to **Django-admin actions**
  (`admin/geomap/location/import-locations/`, staff only); the classification and collection package writes stay.
  Research projects, classification projects and classificators can still be created only in the web (the SDK
  creates them on v1; on v2 it raises `UnsupportedVersionError`).
- **Data model**: the final, user and AI classifications are one table (`classification_type`), so their lists give
  other fields (#61, #62), and a bounding box is one flat box per observation (#56, #75).

138 entry points (63 of the data API, 73 of the citizen science app, 2 of
the docs); **16 new** against v1 (marked *new*), **6 removed**. From the URL resolver of a
2.0.0a2 server.

### Data API

| Path | Methods | View (in `trapper.apps`) | vs v1 | SDK |
|---|---|---|---|---|
| `/accounts/api/` | GET | `DRF APIRootView` |  |  |
| `/accounts/api/test/` | GET | `common.views_api.TestAPIView` |  |  |
| `/accounts/api/users` | GET | `accounts.views.api.UserViewSet` |  | users |
| `/accounts/api/users/<pk>` | GET | `accounts.views.api.UserViewSet` |  | users |
| `/accounts/api/users/login/` | POST | `accounts.views.api.TestUserLogin` |  |  |
| `/geomap/api/` | GET | `DRF APIRootView` |  |  |
| `/geomap/api/deployments` | GET | `geomap.views.api.DeploymentViewSet` |  | deployments |
| `/geomap/api/deployments/<pk>` | GET | `geomap.views.api.DeploymentViewSet` |  | deployments |
| `/geomap/api/deployments/export/` | GET | `geomap.views.api.DeploymentTableView` |  | deployments |
| `/geomap/api/locations` | GET | `geomap.views.api.LocationViewSet` |  | locations |
| `/geomap/api/locations/<pk>` | GET | `geomap.views.api.LocationViewSet` |  | locations |
| `/geomap/api/locations/export/` | GET | `geomap.views.api.LocationTableView` |  | locations |
| `/media_classification/api/` | GET | `DRF APIRootView` |  |  |
| `/media_classification/api/ai-classifications` | GET | `media_classification.views.api.AIClassificationViewSet` |  | ai_classifications |
| `/media_classification/api/ai-classifications/<pk>` | GET | `media_classification.views.api.AIClassificationViewSet` |  | ai_classifications |
| `/media_classification/api/ai-classifications/results/<project_pk>/` | GET | `media_classification.views.api.AIClassificationResultsView` |  | ai_classifications |
| `/media_classification/api/classifications` | GET | `media_classification.views.api.ClassificationViewSet` |  | classifications |
| `/media_classification/api/classifications/<pk>` | GET | `media_classification.views.api.ClassificationViewSet` |  | classifications |
| `/media_classification/api/classifications/import/` | POST | `media_classification.views.api.ClassificationImport` |  | classifications |
| `/media_classification/api/classifications/results/<project_pk>/` | GET | `media_classification.views.api.ClassificationResultsView` |  | classifications |
| `/media_classification/api/classifications/results/agg/<project_pk>/` | GET | `media_classification.views.api.ClassificationResultsAggView` |  | classification_results_agg, classifications |
| `/media_classification/api/classifications_map` | GET | `media_classification.views.api.ClassificationMapViewSet` |  | classifications_map |
| `/media_classification/api/classifications_map/<pk>` | GET | `media_classification.views.api.ClassificationMapViewSet` |  | classifications_map |
| `/media_classification/api/classificators` | GET | `media_classification.views.api.ClassificatorViewSet` |  | classificators |
| `/media_classification/api/classificators/<pk>` | GET | `media_classification.views.api.ClassificatorViewSet` |  | classificators |
| `/media_classification/api/classify/ai/callback/<ai_provider_token>/` | PUT | `media_classification.views.api.classify_ai_callback` |  |  |
| `/media_classification/api/classify/ai/classification_extra/<ai_provider_token>/<classification_job_id>/<resource_name>/` | GET | `media_classification.views.api.classify_ai_extra_resource` |  |  |
| `/media_classification/api/collection/<collection_pk>/resources` | GET | `media_classification.views.api.ClassificationResourcesViewSet` |  | classification_projects |
| `/media_classification/api/collection/<collection_pk>/resources/` | GET | `media_classification.views.api.ClassificationResourcesViewSet` |  | classification_projects |
| `/media_classification/api/collection/<collection_pk>/resources/<pk>` | GET | `media_classification.views.api.ClassificationResourcesViewSet` |  | classification_projects |
| `/media_classification/api/media/<project_pk>/` | GET | `media_classification.views.api.ClassificationProjectMediaTableView` |  | classification_media |
| `/media_classification/api/package/<project_pk>/` | GET | `media_classification.views.api.ResultsDataPackageAPIView` |  | classification_package |
| `/media_classification/api/project/<project_pk>/collections` | GET | `media_classification.views.api.ClassificationProjectCollectionViewSet` |  | classification_projects |
| `/media_classification/api/project/<project_pk>/collections/<pk>` | GET | `media_classification.views.api.ClassificationProjectCollectionViewSet` |  | classification_projects |
| `/media_classification/api/projects` | GET | `media_classification.views.api.ClassificationProjectViewSet` |  | classification_projects |
| `/media_classification/api/projects/<pk>` | GET | `media_classification.views.api.ClassificationProjectViewSet` |  | classification_projects |
| `/media_classification/api/sequences` | GET | `media_classification.views.api.SequenceViewSet` |  | sequences |
| `/media_classification/api/sequences/<pk>` | GET | `media_classification.views.api.SequenceViewSet` |  | sequences |
| `/media_classification/api/user-classifications` | GET | `media_classification.views.api.UserClassificationViewSet` |  | user_classifications |
| `/media_classification/api/user-classifications/<pk>` | GET | `media_classification.views.api.UserClassificationViewSet` |  | user_classifications |
| `/research/api/` | GET | `DRF APIRootView` |  |  |
| `/research/api/project/<project_pk>/collections` | GET | `research.views.api.ResearchProjectCollectionViewSet` |  | research_project_collections |
| `/research/api/project/<project_pk>/collections/<pk>` | GET | `research.views.api.ResearchProjectCollectionViewSet` |  | research_project_collections |
| `/research/api/projects` | GET | `research.views.api.ResearchProjectViewSet` |  | research_projects |
| `/research/api/projects/<pk>` | GET | `research.views.api.ResearchProjectViewSet` |  | research_projects |
| `/storage/api/` | GET | `DRF APIRootView` |  |  |
| `/storage/api/collection/process/` | POST | `storage.views.api.ProcessUploadedCollection` |  | collections |
| `/storage/api/collections` | GET | `storage.views.api.CollectionViewSet` |  | collections |
| `/storage/api/collections/<pk>` | GET | `storage.views.api.CollectionViewSet` |  | collections |
| `/storage/api/collections_append` | GET | `storage.views.api.CollectionAppendViewSet` |  | collections |
| `/storage/api/collections_append/<pk>` | GET | `storage.views.api.CollectionAppendViewSet` |  | collections |
| `/storage/api/collections_map` | GET | `storage.views.api.CollectionMapViewSet` |  | collections |
| `/storage/api/collections_map/<pk>` | GET | `storage.views.api.CollectionMapViewSet` |  | collections |
| `/storage/api/resources` | GET | `storage.views.api.ResourceViewSet` |  | resources |
| `/storage/api/resources/<pk>` | GET | `storage.views.api.ResourceViewSet` |  | resources |
| `/storage/api/resources/collection/<collection_pk>` | GET | `storage.views.api.ResourceCollectionViewSet` |  | resources |
| `/storage/api/resources/collection/<collection_pk>/<pk>` | GET | `storage.views.api.ResourceCollectionViewSet` |  | resources |
| `/storage/api/resources/location/<location_pk>` | GET | `storage.views.api.ResourceLocationViewSet` |  | resources |
| `/storage/api/resources/location/<location_pk>/<pk>` | GET | `storage.views.api.ResourceLocationViewSet` |  | resources |
| `/storage/api/upload-auth/` | GET | `storage.views.api.UploadAuthView` | **new** | client (version check) |
| `/tables/api/` | GET | `DRF APIRootView` |  |  |
| `/tables/api/species` | GET | `extra_tables.views.api.SpeciesViewSet` |  | species |
| `/tables/api/species/<pk>` | GET | `extra_tables.views.api.SpeciesViewSet` |  | species |

### Citizen science app API

| Path | Methods | View (in `trapper.apps`) | vs v1 | SDK |
|---|---|---|---|---|
| `/api/accounts/activate/<uidb64>/<token>/` | POST | `accounts.views_rest.ActivateAccountView` |  |  |
| `/api/accounts/avatar/<user_pk>/` | GET | `accounts.views_rest.UserAvatarView` |  |  |
| `/api/accounts/change-password/` | PUT | `accounts.views_rest.ChangePasswordView` |  |  |
| `/api/accounts/delete-user-account/` | DELETE | `accounts.views_rest.DeleteUserAccount` |  |  |
| `/api/accounts/login/` | POST | `accounts.views_rest.CustomLoginView` |  |  |
| `/api/accounts/logout/` | POST | `accounts.views_rest.CustomLogoutView` |  |  |
| `/api/accounts/password-reset/<uidb64>/<token>/` | POST | `accounts.views_rest.PasswordResetView` |  |  |
| `/api/accounts/profile/` | GET, PATCH | `accounts.views_rest.ProfileView` |  |  |
| `/api/accounts/profile/<user_pk>/` | GET | `accounts.views_rest.UserProfileView` |  |  |
| `/api/accounts/register/` | POST | `accounts.views_rest.RegisterView` |  |  |
| `/api/accounts/request-password-reset/` | POST | `accounts.views_rest.RequestPasswordResetView` |  |  |
| `/api/accounts/resend-activation/<uidb64>/` | POST | `accounts.views_rest.ResendAccountActivationView` |  |  |
| `/api/accounts/set-default-cs-project/` | PUT | `accounts.views_rest.SetDefaultCSProjectView` |  |  |
| `/api/cs/<cs_project_slug>/` | GET | `citizen_science.views_rest.CSProjectView` |  |  |
| `/api/cs/<cs_project_slug>/background-image/` | GET | `citizen_science.views_rest.CSProjectBackgroundImageView` |  |  |
| `/api/cs/<cs_project_slug>/complete-upload/` | POST | `citizen_science.views_rest.CSProjectCompleteUploadView` |  |  |
| `/api/cs/<cs_project_slug>/create-upload/` | POST | `citizen_science.views_rest.CSProjectCreateUploadView` |  |  |
| `/api/cs/<cs_project_slug>/dashboard/` | GET | `citizen_science.views_rest.CSDashboardView` |  |  |
| `/api/cs/<cs_project_slug>/dashboard/refresh-cache/` | POST | `citizen_science.views_rest.CSDashboardRefreshCacheView` | **new** |  |
| `/api/cs/<cs_project_slug>/ingest/` | POST | `citizen_science.views_rest.CSProjectIngestMediaView` | **new** |  |
| `/api/cs/<cs_project_slug>/media/` | GET | `citizen_science.views_rest.CSProjectMediaView` |  |  |
| `/api/cs/<cs_project_slug>/media/<media_pk>/` | GET | `citizen_science.views_rest.CSProjectMediaResourceView` |  |  |
| `/api/cs/<cs_project_slug>/media/<media_pk>/user/<user_pk>/` | GET | `citizen_science.views_rest.CSProjectUserMediaResourceView` | **new** |  |
| `/api/cs/<cs_project_slug>/media/calibration/` | DELETE, GET, POST, PUT | `citizen_science.views_rest.CSProjectCalibrationMediaView` | **new** |  |
| `/api/cs/<cs_project_slug>/media/calibration/<pk>/` | DELETE, GET, POST, PUT | `citizen_science.views_rest.CSProjectCalibrationMediaView` | **new** |  |
| `/api/cs/<cs_project_slug>/media/scroll/` | GET | `citizen_science.views_rest.CSProjectMediaScrollView` |  |  |
| `/api/cs/additional_styles/` | GET | `citizen_science.views_rest.CSAdditionalStylesView` |  |  |
| `/api/cs/background_image/` | GET | `citizen_science.views_rest.CSProjectBackgroundView` |  |  |
| `/api/cs/gdpr/` | GET | `citizen_science.views_rest.CSGDPRView` |  |  |
| `/api/cs/inbox/` | GET | `citizen_science.views_rest.CSInboxView` |  |  |
| `/api/cs/inbox/<message_id>/mark-as-received/` | PATCH | `citizen_science.views_rest.CSInboxMarkAsReceivedView` |  |  |
| `/api/cs/logo/` | GET | `citizen_science.views_rest.CSProjectLogoView` |  |  |
| `/api/cs/ping/` | GET | `citizen_science.views_rest.CSPingView` |  |  |
| `/api/cs/projects/` | GET | `citizen_science.views_rest.CSProjectsView` |  |  |
| `/api/cs/public_stats/` | GET | `citizen_science.views_rest.CSPublicStatsView` |  |  |
| `/api/cs/settings/` | GET | `citizen_science.views_rest.CSProjectSettingsView` |  |  |
| `/api/cs/sidebar_image/` | GET | `citizen_science.views_rest.CSProjectSidebarBackgroundView` |  |  |
| `/api/cs/tos/` | GET | `citizen_science.views_rest.CSTOSView` |  |  |
| `/api/cs/version/` | GET | `citizen_science.views_rest.CSAppVersionView` |  | client (version check) |
| `/api/deployments/<cs_project_slug>/` | GET | `geomap.views.views_rest.CSDeploymentsView` |  | project_deployments |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/` | DELETE, GET, PATCH | `geomap.views.views_rest.CSDeploymentView` |  | project_deployments |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/calibration-results/` | GET | `geomap.views.views_rest.DeploymentCalibrationResultView` | **new** | project_deployments |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/depth-calibration/` | POST | `geomap.views.views_rest.RequestDepthCalibrationView` | **new** | project_deployments |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/estimate-distances/` | POST | `geomap.views.views_rest.RequestDistanceEstimationView` | **new** | project_deployments |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/progress/` | GET | `geomap.views.views_rest.CSDeploymentProcessingProgressView` |  | project_deployments |
| `/api/deployments/<cs_project_slug>/<deployment_pk>/update_timestamps/` | PUT | `geomap.views.views_rest.CSDeploymentUpdateTimestampsView` |  | project_deployments |
| `/api/deployments/<cs_project_slug>/locations/` | GET | `geomap.views.views_rest.CSLocationsView` |  | project_deployments |
| `/api/deployments/geojson/` | GET | `geomap.views.api.DeploymentsGeoView` | **new** | deployments, project_deployments |
| `/api/media-classifications/<cs_project_slug>/classify/` | POST | `media_classification.views_rest.GroupClassifyView` |  |  |
| `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/` | POST | `media_classification.views_rest.SingleClassifyView` |  |  |
| `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/approve/` | POST | `media_classification.views_rest.AdminApproveClassificationView` | **new** |  |
| `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/delete/` | DELETE | `media_classification.views_rest.DeleteOwnClassificationView` | **new** |  |
| `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/user/<user_pk>/delete/` | DELETE | `media_classification.views_rest.AdminDeleteClassificationView` | **new** |  |
| `/api/media-classifications/<cs_project_slug>/classify/delete/` | DELETE | `media_classification.views_rest.DeleteOwnClassificationsView` | **new** |  |
| `/api/media-classifications/<cs_project_slug>/classify_video/<classification_pk>/` | POST | `media_classification.views_rest.SingleClassifyVideoView` |  |  |
| `/api/media-classifications/<cs_project_slug>/feedback/` | POST | `media_classification.views_rest.FeedbackGroupClassifyView` |  |  |
| `/api/media-classifications/<cs_project_slug>/feedback/<classification_pk>/` | POST | `media_classification.views_rest.FeedbackClassifyView` |  |  |
| `/api/media-classifications/<cs_project_slug>/group-annotations/<classification_pk>/` | POST | `media_classification.views_rest.GroupAnnotationsView` | **new** |  |
| `/api/media-classifications/<cs_project_slug>/mark-as-favorite/<classification_pk>/` | POST | `media_classification.views_rest.MarkClassifyAsFavoriteView` |  |  |
| `/api/media-classifications/<cs_project_slug>/request-new-species/<classification_pk>/` | POST | `media_classification.views_rest.RequestNewSpeciesForClassifyView` |  |  |
| `/api/media-classifications/<cs_project_slug>/sequences/` | GET | `media_classification.views_rest.SequencesView` |  |  |
| `/api/media-classifications/classifications/<classification_pk>/frames/` | GET | `media_classification.views_rest.ClassificationFramesView` | **new** |  |
| `/api/teams/` | GET | `teams.views_rest.TeamsListingView` |  |  |
| `/api/teams/<cs_project_slug>/<team_id>/` | DELETE, GET, PATCH | `teams.views_rest.TeamManageView` |  |  |
| `/api/teams/<cs_project_slug>/<team_id>/share_deployments/` | POST | `teams.views_rest.ShareDeploymentsView` |  |  |
| `/api/teams/<team_id>/members/<team_membership_id>/` | DELETE | `teams.views_rest.TeamMemberView` |  |  |
| `/api/teams/<team_id>/members/approve/` | GET | `teams.views_rest.MemberApproveInvitationView` |  |  |
| `/api/teams/<team_id>/members/invite/` | POST | `teams.views_rest.TeamLeaderInviteMemberView` |  |  |
| `/api/teams/<team_id>/members/leave/` | POST | `teams.views_rest.MemberLeaveTeamView` |  |  |
| `/api/teams/<team_id>/members/reject/` | GET | `teams.views_rest.MemberRejectInvitationView` |  |  |
| `/api/teams/available_for_sharing/` | GET | `teams.views_rest.TeamsForSharingView` |  |  |
| `/api/teams/create/` | POST | `teams.views_rest.TeamCreateView` |  |  |
| `/api/teams/members/search/` | GET | `teams.views_rest.TeamLeaderSearchNewMemberView` |  |  |

### API docs

| Path | Methods | View (in `trapper.apps`) | vs v1 | SDK |
|---|---|---|---|---|
| `/docs/api/` | GET | `drf_yasg.views.SchemaView` |  |  |
| `/docs/api/redoc/` | GET | `drf_yasg.views.SchemaView` |  |  |

### Removed against v1

| Path | Methods | View on v1 | SDK |
|---|---|---|---|
| `/api/cs/<cs_project_slug>/upload-media/` | POST | `citizen_science.views_rest.CSProjectUploadMediaView` |  |
| `/geomap/api/locations/geojson/` | GET | `geomap.views.api.LocationGeoViewSet` | locations, locations_geojson |
| `/geomap/api/maps` | GET | `geomap.views.api.MapViewSet` | maps |
| `/geomap/api/maps/<pk>` | GET | `geomap.views.api.MapViewSet` | maps |
| `/storage/api/collections_ondemand` | GET | `storage.views.api.CollectionOnDemandViewSet` | collections |
| `/storage/api/collections_ondemand/<pk>` | GET | `storage.views.api.CollectionOnDemandViewSet` | collections |

### Uploader (a separate service)

On v2 the container `trapper_uploader` runs **tusd** (`tusproject/tusd`, the reference server of the **tus**
resumable upload protocol) at `/uploader/tus/`, instead of v1's HTTP uploader, which is **gone**: `/uploader/auth/login`,
`/uploader/upload/init`, `/uploader/upload/chunk/<index>` and `/uploader/upload/complete` answer `404`. A client asks
Django whether it may upload (`storage/api/upload-auth/`), creates the upload with `POST /uploader/tus/`, sends it with
`PATCH /uploader/tus/<id>` (and `HEAD` to resume), and Trapper moves the finished file into the account's folder (a
hook with `TUS_HOOK_SECRET`). The SDK does it with `tus_uploader` (`client.get_uploader()` picks it on v2).

| Path | Methods | What it does | SDK |
|---|---|---|---|
| `/uploader/tus/` | POST | create an upload (its size and metadata, such as the file name) | tus_uploader |
| `/uploader/tus/<id>` | PATCH, HEAD | send the bytes from an offset; how far it got | tus_uploader |

### Web routes the SDK uses on v2

| Path | SDK |
|---|---|
| `/admin/geomap/deployment/import-deployments/` | deployments |
| `/admin/geomap/location/import-locations/` | locations |
| `/storage/resource/media/<resource_pk>/<resource_field>/<token>/<filename>` | resources |

### Issues on v2

Every issue of this file, as it is on Trapper v2 (2.0.0a2, old routes): 76 open, 2 partly, 1 do not happen, 9 not
checked. Each entry is complete on its own, with an example taken from a live server (the test instances with dataset 1;
the token header is left out).

*On <version>*: **yes**, the problem is there; **partly**; **no**, it does not happen on this version; **solved**, fixed
on the new API; **worse**; **?**, not checked. *SDK can*: whether the SDK can make up for it on the client (*yes*,
*partly*, or *no* when only Trapper can fix it); *SDK does*: whether it does it today.

| # | Title | Area | On v2 | SDK can | SDK does |
|---|---|---|---|---|---|
| 1 | Add an endpoint to create research projects | research | yes | yes | ~~yes~~ **no, by decision** |
| 2 | Add update and delete endpoints for research projects | research | yes | yes | no, by decision |
| 3 | Return every research project field from the API | research | yes | partly | no |
| 4 | Let owners see their own pending research projects | research | yes | partly | partly |
| 5 | Answer rejected create/update requests with a JSON `400` | cross-cutting | ? | partly | partly |
| 6 | Manage research project roles and collections through the API | research | yes | yes | no |
| 7 | Add create endpoints for classification projects and classificators | media_classification | yes | yes | yes |
| 8 | Import locations and deployments through the API | geomap | yes | yes | yes |
| 9 | Expose the outcome of asynchronous imports | cross-cutting | yes | partly | partly |
| 10 | Answer an invalid classification import with a `400` and the report | media_classification | yes | partly | partly |
| 11 | Reject a blank `timezone` and `research_project` on import | geomap | ? | yes | yes |
| 12 | Accept token authentication for every write operation | cross-cutting | yes | yes | yes |
| 13 | Do not delete on a `GET` request | media_classification | ? | partly | partly |
| 14 | Return primary keys, not names, for the related objects of a classification project | media_classification | yes | yes | yes |
| 15 | Return the species and standard attributes of a classificator | media_classification | yes | partly | no |
| 16 | Reject unknown species when saving a classificator | media_classification | ? | yes | no |
| 17 | Approve or reject a pending research project through the API | research | yes | partly | no, by decision |
| 18 | Filter research projects by name, status and keyword, and reject unknown filters | research | yes | yes | partly |
| 19 | Expose the valid values of the research project choice fields | research | yes | yes | yes |
| 20 | Return the primary keys of the owner and the members of a research project | research | yes | partly | partly |
| 21 | Use one URL convention, and answer API paths with JSON | cross-cutting | yes | yes | yes |
| 22 | Create, update and delete locations through the API | geomap | yes | partly | partly |
| 23 | Return every field of a location, and its related objects as keys | geomap | yes | yes | no |
| 24 | Return the coordinates of a location as numbers | geomap | yes | yes | yes |
| 25 | Filter the list of locations by area | geomap | partly | yes | yes |
| 26 | Reject the filters and the ordering the list does not apply | cross-cutting | yes | partly | partly |
| 27 | Create, update and delete deployments through the API | geomap | yes | partly | partly |
| 28 | Return every field of a deployment, and its related objects as keys | geomap | yes | yes | no |
| 29 | Give `session`, `array` and the bait type their own columns in the deployment export | geomap | yes | yes | yes |
| 30 | Write the dates of a deployment in one format | geomap | yes | yes | yes |
| 31 | Answer an empty export with an empty CSV, not a `400` | cross-cutting | yes | partly | partly |
| 32 | Filter the list of deployments by collection | geomap | yes | yes | yes |
| 33 | Filter the list of deployments by area in every version | geomap | partly | yes | yes |
| 34 | Create, update and delete resources through the API | storage | yes | partly | no |
| 35 | Return every field of a resource, and its related objects as keys | storage | yes | partly | partly |
| 36 | Serve the files of a resource with the API token | storage | yes | yes | yes |
| 37 | Do not answer `deployment__isnull` with a `500` | storage | yes | yes | yes |
| 38 | Read every list filter of a resource the same way | storage | yes | yes | yes |
| 39 | Do not turn every model field of a resource into a filter | storage | yes | partly | no |
| 40 | Add an export endpoint for resources | storage | yes | yes | yes |
| 41 | Download a set of resources through the API, asynchronously and by filters | storage | yes | partly | partly |
| 42 | Create, update and delete collections, and add or remove their resources, through the API | storage | yes | partly | no |
| 43 | Return every field of a collection, and how many resources it has | storage | yes | partly | partly |
| 44 | Give the collection endpoints one shape | storage | yes | yes | yes |
| 45 | Reject a collection `status` that does not exist | storage | yes | yes | yes |
| 46 | Create a collection from a package through the API, and follow the task | storage | yes | partly | partly |
| 47 | Read the boolean parameters of the media table as booleans | media_classification | yes | yes | yes |
| 48 | Answer an empty media or results table with an empty list, not a `400` | media_classification | yes | partly | partly |
| 49 | Let the media table be read in pages | media_classification | yes | partly | partly |
| 50 | Say in the media table what each image shows, and fill `exifData` | media_classification | yes | yes | no |
| 51 | Filter by the collection's own pk, not by its link to the classification project | media_classification | ? | yes | yes |
| 52 | Make `private_species` of the media table work | media_classification | yes | yes | no |
| 53 | Create, update and approve classifications through the API | media_classification | yes | partly | partly |
| 54 | Return in the classification list the fields the results table has | media_classification | yes | yes | no |
| 55 | Document the format of the results table that can be imported, and what `observationID` is | media_classification | yes | yes | yes |
| 56 | Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row | media_classification | yes | yes | yes |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | media_classification | yes | no | no |
| 58 | Answer `classified` and `classified_ai` in the results and media tables | media_classification | yes | yes | no |
| 59 | Call the filter for an approved classification the same in v1 and v2 | media_classification | yes | yes | yes |
| 60 | Make `approved` work in the AI results table of v2 | media_classification | yes | yes | partly |
| 61 | Return the same fields in the AI classification list of v1 and v2 | media_classification | yes | partly | partly |
| 62 | Use one scale for the confidence of an AI classification | media_classification | yes | yes | yes |
| 63 | Filter the user and AI lists by deployment or collection without the project | media_classification | yes | partly | partly |
| 64 | Apply the same filters to the user and AI lists in v1 and v2 | media_classification | yes | partly | partly |
| 65 | Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null` | cross-cutting | yes | yes | yes |
| 66 | Read the list parameters of the data package (`keywords`, `licenses`, `private_species`) | media_classification | yes | partly | partly |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | media_classification | yes | partly | partly |
| 68 | Do not fail the data package of a project with no admin | media_classification | ? | partly | partly |
| 69 | Limit the sequences to what the user can see, and fix their `search` | media_classification | yes | partly | partly |
| 70 | Do not show every account and its email to every user, and let the user list be filtered | accounts | yes | partly | partly |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | cross-cutting | yes | partly | partly |
| 73 | Link each collection of a package to its own classification project | storage | yes | yes | no |
| 74 | Do not drop rows from a list when its cached count is stale (v1) | media_classification | no | partly | partly |
| 75 | Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2) | media_classification | yes | yes | yes |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | media_classification | yes | partly | partly |
| 77 | Page the lists of sequences, the classifications map and the resources of a location | cross-cutting | yes | partly | partly |
| 78 | Refresh the cached count of a list when rows are added | cross-cutting | yes | partly | partly |
| 79 | Page large lists with a cursor | cross-cutting | yes | partly | partly |
| 80 | Give clients a transition when routes are removed, and version the API | cross-cutting | yes | partly | partly |
| 81 | Do not put exception texts in error responses | cross-cutting | yes | no | no |
| 82 | Reject unknown values of the classification import flags | media_classification | ? | yes | yes |
| 83 | Say when `page_size` is capped | cross-cutting | yes | yes | yes |
| 84 | Publish the API schema without login | cross-cutting | yes | no | no |
| 85 | Check the species of an import against the project's classificator | media_classification | ? | partly | no |
| 86 | Expose AI providers, pipelines and runs through the API | media_classification | yes | no | no |
| 87 | Name the routes of the API consistently | cross-cutting | yes | yes | yes |
| 88 | Remove the operations that do nothing | citizen_science | ? | no | no |
| 89 | Describe the error answers and the CSV answers in the API schema | cross-cutting | yes | no | no |

#### 1. Add an endpoint to create research projects

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** As on v1, `ResearchProjectViewSet` is read-only: there is no API to create a research project. The v1
web form is not what v2 uses either: a project is created in the web interface (the SDK's form-based `create()` works on
v1 only and raises `UnsupportedVersionError` on v2), so a script or integration cannot create one on v2 at all.

**Example (v2).wildINTEL-Spain**

```text
POST /research/api/projects
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST research/api/projects`, authenticated with a token, answering `201` with the project as `GET
research/api/projects/<pk>` shows it. As in the form, the authenticated user becomes the owner and a project
administrator, and a non-staff user's project stays *not approved* until an administrator approves it.

Fields: `name`, `acronym` (3 to 10 characters; both unique), `sampling_design`, `sensor_method`, `animal_types`,
`bait_use`, `event_interval`, `keywords`, `abstract`, `methods`, `description`, and `project_roles`. `keywords` is a
**list**: the web form takes a single string, and Trapper parses it with django-taggit, which splits on spaces when
there is no comma, so one keyword with a space (`camera trap`) is saved as two (`camera` and `trap`) unless it is
quoted. A list has no such trap.

**Members in the same request.** The web form takes the project's members together with the project (a `project_roles`
formset). Checked against a v1.7.4 server: it accepts any number of rows, each with a user and a role (`1` admin, `2`
expert, `3` collaborator); it refuses the same user twice with `This user already has a role in this project.`; and it
does not require the creator to be one of the members, nor any member at all. The endpoint should take the same list, so
that a project and its team are created in one call, and answer `400` for a repeated user:

```json
{"name": "Doñana mammals", "acronym": "DONMAM",
 "project_roles": [{"user": 7, "name": "expert"}, {"user": 9, "name": "collaborator"}]}
```

**In the SDK.** *Decision (2 Dec 2026): the SDK does not support creating research projects, in any Trapper version; `research_projects.create()` was removed from the SDK.* It used to simulate the form with a cookie session and a CSRF token. It needs
`user_name`/`user_password` (the *email* on servers that log in by email), so a token alone cannot create a project.
Members can be sent with it, but only when the project is created: there is no way to change them afterwards (see #6).

#### 2. Add update and delete endpoints for research projects

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `research/project/update/<pk>/` and `research/project/delete/<pk>/` are web views
only. The serializer already tells the client whether the user may use them (`update_data`, `delete_data`), but there is
no API call to use them with.

**Example (v2).**

```text
PATCH /research/api/projects/1
→ 405 application/json  {"detail":"Method \"PATCH\" not allowed."}

DELETE /research/api/projects/1
→ 405 application/json  {"detail":"Method \"DELETE\" not allowed."}
```

**Proposal.** `PATCH`/`PUT`/`DELETE research/api/projects/<pk>`, honouring the existing role permissions (administrators
only).

**In the SDK.** None, and none planned: *decision (2 Dec 2026): the SDK does not update or delete research projects, in any Trapper version, as it does not create them.*

#### 3. Return every research project field from the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `ResearchProjectSerializer.Meta.fields` is a hand-written list that stops at what
the web grid needs. These model fields are stored but never returned: `sampling_design`, `sensor_method`,
`animal_types`, `bait_use`, `event_interval`, `abstract`, `methods`, `description` and `is_citizen_science`. Today's
output has only `pk`, `name`, `owner`, `owner_profile`, `acronym`, `keywords`, `date_created`, `project_roles`,
`update_data`, `detail_data`, `delete_data` and `status`.

**Example (v2).**

```text
GET /research/api/projects/1
→ 200 application/json  keys: ['acronym', 'date_created', 'delete_data', 'detail_data', 'keywords', 'name', 'owner', 'owner_profile', 'pk', 'project_roles', 'status', 'update_data']
```

**Proposal.** Return them, with each choice field as its value and its label. Keep the grid-oriented fields
(`update_data`, ...) so nothing existing breaks.

**In the SDK.** None. A project created with those values cannot be read back through the API (only on the web page of
the project).

#### 4. Let owners see their own pending research projects

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**. A pending project (`PEND`, owner `rp_user`) made for the example

**Problem (v2, the same as on v1).** `ResearchProject.objects.get_accessible()` ends in `.filter(status=True)`, so it
hides every project that is not approved, even from its owner. A non-staff account creates its project with
`status=None` (waiting for an administrator) and then cannot find it through the API.

**Example (v2).**

```text
GET /research/api/projects?search=Pending  (as rp_user)
→ 200 application/json  count 0: []
```

**Proposal.** Include, for the owner and the project's administrators, the projects that are not yet approved, and
return their `status` so a client can tell them apart.

**In the SDK.** None: `research_projects.create()`, which returned `None` when the new project could not be read back, was removed (decision of 2 Dec 2026: the SDK does not create research projects).

#### 5. Answer rejected create/update requests with a JSON `400`

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Not checked**. The web forms of v2 were not tried

**Problem (v2, the same as on v1).** The web forms answer an invalid submission with `200` and the form re-rendered as
HTML. The reason is inside the markup (for a research project, `name: Research project with this Name already exists.`
in a `help-block`; the page banner only says "Error creating new project").

**Proposal.** In the API endpoints from #1, #2, #6, #7, #8 answer `400` with the errors by field:

```json
{"name": ["Research project with this Name already exists."], "acronym": ["Ensure this value has at least 3 characters (it has 2)."]}
```

**In the SDK.** `APIClientBase._extract_html_error_text()` scrapes the `help-block` markup. It breaks when the template
changes.

#### 6. Manage research project roles and collections through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** Granting a role on a project, and linking or unlinking collections
(`project/collection/add/` and its delete views), only exist as web forms. The API reads both (`project_roles`,
`research/api/project/<pk>/collections`) but cannot change them.

**Example (v2).**

```text
POST /research/api/project/1/collections
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** Endpoints to add, change and remove the roles of a project, and to link or unlink a collection
(`POST`/`DELETE research/api/project/<pk>/collections`).

**In the SDK.** None.

#### 7. Add create endpoints for classification projects and classificators

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** `ClassificationProjectViewSet`, `ClassificationProjectCollectionViewSet` and `ClassificatorViewSet`
are read-only, as on v1. Classification projects, their collections and classificators are created in the web interface
only (the classificator's `update_data` points to `/admin/media_classification/ classificator/<pk>/change/`); the SDK's
form-based `create()` methods work on v1 only.

**Example (v2).**

```text
POST /media_classification/api/projects
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}

POST /media_classification/api/classificators
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST media_classification/api/projects`, `POST .../project/<pk>/collections` and `POST
media_classification/api/classificators`, answering `201`. A classificator is a taxonomy and attribute schema, so its
JSON representation (species, tracked species, the dynamic attributes and the form template) needs agreeing first.

**Notes.** Adding collections to a classification project (`project/collection/add/`) takes the primary keys of the
*research project's* collection links (`ResearchProjectCollection`), not of the storage collections, and the collections
must already be linked to the research project. An API should take the storage collection primary keys and say clearly
when one is not part of the research project.

**In the SDK.** `classification_projects.create()`, `.add_collections()` and `.remove_collection()`
simulate the forms. `classificators.create()` did too and was removed on 2 Dec 2026: the SDK does not create classificators in any version.

#### 8. Import locations and deployments through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** The REST API is read-only for locations and deployments, and the v1 import forms are gone: v2 imports
them with **Django-admin actions** (`/admin/geomap/location/import-locations/`,
`/admin/geomap/deployment/import-deployments/`), which need a web session of a **staff** account and a CSRF token
scraped from the admin page. A token is redirected to the admin login.

**Example (v2).**

```text
GET /admin/geomap/location/import-locations/
→ 302 → /admin/login/?next=/admin/geomap/location/import-locations/
```

**Proposal.** `POST geomap/api/locations/import/` and `POST geomap/api/deployments/import/`, with token authentication,
taking the same CSV (and GPX for locations) and fields as the forms, and answering `202` with something to follow the
import by (see #9).

**In the SDK.** `locations.import_locations()` and `deployments.import_deployments()` simulate the forms.

#### 9. Expose the outcome of asynchronous imports

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** Locations and deployments are imported by a celery task, and there is no endpoint
to ask whether it finished or failed. A failure is only visible in the task result table, and the request that queued it
has already answered success.

**Proposal.** Return a task id when the import is queued and offer `GET .../tasks/<id>/` with `state`, `progress` and
the per-row errors when it fails.

**In the SDK.** `wait_for_import()` polls the list API until the imported rows appear, and gives up after a timeout. It
cannot tell a failed import from a slow one.

#### 10. Answer an invalid classification import with a `400` and the report

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `POST media_classification/api/classifications/import/` answers a bare HTTP `500`
when the table fails validation: Trapper cannot serialize its own validation report. Seen on v1 and v2.

**Example (v2).**

```text
POST /media_classification/api/classifications/import/
→ 500 text/html  (HTML page: Server Error (500))
```

**Proposal.** Answer `400` with the validation report (the failing rows and why).

**In the SDK.** `import_classifications(check_table=True)` checks the table locally first (`_id` and
`classificationMethod` columns, `sex` only `female`/`male`), and the `APIError` for a `500` lists what to check.

#### 11. Reject a blank `timezone` and `research_project` on import

**Labels:** bug, geomap  
**Fixed by the SDK:** yes  
**On v2:** **Not checked**. The admin import of v2 was not tried with a blank timezone

**Problem (v2, the same as on v1).** `LocationImportForm` declares `timezone` and `research_project` with
`required=False`. A missing `research_project` is rejected later by `clean_research_project()` with a `200` that looks
like success. A blank `timezone` is not rejected at all: the rows are saved with `bulk_create()`, which skips model
validation, and the corrupt value breaks later listings with a `500`, long after the import reported success.

**Proposal.** Declare both fields as required in the form, and validate the rows before `bulk_create()`.

**In the SDK.** `import_locations()` makes both arguments mandatory.

#### 12. Accept token authentication for every write operation

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** Everything that is not in the REST API needs a web session: the location and deployment imports are
Django-admin actions (staff only, #8), and research projects, classification projects and classificators are created in
the web interface. An integration that holds only a token cannot do any of it.

**Example (v2).**

```text
GET /admin/geomap/location/import-locations/
→ 302 → /admin/login/?next=/admin/geomap/location/import-locations/
```

**Proposal.** Give each write operation an API endpoint (the issues above), so that a token is enough.

**In the SDK.** `session_login()` and `session_post_multipart()`.

#### 13. Do not delete on a `GET` request

**Labels:** bug, security  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Not checked**. Not checked on v2 (the delete views were not tried)

**Problem (v2, the same as on v1).** `BaseDeleteView` deletes the object on `GET` (`project/collection/delete/<pk>/`,
`project/delete/<pk>/`, and every view built on it). A `GET` that changes data can be triggered by a link, an image tag
or a prefetch, and is not protected by the CSRF token the `POST` variant carries. Deleting a project collection also
deletes the classifications made on it (`on_delete=CASCADE`).

**Proposal.** Delete only on `DELETE` (or `POST`) and answer `204`, with the reason in the body when it is refused (no
permission, protected objects) instead of a redirect with a flash message.

**In the SDK.** `remove_collection()` issues the `GET` and then checks through the API that the link is gone.

#### 14. Return primary keys, not names, for the related objects of a classification project

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET media_classification/api/projects/` returns `classificator` as a primary key
but `research_project` as the research project's *name*. A client cannot tell which research project it is without a
second lookup by name, and the add-collections form needs the primary key.

**Example (v2).**

```text
GET /media_classification/api/projects/1
→ 200 application/json
{"pk": 1, "name": "Mamíferos de Doñana y Sierra Morena", "classificator": 1, "research_project": "SDK test project", "owner": "sdktest"}
```

**Proposal.** Return both as primary keys (plus the name next to it if it is wanted, e.g. `research_project` and
`research_project_name`).

**In the SDK.** The research project's primary key is looked up by its name, which is unique.

#### 15. Return the species and standard attributes of a classificator

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET media_classification/api/classificators/` returns the name, the owner, the
`predefined_attrs`/`custom_attrs` and the attribute order, but not what the creation form asks for: `species`,
`tracked_species`, `template` and the standard flags (`sex`, `age`, `count_new`, `behaviour`, `individual_id`,
`classification_confidence`). They can be set and not read back.

**Example (v2).**

```text
GET /media_classification/api/classificators/1
→ 200 application/json
{"pk":1,"name":"Mamíferos ibéricos","owner":"sdktest","owner_profile":null,"updated_date":"2026-11-25T13:54:19.009657Z","static_attrs_order":"is_setup","dynamic_attrs_order":"observation_type,species,count,sex,age","description":"","group_level_annotations":false,"update_data":"/admin/media_classification/classificator/1/change/","detail_data":"/admin/media_classification/classificator/1/change/","delete_data":"/admin/media_classification/classificator/1/delete/"}
```

**Proposal.** Return them. The attribute order only lists the enabled optional attributes, so the flags can be guessed
from it, but the species and the template cannot.

**In the SDK.** None.

#### 16. Reject unknown species when saving a classificator

**Labels:** bug, media_classification  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Not checked**. The classificator form of v2 was not tried

**Problem (v2, the same as on v1).** `ClassificatorForm.clean()` turns the comma-separated species into
`Species.objects.filter(pk__in=...)`. A primary key that does not exist is dropped without an error, so a classificator
whose `species` are all unknown is saved with an empty list, which means *every species is valid*.

**Proposal.** Compare the number of species found with the number asked for, and fail with the unknown keys. Same for
`tracked_species`.

**In the SDK.** None: the docs ask the user to check the keys with `client.species`.

#### 17. Approve or reject a pending research project through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** A project created by a non-staff account stays *not approved* (`status=None`) until
an administrator approves it, and that is only possible in the Django admin: the field is read by the API and set
nowhere else (the creation view sets it to approved for staff, and nothing else touches it). The administrators are
notified by e-mail with a link to the admin.

**Example (v2).**

```text
POST /research/api/projects/1/approve
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** An action for administrators, for example `POST research/api/projects/<pk>/approve` and `.../reject`, or
`status` as a writable field of the `PATCH` in #2. Approving already sends the notification to the owner (a signal on
the status change), so nothing else has to change.

**In the SDK.** None: an integration that creates projects for non-staff accounts cannot finish the job.

#### 18. Filter research projects by name, status and keyword, and reject unknown filters

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `ResearchProjectFilter` accepts `owner`, `keywords` and `acronym`; search covers
name, acronym, abstract and owner but is a partial match. Checked against a v1.7.4 server:

- `name` and `status` are **not** filters, and are **ignored silently**: `?name=zzz` and `?status=false` return the same
  20 projects as no filter at all. A client that mistypes a filter name gets everything.

- `keywords` filters by the primary key of the tag, but no endpoint lists the keywords, so a client cannot know the key.
  An unknown key answers `400`, as it should.

The same happens on the other endpoints: `GET geomap/api/locations?unknown_filter=1` returns all 16 locations of the
test server, as no filter would.

**Example (v2).**

```text
GET /research/api/projects?name=zzz
→ 200 application/json  count 2

GET /research/api/projects?status=false
→ 200 application/json  count 2

GET /research/api/projects
→ 200 application/json  count 2
```

**Proposal.** Add `name` (exact) and `status` filters; accept keywords by name (`?keywords=mammals`) or add a keywords
endpoint; and answer `400` for a query parameter the endpoint does not know, as it does for a bad `keywords` value.

**In the SDK.** `search=` and a comparison of the name in the client.

#### 19. Expose the valid values of the research project choice fields

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `sampling_design`, `sensor_method`, `animal_types` and `bait_use` accept a closed
list of values, but nothing in the API lists them: there is no endpoint, and `OPTIONS research/api/projects` returns
only the name, description and parsers (the viewset is read-only, so it has no field metadata). Clients copy the lists
from Trapper's source code and can fall behind.

**Example (v2).**

```text
OPTIONS /research/api/projects
→ 200 application/json
{"name":"Research Project List","description":"Return list of research projects.\nList of projects is limited only to those which are accessible\nfor current user (if provided)","renders":["application/json"],"parses":["application/json","application/x-www-form-urlencoded","multipart/form-data"]}
```

**Proposal.** Once the endpoint of #1 exists, `OPTIONS` on it would describe the fields with their choices, which is
what Django REST Framework does by default for a writable serializer. Until then, a read-only listing would do.

**In the SDK.** The values are copied into `trapper_client.enums`.

#### 20. Return the primary keys of the owner and the members of a research project

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET research/api/projects` returns the owner as a display name (`"owner":
"rp_staff"`) and a profile URL, and each entry of `project_roles` as `user` (a displawildINTEL-Spainy name), `username`, `profile` (a
URL) and `roles` (labels, as in `["Admin"]`). Checked against a v1.7.4 server: no primary key of a user, and no numeric
value of a role. A client cannot tell which user of `accounts/api/users` is the owner or a member without matching
names, and cannot compare a role with the values the form accepts (`1`, `2`, `3`).

**Example (v2).**

```text
GET /research/api/projects/1
→ 200 application/json
{"owner": "sdktest", "owner_profile": null, "project_roles": [{"user": "ana", "username": "ana", "profile": null, "roles": ["Expert"]}, {"user": "luis", "username": "luis", "profile": null, "roles": ["Collaborator"]}, {"user": "rp_staff", "username": "rp_staff", "profile": null, "roles": ["Admin"]}, {"user": "rp_user", "username": "rp_user", "profile": null, "roles": ["Collaborator"]}, {"user": "sdktest", "username": "sdktest", "profile": null, "roles": ["Admin"]}]}
```

**Proposal.** Return the owner and every member with their primary key (`owner` as an object, or an `owner_id` next to
the name), and each role as its value and its label, as proposed for the choice fields in #3. This is what the create
and roles endpoints of #1 and #6 would take.

**In the SDK.** Members are matched by user name.

#### 21. Use one URL convention, and answer API paths with JSON

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The API mixes two conventions. Checked against a v1.7.4 server:

- `research/api/projects`, `research/api/projects/3`, `media_classification/api/projects` and
  `media_classification/api/classificators` answer `200`, while the same paths with a trailing slash answer `404`.

- `geomap/api/locations/geojson/` answers `200` and without the slash it answers `404`.

- A path that is not found under `/api/` answers an **HTML** page (`404 text/html`) for some routes and JSON for others.

A client has to know which convention each route uses, and cannot read the error of a wrong one.

**Example (v2).**

```text
GET /research/api/projects
→ 200 application/json  {"pagination":{"page":1,"page_size":10,"pages":1,"count":2},"results":[{"pk":2,"name":"Pending project of rp_user","owner":"rp_user","owner_profile":null,"acronym":"PEND","keywords":[],"date_created":…

GET /research/api/projects/
→ 404 text/html  (HTML page: Page not found (404))

GET /geomap/api/zzz
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** One convention for every route (the router's own is no trailing slash), accepting the other with a
redirect, and a JSON body for every error under the API, including `404`.

**In the SDK.** Each component spells its endpoint the way the server expects it.

#### 22. Create, update and delete locations through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `LocationViewSet` is a `PaginatedReadOnlyModelViewSet`: `OPTIONS
geomap/api/locations` answers `Allow: GET, HEAD, OPTIONS`. A location can only be created in bulk, by the CSV import
form (#8), and can only be edited or deleted in the web map (`update_data` points to
`/geomap/map/?locations=16&edit=true`). The import creates locations; it does not update the ones that exist: it only
reads `locationID`, `longitude`, `latitude` and a few optional columns, ignores `_id`, and rejects a `locationID` that
exists in the research project. The **deployment** import does update, with its `update` option and an `_id` column
(*checked in the source, v1*), so the two imports behave differently.

**Example (v2).**

```text
OPTIONS /geomap/api/locations
→ 200  Allow: GET, HEAD, OPTIONS

POST /geomap/api/locations
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST geomap/api/locations`, and `PATCH`/`PUT`/`DELETE geomap/api/locations/<pk>`, with token
authentication and the permissions the web views already check (owner and managers). Fields: `location_id`, `name`,
`description`, `coordinates`, `timezone`, `ignore_DST`, `coordinate_uncertainty`, `is_public` and `research_project`.
Validate the `timezone` (see #11).

**In the SDK.** `locations.import_locations()` creates locations from a CSV, one row or many. There is no way to correct
or delete one.

#### 23. Return every field of a location, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** Checked against a v1.7.4 server, `GET geomap/api/locations` returns `city`,
`coordinates`, `country`, `county`, `date_created`, `description`, `is_public`, `location_id`, `name`, `owner`,
`owner_profile`, `pk`, `research_project`, `state`, `timezone` and the `update_data`/`delete_data` URLs. It leaves out
`ignore_DST`, `coordinate_uncertainty` and `managers`, which the model has and the CSV export
(`geomap/api/locations/export/`) partly carries (`ignoreDST`). Related objects are display values, not keys:

- `owner` is a user name (`"rp_staff"`);

- `research_project` is the **acronym** (`"c50e23d"`), while the CSV export gives its primary key (`1`) in
  `researchProject`: the same field in two shapes.

The same location comes in **three shapes**, and neither the JSON nor the export holds every field. Checked on v1.7.4
and on a v2 server: the JSON has the name, the owner, `is_public`, `date_created` and the place names that the export
does not have; the export has `ignoreDST`, `habitat`, the research project as a key and the coordinates as two numbers,
which the JSON does not.

**Cause.** In Trapper's source there is one serializer per shape, each with its own hand-written field list:
`LocationSerializer` (the JSON list and detail), `LocationGeoSerializer` (the GeoJSON, which only sends `pk`,
`location_id` and `name`) and `LocationTableSerializer` (the CSV). They are not derived from one another, so they drift
apart.

**On v2.** The JSON does not even carry `city`, `county`, `state` and `country`, while the export carries `country`.

**Example (v2).**

```text
GET /geomap/api/locations/6
→ 200 application/json
{"pk":6,"name":"Sierra Morena - Arroyo Hondo","date_created":"2026-11-25T13:54:12.174992Z","description":null,"location_id":"sm-02","is_public":false,"coordinates":"-6.1995, 38.221","owner":"sdktest","owner_profile":null,"research_project":"SDKT","timezone":"Europe/Madrid","update_data":null,"delete_data":null}

GET /geomap/api/locations/export/?pk=6
→ 200 text/csv
locationID,longitude,latitude,timezone,ignoreDST,habitat,comments,_id,researchProject
sm-02,-6.1995,38.221,Europe/Madrid,False,,,6,1
```

**Proposal.** Return the missing fields, and the owner and the research project as primary keys (with the name or
acronym next to them if it is wanted). Same as #14 and #20 for classification and research projects. Make the JSON
detail the complete representation of a location, and build the other two from it (or from one shared field list) so
that the same piece of data cannot change value with the format.

**In the SDK.** `locations.export(file=None)` returns `ignore_dst`, `habitat` and `research_project_id`, so those can be
read from there; the SDK does not join the two shapes. `Location` gets `longitude` and `latitude` from the coordinates
string. `coordinate_uncertainty` and `managers` are in neither, and cannot be read.

#### 24. Return the coordinates of a location as numbers

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The list returns `"coordinates": "-6.44, 37.05"`, a single string with the
longitude first. There is no GeoJSON or pair of numbers, and nothing says which is the axis order.

**On v2.** The GeoJSON endpoint (`geomap/api/locations/geojson/`) returns a proper `Point` (`[-6.44, 37.05]`), but it
was removed in Trapper v2.

**Example (v2).**

```text
GET /geomap/api/locations/6
→ 200 application/json
{"pk": 6, "location_id": "sm-02", "coordinates": "-6.1995, 38.221"}
```

**Proposal.** `longitude` and `latitude` as numbers in the list and the detail (or a GeoJSON `geometry`), in Trapper v1
and v2.

**In the SDK.** `Location.coordinates` is the raw string; the caller splits it. The GeoJSON endpoint is wrapped by
`client.locations_geojson` (Trapper v1 only).

#### 25. Filter the list of locations by area

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Partly**

**Problem (v2, the same as on v1).** `LocationFilter` excludes `coordinates`, so the list has no complete spatial
filter. Checked live:

| | `in_bbox` | `radius` |
|---|---|---|
| v1, `GET geomap/api/locations` | **ignored silently** (`0,0,1,1` returns 16 of 16) | **ignored silently** |
| v2, `GET geomap/api/locations` | applied, edges included (`-7,36,-5,38` returns 13 of 15) | **ignored silently** |
| v1, GeoJSON endpoint | applied | applied |

**On v2.** The only endpoint that applies `radius` is the GeoJSON one, which Trapper v2 removed.

**Example (v2).**

```text
GET /geomap/api/locations?in_bbox=-7,36,-5,37.2
→ 200 application/json  count 19

GET /geomap/api/locations?radius=-6.44,37.05,1
→ 200 application/json  count 21

GET /geomap/api/locations
→ 200 application/json  count 21
```

**Proposal.** Apply `in_bbox` and `radius` on the list in every version, and keep them when the GeoJSON endpoint goes.

**In the SDK.** `client.locations.in_area(bbox=..., center=..., radius=...)` filters on the client, in both versions (on
v2 it also sends the box as `in_bbox`, to read fewer pages), and the SDK warns when a filter the list does not apply is
passed (see entry 26). `client.locations_geojson.get(in_bbox=..., radius=...)` still works on Trapper v1.

#### 26. Reject the filters and the ordering the list does not apply

**Labels:** enhancement, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The list endpoints answer `200` with **every** item when a query parameter is not a
filter they know, so a typo or a filter that exists only in the other version looks like a success. Checked live on the
locations list in v1 and v2: `?foo=bar`, `?ignoreDST=true`, `?radius=0,0,1` and `?country=ZZ` on v2 change nothing.
`?ordering=-name` and `?ordering=bogus` also change nothing: the list is not orderable, and says nothing. (A filter with
an invalid value is answered with a `400` and the field, as it should.)

**Example (v2).**

```text
GET /geomap/api/locations?foo=bar
→ 200 application/json  count 21

GET /geomap/api/locations?ordering=bogus
→ 200 application/json  count 21

GET /geomap/api/locations?is_public=maybe
→ 200 application/json
{"pagination":{"page":1,"page_size":10,"pages":3,"count":21},"results":[{"pk":21,"name":null,"date_created":"2026-11-25T17:14:34.884020Z","description":null,"location_id":"e2e-522bd9a5","is_public":fa…
```

**Proposal.** Answer `400` with the names of the unknown parameters, or at least list the accepted filters in the
`OPTIONS` response, and either implement `ordering` or reject it.

**In the SDK.** For locations and deployments, `UnknownFilterWarning` names the filters the server would ignore; the
filters each version applies are listed in their guides (checked live on v1 and v2: `colls`, `collections`, `ordering`,
`radius`, `bait_use` and a typo are ignored on the deployment list too), and for resources (`ordering`, `in_bbox`,
`radius` and a typo; `locations_map` on v2) and collections (`ordering`, `description`, `date_created`, a typo;
`locations_map` on v2). The media table of a classification project (and the classification list and results) are
described in #47 to #51; the other endpoints are not checked yet.

#### 27. Create, update and delete deployments through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `DeploymentViewSet` is a read-only viewset: `OPTIONS geomap/api/deployments` and
`geomap/api/deployments/<pk>` answer `Allow: GET, HEAD, OPTIONS` on v1 and v2. A deployment can be created in bulk by
the CSV import form (#8), and created, edited or deleted one by one only in the web views
(`geomap/deployment/create|update|delete/<pk>/`). The import is the one way to **update** by script: with its `update`
option and an `_id` column it changes the deployments that exist (checked on v1 and v2: export, edit, import, and the
value changes). Two things make that fragile:

- It answers `True` before the change is applied, and nothing says when it has been (#9): a read just after still gives
  the old value.

- A number that is `0` is stored as `NULL`: importing `cameraHeight=0` as an update leaves the height empty (checked on
  v1 and v2), because the importer skips every falsy value (`if val:`).

**Example (v2).**

```text
OPTIONS /geomap/api/deployments/1
→ 200  Allow: GET, HEAD, OPTIONS

PATCH /geomap/api/deployments/1
→ 405 application/json  {"detail":"Method \"PATCH\" not allowed."}
```

**Proposal.** `POST geomap/api/deployments`, and `PATCH`/`PUT`/`DELETE geomap/api/deployments/<pk>`, with token
authentication and the permissions the web views already check, and a way to know when an import has finished (#9).
Apply an explicit `0` and an empty text as such.

**In the SDK.** `deployments.import_deployments(update=True)` with the CSV that `deployments.export(raw=True)` gives (it
keeps `_id`), and `deployments.wait_for_update()` to know when the new values are there. There is no way to create or
delete a single deployment, and a `0` cannot be written.

#### 28. Return every field of a deployment, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** Checked on v1 and v2, a deployment has two shapes and neither is complete. `GET
geomap/api/deployments` gives `pk`, `deployment_code`, `deployment_id`, `location`, `location_id`, `start_date`,
`end_date`, `owner`, `owner_profile`, `research_project`, `tags`, `correct_setup`, `correct_tstamp` and three action
URLs. `geomap/api/deployments/export/` gives 25 columns, among them the camera fields, `habitat`, `deploymentComments`,
`latitude` and `longitude`, but **not** the owner, the research project, `correct_setup` or `correct_tstamp`. From the
model, `view_quality`, `date_created`, `managers`, `capture_method`, `is_incomplete` and `status` are in neither
*(unverified on a server)*. As with locations (#23), each shape is built by its own serializer. Besides:

- The related objects come in different forms in the same row: `location` is a primary key, `location_id` the text key
  of that location, `research_project` an **acronym** and `owner` a **user name**, and the export has none of the three.

- The same flag has opposite meanings: `correct_tstamp` is `true` when the timestamps are right, and the export column
  `timestampIssues` is `true` when there are problems. The export negates it and the import negates it back (checked:
  importing `timestampIssues=true` sets `correct_tstamp` to `false`).

- The list has fields made for the web page: `detail_data`, `update_data`, `delete_data` and `owner_profile` are URLs of
  the web views on v1 and `null` on v2.

**Example (v2).**

```text
GET /geomap/api/deployments/1
→ 200 application/json  keys: ['correct_setup', 'correct_tstamp', 'delete_data', 'deployment_code', 'deployment_id', 'detail_data', 'end_date', 'location', 'location_id', 'owner', 'owner_profile', 'pk', 'research_project', 'start_date', 'tags', 'update_data']

GET /geomap/api/deployments/export/?pk=1
→ 200 text/csv  (25 columns)
deploymentID,locationID,locationName,latitude,longitude,coordinateUncertainty,deploymentStart,deploymentEnd,setupBy,cameraID,cameraModel,cameraDelay,cameraHeight,cameraDepth,cameraTilt,cameraHeading,detectionDistance,timestampIssues,baitUse,featureType,habitat,deploymentGroups,deploymentTags,deploymentComments,_id
```

**Proposal.** One serializer for the whole deployment, with the related objects as primary keys (and a name next to them
if it helps), and the others (CSV, GeoJSON) built from it. Name the timestamp flag the same way in both. Leave the
web-page fields out of the API.

**In the SDK.** The guide lists the fields of each shape and gives the join by `pk` that gets all of them; the fields
that are in neither cannot be read.

#### 29. Give `session`, `array` and the bait type their own columns in the deployment export

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** The export has no `session`, `array` or `baitType` column. `DeploymentsSerializer` packs the first two
into `deploymentGroups` (`session:S | array:A`) and the tags into `deploymentTags`, joined by ` | `, and **appends** the
bait type to those tags as `baitType:<value>`, so a bait looks like a tag. Checked on v2 with a deployment imported with
`session:s1 | array:a1` and `spring | x`: the export gives those two columns as they went in. The importer reads
`deploymentGroups` and `deploymentTags` back, but has no `baitType` column, so a bait cannot be set by import and the
packed form was read from the source only *(unverified on a server)*. `baitUse` is derived from the bait type.

**Example (v2).**

```text
GET /geomap/api/deployments/export/?pk=1
→ 200 text/csv
deploymentID,locationID,locationName,latitude,longitude,coordinateUncertainty,deploymentStart,deploymentEnd,setupBy,cameraID,cameraModel,cameraDelay,cameraHeight,cameraDepth,cameraTilt,cameraHeading,detectionDistance,timestampIssues,baitUse,featureType,habitat,deploymentGroups,deploymentTags,deploymentComments,_id
don01-2024a-don-01,don-01,Doñana - Laguna del Sopetón,37.0521,-6.4412,10,2024-03-01T10:00:00+0100,2024-04-15T09:30:00+0200,"","","",,,,,,,false,false,"","",,"","",1
```

**Proposal.** Real `session`, `array` and `baitType` columns, accepted by the import too, and the tags alone in
`deploymentTags`.

**In the SDK.** `DeploymentExport` splits them: `session`, `array`, `tags` and `bait_type`.

#### 30. Write the dates of a deployment in one format

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The same instant is written in two ways. Checked on v1 and v2: the JSON list gives
`2024-01-01T00:00:00+01:00` and the export `2024-01-01T00:00:00+0100`, without the colon in the offset. The timezone
name is in neither shape (the offset comes from the deployment's own timezone, `start_date_tz`, in the source *(not
checked with a deployment in another timezone)*).

**Example (v2).**

```text
GET /geomap/api/deployments/1
→ 200 application/json
{"start_date": "2024-03-01T10:00:00+01:00", "end_date": "2024-04-15T09:30:00+02:00"}

GET /geomap/api/deployments/export/?pk=1
→ 200 text/csv  (1 rows)
deploymentStart,deploymentEnd
2024-03-01T10:00:00+0100,2024-04-15T09:30:00+0200
```

**Proposal.** ISO 8601 with the colon in the offset in both, and the timezone name as a field.

**In the SDK.** The dates of `Deployment` and `DeploymentExport` are read as timezone-aware `datetime`.

#### 31. Answer an empty export with an empty CSV, not a `400`

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET geomap/api/deployments/export/` and `geomap/api/locations/export/` answer `400
["Empty queryset or you have no permission to access the requested objects."]` when no row matches (checked on v1 and
v2), while the list with the same filter answers `200` with `count: 0`. A filter that matches nothing and a missing
permission look the same, and a caller must treat a `400` as a normal result.

**Example (v2).**

```text
GET /geomap/api/deployments?deployment_code=nothing
→ 200 application/json  count 0

GET /geomap/api/deployments/export/?deployment_code=nothing
→ 400 application/json
["Empty queryset or you have no permission to access the requested objects."]
```

**Proposal.** Answer `200` with the header row only, and `403` for a missing permission.

**In the SDK.** The guide warns about the `BadRequestError`, and `deployments.wait_for_update()` counts it as "not there
yet".

#### 32. Filter the list of deployments by collection

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The list of deployments has no collection filter in the servers checked (v1.7.4 and
a v2 build): `?collections=2`, `?collection=2` and `?colls=2` are ignored and every deployment comes back, although a
deployment's media belong to collections. The development source (`v1.7.3-63`) declares a `collections` filter
(`CollectionDeploymentFilter`) in `DeploymentFilter` that the servers tested do not have, and it was **not** tried
*(unverified)*.

**Example (v2).**

```text
GET /geomap/api/deployments?collection=2
→ 200 application/json  count 22

GET /geomap/api/deployments
→ 200 application/json  count 22
```

**Proposal.** Ship that filter and apply it to the list and to the export.

**In the SDK.** `deployments.by_collection()`, `by_collection_with_counts()` and `export_by_collection()` ask the
resources API, one request per candidate deployment.

#### 33. Filter the list of deployments by area in every version

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Partly**

**Problem (v2, the same as on v1).** A deployment has no coordinates in the JSON, only its location's pk. The list
applies `in_bbox` on v2 (`-7,36,-5,38` returns 13 of 15) and **ignores it on v1** (the same request returns every
deployment); `radius` is ignored by both. The export has `latitude` and `longitude` but no spatial filter on v1.

**Example (v2).**

```text
GET /geomap/api/deployments?in_bbox=-7,36,-5,37.2
→ 200 application/json  count 20

GET /geomap/api/deployments
→ 200 application/json  count 22
```

**Proposal.** Accept `in_bbox` and `radius` on the list and the export in every version (see #25 for locations).

**In the SDK.** `deployments.in_area()` finds the locations in the area and asks for their deployments; the SDK warns
when a filter the list does not apply is passed (see entry 26).

#### 34. Create, update and delete resources through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `ResourceViewSet` is a read-only viewset: `OPTIONS storage/api/resources` answers
`Allow: GET, HEAD, OPTIONS` on v1 and v2. A resource is created by an upload (its own endpoints and the uploader), and
can only be edited or deleted in the web views: the list gives their URLs in `update_data` and `delete_data` (v1; `null`
on v2). There is no way to correct the name, the tags or the date of a resource by script, or to delete one.

**Example (v2).**

```text
OPTIONS /storage/api/resources/1
→ 200  Allow: GET, HEAD, OPTIONS

DELETE /storage/api/resources/1
→ 405 application/json  {"detail":"Method \"DELETE\" not allowed."}
```

**Proposal.** `PATCH`/`PUT`/`DELETE storage/api/resources/<pk>`, with token authentication and the permissions the web
views already check. Delete on `DELETE`, not on a `GET` (see #13).

**In the SDK.** None: resources can be read and downloaded, not changed.

#### 35. Return every field of a resource, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET storage/api/resources` gives 18 keys (checked on v1 and v2): `pk`, `name`,
`owner`, `owner_profile`, `resource_type`, `date_recorded`, `observation_type`, `species`, `tags`, `url`,
`url_original`, `mime`, `preview_url`, `thumbnail_url`, `update_data`, `detail_data`, `delete_data` and
`date_recorded_correct`. It does **not** say which deployment a resource belongs to, which collections it is in, its
`status`, when it was uploaded, or its size and checksum, although the model has them and the list can be filtered by
deployment, collection and status. The related objects that do come are names (`owner`, `tags`), and `observation_type`
and `species` are lists of strings *(not seen with data: no resource of the test servers is classified)*. As with
locations (#23), the keys the web page needs (`update_data`, `detail_data`, `delete_data`, `owner_profile`) are in the
API: URLs on v1 and `null` on v2.

**On v2.** The deployment only appears on `storage/api/resources/location/<pk>`, as the text `deployment_id` (v2; that
sub-endpoint also leaves out the name, the owner and the URLs), so finding the deployment of a resource takes one
request per deployment.

**Example (v2).**

```text
GET /storage/api/resources/1
→ 200 application/json
{"pk":1,"name":"don01-2024a_0004","owner":"sdktest","owner_profile":null,"resource_type":"I","date_recorded":"2024-03-19T13:30:31+01:00","observation_type":[],"species":[],"tags":[],"url":"/storage/resource/media/1/pfile/","url_original":"/storage/resource/media/1/file/","mime":"image/jpeg","preview_url":"/storage/resource/media/1/pfile/","thumbnail_url":"/storage/resource/media/1/tfile/","update_data":null,"detail_data":null,"delete_data":null,"date_recorded_correct":true}
```

**Proposal.** One serializer with the whole resource, the related objects as primary keys (`deployment`, `collections`,
`owner`), and the other shapes built from it. Leave the web-page fields out.

**In the SDK.** `resources.where(deployments=...)` and `where_by_collection()` go the other way: from a deployment or a
collection to its resources. The deployment of one resource cannot be read.

#### 36. Serve the files of a resource with the API token

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The resources API lists resources but does not serve their files. They come from a
web view, `storage/resource/media/<pk>/file/` (and `pfile`, `tfile`), which does not take the API token: with a token,
or with no login at all, it answers `404`, and it answers `404` too when the account has no permission (the view raises
`Http404` instead of `403`), so a missing file and a forbidden one look alike. With a web session it serves the file
(checked on v1 and v2: the original JPEG). `url` is the preview, which does not exist if it was not generated (`404`),
and `preview_url` and `thumbnail_url` fall back to a placeholder that is a static file. Behind no proxy, a development
v1 answers `200` with an empty body and an `X-Accel-Redirect` header.

There is a way in without a session, but it is not in the resources API. The view accepts the resource's own token as
`?rt=<token>`, and **the media table of a classification project** (`GET media_classification/api/media/<project_pk>/`)
gives it in the URL of every file: an anonymous `GET` of that URL answers `200` with the file (checked on v1 and v2). So
the token exists and works, but:

- it is only given for the resources of a classification project (the table lists the **final classifications** of the
  project), and the resources API, which is where a caller starts, does not have it;

- it is the resource's `token`, the same one in every table and valid until someone regenerates it with a web action
  *(from the source)*: a link that is leaked keeps working, and the API has no way to revoke or expire it.

**Example (v2).**

```text
GET /storage/resource/media/1/file/
→ 404 text/html  (HTML page: Page not found (404))

GET /storage/resource/media/1/file/  (no credentials)
→ 404 text/html  (HTML page: Page not found (404))

GET /media_classification/api/media/1/?deployment=1
→ 200 text/csv  (4 rows)
mediaID,filePath
1,http://localhost:11180/storage/resource/media/1/file/?rt=CmE4-3EtZ7l_vKeD7hVgQf9oBel7DMbr7YFq3VahbwA
2,http://localhost:11180/storage/resource/media/2/file/?rt=25UBKMOF-vSLjo82exf83CXRqnQvna9tTlk58YvossA
3,http://localhost:11180/storage/resource/media/3/file/?rt=LtV1z1w90TuIWy9Z75D_TV80vFxxbZOxepxXEYfAHhs
```

**Proposal.** `GET storage/api/resources/<pk>/file` (and `/preview`, `/thumbnail`), with token authentication, `401`,
`403` and `404` told apart, and the file in the body whatever serves it, for any resource and not only those of a
classification project. Or, at least, give the download URL of a resource in the resources API.

**In the SDK.** For the resources of a classification project, `classification_media.download_project_media_files()`
uses those URLs: only a token, in parallel, with a ZIP if wanted. For any other, `resources.download()` logs in with a
web session (`user_name`/`user_password`), streams the file to disk and retries network failures with tenacity.

#### 37. Do not answer `deployment__isnull` with a `500`

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `ResourceFilter` declares `deployment__isnull = django_filters.BooleanFilter()` and
`GET storage/api/resources?deployment__isnull=true` (or `false`) answers `500` with an **HTML** page, on v1 and v2 (an
empty value is fine). The resources without a deployment cannot be listed.

**Example (v2).**

```text
GET /storage/api/resources?deployment__isnull=true
→ 500 text/html  (HTML page: Server Error (500))
```

**Proposal.** Fix the filter (it is probably missing its `field_name` and `lookup_expr`, *not checked*), so that it
lists the resources with no deployment, and answer a server error with JSON.

**In the SDK.** `UnknownFilterWarning` names it, and the guide no longer lists it.

#### 38. Read every list filter of a resource the same way

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The list filters take their lists in two ways and fail quietly with the other one
(checked on v1 and v2): `deployments` and `collections` read repeated parameters, `pk` and `locations_map` one string
with commas. `?deployments=1,2` is **ignored** and returns every resource (29 of 29), `?collections=2,3` is a `400`,
`?pk=1&pk=2` keeps one pk, and `?locations_map=1&locations_map=2` finds nothing.

**On v2.** `locations_map` is ignored on v2 (it has no maps).

**Example (v2).**

```text
GET /storage/api/resources?deployments=1,2
→ 200 application/json  count 36

GET /storage/api/resources?deployments=1&deployments=2
→ 200 application/json  count 7

GET /storage/api/resources
→ 200 application/json  count 36

GET /storage/api/resources?collections=1,2
→ 400 application/json
{"collections":["Select a valid choice. 1,2 is not one of the available choices."]}
```

**Proposal.** One convention (repeated parameters or commas) for all of them, and a `400` for a value that cannot be
read instead of ignoring it.

**In the SDK.** The list filters accept a list or a comma-separated string and are sent the way Trapper reads each one;
the SDK warns about `locations_map` on v2.

#### 39. Do not turn every model field of a resource into a filter

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `ResourceFilter` excludes some fields and exposes the rest as filters, so the list
accepts `token`, `file_checksum_hash`, `file_size`, `mime_type` and `deployment` (checked: each one is applied on v1 and
v2). `token` is the secret that gives access to a resource with `?rt=`, and the list filters on it. Meanwhile the useful
ones are not documented.

**Example (v2).**

```text
GET /storage/api/resources?file_size=322
→ 200 application/json  count 18

GET /storage/api/resources?token=x
→ 200 application/json  count 0
```

**Proposal.** List the filters that are meant to exist, drop `token` and `file_checksum_hash`, and answer `400` to the
rest of the parameters (see entry 26).

**In the SDK.** The guide lists the filters each version applies.

#### 40. Add an export endpoint for resources

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** Locations and deployments have `.../export/` (a CSV), and resources do not:
`storage/api/resources/export` and `.../export/` answer `404` on v1 and v2.

**Example (v2).**

```text
GET /storage/api/resources/export/
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** `GET storage/api/resources/export/`, with the same filters as the list and the same columns as the list,
plus the ones entry 35 asks for.

**In the SDK.** `resources.export()` builds the CSV from the JSON list, so it reads every page.

#### 41. Download a set of resources through the API, asynchronously and by filters

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The files of several resources, those of a deployment, of a collection or of a
filtered search, cannot be asked for together. Two ways exist and neither is an API for resources:

- **The media table of a classification project** (`media_classification/api/media/<project_pk>/`, with the filters of
  the classifications list: deployment, collection, dates, species, ...) gives a URL with the resource's token for each
  file, which can be downloaded with no session (see entry 36). It works for **the resources of a classification project
  only**, and a caller must fetch the table and then make one request per file.

- **Trapper v1's web page** has *Generate data package* for the resources marked in the list (`POST
  storage/resource/data-package/`, with `resources_pks`, `package_name` and `metadata`). Checked on v1 with two
  resources: it answers `{"success": true, "msg": "...your data package is being generated now."}`, a celery task builds
  a ZIP, and the ZIP is served at `/accounts/data-package/<pk>/` with a web session (its files are `<pk>_<name>.<ext>`,
  plus a `00_METADATA.csv` with `metadata`, *from the source*). But it takes a **list of primary keys**, not filters; it
  refuses the whole package above `DATA_PACKAGE_MAX_SIZE`, 10 MB by default (*from the source*: about two hundred
  camera-trap photos); the answer **does not say which package it is** (no id, no task id) and the packages of an
  account are listed only on its profile page *(from the source)*; it takes no token; and **on v2 it does not exist**
  (`404`).

So for a resource that is in no classification project, or for a plain selection, the only way is one request per file
with a web session.

**Example (v2).**

```text
POST /storage/resource/data-package/
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** An API endpoint, in v1 and v2, that takes the filters of the resource list (`deployments`, `collections`,
`rdate_from`, `tags`, ... or a list of pks), starts the packaging as a background task and answers with a task id; `GET
.../tasks/<id>/` with its state (see #9), and a download link that takes the token once it is ready. No fixed small cap
(or one the answer states), and a `404` that tells a missing file from a permission (entry 36).

**In the SDK.** For the resources of a classification project, `classification_media.download_project_media_files()` and
`download_collection_media_files()`: only a token, in parallel (`parallel=True`), with a ZIP (`compress=True`), choosing
with the filters of the media table. For any deployment or collection, `deployments.download_resources()` and
`collections.download_resources()` (and `resources.download_many()`): one file at a time with a web session, choosing
with the filters of the resource list or a `filter_fn`, skipping what is already on disk, and reporting what failed;
sequential, so slow for thousands of files.

#### 42. Create, update and delete collections, and add or remove their resources, through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `CollectionViewSet` is read-only: `OPTIONS storage/api/collections` answers `Allow:
GET, HEAD, OPTIONS` on v1 and v2. Creating an empty collection, editing it, deleting it, and adding or removing
resources are web views: `collection/create/`, `collection/update/<pk>/`, `collection/delete/<pk>`, `collection/append/`
and `collection/resource-delete/<pk>/` *(from the source, not tried on a server)*. The delete is a `BaseDeleteView`,
which deletes on a `GET` (see #13). The only way to create a collection **with** data is a package (entry 46).

**Example (v2).**

```text
OPTIONS /storage/api/collections/1
→ 200  Allow: GET, HEAD, OPTIONS

POST /storage/api/collections
→ 405 application/json  {"detail":"Method \"POST\" not allowed."}
```

**Proposal.** `POST storage/api/collections`, `PATCH`/`PUT`/`DELETE storage/api/collections/<pk>`, and `POST`/`DELETE
storage/api/collections/<pk>/resources`, with token authentication and the permissions the web views check. Fields:
`name`, `description`, `status`, `managers`.

**In the SDK.** None for these. A collection with resources can be created from a package (`get_uploader()` and
`collections.trigger_collection()`, see entry 46).

#### 43. Return every field of a collection, and how many resources it has

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET storage/api/collections` gives nine keys (checked on v1 and v2): `pk`, `name`,
`owner`, `owner_profile`, `status`, `description`, `update_data`, `detail_data` and `delete_data`. The model has more,
and the list filters on some of them (`period_begin`, `period_end`, `cs_deployment`, `is_complete_cs_collection`,
`managers`, `members`, all applied on v1 and v2), but none is returned: not `date_created`, `period_begin`,
`period_end`, `bbox`, `managers`, `members` or the **number of resources**, which takes a request to
`storage/api/resources/collection/<pk>` to know. The last four keys are for the web page: URLs on v1 and `null` on v2,
and on v1 `delete_data` has no trailing slash (`/storage/collection/delete/2`) unlike the others.

**Example (v2).**

```text
GET /storage/api/collections/1
→ 200 application/json
{"pk":1,"name":"Doñana primavera 2024","owner":"sdktest","owner_profile":null,"status":"Private","description":"","update_data":null,"detail_data":null,"delete_data":null}
```

**Proposal.** Return the fields of the model, the related objects as primary keys, and a `resources_count`, and leave
the web-page fields out.

**In the SDK.** The number of resources is `resources.get_by_collection(pk, page_size=1).pagination.count`; the other
fields cannot be read.

#### 44. Give the collection endpoints one shape

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** Three endpoints list collections and answer in three forms (checked on v1 and v2).
`storage/api/collections` and `collections_ondemand` are paginated with the nine fields; `collections_map` has the same
fields but is **one plain list** and ignores `page_size`; `collections_append` is a plain list of only `pk` and `name`.
`collections_map/<pk>` answers the detail too, and `collections/<pk>/` with a trailing slash is a `404` (see
#21).

**On v2.** `collections_ondemand` answers `404` on v2.

**Example (v2).**

```text
GET /storage/api/collections
→ 200 application/json  paged, count 7, row keys: ['delete_data', 'description', 'detail_data', 'name', 'owner', 'owner_profile', 'pk', 'status', 'update_data']

GET /storage/api/collections_map
→ 200 application/json  a plain list of 7; first: {"pk": 1, "name": "Doñana primavera 2024", "owner": "sdktest", "owner_profile": null, "status": "Private", "description": "", "update_data": null, "detail_data": null, "delete_data": null}

GET /storage/api/collections_append
→ 200 application/json  a plain list of 7; first: {"pk": 1, "name": "Doñana primavera 2024"}

GET /storage/api/collections_ondemand
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** One shape (the paginated one) for all, `fields` to choose what a caller needs, and the same endpoints in
v1 and v2.

**In the SDK.** `where_map()`, `get_append()` and the others wrap the plain list as one page, and `where_ondemand()`
raises `UnsupportedVersionError` on v2.

#### 45. Reject a collection `status` that does not exist

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `status` is a plain `django_filters.Filter()` on the collection list: it compares
the text as it is, in upper and lower case, and a value that does not exist is an **empty result with a `200`**, not an
error (checked on v1 and v2: `?status=private` and `?status=Bogus` give 0 collections, `?status=Private` gives them).
The valid values (`Private`, `OnDemand`, `Public`, `Archived`) are listed nowhere in the API. And `pk` reads a list as
one string with commas (`?pk=2,1`) and keeps one pk when it is repeated (`?pk=2&pk=1`), unlike `owners` and
`research_projects`; see
#38.

**Example (v2).**

```text
GET /storage/api/collections?status=Bogus
→ 200 application/json  count 0

GET /storage/api/collections?status=private
→ 200 application/json  count 0

GET /storage/api/collections?status=Private
→ 200 application/json  count 7
```

**Proposal.** A `ChoiceFilter` for `status` (a `400` with the valid ones), and one convention for the lists.

**In the SDK.** `CollectionStatus` resolves `status` in any case and raises `ValueError` listing the valid values; `pk`,
`owners`, `research_projects` and `locations_map` accept a list or a comma-separated string and are sent the way Trapper
reads each one; `UnknownFilterWarning` names what the list ignores (`locations_map` is ignored on v2).

#### 46. Create a collection from a package through the API, and follow the task

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** A collection with its resources is created from a package: a YAML and a ZIP
uploaded to the account's `collections/` folder, and `POST storage/api/collection/process/` to process them (checked on
v1 and v2). The answer is `200` with a `task_id` and the collection appears seconds later, but:

- **Nothing says when the task ends or how**: no endpoint for its state (#9). A file that is skipped (an identical one,
  or an extension Trapper does not accept) goes only to a `.log` next to the ZIP *(from the source)*.

-  On v2 the **first call can answer `404`** ("The requested files were not found in your upload directory") because the
  uploaded files are moved into place a moment after the upload ends (seen once in a handful of runs). v1 answers the
  same with another message.

- The request names the files by their names in a folder of the account: no way to say which upload they are. The YAML
  needs a **classification** project (`project_id`) and deployments that exist, with the same timezone; a problem is a
  `400` with the details in `data.errors`, but the format itself is in `collection_schema.yaml`, not in the API.

**Example (v2).**

```text
POST /storage/api/collection/process/
→ 404 application/json
{"data":{"message":"The requested files were not found in your upload directory. Check the file names, and that the upload finished.","errors":null,"task_id":null}}
```

**Proposal.** `GET .../tasks/<id>/` with the state and the per-file errors, an upload that is complete (and visible)
when its last request answers, and the schema of the YAML served by the API.

**In the SDK.** The guide describes the YAML and the requirements; `get_uploader()` and
`collections.trigger_collection()` do the two steps, and an e2e test tries again for a few seconds on v2.

#### 47. Read the boolean parameters of the media table as booleans

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET media_classification/api/media/<project_pk>/` reads `trapper_url`,
`trapper_url_token`, `private_human` and `private_vehicle` with `query_params.get(name, "True") == "True"`: only the
exact text `True` is true, and `true`, `1` or any other text is **false, with no error** (checked on v1 and v2, project
2, which has two images of humans: by default 26 files are public and 2 private, with `private_human=True` the same, and
with `private_human=true` or `False` all 28 are public; `trapper_url_token=false` takes the token out of every URL).
Every other boolean filter of the API accepts `true`/`false`, and a client that sends a boolean the usual way (Python's
`True` is sent as `true`) gets the **opposite** of what it asked: `private_human=True` shows the files of the humans.

**On v2.** Also `trapper_url` is read and does nothing: `trapper_url=False` still gives absolute URLs (v2; in the source
it is parsed and never passed on).

**Example (v2).**

```text
GET /media_classification/api/media/1/?private_human=True
→ 200 text/csv  (36 rows: filePublic true 34, false 2)

GET /media_classification/api/media/1/?private_human=true
→ 200 text/csv  (36 rows: filePublic true 36, false 0)
```

**Proposal.** Read them like the filters of the same endpoint (`true`/`false`, any case), answer `400` for a value that
is neither, and drop `trapper_url` or make it work.

**In the SDK.** `private_human`, `private_vehicle`, `trapper_url` and `trapper_url_token` are sent as the text
`True`/`False` whatever boolean (or `true`/`false` text) the caller gives, and anything else is a `ValueError`.

#### 48. Answer an empty media or results table with an empty list, not a `400`

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `media_classification/api/media/<project_pk>/` and
`media_classification/api/classifications/results/<project_pk>/` answer `400 ["Empty queryset or you have no permission
to access the requested objects."]` when the filters leave no row (checked on v1 and v2: `?rdate_from=2030-01-01`),
while the list of classifications with the same filter answers `200` with `count: 0`. It is the same problem as #31, in
two more endpoints: a filter that matches nothing and a missing permission look alike.

**Example (v2).**

```text
GET /media_classification/api/classifications?project=1&rdate_from=2030-01-01
→ 200 application/json  count 0

GET /media_classification/api/media/1/?rdate_from=2030-01-01
→ 400 application/json
["Empty queryset or you have no permission to access the requested objects."]
```

**Proposal.** As in #31: `200` with the header row only, and `403` for a missing permission.

**In the SDK.** The results and media components read this `400` as an empty result (`get_*`, `where_*`, `export_*` and
the downloads), which hides a missing permission too: the two cannot be told apart.

#### 49. Let the media table be read in pages

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The media table is built in memory and sent as **one gzip CSV with every row**:
`page` and `page_size` are ignored, and `page=2` answers the same rows as `page=1` (checked on v1 with the first
dataset: 26 rows with `page_size=5`). **The other tables do the same**: the results
(`classifications/results/<project_pk>/`, see #55), the AI results (`ai-classifications/results/<project_pk>/`) and the
trap rates (`classifications/results/agg/<pk>/`, whose rows also come in a different order on each request). The request
for a project with many resources takes as long as the whole table, with no way to ask for a part of it, and the client
cannot tell how big the answer will be beforehand. The list of classifications, which has the same filters, is
paginated. `wildintel-zooniverse` says in its code that for a very large collection (R0038, about 876,000 images) one
request takes longer than the client's timeout, so it asks one deployment at a time *(its own comment, not checked
here)*.

**Example (v2).**

```text
GET /media_classification/api/media/1/?page_size=5&page=2
→ 200 text/csv  (36 rows)
```

**Proposal.** Paginate it like the other lists (with `count`), or document a limit and give a `Link`/`next` header.

**In the SDK.** Filtering by `deployment` and by `collection` makes the answer smaller, one deployment at a time. The
guide says that paging is ignored. *(Not checked: how long a table of tens of thousands of rows takes.)*

#### 50. Say in the media table what each image shows, and fill `exifData`

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** A row of the media table has eleven columns (`mediaID`, `deploymentID`,
`captureMethod`, `timestamp`, `filePath`, `filePublic`, `fileName`, `fileMediatype`, `exifData`, `favorite`,
`mediaComments`; the same on v1 and v2) and nothing about what is in the file: not the observation type, the species,
the count or a bounding box. Yet the table is filtered by them (`species`, `observation_type`, `sex`, `age`) and
`private_human` uses the observation type to hide a file. To know what an image shows, a client asks the results table
(`classifications/results/<pk>/`) and joins the two by `mediaID`. And `exifData` is always empty: in the source the
column is created with `None` for every row.

**Example (v2).**

```text
GET /media_classification/api/media/1/?deployment=1
→ 200 text/csv
mediaID,deploymentID,captureMethod,timestamp,filePath,filePublic,fileName,fileMediatype,exifData,favorite,mediaComments
1,don01-2024a-don-01,activityDetection,2024-03-19T13:30:31+0100,http://localhost:11180/storage/resource/media/1/file/?rt=CmE4-3EtZ7l_vKeD7hVgQf9oBel7DMbr7YFq3VahbwA,true,don01-2024a_0004,image/jpeg,,false,""
```

**Proposal.** An option to add `observationType` and `scientificName` to the media rows, or one table with the media and
its observations, and either fill `exifData` or drop the column.

**In the SDK.** The guide has the join by `mediaID` (the media table with `where_project_media()`, and the results with
`where_project_results()`).

#### 51. Filter by the collection's own pk, not by its link to the classification project

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Not checked**

**Problem (v2).** The `collection` filter of the classification endpoints takes the pk of the link between the project
and the collection (`ClassificationProjectCollection`), as on v1. On the v2 test data the link pks equal the collection
pks (link 1 → collection 1, link 2 → collection 2), so the mismatch could not be shown there; the code path is the same
as v1's.

**Example (v2).**

```text
GET /media_classification/api/project/1/collections
→ 200 application/json
{"pagination":{"page":1,"page_size":10,"pages":1,"count":7},"results":[{"pk":1,"collection_pk":1,"name":"Doñana primavera 2024","status":"Private","is_active":true,"detail_data":null,"approved_count":16,"classified_count":20,"classified_ai_count":2,"total_count":18},{"pk":2,"collection_pk":2,"name":"Sierra Morena primavera 2024","status":"Private","is_active":true,"detail_data":null,"approved_coun…
```

**Proposal.** Accept the collection's pk, which is what the rest of the API calls `collection`, and put the project in
the message of the `400`.

**In the SDK.** `where_collection_media()` and `get_collection_media()` translate the collection's pk into its link;
`where_project_media(collection=...)` and `where_project_results(collection=...)` take the link's pk as they are given.

#### 52. Make `private_species` of the media table work

**Labels:** bug, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `private_species` is meant to hide the files of some species, like `private_human`
and `private_vehicle`, and the view reads it with `query_params.getlist("private_species", [])`. But `GET
media_classification/api/media/<project_pk>/` answers **`500`** for any value (checked on v1 and v2, project 2:
`?private_species=1`, `=1&private_species=2`, `=999999` and an empty `?private_species=`), while the same request
without it answers the table. The cause was not found: the values arrive as text and are compared with the `speciesID`
column of the table (`is_in(private_species)`), which could be the mismatch *(a guess, not checked)*. A caller has no
way to hide a species.

**Example (v2).**

```text
GET /media_classification/api/media/1/?private_species=3140
→ 500 text/html  (HTML page: Server Error (500))
```

**Proposal.** Convert the values to the type of the column, reject a value that is not a species pk with a `400`, and
answer the table.

**In the SDK.** The guide says not to use it. To hide a species, filter the rows on the client with the results table
(the observation type and the species of each `mediaID`) and leave those files out of the download.

#### 53. Create, update and approve classifications through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The classification list and the user classification list answer `Allow: GET, HEAD,
OPTIONS` on v1 and v2, and the only write in all of `media_classification/api` is `POST classifications/import/`. To
classify a resource, correct a species or approve a result there are the web views (`classify/<pk>/`) and nothing else.
The one script-friendly way to change what exists is the import: export the results table with `camtrapdp=False`, edit
it and import it with its `_id` column. That has limits: it only **updates** classifications that already exist (an
`_id` that is not one of the project's is rejected), it runs in the background with no way to follow it (#9), and an
invalid table is a bare `500` (#10). A script that classifies, for example a model that proposes a species, has to build
a CSV for it.

**Example (v2).**

```text
OPTIONS /media_classification/api/classifications/1
→ 200  Allow: GET, HEAD, OPTIONS

PATCH /media_classification/api/classifications/1
→ 405 application/json  {"detail":"Method \"PATCH\" not allowed."}
```

**Proposal.** `POST`/`PATCH` on a classification (its observations and its approval), with the permissions of the web
view, and a `400` with the errors in JSON.

**In the SDK.** `classification_results.import_classifications()`: the guide describes the export, edit and import
cycle. It cannot create a classification for a resource that has none.

#### 54. Return in the classification list the fields the results table has

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** A row of the list has in `dynamic_attrs` the attributes of the project's
classificator (`observation_type`, `species`, `count` and, when the classificator has them, `sex` and `age`), each one
as `{"value": <text>}`: the count is the text `"1"` and the species a name (`"Red deer (Cervus elaphus)"`), not a
primary key. What the results table carries besides is missing: `lifeStage`, `behavior`, `individualID`, the
classification method, who and when, the probability and the comments (the boxes are a separate `bboxes`). The row has
no primary key of the project either, only its name in `classification_project`, and its `collection` is the pk of the
link with the project (#51). A client that wants to show or edit a classification has to ask the results table and join
it with the list by `_id` (which is the `pk` of the list row, checked) or by `mediaID`.

**Example (v2).**

```text
GET /media_classification/api/classifications/2
→ 200 application/json
{"pk":2,"resource":{"pk":2,"name":"don01-2024a_0003","resource_type":"I","thumbnail_url":"/storage/resource/media/2/tfile/","url":"/storage/resource/media/2/pfile/","mime":"image/jpeg","date_recorded":"2024-03-22T21:33:29+01:00","deployment":1,"deployment_id":"don01-2024a-don-01"},"collection":1,"updated_at":"2026-11-25T13:54:51.074589Z","is_setup":false,"static_attrs":{},"dynamic_attrs":[{"observation_type":{"value":"animal"},"species":{"value":"Iberian Lynx (Lynx pardinus)"},"count":{"value":"2"},"sex":{"value":"female"},"age":{"value":"adult"}}],"approved":true,"classified":true,"classified_ai":true,"classification_project":"Mamíferos de Doñana y Sierra Morena","detail_data":null,"delete_data":null,"classify_data":null,"update_data":null,"bboxes":false}

GET /media_classification/api/classifications/results/1/?camtrapdp=False
→ 200 text/csv  (32 columns)
observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,classificationProbability,observationTags,observationComments,countNew,englishName,bboxes,_id
```

**Proposal.** The attributes as typed values (the count a number, the species with its pk), the fields the results table
has, and the pk of the project.

**In the SDK.** The guide says which one to use for what: the results table to know what an image shows.

#### 55. Document the format of the results table that can be imported, and what `observationID` is

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `GET classifications/results/<project_pk>/` answers two formats (checked on v1 and
v2: the same columns on both). With `camtrapdp=True`, **the default**, there are 28 columns and no `_id`; with
`camtrapdp=False` there are 32: `_id`, `countNew`, `englishName` and `bboxes` are added. The import requires `_id`, so
the table you get by default cannot be imported again, and nothing in the API says that the other format is the one for
that. The table has two identifiers and they are not explained: `_id` is the pk of the final classification (it equals
the `pk` of the list row, checked: 5 and 5 on v1, 6 and 6 on v2), and `observationID` is **only the position of the row
in the table that was asked** (in the source it is a counter from 1 that is reset after the rows are sorted; checked on
v2: the same observation is 4 in the whole table and 1 with `sex=male`, while its `_id` stays 6; on v1 it is also 4 with
`camtrapdp=False` and 28 with `camtrapdp=True`). It is not a key, it changes with every filter and format, and the list
does not have it. `_id` is the classification's, not the observation's: **two observations of one image share it**
(checked on v1 and v2: a rabbit and a lynx in one image are two rows with `_id` 6), so an observation has no identifier
at all. The table also ignores `page` and `page_size`, like the media table (#49): `page_size=5` and `page=2` return the
same 28 rows.

**Example (v2).**

```text
GET /media_classification/api/classifications/results/1/?camtrapdp=True
→ 200 text/csv  (28 columns)
observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,classificationProbability,observationTags,observationComments

GET /media_classification/api/classifications/results/1/?camtrapdp=False
→ 200 text/csv  (32 columns)
observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,classificationProbability,observationTags,observationComments,countNew,englishName,bboxes,_id
```

**Proposal.** Say which format is the one to import (or give a single format that serves to read and to import), explain
the two identifiers (or do not put a row counter in a column called `observationID`), and paginate it.

**In the SDK.** `ClassificationResultRecordCamtrapDP` and `ClassificationResultRecordTrapper` are the two formats, and
the guide says to use `camtrapdp=False` for the cycle of exporting, editing and importing.

#### 56. Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The boxes of an observation are stored differently: Trapper v1 keeps a **list of
boxes** (`[[x, y, w, h], [x, y, w, h]]`), v2 **one box**, `[x, y, w, h]`, "for the first occurrence of given object"
(the comment of its model). `GET classifications/results/<project_pk>/` reads each its own way, and a row with the other
shape makes the default format (`camtrapdp=True`) answer **`500` for the whole project**: v2 with `[[x, y, w, h]]` (a
polars `ComputeError: error deserializing JSON ... as numeric` in `_process_bboxes`) and v1 with `[x, y, w, h]` (checked
on both, writing rows from a shell, which skips the forms; whether the web form, the import or the AI worker check the
shape was not checked). The `camtrapdp=False` format passes the text as it is stored and keeps working. In the default
format v1 gives **one row per box, each with `count` 1** (an observation of `count` 2 with two boxes is two rows), and
v2 one row per observation: the same data, a different table.

**Example (v2).**

```text
GET /media_classification/api/ai-classifications/results/1/
→ 200 text/csv  (2 rows)
mediaID,bboxX,bboxY,bboxWidth,bboxHeight
1,0.1,0.1,0.3,0.3
2,0.5,0.5,0.2,0.2

GET /media_classification/api/classifications/results/1/?camtrapdp=False
→ 200 text/csv  (36 rows)
_id,bboxes
1,
2,[]
3,[]
```

**Proposal.** One shape, documented, in both versions; reject a wrong one when it is saved; and give the row with a bad
value as an error of its own instead of a `500` for every other row of the project.

**In the SDK.** The guide has the table of boxes per version. `ClassificationResultRecordTrapper` reads both shapes (the
v1 list and the v2 box) as a list of `BBox`, and the row class is picked by the `_id` column, so a row it cannot read is
an error and not a row of the wrong class.

#### 57. Do not fetch the Camtrap DP schema from the internet in every classification import

**Labels:** bug, api  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v2:** **Open**

**Problem (v2).** `POST classifications/import/` answers `200` ("You have successfully run a celery task.
Classifications are being imported now.") and the task then downloads
`https://raw.githubusercontent.com/tdwg/camtrap-dp/1.0.2/observations-table-schema.json` to validate the table. On a
server that cannot reach GitHub the task ends in `FAILURE` (`ConnectionError ... Temporary failure in name resolution`,
seen in the task result on v2) and nothing changed, and the API gave no sign of it (#9). Checked once, on v2; v1 was not
checked.

**Example (v2).**

```text
POST /media_classification/api/classifications/import/   (a valid table, server without internet access)
→ 200 {"data": {"message": "You have successfully run a celery task. Classifications are being imported now.", ...}}

TaskResult of that task (database only):
  status FAILURE, ConnectionError ... raw.githubusercontent.com ... Temporary failure in name resolution
  (https://raw.githubusercontent.com/tdwg/camtrap-dp/1.0.2/observations-table-schema.json)
Nothing was imported. (Seen on 25 Nov.)
```

**Proposal.** Ship the schema with Trapper (or cache it), and answer the failure through the task state (#9).

**In the SDK.** None: the import returns the message and the `task_id`, and the failure can only be seen in the task
result, or because the classifications did not change.

#### 58. Answer `classified` and `classified_ai` in the results and media tables

**Labels:** bug, api  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2).** `ClassificationFilter` has `classified` and `classified_ai`, which filter on `classified_user` and
`classified_ai`, two annotations that only the list view (`ClassificationViewSet.get_queryset`) adds to the queryset.
The results table (`classifications/results/<project_pk>/`) and the media table (`media/<project_pk>/`) use the same
filter without them, and on **v2 answer `500`** to `?classified=true`, `?classified=false` and `?classified_ai=true`
(checked; the list answers, `27` and `1` of the `28`). v1 answers them in the three. The trap-rate table
(`classifications/results/agg/<project_pk>/`) does the same on v2 (checked).

**Example (v2).**

```text
GET /media_classification/api/classifications/results/1/?classified=true
→ 500 text/html  (HTML page: Server Error (500))

GET /media_classification/api/classifications?classified=true
→ 200 application/json  count 25
```

**Proposal.** Add the annotations to the two views, or take the filters out of those endpoints.

**In the SDK.** The guides say it. *(No workaround: filter on the client with the list, which has them.)*

#### 59. Call the filter for an approved classification the same in v1 and v2

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The filter for "approved" is `approved` on v2 and `status` on v1, in the list, the
results table and the media table (checked in the three, on both versions: `approved=true` gives 24 of 28 on v2 and the
28 on v1, `status=true` the reverse). The version that does not know a name ignores it **without an error** and returns
everything (#38), and the field of the row is `approved` in v2 and `status` in v1 too. A script written for one version
silently stops filtering on the other.

**Example (v2).**

```text
GET /media_classification/api/classifications?approved=true
→ 200 application/json  count 22

GET /media_classification/api/classifications?status=true
→ 200 application/json  count 36

GET /media_classification/api/classifications
→ 200 application/json  count 36
```

**Proposal.** The same name in both, and the old one kept as an alias for a while.

**In the SDK.** `approved=True` is sent as `status` on v1, so the one name works on both; `status` on v2 and any other
name the server version ignores are warned about (`UnknownFilterWarning`).

#### 60. Make `approved` work in the AI results table of v2

**Labels:** bug, api  
**Fixed by the SDK:** partly (it could do it fully)  
**On v2:** **Open**

**Problem (v2).** `AIClassificationFilter` (v2) filters `approved` on the field `approved`, an annotation that only the
list view (`AIClassificationViewSet.get_queryset`) adds. The AI results table
(`ai-classifications/results/<project_pk>/`) uses the same filter without it and answers **`500`** (`FieldError: Cannot
resolve keyword 'approved'`) to `?approved=true` (checked). v1 answers.

**Example (v2).**

```text
GET /media_classification/api/ai-classifications/results/1/?approved=false
→ 500 text/html  (HTML page: Server Error (500))
```

**Proposal.** Add the annotation to `AIClassificationResultsView`, or filter on `is_approved` of the derived final one.

**In the SDK.** `export(approved=...)` on v2 emits an `UnknownFilterWarning` before the request. *(No workaround for the
filter itself: filter the list.)*

#### 61. Return the same fields in the AI classification list of v1 and v2

**Labels:** api, consistency  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2).** The v2 AI list (`ai-classifications`) has no `owner`, `owner_profile`, `classification` or
`created_at`, and sends `updated_at: null`; v1 sends them all. The user list of v2 keeps `owner`. Who ran the model, and
when, is lost, and a client written for v1 breaks on v2 (the SDK raised `ValidationError`).

**Example (v2).**

```text
GET /media_classification/api/ai-classifications
→ 200 application/json  keys: ['ai_provider', 'approved', 'bboxes', 'classification_project', 'classify_data', 'collection', 'delete_data', 'detail_data', 'dynamic_attrs', 'is_setup', 'pk', 'resource', 'static_attrs', 'update_data', 'updated_at']
```

**Proposal.** Return the same fields in both (`owner` = who requested the run, `created_at`).

**In the SDK.** Those fields are optional (`None` on v2).

#### 62. Use one scale for the confidence of an AI classification

**Labels:** api, consistency  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The `confidence` filter reads a fraction (`confidence=0.9`, both versions; `90`
gives nothing). The list gives it as a fraction in v1 (`"classification_confidence": "0.93"`, a string) and as a
percentage in v2, inside each attribute (`"species": {"value": "...", "confidence": 93.0}`), with no
`classification_confidence`.

**Example (v2).**

```text
GET /media_classification/api/ai-classifications
→ 200 application/json
{"dynamic_attrs": [{"observation_type": {"value": "animal", "confidence": 93.0}, "species": {"value": "European Rabbit (Oryctolagus cuniculus)", "confidence": 93.0}, "count": {"value": "1"}, "sex": {"value": "unknown"}, "age": {"value": "unknown"}}]}

GET /media_classification/api/ai-classifications?confidence=0.9
→ 200 application/json  count 1

GET /media_classification/api/ai-classifications?confidence=90
→ 200 application/json  count 0
```

**Proposal.** One scale (a fraction, as the filter and the Camtrap DP `classificationProbability`) and a number, not a
string.

**In the SDK.** `classification_confidence` is the fraction as text (`"0.93"`) on both versions.

#### 63. Filter the user and AI lists by deployment or collection without the project

**Labels:** api, usability  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `deployment` and `collection` of the user and AI lists are checked against the
deployments and collections of `project`. Without `project`, v1 answers `404 No ClassificationProject matches the given
query` and v2 `400 Select a valid choice. 3 is not one of the available choices` — both read as if the deployment did
not exist. The final classification list (`classifications`) does the same.

**Example (v2).**

```text
GET /media_classification/api/user-classifications?deployment=3
→ 400 application/json
{"deployment":["Select a valid choice. 3 is not one of the available choices."]}

GET /media_classification/api/user-classifications?deployment=3&project=1
→ 200 application/json  count 3
```

**Proposal.** Check them against what the user can see when there is no `project`, or answer a `400` that names
`project`.

**In the SDK.** A `ValueError` that asks for `project`, before the request.

#### 64. Apply the same filters to the user and AI lists in v1 and v2

**Labels:** api, consistency  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** In v1 the AI list applies only `project`, `deployment`, `collection`, `ftype`,
`species`, `observation_type`, `bboxes`, `approved`, `confidence` and `ai_provider` (and custom attributes); `owner`,
`user`, `feedback`, `locations_map`, `rdate_*`, `rtime_*`, `sex` and `age` are ignored **without an error**
(`rdate_from=2030-01-01` returns every row). The v1 user list has no `sex`, `age`, `classified` or `classified_ai`. v2
applies all of them.

**Example (v2).**

```text
GET /media_classification/api/ai-classifications?rdate_from=2030-01-01
→ 200 application/json  count 0

GET /media_classification/api/user-classifications?rdate_from=2030-01-01
→ 200 application/json  count 0
```

**Proposal.** The same filters in both (v2's set), or a `400` for an unknown one.

**In the SDK.** `UnknownFilterWarning` for a filter the server's version does not apply.

#### 65. Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null`

**Labels:** api, cross-cutting  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The results tables read `camtrapdp` with `== "True"`: `camtrapdp=true` (what most
HTTP clients send for a boolean, the SDK included) gives Trapper's format. The same as the media table (entry 47). And
the user and AI lists write a missing species as the text `"None"` (`str(None)`), in v1 and v2.

**Example (v2).**

```text
GET /media_classification/api/classifications/results/1/?camtrapdp=true
→ 200 text/csv  (32 columns: observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,indi…)

GET /media_classification/api/classifications/results/1/?camtrapdp=True
→ 200 text/csv  (28 columns: observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,scientificName,count,lifeStage,sex,behavior,indi…)
```

**Proposal.** Read booleans with the same parser as the filters (`true`/`false`/`1`/`0`), and send `null` for no
species.

**In the SDK.** `camtrapdp` is sent as `True`/`False`; `"None"` is read as `None`.

#### 66. Read the list parameters of the data package (`keywords`, `licenses`, `private_species`)

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `ResultsDataPackageGeneratorParams` types `keywords`, `licenses` and
`private_species` as `List`, but `AbstractParams.from_query_params` reads one text per parameter (`query_params.get`)
and `List("a")` fails, so the text is kept. Every request with them fails (checked, v1 and v2): `keywords=a` → `400 'a'
is not of type 'array'`, `licenses=x` → `400 'str' object has no attribute 'name'`, `private_species=3` → `400 'is_in'
cannot check for List(String) values`. The package can only have the research project's keywords and `private` licenses.

**Example (v2).**

```text
GET /media_classification/api/package/1/?keywords=a
→ 400 application/json
{"data":{"message":"Bad request","errors":"[package-error] The data package has an error: descriptor is not valid (The data package has an error: 'a' is not of type 'array' at property 'keywords')","package":null}}

GET /media_classification/api/package/1/?private_species=3
→ 400 application/json
{"data":{"message":"Bad request","errors":"'is_in' cannot check for List(String) values in Int32 data","package":null}}
```

**Proposal.** Read them with `query_params.getlist` (repeated parameters, or comma-separated), and `licenses` as names
of licenses.

**In the SDK.** A `ValueError` that says so, before the request.

#### 67. Make `release` and `get_released` of the data package work, and never cache two packages for one key

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2).** The API saves every package as `CLASSIFICATION_RESULTS_CACHE` (with `released` from `release`), and
`get_released` looks for `CLASSIFICATION_RESULTS` packages: a release made through the API is never found. When there is
none, `get_released=True` builds a new package with the same `cache_key` (the flags are left out of the key) **without
deleting the cached one**. From then on `_check_cache` does `UserDataPackage.objects.get(...)` on two rows and every
request with those parameters, `clear_cache=true` included, answers `400 get() returned more than one UserDataPackage`
(checked on v2; it needed deleting one in the database).

**Example (v2).**

```text
GET /media_classification/api/package/1/?get_released=True   (no package released yet)
→ 200: a new package is built, with the same cache key as the one already cached.

GET /media_classification/api/package/1/
→ 400 {"data": {"message": "Bad request", "errors": "get() returned more than one UserDataPackage -- it returned 2!", ...}}
(every later request with those parameters, clear_cache=true included; seen on 25 Nov)
```

**Proposal.** `get_released` with no release: say so (`404`) instead of building one; use `filter(...).first()` (or a
unique constraint) for the cache; let the API release a package as `CLASSIFICATION_RESULTS`.

**In the SDK.** The error says what happened and that an admin has to delete one; the docs warn.

#### 68. Do not fail the data package of a project with no admin

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Not checked**. Not tried on v2

**Problem (v2, the same as on v1).** On v1 the package's `contributors` are the admins of the classification project
(`classification_project_roles` with role admin). A project with none answers `400 [package-error] ... [] should be
non-empty at property 'contributors'`, which does not say what to do. Also, the download URL answers `200` with an empty
body and `X-Accel-Redirect` when Trapper is not behind its nginx.

**Proposal.** Fall back to the project's owner (or the research project's), or answer a `400` that names the cause.

**In the SDK.** The error adds "give the project an admin role"; the download says when there is no proxy.

#### 69. Limit the sequences to what the user can see, and fix their `search`

**Labels:** bug, security, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `SequenceViewSet.get_queryset` returns `Sequence.objects.all()`: any user with a
token sees every sequence of the server and the PKs of their resources (checked, v1 and v2, with a user with no role: 14
and 23 sequences). Its `search_fields` has `name`, which a sequence does not have: `?search=` answers `500`.
`deployment` reads only comma-separated PKs (a repeated parameter keeps one), unlike the other list filters.

**On v2.** `resources` repeats a resource once per classification of it.

**Example (v2).**

```text
GET /media_classification/api/sequences  (as plainuser)
→ 200 application/json  plain list of 36

GET /media_classification/api/sequences?search=x
→ 500 text/html  (HTML page: Server Error (500))
```

**Proposal.** Filter by the classification projects the user can see; drop `name` from `search_fields`; accept repeated
`deployment`; `distinct()` the resources.

**In the SDK.** `search` is warned about; `deployment` is sent comma-separated; `resources` without repeats.

#### 70. Do not show every account and its email to every user, and let the user list be filtered

**Labels:** security, privacy, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `UserViewSet` returns `User.objects.all()` with `email` to any authenticated user
(checked, v1 and v2, with a user with no role: the 5 accounts and their emails). It has no filter and no `search`: every
parameter is ignored without an error, so finding one user means reading them all.

**Example (v2).**

```text
GET /accounts/api/users  (as plainuser)
→ 200 application/json  6 rows; first: {"pk": 2, "username": "rp_staff", "first_name": "Rp Staff", "last_name": "", "email": "rp_staff@example.org", "name": "rp_staff"}

GET /accounts/api/users?username=ana  (as plainuser)
→ 200 application/json  count 6
```

**Proposal.** Show the email only to the user itself and to admins (or the members of shared projects); add `username`
and `search` filters.

**In the SDK.** `UnknownFilterWarning` for any filter; the docs show a client-side lookup.

#### 71. Order every list by a unique key, so that its pages do not repeat or skip rows

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The final classification list (`media_classification/api/classifications`) has no
ordering: the view does not order it, the model has no `ordering`, and `ordering=` is ignored. Postgres gives each page
in its own order, so paging repeats some rows and skips others (checked: v1 55 rows paged by 10 → 54 different; v2 43 by
3 → 38). `page_size` is capped at 500. With the second test dataset (more than 500 rows) also the user classification
list (v1 600 rows paged by 10 → 596 different; v2 → 562), the AI classification list on v1 (54 → 53), the resource list
on v1 (640 → 629) and the resources of a collection (`storage/api/resources/collection/<pk>`, 540 rows paged by 10: v1
517 different, v2 530).

**On v2.** The resource list does it too on v2 (ordered by recording time, which is not unique: 45 rows paged by 10 → 43
different), on the old and the new routes, and the species list (ordered by English name, which repeats). The species
list of v2 has 36228 rows, so it takes 73 pages of 500 whatever the data.

**Example (v2).**

```text
GET /media_classification/api/classifications
→ 200 application/json  count 36; read in pages of 3: 36 rows, 35 different
```

**Proposal.** Order every list by a unique key, or add `pk` as the last key of its ordering. The new API's `sort_by`
already lets a client do it (`?sort_by=pk` pages without repeats).

**In the SDK.** These lists (classifications, resources and the resources of a collection, species, user and AI
classifications) are read in pages of 500 (one request when it fits), also by `export()`; a longer one drops the
repeated rows and warns (`UnstableOrderWarning`): the rows a page skipped cannot be read.

#### 73. Link each collection of a package to its own classification project

**Labels:** bug  
**Fixed by the SDK:** no (it could do it fully)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** A collection package (YAML) may define several collections, each with its own
`project_id`. The validation (`collection_upload.py`, `clean_project`) keeps a single `self.classification_project`,
overwritten for each collection, and the import then links **every** collection to the project of the last one (checked
on v1 and v2: two collections with `project_id` A and B both ended linked to B, with all 640 classifications in B).

**Example (v2).**

```text
collections.yaml with two collections, project_id 1 and project_id 2
POST /storage/api/collection/process/
→ 200 {"data": {"message": "...", "task_id": "..."}}; both collections end up linked to project 2.
(Checked on 25 Nov with dataset 2: all 640 classifications in the second project.)
```

**Proposal.** Keep the project per collection definition.

**In the SDK.** The docstring of `collections.trigger_collection()` says to put one collection per package.

#### 74. Do not drop rows from a list when its cached count is stale (v1)

**Labels:** bug, cache  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Does not happen**

**Problem (v2).** It does not happen on v2: the v2 paginator slices the page with the real queryset ("bypasses the
cached count entirely"), so a list never loses rows because its count is stale. Only the `count` and `pages` it reports
can be stale (#78).

**Proposal.** Slice the page with the real queryset, not the cached count, and bump the cache version when a row is
created (as the collection upload does). See #78.

**In the SDK.** `classification_projects.create()` returns the project it created; the docs say not to look it up in the
list right after. A project already cut from the list cannot be read through it until the cache expires.

#### 75. Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2)

**Labels:** bug, data integrity  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The import (`tasks/classification_import.py`) still says the v1 shape in its
comment (`[[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8]]`), declares the column as a bare `ArrayField` and stores whatever
`json.loads` gives. A single row imported in the v1 shape makes **every** export of the project fail: the results
(`classifications/results/<pk>/`) answer `500` (`polars ComputeError: error deserializing value "Array([...])" as
numeric`) and the data package `400`, for every user, and no API can repair the row. A cell that is not JSON is dropped
without a word (v1 and v2).

**On v2.** V2 changed the model: `ClassificationDynamicAttrs.bboxes` is now **one flat box** `[x, y, w, h]` (one box per
observation), and the table export (`serializers_tables.py`, `_process_bboxes`) decodes it as `List(Float64)`.

**Example (v2).**

```text
POST /media_classification/api/classifications/import/   (one row with bboxes "[[0.1,0.1,0.2,0.2]]", the v1 shape)
→ 200, imported (nothing checks the shape)

GET /media_classification/api/classifications/results/1/
→ 500 (polars ComputeError: error deserializing value "Array([...])" as numeric)
GET /media_classification/api/package/1/
→ 400, for every user, until the row is fixed in the database. (Checked on 25 Nov, on a throwaway project.)
```

**Proposal.** Validate the shape of each cell on import (and reject the row, or split a list of boxes into
observations), fix the comment, and make the export skip or report a bad row instead of failing the project.

**In the SDK.** `classification_results.import_classifications()` checks the `bboxes` column before sending
(`check_table=True`): one flat box per row on v2, a list of boxes on v1, valid JSON on both; otherwise `ValueError`
naming the rows.

#### 76. Let the experts and collaborators of a classification project import their classifications, or say why not

**Labels:** api, permissions, errors  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** The classification import (`media_classification/api/classifications/import/`)
offers in its `project` field only the projects the account **administers**. An expert or a collaborator of the project
(checked on v1 and v2 with the first test dataset: `ana`, expert, and `luis`, collaborator) gets `400 {"project":
["Select a valid choice. That choice is not one of the available choices."]}`, the same answer as for a project that
does not exist: nothing says that it is a permission, and there is no other way to send their classifications through
the API.

**Example (v2).**

```text
POST /media_classification/api/classifications/import/  (as ana)
→ 400 application/json
{"data":{"message":"Bad request","errors":{"project":["Select a valid choice. That choice is not one of the available choices."]},"task_id":null}}
```

**Proposal.** Accept the import from experts and collaborators for their own classifications (approval stays with the
admins), or answer `403` with a message that names the role needed.

**In the SDK.** `import_classifications()` adds to that error that Trapper accepts the import only from an admin of the
project. *(No workaround for the permission itself: an admin has to import, or give the role.)*

#### 77. Page the lists of sequences, the classifications map and the resources of a location

**Labels:** api, performance  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2, the same as on v1).** `media_classification/api/sequences`,
`media_classification/api/classifications_map` and `storage/api/resources/location/<pk>` ignore `page` and `page_size`
and answer **one plain list** with every row (checked on v1 and v2 with the second test dataset: 216 sequences, 642
classifications, 95 resources of one location, with `page_size=3`). The other lists (and `resources/collection/<pk>`)
answer `{"pagination", "results"}`. The size of the answer grows with the data of the whole server (the sequences are
not limited to the user, see #69).

**Example (v2).**

```text
GET /media_classification/api/sequences?page_size=3
→ 200 application/json  a plain list of 36; first: {"pk": 4, "sequence_id": 1, "sequence_uuid": "72e8423b-3e53-4c0a-b038-80a3d71bfc95", "resources": [5, 5], "created_at": "2026-11-25T13:54:41.662008Z"}

GET /media_classification/api/classifications_map?page_size=3
→ 200 application/json  a plain list of 36; first: {"pk": 65, "resource": {"pk": 33, "name": "e2e-pkg-30fe0a66_0", "resource_type": "I", "thumbnail_url": "/storage/resource/media/33/tfile/", "date_recorded": "2024-03-01T10:00:00+01:00", "deployment": 

GET /storage/api/resources/location/1?page_size=3
→ 200 application/json  a plain list of 7; first: {"pk": 1, "resource_type": "I", "deployment": "don01-2024a-don-01", "date_recorded": "2024-03-19T13:30:31+01:00", "tags": [], "preview_url": "/storage/resource/media/1/pfile/", "thumbnail_url": "/stor
```

**Proposal.** Use the same paginator as the other lists.

**In the SDK.** The plain list is read as one page (`get()`, `get_all()` and `where()` give every row); the `page_size`
asked for cannot be honoured, and the e2e tests skip the paging check on them.

#### 78. Refresh the cached count of a list when rows are added

**Labels:** bug, cache, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2).** The paginator caches the `count` of each query, per user, for an hour, and nothing refreshes it when
rows are added, as on v1. On v2 it is milder: the page is sliced with the real queryset (`page()` is overridden), so
**every row is returned**, and only `count` and `pages` are stale. A client that stops at `pages` loses the last rows;
one that reads until a short page gets them all. Each filter is a separate cache key, so `status=Private` and
`status=private` can answer different counts.

**Example (v2).**

```text
GET /geomap/api/locations?page_size=5   (18 locations; count cached at 15 before the e2e writes)
→ 200 {"pagination": {"count": 15, "pages": 3, ...}}
GET /geomap/api/locations?page_size=5&page=4   (past "pages")
→ 200, the other 3 locations. (Checked on 25 Nov; today, with the cache expired: count 21, rows read 21.)
```

**Proposal.** Bump a version per model (or per list) when a row is created or deleted, as the project version does, or
do not cache counts this small; and slice the page with the real queryset, not the cached count (as v2 does).

**In the SDK.** `get_all()`, `where()` and `export()` keep asking for the next page while the last one came back full,
past the `pages` the server gives, until a page is short, empty or a `404`: on v2 they get every row (before, they
stopped at `pages` and lost the last ones). A count read from `pagination` can still be low.

#### 79. Page large lists with a cursor

**Labels:** enhancement, api, performance  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2).** The same page-number paging as v1, with the same cap of 500 rows per page. The species list of v2 has
36,227 rows: reading it takes 73 requests of 500 (the SDK measured 3,623 requests and 203 s in pages of 10, 73 requests
and 5 s in pages of 500), and a deep page costs about twice the first one at this size. The default orders are not
unique, so rows repeat and go missing (#71: the 36 final classifications of dataset 1 read in pages of 3 gave 35
different rows).

**Example (v2).**

```text
GET /tables/api/species?page_size=500&page=1    → 200 in 0.086 s
GET /tables/api/species?page_size=500&page=36   → 200 in 0.200 s
GET /tables/api/species?page_size=500&page=73   → 200 in 0.172 s
(36,227 species, 73 pages; median of three requests each)
```

**Proposal.** A cursor for the lists that can be large (classifications, user and AI classifications, resources,
species, sequences): `?after=<pk>&limit=<n>` (or an opaque `cursor`), answered with the rows of `pk > after` in `pk`
order and a `next` link to the following page, or none at the end. It costs the same at any depth, it cannot repeat or
skip a row when rows are added or deleted while a client reads, and it needs no `count` (#78). Keep `page` for the web
grids if they need it, and give the limit a documented maximum (#83).

**In the SDK.** Lists that can be long are read in pages of 500 (one request when the list fits) and the repeated rows
of an unstable order are dropped with an `UnstableOrderWarning` (#71); on the new API it sends `sort_by=pk`. The rows a
page skipped cannot be read, and the number of requests cannot be reduced.

#### 80. Give clients a transition when routes are removed, and version the API

**Labels:** api, compatibility  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On v2:** **Open**

**Problem (v2).** v2 kept the v1 paths but **removed six routes without notice**: the GeoJSON of locations, the umap
maps (`geomap/api/maps`), the on-demand collections and the v1 photo upload of citizen science. A client written for v1
gets an HTML `404` for them, with nothing that says they were removed on purpose or what replaces them. The version
route answers `2.0.0a`, without the patch level.

**Example (v2).**

```text
GET /api/cs/version/
→ 200 application/json
{"version":"2.0.0a"}

GET /geomap/api/locations/geojson/   (served by v1)
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** A versioning policy written down and applied: (1) say what `v2` in `/api/v2/` stands for, the version of
the API contract or of Trapper, and what the next breaking change will be called; (2) once released, change `/api/v2/`
only by adding (new routes, new optional fields); (3) before removing or renaming a route, serve both for a stated
period, mark the old one with `Deprecation` and `Sunset` headers and a link to the replacement, and list it in a
changelog of the API; (4) keep one stable route that tells a client the version of the server and of the API (the old
`/api/cs/version/`, or a `GET /api/` that answers `{"trapper": ..., "api": ...}`) at the same path in every version.

**In the SDK.** It detects the version at run time (`api/cs/version/`, then `storage/api/upload-auth/`, then
`api/v2/probe/auth/`) and keeps one table of routes per version, so it can follow changes once it knows them; it raises
`UnsupportedVersionError` for a route a version removed. It cannot know of a removal in advance.

#### 81. Do not put exception texts in error responses

**Labels:** bug, api, errors  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v2:** **Open**

**Problem (v2).** As on v1: the data package answers the polars and frictionless errors as they are, and the cache error
of #67 is Django's `MultipleObjectsReturned` text.

**Example (v2).**

```text
GET /media_classification/api/package/1/?private_species=3
→ 400 application/json
{"data":{"message":"Bad request","errors":"'is_in' cannot check for List(String) values in Int32 data","package":null}}
```

**Proposal.** Catch the exceptions of the package builder and of the table views, log them with a request id, and answer
a message written for the client (`"keywords must be a list"`, `"no approved classification matches"`, `"two cached
packages for this request; ask an administrator"`) with a stable error code; never the text of a Python or polars
exception.

**In the SDK.** For the cases it knows (#66, #67, #68) the SDK adds an explanation to the error or refuses the parameter
before sending it; the others reach the caller as they come.

#### 82. Reject unknown values of the classification import flags

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On v2:** **Not checked**

**Problem (v2).** Not checked on v2, for the same reasons as on v1.

**Proposal.** Read the flags with the same boolean parser as the filters and answer `400` naming the field for a value
that is not a boolean (as `?is_public=maybe` already does on the lists).

**In the SDK.** `import_classifications()` takes Python booleans and sends them in the form Trapper reads, so a wrong
value cannot be sent by mistake.

#### 83. Say when `page_size` is capped

**Labels:** api, usability  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** As on v1: `page_size=5000` gives 500 rows, with `page_size: 500` and `pages: 73` in the answer and no
error.

**Example (v2).**

```text
GET /tables/api/species?page_size=5000
→ 200 {"pagination": {"page": 1, "page_size": 500, "pages": 73, "count": 36227}, ...}   (500 rows)
```

**Proposal.** Document the maximum in every list (in the OpenAPI schema as `maximum: 500`), and either answer `400` for
a larger value or keep capping it but say so (the `page_size` of the answer already shows the value used; a `Warning`
header or a note in the docs is enough).

**In the SDK.** It never asks for more than 500 and reads the rest in further pages.

#### 84. Publish the API schema without login

**Labels:** api, documentation  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v2:** **Open**

**Problem (v2).** As on v1.

**Example (v2).**

```text
GET /docs/api/?format=openapi   (no credentials)
→ 401 application/openapi+json
```

**Proposal.** Serve the schema and its docs page to anonymous users (it describes the API, it does not expose data), and
publish the schema of each release with Trapper's documentation, so that clients can be generated and checked against it
before connecting to a server.

**In the SDK.** None: the SDK's tables of routes and schemas are written by hand from the servers.

#### 85. Check the species of an import against the project's classificator

**Labels:** bug, data integrity  
**Fixed by the SDK:** no (it could do it partly)  
**On v2:** **Not checked**

**Problem (v2).** Not checked on v2, for the same reasons as on v1.

**Proposal.** Validate `scientificName` against the species of the project's classificator (and its tracked species), as
the web form does, and name them in the error. If a species outside it must be importable (an AI model with more
classes, for example), make that an explicit option of the import.

**In the SDK.** None. The SDK could check the names before sending if the classificator's species were readable through
the API, which they are not (#15).

#### 86. Expose AI providers, pipelines and runs through the API

**Labels:** enhancement, api, ai  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v2:** **Open**

**Problem (v2).** As on v1: providers are registered in the admin (`AIProviderConnection`, `manage.py sync_ai_models`),
jobs are started in the web interface, and the API only reads their results.

**Example (v2).**

```text
GET /media_classification/api/ai-providers
→ 404 text/html
```

**Proposal.** Read routes for the AI providers and models (`GET /api/v2/ai/providers/`, with each model's name, version
and classes) and the pipelines (`GET /api/v2/ai/pipelines/`); `POST /api/v2/ai/runs/` to start a run on a project (and a
filter of its media), `GET /api/v2/ai/runs/<pk>/` for its state, batches and errors, and `POST .../cancel/`. Each AI
classification should then say which run, model and version produced it (see #61).

**In the SDK.** The SDK reads the AI classifications and filters them by `ai_provider` (a pk it cannot list); it cannot
start or follow an AI run.

#### 87. Name the routes of the API consistently

**Labels:** api, consistency  
**Fixed by the SDK:** yes  
**On v2:** **Open**

**Problem (v2).** As on v1: the same routes with the same mixture of conventions.

**Example (v2).**

```text
GET /research/api/project/1/collections
GET /storage/api/collections_append
DELETE /api/media-classifications/<slug>/classify/<pk>/delete/
(from the schema of the v2 server)
```

**Proposal.** Agree on a few rules and apply them to the whole of `/api/v2/` before it is released (after that, renaming
breaks clients, #80): (1) plural nouns, `kebab-case`, the same name for the same thing (`research-projects/` and
`classification-projects/`); (2) sub-resources under their parent and keyed by their own pk
(`classification-projects/<pk>/collections/<collection_pk>/`, #51); (3) the tables of a project under the project
(`classification-projects/<pk>/results/`, `.../media/`, `.../package/`); (4) actions as HTTP methods on the resource
(`DELETE .../classifications/<pk>/` instead of `.../classify/<pk>/delete/`, `POST teams/` instead of `teams/create/`),
and a verb only for a real action that is not a create, update or delete (`.../approve/`).

**In the SDK.** Each component knows the routes of each version, so a client of the SDK does not see the names; the
SDK's tables of routes grow with every inconsistency.

#### 88. Remove the operations that do nothing

**Labels:** api, cleanup  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v2:** **Not checked**

**Problem (v2).** v2 serves the calibration samples of a citizen science project at two routes with the four methods
each (`/api/cs/<slug>/media/calibration/` and `.../calibration/<id>/`: `GET`, `POST`, `PUT`, `DELETE`). Whether the
operations that make no sense (a `DELETE` without a pk, a `GET` of one pk) behave as on the new API was not tried: the
SDK does not use these routes.

**Example (v2).**

```text
(from the schema of the v2 server)
/api/cs/{cs_project_slug}/media/calibration/        GET, POST, PUT, DELETE
/api/cs/{cs_project_slug}/media/calibration/{id}/   GET, POST, PUT, DELETE
```

**Proposal.** Serve only the operations that mean something: `GET`/`POST` on the collection route (`.../calibration/`,
with the deployment as a filter) and `GET`/`PUT`/`DELETE` on the item route (`.../calibration/<pk>/`), so that a `PUT`
without a pk or a `DELETE` of the collection cannot be sent, and the schema does not list operations that cannot work.

**In the SDK.** The SDK does not cover the citizen science API.

#### 89. Describe the error answers and the CSV answers in the API schema

**Labels:** api, documentation  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On v2:** **Open**

**Problem (v2).** As on v1: 134 operations, none with an error answer documented, and `application/json` declared for
the CSV tables too.

**Example (v2).**

```text
GET /docs/api/?format=openapi   (with a token)
→ swagger 2.0, 134 operations, 0 with a 4xx answer documented, "produces": ["application/json"]
```

**Proposal.** Declare in the schema, for every operation, the error answers it can give (`400`, `401`, `403`, `404`,
`409`) with the one error shape (#5), and for the tables and exports their real media type (`text/csv`, gzip) and their
columns; then a generated client knows what it will receive, and the docs page shows it.

**In the SDK.** The SDK's error classes and its CSV row models are written by hand from what the servers answered.

---

## New API (ninja, `refactor-api-ninja`)

Trapper v1 and v2 (up to 2.0.0a2) serve their API with **Django REST Framework** (DRF): `ViewSet`s and `Serializer`s
written by hand, behind routes spread over each app (`geomap/api/...`, `storage/api/...`, `media_classification/api/...`).
The branch `refactor-api-ninja` rewrites it with **Django Ninja**, modelled on FastAPI:

- **Pydantic schemas and type hints** declare what each operation takes and returns; Ninja validates the request and
  serializes the answer from them (so a malformed filter value is now a `400`, not ignored).
- The **OpenAPI schema** is generated from those declarations, with a description of every operation
  (`/api/v2/docs/`, `/api/v2/docs/redoc/`, `/api/v2/openapi.json`; the schema needs a token).
- Trapper uses **django-ninja-extra** on top: class-based controllers (`@api_controller("/research")`, methods with
  `@route.get(...)`), object permissions (`CanView`, `CanUpdate`, `CanDelete`) and its own paginator. Everything is
  mounted at **`/api/v2/`** (`trapper/api.py`); files are served under `/api/v2/files/` and `/storage/resource/media/`.

**What is checked here.** The image `trapper:refactor-api-ninja` **built on 27 Nov 2026** (it reports `2.0.0a4`), on
29-30 Nov, with the first test dataset migrated from the 18 Nov image. Since that earlier image:

- **DRF is removed** (the "phase 10" of the refactor): `rest_framework` is not installed and **every old route answers
  an HTML `404`** (`/media_classification/api/projects`, `/api/cs/version/`, ...). Only `/api/v2/` is left. There is no
  redirect and no deprecation period, so every client written for v1 or v2 stops working.
- **Tokens survive**: `accounts.ApiToken` replaces DRF's token table, and a migration copies the keys as they were
  (`Authorization: Token <key>` keeps working). Also accepted: the web session (with CSRF on writes), `X-Session-Token`
  (allauth headless), OAuth2 bearer and HTTP Basic (the last two only on the routes integrations use).
- **Removed operations**: `collections/map/`, `resources/location/<pk>/`; the team invitations are accepted and
  declined with `POST` instead of `GET`.
- **AI**: the push callbacks of the AI workers are gone; Trapper now submits *AI pipeline runs* to an "AI Manager" and
  polls them (there is no API for pipelines or runs).

**What it covers.** Everything the old data API had, read-only: locations and deployments (with `export/` and the
deployments `geojson/`), resources (by collection), collections (`append/`, the package `upload-auth/` and `process/`),
research projects and classification projects with their collections, classificators, final, user and AI
classifications (`map/`, `import/`), the tables (`results/`, `results/agg/`, `media/`, `package/`), species, sequences
and users; plus the citizen-science app (`cs/`, `cs-deployments/`, `cs-classifications/`), accounts, teams and
`probe/auth/`. **Outside citizen science, teams and accounts the only writes are** `POST collections/process/`,
`POST classifications/import/` and `POST classification-projects/<pk>/open-notebook/`.

New for clients: `sort_by`/`reverse` on every list, `all_filtered=true` (only the matching pks), `page_size` up to 500
(more is cut to 500 without a word), `400` keyed by parameter for a malformed value, `GET /api/v2/probe/auth/` to test
a token. The species' text in classifications is now `"Oryctolagus cuniculus (European Rabbit) [species]"`.

108 paths, 119 operations, from the OpenAPI schema of the 27 Nov image. *Old route*: the DRF
route it replaces (gone in this image), or **new**.

| Path | Methods | Old route | SDK | Summary |
|---|---|---|---|---|
| `/api/v2/accounts/profile/` | GET, PATCH | `/api/accounts/profile/` |  | GET: Get my profile; PATCH: Update my profile |
| `/api/v2/accounts/profile/{user_pk}/` | GET | `/api/accounts/profile/<user_pk>/` |  | GET: Get another user's public profile |
| `/api/v2/accounts/change-password/` | PUT | `/api/accounts/change-password/` |  | PUT: Change my password |
| `/api/v2/accounts/set-default-cs-project/` | PUT | `/api/accounts/set-default-cs-project/` |  | PUT: Set my default citizen-science project |
| `/api/v2/accounts/delete-user-account/` | DELETE | `/api/accounts/delete-user-account/` |  | DELETE: Delete my account |
| `/api/v2/accounts/resend-activation/` | POST | **new** |  | POST: Send the activation link again |
| `/api/v2/users/` | GET | `/accounts/api/users` | users | GET: List users |
| `/api/v2/users/{user_pk}/` | GET | `/accounts/api/users/<pk>` | users | GET: Get one user |
| `/api/v2/probe/auth/` | GET | **new** | client (version check) | GET: Confirm that credentials are accepted |
| `/api/v2/cs/gdpr/` | GET | `/api/cs/gdpr/` |  | GET: Get the GDPR consent document |
| `/api/v2/cs/tos/` | GET | `/api/cs/tos/` |  | GET: Get the terms of service |
| `/api/v2/cs/settings/` | GET | `/api/cs/settings/` |  | GET: Get the site configuration |
| `/api/v2/cs/version/` | GET | `/api/cs/version/` |  | GET: Get the server version |
| `/api/v2/cs/ping/` | GET | `/api/cs/ping/` |  | GET: Diagnostic ping |
| `/api/v2/cs/public_stats/` | GET | `/api/cs/public_stats/` |  | GET: Get the public statistics |
| `/api/v2/cs/inbox/` | GET | `/api/cs/inbox/` |  | GET: List unread inbox messages |
| `/api/v2/cs/inbox/{message_id}/mark-as-received/` | PATCH | `/api/cs/inbox/<message_id>/mark-as-received/` |  | PATCH: Mark one inbox message as read |
| `/api/v2/cs/projects/` | GET | `/api/cs/projects/` |  | GET: List citizen-science projects |
| `/api/v2/cs/{cs_project_slug}/` | GET | `/api/cs/<cs_project_slug>/` |  | GET: Get one citizen-science project |
| `/api/v2/cs/{cs_project_slug}/media/` | GET | `/api/cs/<cs_project_slug>/media/` |  | GET: A citizen-science project's media gallery |
| `/api/v2/cs/{cs_project_slug}/media/scroll/` | GET | `/api/cs/<cs_project_slug>/media/scroll/` |  | GET: Infinite scroll over a project's media |
| `/api/v2/cs/{cs_project_slug}/media/{media_pk}/` | GET | `/api/cs/<cs_project_slug>/media/<media_pk>/` |  | GET: One media item, as the requesting user sees it |
| `/api/v2/cs/{cs_project_slug}/media/{media_pk}/user/{user_pk}/` | GET | `/api/cs/<cs_project_slug>/media/<media_pk>/user/<user_pk>/` |  | GET: One media item, as a named user classified it |
| `/api/v2/cs/{cs_project_slug}/media/calibration/` | GET, POST, PUT, DELETE | `/api/cs/<cs_project_slug>/media/calibration/` |  | GET: List a deployment's calibration samples; POST: Create a calibration sample; PUT: Update a calibration sample; DELETE: Delete without a primary key (always 400) |
| `/api/v2/cs/{cs_project_slug}/media/calibration/{pk}/` | GET, POST, PUT, DELETE | `/api/cs/<cs_project_slug>/media/calibration/<pk>/` |  | GET: List a deployment's calibration samples (the pk is ignored); POST: Create a calibration sample (the pk is ignored); PUT: Update a calibration sample (the pk is ignored); DELETE: Delete a calibration sample |
| `/api/v2/cs/{cs_project_slug}/dashboard/` | GET | `/api/cs/<cs_project_slug>/dashboard/` |  | GET: Get a project's dashboard statistics |
| `/api/v2/cs/{cs_project_slug}/dashboard/refresh-cache/` | POST | `/api/cs/<cs_project_slug>/dashboard/refresh-cache/` |  | POST: Recompute a project's cached dashboard statistics |
| `/api/v2/cs/{cs_project_slug}/create-upload/` | POST | `/api/cs/<cs_project_slug>/create-upload/` |  | POST: Start an upload: get or create its deployment and collection |
| `/api/v2/cs/{cs_project_slug}/complete-upload/` | POST | `/api/cs/<cs_project_slug>/complete-upload/` |  | POST: Finish an upload and hand the collection to the completion task |
| `/api/v2/cs/{cs_project_slug}/ingest/` | POST | `/api/cs/<cs_project_slug>/ingest/` |  | POST: Turn finished resumable uploads into resources |
| `/api/v2/species/` | GET | `/tables/api/species` | species | GET: List species |
| `/api/v2/species/{species_pk}/` | GET | `/tables/api/species/<pk>` | species | GET: Get one species |
| `/api/v2/research/projects/` | GET | `/research/api/projects` | research_projects | GET: List research projects |
| `/api/v2/research/projects/{project_pk}/` | GET | `/research/api/projects/<pk>` | research_projects | GET: Get one research project |
| `/api/v2/research/projects/{project_pk}/collections/` | GET | `/research/api/project/<project_pk>/collections` | research_project_collections | GET: List a project's collections |
| `/api/v2/research/projects/{project_pk}/collections/{project_collection_pk}/` | GET | `/research/api/project/<project_pk>/collections/<pk>` | research_project_collections | GET: Get one of a project's collections, by the membership row's pk |
| `/api/v2/resources/` | GET | `/storage/api/resources` | resources | GET: List resources |
| `/api/v2/resources/{resource_pk}/` | GET | `/storage/api/resources/<pk>` | resources | GET: Get one resource |
| `/api/v2/resources/collection/{collection_pk}/` | GET | `/storage/api/resources/collection/<collection_pk>` | resources | GET: List the resources in a collection |
| `/api/v2/resources/collection/{collection_pk}/{resource_pk}/` | GET | `/storage/api/resources/collection/<collection_pk>/<pk>` | resources | GET: Get one resource of a collection |
| `/api/v2/collections/` | GET | `/storage/api/collections` | collections | GET: List collections |
| `/api/v2/collections/append/` | GET | `/storage/api/collections_append` |  | GET: List collections the caller may add resources to |
| `/api/v2/collections/append/{collection_pk}/` | GET | `/storage/api/collections_append/<pk>` |  | GET: Get one collection the caller may add resources to |
| `/api/v2/collections/{collection_pk}/` | GET | `/storage/api/collections/<pk>` | collections | GET: Get one collection |
| `/api/v2/collections/upload-auth/` | GET | `/storage/api/upload-auth/` |  | GET: Confirm that the caller may upload packages |
| `/api/v2/collections/process/` | POST | `/storage/api/collection/process/` |  | POST: Start processing a collection package already uploaded |
| `/api/v2/locations/` | GET | `/geomap/api/locations` | locations | GET: List locations |
| `/api/v2/locations/export/` | GET | `/geomap/api/locations/export/` | locations | GET: Download the filtered locations as CSV |
| `/api/v2/locations/{location_pk}/` | GET | `/geomap/api/locations/<pk>` | locations | GET: Get one location |
| `/api/v2/deployments/` | GET | `/geomap/api/deployments` | deployments | GET: List deployments |
| `/api/v2/deployments/geojson/` | GET | `/api/deployments/geojson/` |  | GET: The deployments map feed |
| `/api/v2/deployments/export/` | GET | `/geomap/api/deployments/export/` | deployments | GET: Download the filtered deployments as gzipped CSV |
| `/api/v2/deployments/{deployment_pk}/` | GET | `/geomap/api/deployments/<pk>` | deployments | GET: Get one deployment |
| `/api/v2/cs-deployments/{cs_project_slug}/` | GET | `/api/deployments/<cs_project_slug>/` |  | GET: List a citizen-science project's deployments |
| `/api/v2/cs-deployments/{cs_project_slug}/locations/` | GET | `/api/deployments/<cs_project_slug>/locations/` |  | GET: The locations of a project's deployments |
| `/api/v2/cs-deployments/{cs_project_slug}/{deployment_pk}/` | GET, PATCH, DELETE | `/api/deployments/<cs_project_slug>/<deployment_pk>/` |  | GET: One deployment; PATCH: Edit a deployment; DELETE: Delete a deployment and everything left orphaned by it |
| `/api/v2/cs-deployments/{cs_project_slug}/{deployment_pk}/progress/` | GET | `/api/deployments/<cs_project_slug>/<deployment_pk>/progress/` |  | GET: Per-stage AI progress, polled while the deployment is processing |
| `/api/v2/cs-deployments/{cs_project_slug}/{deployment_pk}/update_timestamps/` | PUT | `/api/deployments/<cs_project_slug>/<deployment_pk>/update_timestamps/` |  | PUT: Shift the recorded time of the deployment's media |
| `/api/v2/classifications/` | GET | `/media_classification/api/classifications` | classifications | GET: List final classifications |
| `/api/v2/classifications/map/` | GET | `/media_classification/api/classifications_map` | classifications_map | GET: List final classifications for the map, unpaginated |
| `/api/v2/classifications/map/{classification_pk}/` | GET | `/media_classification/api/classifications_map/<pk>` | classifications_map | GET: Get one final classification in the map shape |
| `/api/v2/classifications/{classification_pk}/` | GET | `/media_classification/api/classifications/<pk>` | classifications | GET: Get one final classification |
| `/api/v2/user-classifications/` | GET | `/media_classification/api/user-classifications` | user_classifications | GET: List user and feedback classifications |
| `/api/v2/user-classifications/{classification_pk}/` | GET | `/media_classification/api/user-classifications/<pk>` | user_classifications | GET: Get one user classification |
| `/api/v2/ai-classifications/` | GET | `/media_classification/api/ai-classifications` | ai_classifications | GET: List AI classifications |
| `/api/v2/ai-classifications/{classification_pk}/` | GET | `/media_classification/api/ai-classifications/<pk>` | ai_classifications | GET: Get one AI classification |
| `/api/v2/ai-classifications/results/{project_pk}/` | GET | `/media_classification/api/ai-classifications/results/<project_pk>/` | ai_classifications | GET: AI observations for one project, as a gzipped CSV |
| `/api/v2/classificators/` | GET | `/media_classification/api/classificators` | classificators | GET: List classificators |
| `/api/v2/classificators/{classificator_pk}/` | GET | `/media_classification/api/classificators/<pk>` | classificators | GET: Get one classificator |
| `/api/v2/classification-projects/` | GET | `/media_classification/api/projects` | classification_projects | GET: List classification projects |
| `/api/v2/classification-projects/{project_pk}/` | GET | `/media_classification/api/projects/<pk>` | classification_projects | GET: Get one classification project |
| `/api/v2/classification-projects/{project_pk}/collections/` | GET | `/media_classification/api/project/<project_pk>/collections` | classification_projects | GET: List a project's collections |
| `/api/v2/classification-projects/{project_pk}/collections/{project_collection_pk}/` | GET | `/media_classification/api/project/<project_pk>/collections/<pk>` | classification_projects | GET: Get one of a project's collections, by the membership row's pk |
| `/api/v2/sequences/` | GET | `/media_classification/api/sequences` | sequences | GET: List sequences |
| `/api/v2/sequences/{sequence_pk}/` | GET | `/media_classification/api/sequences/<pk>` | sequences | GET: Get one sequence |
| `/api/v2/classification-collections/{collection_pk}/resources/` | GET | `/media_classification/api/collection/<collection_pk>/resources/` | classification_projects | GET: List a collection's classified resources |
| `/api/v2/cs-classifications/{cs_project_slug}/classify/{classification_pk}/` | POST | `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/` |  | POST: Classify one resource |
| `/api/v2/cs-classifications/{cs_project_slug}/classify_video/{classification_pk}/` | POST | `/api/media-classifications/<cs_project_slug>/classify_video/<classification_pk>/` |  | POST: Classify one video resource |
| `/api/v2/cs-classifications/{cs_project_slug}/feedback/{classification_pk}/` | POST | `/api/media-classifications/<cs_project_slug>/feedback/<classification_pk>/` |  | POST: Leave feedback on one resource |
| `/api/v2/cs-classifications/{cs_project_slug}/classify/` | POST | `/api/media-classifications/<cs_project_slug>/classify/` |  | POST: Classify a set of resources at once |
| `/api/v2/cs-classifications/{cs_project_slug}/feedback/` | POST | `/api/media-classifications/<cs_project_slug>/feedback/` |  | POST: Leave feedback on a set of resources |
| `/api/v2/cs-classifications/{cs_project_slug}/classify/{classification_pk}/delete/` | DELETE | `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/delete/` |  | DELETE: Delete your own classification of one resource |
| `/api/v2/cs-classifications/{cs_project_slug}/classify/delete/` | DELETE | `/api/media-classifications/<cs_project_slug>/classify/delete/` |  | DELETE: Delete several of your own classifications |
| `/api/v2/cs-classifications/{cs_project_slug}/classify/{classification_pk}/approve/` | POST | `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/approve/` |  | POST: Approve one user's classification as the final one |
| `/api/v2/cs-classifications/{cs_project_slug}/classify/{classification_pk}/user/{user_pk}/delete/` | DELETE | `/api/media-classifications/<cs_project_slug>/classify/<classification_pk>/user/<user_pk>/delete/` |  | DELETE: Delete one user's classification |
| `/api/v2/cs-classifications/{cs_project_slug}/mark-as-favorite/{classification_pk}/` | POST | `/api/media-classifications/<cs_project_slug>/mark-as-favorite/<classification_pk>/` |  | POST: Add or remove a favourite |
| `/api/v2/cs-classifications/{cs_project_slug}/request-new-species/{classification_pk}/` | POST | `/api/media-classifications/<cs_project_slug>/request-new-species/<classification_pk>/` |  | POST: Ask the project admins to add a species |
| `/api/v2/cs-classifications/{cs_project_slug}/group-annotations/{classification_pk}/` | POST | `/api/media-classifications/<cs_project_slug>/group-annotations/<classification_pk>/` |  | POST: Replace the group-level annotations |
| `/api/v2/cs-classifications/{cs_project_slug}/classifications/{classification_pk}/predictions/` | GET | `/api/media-classifications/<cs_project_slug>/classifications/<classification_pk>/predictions/` |  | GET: The AI predictions behind the rows of one classification |
| `/api/v2/cs-classifications/{cs_project_slug}/sequences/` | GET | `/api/media-classifications/<cs_project_slug>/sequences/` |  | GET: The classifications making up each requested sequence |
| `/api/v2/classifications/import/` | POST | `/media_classification/api/classifications/import/` | classifications | POST: Import expert and AI classifications from a CSV |
| `/api/v2/classifications/results/agg/{project_pk}/` | GET | `/media_classification/api/classifications/results/agg/<project_pk>/` |  | GET: Trap rates per deployment, as GeoJSON or gzipped CSV |
| `/api/v2/classifications/package/{project_pk}/` | GET | `/media_classification/api/package/<project_pk>/` |  | GET: Build or fetch a results data package and return its download URL |
| `/api/v2/classifications/results/{project_pk}/` | GET | `/media_classification/api/classifications/results/<project_pk>/` | classifications | GET: Observations for one project, as a gzipped CSV |
| `/api/v2/classifications/media/{project_pk}/` | GET | `/media_classification/api/media/<project_pk>/` |  | GET: The media table for one project, as a gzipped CSV |
| `/api/v2/classification-projects/{project_pk}/open-notebook/` | POST | **new** |  | POST: Get the JupyterHub link for working on a project |
| `/api/v2/teams/invitations/{team_id}/` | GET | **new** |  | GET: Read an invitation |
| `/api/v2/teams/invitations/{team_id}/approve/` | POST | `/api/teams/<team_id>/members/approve/` |  | POST: Accept an invitation |
| `/api/v2/teams/invitations/{team_id}/reject/` | POST | `/api/teams/<team_id>/members/reject/` |  | POST: Decline an invitation |
| `/api/v2/teams/` | GET | `/api/teams/` |  | GET: List the teams I belong to |
| `/api/v2/teams/available_for_sharing/` | GET | `/api/teams/available_for_sharing/` |  | GET: Teams I can share deployments with |
| `/api/v2/teams/{cs_project_slug}/{team_id}/` | GET, PATCH, DELETE | `/api/teams/<cs_project_slug>/<team_id>/` |  | GET: Team details; PATCH: Update a team; DELETE: Delete a team |
| `/api/v2/teams/members/search/` | GET | `/api/teams/members/search/` |  | GET: Search users to invite |
| `/api/v2/teams/create/` | POST | `/api/teams/create/` |  | POST: Create a team |
| `/api/v2/teams/{team_id}/members/invite/` | POST | `/api/teams/<team_id>/members/invite/` |  | POST: Invite members |
| `/api/v2/teams/{team_id}/members/leave/` | POST | `/api/teams/<team_id>/members/leave/` |  | POST: Leave a team |
| `/api/v2/teams/{team_id}/members/{team_membership_id}/` | DELETE | `/api/teams/<team_id>/members/<team_membership_id>/` |  | DELETE: Remove a member |
| `/api/v2/teams/{cs_project_slug}/{team_id}/share_deployments/` | POST | `/api/teams/<cs_project_slug>/<team_id>/share_deployments/` |  | POST: Share deployments with a team |

**Uploader:** the same **tusd** as v2 at `/uploader/tus/`: `collections/upload-auth/` says whether the account may
upload, then the tus upload, then `collections/process/`.

### Issues on the new API

**Change of the image of 3 Dec 2026 (`107a948d`, `5221c92e`, `db03280d`).** The new API names the primary key of every row **`id`** (it was `pk`), the path parameters follow (`{id}`, `{project_id}`,
`{classification_id}`...), and a good number of filters and fields have another name: `owner` (boolean) is `is_mine`, `classified` is `is_classified`, `approved` is `is_approved` (`is_approved_result` in the user and AI
lists), `bboxes` is `has_bboxes`, `ftype` is `resource_type`, `ignore_DST` is `ignore_dst`, `humans_blurred` is `is_blurred`, `deployment__isnull` is `has_deployment` (the opposite), `correct_setup` and
`correct_tstamp` are `is_setup_correct` and `is_timestamp_correct`, `keyword` is `keyword_names`, `date_created` is `created_at`, `status_date` is `status_changed_at`, `mime` is `mime_type`; the classification import takes `project` and
`ai_provider` (not `project_id` and `ai_provider_id`), and the project roles come as one `role` per user. The examples of the entries below that give `pk` or the old names were written before; the entries rechecked on the image of 3 Dec
say so. The SDK still gives `pk` and sends the old names of the filters, translated.


Every issue of this file, as it is on the new API (`/api/v2/`, image of 27 Nov 2026; entries marked 1, 2 or 3 Dec were rechecked on the image of 1 Dec, 2 Dec or 3 Dec, the last one being the one of the branch at `107a948d`): 27 open, 14 partly, 0 worse, 43
solved, 0 not checked, 5 dropped. Each entry is complete on its own, with an example taken from a live server (the test
instances with dataset 1; the token header is left out).

*On <version>*: **yes**, the problem is there; **partly**; **no**, it does not happen on this version; **solved**, fixed
on the new API; **worse**; **?**, not checked. *SDK can*: whether the SDK can make up for it on the client (*yes*,
*partly*, or *no* when only Trapper can fix it); *SDK does*: whether it does it today.

| # | Title | Area | On ninja | SDK can | SDK does |
|---|---|---|---|---|---|
| 1 | ~~Add an endpoint to create research projects~~ | research | ~~yes~~ **dropped** | ~~yes~~ | **no, by decision** |
| 2 | ~~Add update and delete endpoints for research projects~~ | research | ~~yes~~ **dropped** | ~~yes~~ | **no, by decision** |
| 3 | Return every research project field from the API | research | **solved** | partly | no |
| 4 | ~~Let owners see their own pending research projects~~ | research | ~~yes~~ **dropped** | ~~partly~~ | ~~partly~~ |
| 5 | Answer rejected create/update requests with a JSON `400` | cross-cutting | partly | partly | partly |
| 6 | Manage research project roles through the API | research | yes | yes | no |
| 6bis | Link and unlink collections of a research project through the API | research | yes | yes | no |
| 7 | ~~Add create endpoints for classification projects and classificators~~ | media_classification | ~~yes~~ **dropped** | ~~yes~~ | ~~yes~~ |
| 8 | Import locations and deployments through the API | geomap | yes | yes | yes |
| 9 | Expose the outcome of asynchronous imports | cross-cutting | yes | partly | partly |
| 10 | Answer an invalid classification import with a `400` and the report | media_classification | solved | partly | partly |
| 11 | Reject a blank `timezone` and `research_project` on import | geomap | solved | yes | yes |
| 12 | Accept token authentication for every write operation | cross-cutting | partly | yes | yes |
| 13 | Do not delete on a `GET` request | media_classification | solved | partly | partly |
| 14 | Return primary keys, not names, for the related objects of a classification project | media_classification | partly | yes | yes |
| 15 | Return the species and standard attributes of a classificator | media_classification | **solved** | partly | no |
| 16 | Reject unknown species when saving a classificator | media_classification | solved | yes | no |
| 17 | ~~Approve or reject a pending research project through the API~~ | research | ~~yes~~ **dropped** | ~~partly~~ | **no, by decision** |
| 18 | Filter research projects by name, status and keyword, and reject unknown filters | research | partly | yes | partly |
| 19 | Expose the valid values of the research project choice fields | research | partly | yes | yes |
| 20 | Return the primary keys of the owner and the members of a research project | research | solved | partly | partly |
| 21 | Use one URL convention, and answer API paths with JSON | cross-cutting | partly | yes | yes |
| 22 | Create, update and delete locations through the API | geomap | yes | partly | partly |
| 23 | Return every field of a location, and its related objects as keys | geomap | **solved** | yes | no |
| 24 | Return the coordinates of a location as numbers | geomap | partly | yes | yes |
| 25 | Filter the list of locations by area | geomap | solved | yes | yes |
| 26 | Reject the filters and the ordering the list does not apply | cross-cutting | **solved** | partly | partly |
| 27 | Create, update and delete deployments through the API | geomap | yes | partly | partly |
| 28 | Return every field of a deployment, and its related objects as keys | geomap | **solved** | yes | no |
| 29 | Give `session`, `array` and the bait type their own columns in the deployment export | geomap | **solved** | yes | yes |
| 30 | Write the dates of a deployment in one format | geomap | solved | yes | yes |
| 31 | Answer an empty export with an empty CSV, not a `400` | cross-cutting | solved | partly | partly |
| 32 | Filter the list of deployments by collection | geomap | partly | yes | yes |
| 33 | Filter the list of deployments by area in every version | geomap | solved | yes | yes |
| 34 | Create, update and delete resources through the API | storage | yes | partly | no |
| 35 | Return every field of a resource, and its related objects as keys | storage | solved | partly | partly |
| 36 | Serve the files of a resource with the API token | storage | yes | yes | yes |
| 37 | Do not answer `deployment__isnull` with a `500` | storage | solved | yes | yes |
| 38 | Read every list filter of a resource the same way | storage | partly | yes | yes |
| 39 | Do not turn every model field of a resource into a filter | storage | partly | partly | no |
| 40 | Add an export endpoint for resources | storage | yes | yes | yes |
| 41 | Download a set of resources through the API, asynchronously and by filters | storage | yes | partly | partly |
| 42 | Create, update and delete collections, and add or remove their resources, through the API | storage | yes | partly | no |
| 43 | Return every field of a collection, and how many resources it has | storage | solved | partly | partly |
| 44 | Give the collection endpoints one shape | storage | solved | yes | yes |
| 45 | Reject a collection `status` that does not exist | storage | solved | yes | yes |
| 46 | Create a collection from a package through the API, and follow the task | storage | partly | partly | partly |
| 47 | Read the boolean parameters of the media table as booleans | media_classification | solved | yes | yes |
| 48 | Answer an empty media or results table with an empty list, not a `400` | media_classification | solved | partly | partly |
| 49 | Let the media table be read in pages | media_classification | partly | partly | partly |
| 50 | Say in the media table what each image shows, and fill `exifData` | media_classification | yes | yes | no |
| 51 | Filter by the collection's own pk, not by its link to the classification project | media_classification | solved | yes | yes |
| 52 | Make `private_species` of the media table work | media_classification | solved | yes | yes |
| 53 | Create, update and approve classifications through the API | media_classification | yes | partly | partly |
| 54 | Return in the classification list the fields the results table has | media_classification | solved | yes | yes |
| 55 | Document the format of the results table that can be imported, and what `observationID` is | media_classification | solved | yes | yes |
| 56 | Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row | media_classification | solved | yes | yes |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | media_classification | yes | no | no |
| 58 | Answer `classified` and `classified_ai` in the results and media tables | media_classification | solved | yes | no |
| 59 | Call the filter for an approved classification the same in v1 and v2 | media_classification | solved | yes | yes |
| 60 | Make `approved` work in the AI results table of v2 | media_classification | solved | yes | partly |
| 61 | Return the same fields in the AI classification list of v1 and v2 | media_classification | solved | partly | partly |
| 62 | Use one scale for the confidence of an AI classification | media_classification | solved | yes | yes |
| 63 | Filter the user and AI lists by deployment or collection without the project | media_classification | solved | partly | partly |
| 64 | Apply the same filters to the user and AI lists in v1 and v2 | media_classification | solved | partly | partly |
| 65 | Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null` | cross-cutting | solved | yes | yes |
| 66 | Read the list parameters of the data package (`keywords`, `licenses`, `private_species`) | media_classification | yes | partly | partly |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | media_classification | solved | partly | partly |
| 68 | Do not fail the data package of a project with no admin | media_classification | yes | partly | partly |
| 69 | Limit the sequences to what the user can see, and fix their `search` | media_classification | solved | partly | partly |
| 70 | Do not show every account and its email to every user, and let the user list be filtered | accounts | solved | partly | partly |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | cross-cutting | solved | partly | partly |
| 73 | Link each collection of a package to its own classification project | storage | yes | yes | no |
| 74 | Do not drop rows from a list when its cached count is stale (v1) | media_classification | solved | partly | partly |
| 75 | Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2) | media_classification | partly | yes | yes |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | media_classification | solved | partly | partly |
| 77 | Page the lists of sequences, the classifications map and the resources of a location | cross-cutting | solved | partly | partly |
| 78 | Refresh the cached count of a list when rows are added | cross-cutting | yes | partly | partly |
| 79 | Page large lists with a cursor | cross-cutting | yes | partly | partly |
| 80 | Give clients a transition when routes are removed, and version the API | cross-cutting | yes | partly | partly |
| 81 | Do not put exception texts in error responses | cross-cutting | yes | no | no |
| 82 | Reject unknown values of the classification import flags | media_classification | solved | yes | yes |
| 83 | Say when `page_size` is capped | cross-cutting | yes | yes | yes |
| 84 | Publish the API schema without login | cross-cutting | yes | no | no |
| 85 | Check the species of an import against the project's classificator | media_classification | yes | partly | no |
| 86 | Expose AI providers, pipelines and runs through the API | media_classification | yes | no | no |
| 87 | Name the routes of the API consistently | cross-cutting | yes | yes | yes |
| 88 | Remove the operations that do nothing | citizen_science | yes | no | no |
| 89 | Describe the error answers and the CSV answers in the API schema | cross-cutting | partly | no | no |

#### 1. ~~Add an endpoint to create research projects~~ (dropped)

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** ~~**Open**~~ **Dropped**  
**Decision (1 Dec 2026):** dropped on the new API: ninja will not support creating or updating research projects. The entry is kept for the record. The SDK does not support it in any version (see *In the SDK*).  

**Problem (new API).** Still no route to create a research project: `/api/v2/research/projects/` has only `GET` (list
and detail, and the project's collections). Outside citizen science, teams and accounts the only writes of `/api/v2/`
are `collections/process/`, `classifications/import/` and `open-notebook/`; an unknown method answers `405` with an
**HTML** page. In this image the web interface is the Django admin, so a project is created there, with a session.

**Example (ninja, 27 Nov build).**

```text
POST /api/v2/research/projects/
→ 405 text/html  (HTML page)
```

**Proposal.** `POST /api/v2/research/projects/`, authenticated with a token, answering `201` with the project as `GET
/api/v2/research/projects/<pk>/` shows it; the creator becomes owner and admin, and a non-staff user's project stays not
approved. Fields and the members list as described for v1 (`project_roles` in the same request, a `400` for a repeated
user).

**In the SDK.** *Decision (2 Dec 2026): the SDK does not support creating research projects, in any Trapper version; `research_projects.create()` was removed from the SDK.* It used to simulate the form with a cookie session and a CSRF token. It needs
`user_name`/`user_password` (the *email* on servers that log in by email), so a token alone cannot create a project.
Members can be sent with it, but only when the project is created: there is no way to change them afterwards (see #6).
*(On the new API: the SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov
image it does not detect the new API yet and calls the old routes, which are gone: SDK issue #134.)*

#### 2. ~~Add update and delete endpoints for research projects~~ (dropped)

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** ~~**Open**~~ **Dropped**  
**Decision (1 Dec 2026):** dropped on the new API: ninja will not support creating or updating research projects. The entry is kept for the record.  

**Problem (new API).** No `PATCH`, `PUT` or `DELETE` on `/api/v2/research/projects/<pk>/`. The row still carries
`update_data`/`delete_data`, now `null`. Outside citizen science, teams and accounts the only writes of `/api/v2/` are
`collections/process/`, `classifications/import/` and `open-notebook/`; an unknown method answers `405` with an **HTML**
page.

**Example (ninja, 27 Nov build).**

```text
PATCH /api/v2/research/projects/1/
→ 405 text/html  (HTML page)

DELETE /api/v2/research/projects/1/
→ 405 text/html  (HTML page)
```

**Proposal.** `PATCH`/`PUT`/`DELETE /api/v2/research/projects/<pk>/` with the role permissions the admin checks.

**In the SDK.** None, and none planned: *decision (2 Dec 2026): the SDK does not update or delete research projects, in any Trapper version, as it does not create them.* *(On the new API: the SDK reads `/api/v2/`
since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and
calls the old routes, which are gone: SDK issue #134.)*

#### 3. Return every research project field from the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** **Solved** (checked on the 1 Dec 2026 image)

**Problem (new API, 27 Nov build).** The row had the same twelve keys as on v1 and v2 (`pk`, `name`, `acronym`, `owner`,
`owner_profile`, `keywords`, `date_created`, `project_roles`, `status` and the three web-page keys): the description,
abstract, methods, sampling design, sensor method, animal types, bait use, event interval and `is_citizen_science` were
not returned.

**Now (1 Dec 2026 image).** `GET /api/v2/research-projects/<pk>/` and the list rows have the same 24 keys, every field
of the model: `description`, `abstract`, `methods`, `event_interval`, `is_citizen_science`, `status_date`, and each
choice field as its stored code plus a `<field>_label` with the text in the request's language (`sampling_design: 1`,
`sampling_design_label: "simpleRandom"`; `status: true`, `status_label: "Approved"`). The codes are documented in the
OpenAPI schema (see #19). The web-page keys are gone, the relations follow the pattern of #14 (`owner` is the pk,
`owner_name` the display name, each `project_roles` item has `user` and `user_name`) and the collections are served by
`/research-projects/<pk>/collections/`.

```text
GET /api/v2/research-projects/1/
→ 200 application/json  keys: abstract, acronym, animal_types, animal_types_label, bait_use, bait_use_label,
  date_created, description, event_interval, is_citizen_science, keywords, methods, name, owner, owner_name, pk,
  project_roles, sampling_design, sampling_design_label, sensor_method, sensor_method_label, status, status_date,
  status_label
```

**Remaining.** `owner_name` is the full name when set and the username otherwise; #14 proposes an `owner_username` next
to the pk. The route moved from `research/projects/` to `research-projects/` (SDK issue #134).

**In the SDK.** None needed on the client once the SDK reads the new routes. *(SDK issue #134.)*


#### 4. ~~Let owners see their own pending research projects~~ (dropped)

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** ~~**Open**~~ **Dropped**  
**Decision (2 Dec 2026):** dropped on the new API: research projects are created and approved in the admin (see #1, #2
and #17), so a pending project is not something the API has to show to its owner. The entry is kept for the record.  

**Problem (new API).** A project that is not approved is still hidden from its owner. Checked with a pending project
(`PEND`, owner `rp_user`, `status` null): `rp_user` gets an empty list, while the superuser `sdktest` sees it.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/research/projects/?search=Pending  (as rp_user)
→ 200 application/json  count 0: []
```

**Proposal.** Include, for the owner and the project's administrators, the projects that are not yet approved, and
return their `status` so a client can tell them apart.

**In the SDK.** None: `research_projects.create()`, which returned `None` when the new project could not be read back, was removed (decision of 2 Dec 2026: the SDK does not create research projects).


#### 5. Answer rejected create/update requests with a JSON `400`

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Partly** (checked on the 1 Dec 2026 image and, points 1 to 3, on the one of 3 Dec)

**Problem (new API, 27 Nov build).** The API answered JSON errors in **three shapes**: validation errors keyed by field,
the `{"data": {"message", "errors", ...}}` envelope of the import, the package and the collection processing, and
`{"detail": "..."}` for authentication and missing objects. Some `400`s carried Python exception texts.

**Now (1 Dec 2026 image).** Most of the proposal is done. Every JSON error of `/api/v2/` is one **RFC 9457** problem
(`Content-Type: application/problem+json`, schema `Problem` declared in the OpenAPI of every operation) with `status`,
`title`, `detail`, `code` and an `errors` list whose items have `field`, `location` (`query`, `body`, `file`) and
`message`. Checked with `400` (invalid value, unknown parameter, `page=0`), `401`, `403`, `404`, `405` and `500`; the
`{"data": ...}` envelope is gone from the errors, the package no longer shows Python text, and the errors of an
uploaded table are one item per cell with `location: file` and its `row` (see #10). A path without the trailing slash
answers `308`.

```text
GET /api/v2/locations/?foo=1
→ 400 application/problem+json
  {"status": 400, "title": "Bad Request", "detail": "One or more values are not valid.", "code": "validation_error",
   "errors": [{"field": "foo", "location": "query", "message": "Unknown parameter."}]}

POST /api/v2/classifications/import/   (project_id=1, two bad cells)
→ 400 {"status": 400, "code": "validation_error", "detail": "Your table could not be imported; ...",
       "errors": [{"field": "scientificName", "location": "file", "row": 3, "message": "..."},
                  {"field": "count", "location": "file", "row": 3, "message": "..."}]}
```

**Update (image of 3 Dec 2026, `db03280d`).** Three of the four points are fixed, and the import declares its form:

| Request | Answer on 3 Dec |
|---|---|
| import with a CSV without `scientificName` | `400 problem+json`, `code: validation_error`, one item `{"field": "scientificName", "location": "file", "message": "This column is required."}` (it was a `500`) |
| import as `ana` (expert), `luis` (collaborator) or `plainuser` | `403 permission_denied`, "Only the project's owner or an admin may import classifications." (it was a `400` on `project_id`) |
| `Authorization: Token bad` | `401`, `code: authentication_failed`, "The credentials sent are invalid, expired, or not accepted on this route."; no header at all is still `not_authenticated` |
| import with an unknown project, `approve=maybe`, `project_id=1` (the old field name) | `404 not_found`; `400` `approve`: "Must be a valid boolean."; `400` `project_id`: "Unknown parameter." |

The import now declares its multipart fields in the schema (`project`, `file`, `approve`, `import_bboxes`, `import_expert_classifications`, `import_ai_classifications`, `overwrite`, `ai_provider`) and names the project `project`, as the lists do.
**Point 4 is still there:** the data package of a project with no admin, and every option of the package that the server cannot read, answers `400 bad_request`, "The data package could not be built with these options.", with an empty `errors` (a project
with no admin: checked again on 3 Dec). Whether it is still a `MultipleObjectsReturned` behind a duplicate package is no longer visible (#67 does not fail any more). The `errors` items still have no `code` of their own.

**What is still wrong.**

1. **A table without a required column is a `500`.** `POST /api/v2/classifications/import/` with a CSV that has no
   `scientificName` column raises `KeyError: 'scientificName'` in `ClassificationImporter.get_species()`; the client gets
   `500 server_error` and nothing is logged. It should be a `400` with an item of `location: file` naming the column.
2. **A caller without permission gets a misleading `400`.** The import as an expert (`ana`) answers `400` with
   `{"field": "project_id", "message": "Select a valid choice. That choice is not one of the available choices."}`,
   because the admin form is reused to check the permission. It should be `403 permission_denied`.
3. **An invalid token says that no credentials were sent.** `Authorization: Token bad` answers the same `401`
   (`not_authenticated`, "Authentication credentials were not provided.") as no header at all; it should be a different
   `code` (for example `authentication_failed`).
4. **A server failure of the data package is answered as a `400`.** `GET /classification-projects/1/packages/` answers
   `400 bad_request` ("The data package could not be built with these options.", empty `errors`). The log shows the real
   cause: `UserDataPackage.objects.get(...)` finds three rows for the same user and project
   (`MultipleObjectsReturned`). The request is valid and the caller can do nothing about it, so it must be a **`500`**
   (`server_error`), not a `400`; and the lookup should be a `filter().first()` or the table needs a unique constraint.
   A `400` is right only when the options themselves are wrong. The original case (a project with nothing approved) could not be
   retested because this one fails first.

Smaller points: the `errors` items have no `code` of their own (the proposal had one); the `308` has an HTML body; the
import does not declare its multipart fields in the OpenAPI (no `requestBody`: `project_id`, `file` and the flags are
only in the description), and calls the project `project_id` where the lists call it `project`.

**In the SDK.** `APIClientBase._extract_html_error_text()` scrapes the `help-block` markup of the old web forms; the new
API does not need it. The SDK can read `code` and `errors[]` as soon as it reads the new routes (SDK issue #134).


#### 6. Manage research project roles through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Open**

*(Split on 1 Dec 2026: the roles of a project and the collections linked to it are two different things; the
collections are now #6bis.)*

**Problem (new API).** The roles of a research project (`project_roles` in the row) are read-only: there is no route to
grant, change or remove a user's role. The schema's research routes are only the list, the detail and the project's
collections, all `GET`. Outside citizen science, teams and accounts the only writes of `/api/v2/` are
`collections/process/`, `classifications/import/` and `open-notebook/`; an unknown method answers `405` with an
**HTML** page.

**Example (ninja, 27 Nov build, from the OpenAPI schema).**

```text
/api/v2/research/projects/                                      GET
/api/v2/research/projects/{project_pk}/                         GET
/api/v2/research/projects/{project_pk}/collections/             GET
/api/v2/research/projects/{project_pk}/collections/{pk}/        GET
→ no route for the roles
```

**Proposal.** `GET`/`POST /api/v2/research/projects/<pk>/roles/` to list and grant roles (user and role name), and
`PATCH`/`DELETE /api/v2/research/projects/<pk>/roles/<role_pk>/` to change and remove one, with the permissions the
admin checks, and a `400` for a repeated user.

**In the SDK.** None after creation: `research_projects.create()` can send the members only when the project is created
(#1). *(On the new API: the SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27
Nov image it does not detect the new API yet and calls the old routes, which are gone: SDK issue #134.)*

#### 6bis. Link and unlink collections of a research project through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Open**

*(Split from #6 on 1 Dec 2026.)*

**Problem (new API).** The collections of a research project are read-only: `/api/v2/research/projects/<pk>/collections/`
and `.../collections/<pk>/` have only `GET`, so a collection cannot be linked to a project or unlinked from it through
the API.

**Example (ninja, 27 Nov build).**

```text
POST /api/v2/research/projects/1/collections/
→ 405 text/html  (HTML page)
```

**Proposal.** `POST /api/v2/research/projects/<pk>/collections/` (taking the storage collection pks) to link, and
`DELETE /api/v2/research/projects/<pk>/collections/<pk>/` to unlink, with the permissions the admin checks.

**Note: unlinking affects the classification projects.** A classification project does not use a storage collection
directly but this link: `ClassificationProjectCollection.collection` points to the `ResearchProjectCollection`, with
`on_delete=PROTECT` (checked in the source on 1 Dec 2026). So:

- While a classification project of the research project uses the collection, the link cannot be deleted: the
  `DELETE` should answer **`409`** in the error format of #5, naming the classification projects that use it, not
  the `500` of an unhandled `ProtectedError`.
- To unlink it, the collection has to be removed from those classification projects first, and that removal deletes,
  in cascade, the classifications and sequences made on it in each project. Through the API that first step is not
  possible (linking and unlinking the collections of a classification project is part of #7, dropped), so a collection
  that is being classified can only be unlinked from its research project in the admin.
- The same chain blocks deleting the collection itself (#42).

**In the SDK.** None. *(On the new API: the SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov
image; on the 27 Nov image it does not detect the new API yet and calls the old routes, which are gone: SDK issue
#134.)*

#### 7. ~~Add create endpoints for classification projects and classificators~~ (dropped)

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** ~~**Open**~~ **Dropped**  
**Decision (1 Dec 2026):** dropped on the new API: the API does not need to create classification projects or classificators, nor to link collections to a classification project or unlink them (they stay in this entry: it is the same entity, unlike #6bis). The entry is kept for the record.  

**Problem (new API).** Classification projects, their collections and classificators are read-only on `/api/v2/`; the
classificator row links to the admin (`/admin/media_classification/classificator/1/change/`). Outside citizen science,
teams and accounts the only writes of `/api/v2/` are `collections/process/`, `classifications/import/` and
`open-notebook/`; an unknown method answers `405` with an **HTML** page.

**Example (ninja, 27 Nov build).**

```text
POST /api/v2/classification-projects/
→ 405 text/html  (HTML page)

POST /api/v2/classificators/
→ 405 text/html  (HTML page)
```

**Proposal.** `POST /api/v2/classification-projects/`, `POST /api/v2/classification-projects/<pk>/collections/` (taking
the storage collection pks) and `POST /api/v2/classificators/`, answering `201`.

**In the SDK.** `classification_projects.create()`, `.add_collections()` and `.remove_collection()`
simulate the forms. `classificators.create()` did too and was removed on 2 Dec 2026: the SDK does not create classificators in any version. *(On the new API: the SDK reads `/api/v2/` since its ninja phase 1,
written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the old routes, which
are gone: SDK issue #134.)*

#### 8. Import locations and deployments through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Open**

**Problem (new API).** No import route on `/api/v2/`. The imports are still the Django-admin actions of v2
(`/admin/geomap/location/import-locations/`, `/admin/geomap/deployment/import-deployments/`): a token is sent to the
admin login, and a staff session with a scraped CSRF token is needed.

**Example (ninja, 27 Nov build).**

```text
GET /admin/geomap/location/import-locations/
→ 302 → /admin/login/?next=/admin/geomap/location/import-locations/

POST /api/v2/locations/import/
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** `POST /api/v2/locations/import/` and `POST /api/v2/deployments/import/` with token authentication, the
same CSV as the admin action, answering `202` with a task id (#9). The route's input (its `Form`/`File` parameters, from
which the OpenAPI schema is generated) should state what the importer really needs: `research_project` **required**
(today the admin form declares it `required=False` and rejects a blank one in `clean_research_project()`), and
`timezone` **optional**, described as taken from each row's coordinates when blank (#11), for example:

```python
@router.post("/locations/import/", response={202: TaskOut})
def import_locations(
    request,
    research_project: int = Form(..., description="Research project the locations belong to."),
    timezone: str | None = Form(
        None,
        description="IANA timezone for every location. If blank, it is taken from each row's coordinates.",
    ),
    ignore_DST: bool = Form(False),
    csv_file: UploadedFile = File(...),
):
    ...
```

**In the SDK.** `locations.import_locations()` and `deployments.import_deployments()` simulate the forms. *(On the new
API: the SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not
detect the new API yet and calls the old routes, which are gone: SDK issue #134.)*

#### 9. Expose the outcome of asynchronous imports

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open**

**Problem (new API).** The classification import answers `201` with a `task_id`, and the task's outcome (for example "1
media already had a result from the same person and were left unchanged") is written to the database only: there is no
route to read a task (`/api/v2/tasks/` is a `404`). The models exist (`accounts.UserTask`, `UserRemoteTask`), but no
controller exposes them. Packages and the collection processing are in the same situation.

**Example (ninja, 27 Nov build).**

```text
POST /api/v2/classifications/import/
→ 201 application/json
{"data":{"message":"You have successfully run a celery task. Classifications are being imported now.","errors":null,"task_id":"818a3487-0087-4cfd-bcdb-c3a185705446"}}

GET /api/v2/tasks/
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** `GET /api/v2/tasks/<id>/` with `state`, `progress`, the result message and the per-row errors, for every
operation that answers with a `task_id`.

**In the SDK.** `wait_for_import()` polls the list API until the imported rows appear, and gives up after a timeout. It
cannot tell a failed import from a slow one. *(On the new API: the SDK reads `/api/v2/` since its ninja phase 1, written
against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the old routes, which are
gone: SDK issue #134.)*

#### 10. Answer an invalid classification import with a `400` and the report

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** An invalid table answered `400` with the raw *frictionless* report nested four
levels down, in `data.errors.tasks[0].errors[]`, while the top-level `data.errors.errors` of the same answer was an empty
list, so a client that looked there saw no error at all. (The 18 Nov image rejected even a valid table with `400
{"observations_csv": []}`.)

**Now (2 Dec 2026 image).** The report is in the single error format of #5: one item of `errors` per failing cell, with
`location: file`, `field` the column, `row` and the rule in `message`. The unknown `_id` and the shape of `bboxes` (#75)
are checked too. Valid tables answer `201` with the `task_id`.

```text
POST /api/v2/classifications/import/   (project_id=1, sex=unknown, count=abc)
→ 400 application/problem+json
  {"status": 400, "title": "Bad Request", "code": "validation_error",
   "detail": "Your table could not be imported; correct all the errors and try again.",
   "errors": [{"field": "count", "location": "file", "row": 2,
               "message": "Type error in the cell \"abc\" in row \"2\" and field \"count\" at position \"3\": type is \"integer/default\""},
              {"field": "sex", "location": "file", "row": 2,
               "message": "The cell \"unknown\" in row at position \"2\" and field \"sex\" ... constraint \"enum\" is \"['female', 'male']\""}]}

POST /api/v2/classifications/import/   (_id=99999)
→ 400 {"errors": [{"field": "_id", "location": "file", "row": 2,
       "message": "Type error in the cell \"99999\" ... Not an approved result of this project. Import a file from this project's approved-results export (Trapper format); ..."}]}
```

**Remaining (minor).**

- The items have no `code` of their own: the rule that is broken (`enum`, `type`) is only in the text of `message`.
- The messages are the raw *frictionless* texts, with gaps such as `in row ""` or `at position ""` in the `_id` error.
- An unknown `scientificName` is reported as `constraint "enum" is "['Homo sapiens']"`, as if that were the only value
  allowed, although other species of the project are accepted when they are valid: the list in the message is
  misleading. Not investigated.

**In the SDK.** Works on the new API (checked on 2 Dec 2026): a valid table answers with the `task_id`, an invalid one raises
`BadRequestError` with `status=400`, `code="validation_error"` and `errors` (one item per cell, with `row` and
`field`; `e.errors_for("sex")` gives the ones of a column), and the message lists them
(`[file] row 2, count: Type error ...`). `import_classifications(check_table=True)` still checks the table locally first
(`_id` and `classificationMethod` columns, `sex` only `female`/`male`).

#### 11. Reject a blank `timezone` and `research_project` on import

**Labels:** bug, geomap  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 1 and 2 Dec 2026)

**Solved.** The location import is still the admin action (`/admin/geomap/location/import-locations/`, with a staff
session), and `LocationImportForm` still declares both fields with `required=False`, but neither leaves a corrupt row
any more:

- A blank `timezone` is now inferred from the coordinates of each row: `LocationImporter.import_locations()` calls
  `TimezoneFinder` itself, because `bulk_create()` skips `Location.save()`, which is where the inference lives (the
  source says so, and `test_blank_timezone_is_inferred_from_the_coordinates` covers it). The imported location reads
  back through the API with a valid timezone.
- A blank `research_project` is rejected by `clean_research_project()` before anything is written: the form is shown
  again with "You have to select a research project." (a `200` with the error, not a success message).

**Example (ninja, 27 Nov build).**

```text
POST /admin/geomap/location/import-locations/  research_project=1, timezone=""
     locationID,longitude,latitude / ex11-tz-blank,-6.45,37.0
→ 302 → /admin/geomap/location/  (success flash)

GET /api/v2/locations/?search=ex11
→ 200 {"pagination":{...,"count":1},"results":[{"pk":7,"location_id":"ex11-tz-blank","coordinates":"-6.45, 37.0",
       "research_project":"SDKT","timezone":"Europe/Madrid",...}]}

POST /admin/geomap/location/import-locations/  research_project="", timezone="Europe/Madrid"
→ 200 text/html  (the form again, with "You have to select a research project.")
```

**Proposal.** Nothing more on this issue. The import has no API route yet (#8); its proposal says how that route should
declare both fields.

**In the SDK.** `import_locations()` makes both arguments mandatory. On ninja the timezone could be optional (the server
infers it), but the SDK keeps it mandatory so the call behaves the same on v1, v2 and ninja. Checked on 2 Dec 2026 against
the ninja instance: with `research_project=1` and a timezone, and with an empty timezone, the import is accepted and
returns `True`. With no research project it raises `APIError`, but the message is the admin page's text (scripts and
styles included) with the form error lost in it: the SDK scrapes the old forms' markup, not the admin's (SDK issue #134).

#### 12. Accept token authentication for every write operation

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly**

**Problem (new API).** Every route of `/api/v2/` accepts the token (`Authorization: Token <key>`), and the keys of v1/v2
were copied over. But what has no API route is still done with a form, now the admin's: it needs a session opened
with the user's password (a token is sent to the login page), so an integration that holds only a token cannot do it.

This is the umbrella issue: `/api/v2/` should expose, as token-authenticated routes, the operations that are done
through forms, at least the ones a client needs. Each operation has its own entry, which says whether it is wanted:

| Operation done through a form | Entry | Wanted on the API |
|---|---|---|
| Import locations and deployments | #8 | yes |
| Grant, change and remove the roles of a research project | #6 | yes |
| Link and unlink the collections of a research project | #6bis | yes |
| Create, update and delete locations | #22 | yes (whether `timezone` and `ignore_DST` may change: to discuss) |
| Create, update and delete deployments | #27 | yes (extending the citizen-science routes; moving and deleting: to discuss) |
| Create, update and delete resources | #34 | not reviewed yet |
| Create, update and delete collections, add and remove their resources | #42 | delete: yes (the API already creates them, #46); the rest not reviewed yet |
| Create, update and approve classifications | #53 | not reviewed yet |
| Create and update research projects | #1, #2 | no (dropped) |
| Approve or reject a pending research project | #17 | no (dropped) |
| Create classification projects and classificators, link and unlink their collections | #7 | no (dropped) |

**Example (ninja, 27 Nov build).**

```text
GET /admin/geomap/location/import-locations/
→ 302 → /admin/login/?next=/admin/geomap/location/import-locations/
```

**Proposal.** Give each operation marked as wanted its `/api/v2/` route, as its entry describes, so that a token is
enough. The table is updated as the entries are reviewed.

**In the SDK.** `session_login()` and `session_post_multipart()` open the session the admin forms need (the location
import works with them on ninja, checked on 2 Dec 2026). The SDK detects the new API by itself since 2 Dec 2026: the
1 Dec image moved the routes it probed for the version (`api/cs/version/` is now `api/v2/cs/version/`,
`storage/api/upload-auth/` is `api/v2/collections/upload-auth/`) and without that change an `auto` client took the server
for v1; both routes are tried now. Everything else of the SDK still reads the old routes (SDK issue #134).

#### 13. Do not delete on a `GET` request

**Labels:** bug, security  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 1 and 2 Dec 2026)

**Solved.** Nothing deletes or changes data on a `GET` any more (checked in the source and on the server on 1 Dec; on 2 Dec the 65 `GET` routes of the OpenAPI were requested and no row was deleted or changed, and the old delete routes answer `404`):

- The web views that did it are gone: `BaseDeleteView` and the routes built on it (`project/collection/delete/<pk>/`,
  `project/delete/<pk>/`, ...) no longer exist; the only `get()` views left serve files.
- In `/api/v2/` every change is a `POST`, `PATCH` or `DELETE`. The only `GET` whose name suggests an action is
  `probe/auth/`, which only checks the credentials. The team invitations, which were accepted and declined with a `GET`
  from an e-mail link, are `POST` now.
- The admin's delete views answer a `GET` with the confirmation page, and delete only on the `POST` of its form, which
  carries the CSRF token.

**One thing to note.** `GET /api/v2/classification-projects/<pk>/packages/` writes a row (`UserDataPackage`, the record of
the package it builds). It deletes nothing and touches no user data, but it is a write on a `GET` (see #5 and #67).

**Example (ninja, 2 Dec 2026).**

```text
GET /api/v2/teams/invitations/1/approve/
→ 404 application/problem+json

GET /admin/media_classification/classificationproject/1/delete/   (staff session)
→ 200 text/html  the confirmation page ("Are you sure...?", a POST form); the project is still there
```

**Proposal.** Keep it.

**In the SDK.** Nothing to do on the new API. `classification_projects.remove_collection()` exists only for Trapper v1
(it raises `UnsupportedVersionError` on v2): it opens a web session and issues the `GET` to
`media_classification/project/collection/delete/<pk>/`, which is the very defect of this entry, and then checks through
the API that the link is gone. On the new API there is no route to unlink a collection from a classification project and
none will be added (#7 is dropped), so the SDK cannot do it there.

#### 14. Return primary keys, not names, for the related objects of a classification project

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 2 Dec 2026)

*(On the new API this entry covers every relation of every row, not only those of a classification project; decided
on 1 Dec 2026.)*

**Problem (new API, 27 Nov build).** As on v1 and v2: `classificator` is a pk but `research_project` is the research project's
**name** (`"SDK test project"`), while locations and deployments give the same relation as its **acronym** (`"SDKT"`).
And it is not only this row: each relation comes as a pk, a name or an acronym depending on the endpoint, so a client
cannot use it to fetch the related object or to filter by it without one more request to translate it.

| Row | Relation | Comes as |
|---|---|---|
| classification project | `classificator` | pk (`1`) |
| classification project | `research_project` | name (`"SDK test project"`) |
| location, deployment | `research_project` | acronym (`"SDKT"`) |
| deployment | `location` + `location_id` | pk (`1`) and the readable id (`"don-01"`) |
| collections of a project | `pk` + `collection_pk` | the link's pk and the collection's pk |
| every row (projects, locations, deployments, resources, collections, classificators, classifications) | `owner` | display name (`"sdktest"`) |

`owner` is the user who created the object (a foreign key to the user), but the API writes it as the user's **display
name**: every schema resolves it with `get_full_name() or username` (`resolve_owner()` in `research/schemas.py`,
`geomap/schemas.py`, `storage/schemas.py` and `media_classification/schemas.py`; checked in the source on 1 Dec 2026).
The test accounts have no first and last name, so it shows `"sdktest"`; a user called Ana García would show as `"Ana
García"`. So it is not unique (two users can share a name), it changes when the user edits their profile, and it
cannot be used to fetch the user or to filter by it.

**Example (ninja, 27 Nov build, before).**

```text
GET /api/v2/classification-projects/1/
→ 200 {"pk": 1, "name": "Mamíferos de Doñana y Sierra Morena", "classificator": 1, "research_project": "SDK test project", "owner": "sdktest", ...}

GET /api/v2/locations/1/
→ 200 {"pk": 1, "location_id": "don-01", "research_project": "SDKT", "owner": "sdktest", ...}

GET /api/v2/deployments/1/
→ 200 {"pk": 1, "deployment_id": "don01-2024a-don-01", "location": 1, "location_id": "don-01", "research_project": "SDKT", "owner": "sdktest", ...}
```

**Now (2 Dec 2026 image).** The rule is applied to every row: the relation's own name carries the **primary key** and a
field next to it carries the readable value, named `<relation>_<field>`.

| Row | Relation | Comes as |
|---|---|---|
| classification project | `classificator` + `classificator_name` | pk and name |
| classification project, location, deployment | `research_project` + `research_project_acronym` | pk and acronym |
| deployment | `location` + `location_id` | pk and the readable id |
| resource | `deployment` + `deployment_id` | pk and the readable id |
| classifications, user and AI classifications | `project` + `project_name`, `collection`, `project_collection` | pks and the project's name |
| AI classification | `ai_provider` + `ai_provider_name` | pk and name |
| every row | `owner` + `owner_name` | pk and display name |
| members of a project | `user` + `user_name`, `roles` + `roles_labels` | pk and name |
| collections of a project | `pk` + `collection` | the link's pk and the collection's pk |

`owner` is an integer now, so the transition of #80 applies to it. The pks work as filters: `?research_project=1`,
`?location=1`, `?deployment=7`, `?ai_provider=1` and `?owners=1` answer with rows, so a client can fetch and filter without
translating a name first.

```text
GET /api/v2/deployments/1/
→ 200 {"pk": 1, "deployment_id": "don01-2024a", "location": 1, "location_id": "don-01",
       "research_project": 1, "research_project_acronym": "SDKT", "owner": 1, "owner_name": "sdktest", ...}
```

**What is still wrong.**

1. **There is no `owner_username`.** `owner_name` is the display name (`get_full_name() or username`): not unique, and it
   changes when the user edits their profile, so it cannot identify the user. The proposal asked for `owner_username`
   (unique and stable) to identify and `owner_name` only to show; the field is nowhere in the OpenAPI. The same goes for
   `user_name` of the members of a project (#20).
2. **`classification-projects/` has no `classificator` or `owners` filter** (`400 Unknown parameter.`), while the lists of
   locations, deployments, resources, collections and AI classifications take their relations. Whether that list should
   filter by classificator is to be decided.

**Image of 3 Dec 2026.** The rule is kept and the key is now `id` (no longer `pk`) in every row and nested object (`resource.id`, `species.id`, `owner` stays the pk with `owner_name`). The filter `owner` (a boolean, and the point 18 of this list asked to rename it) is `is_mine`, as the entry proposed, in the lists of research projects, locations, deployments, resources, collections, classifications and the user and AI lists; the filters `owners` (pks) are kept where there were. Still no `owner_username`.

**Proposal (kept for what is left).** One rule for every relation of every row, the one the deployment already follows for its location: the
relation's own name carries the **primary key**, and a field next to it carries a **readable identifier**, named
`<relation>_<field>` after the field it shows:

```json
{
  "pk": 1,
  "name": "Mamíferos de Doñana y Sierra Morena",
  "research_project": 1,
  "research_project_acronym": "SDKT",
  "classificator": 1,
  "classificator_name": "Mamíferos ibéricos",
  "owner": 1,
  "owner_username": "sdktest",
  "owner_name": "sdktest"
}
```

- The pk is what the client sends back: to fetch the object (`GET /api/v2/research/projects/1/`), to filter
  (`?research_project=1`) and in writes. The readable field is for people, and for logs.
- The readable field of an entity is always the same one wherever it appears: `research_project_acronym`,
  `owner_username`, `location_id` (the Camtrap DP `locationID`, not a pk), `classificator_name`, ...
- For users, the readable identifier is `owner_username` (unique and stable); the display name, if it is wanted, goes
  apart as `owner_name` and is never used to identify the user.
- `owner` changes from a string to an integer, so clients that read it break: do it with the transition of #80. The
  owner and the members of a research project are the same case (#20).

**In the SDK.** On v1 and v2 the research project's primary key is still looked up by its name, which is unique
(`_research_project_pk()`). On the new API the relation comes as the pk, so that lookup is not needed, but the SDK schemas
declared `owner` as text, so the lists failed to validate on ninja. On 2 Dec 2026 the research projects, classificators,
classification projects (with their members and collections), locations, deployments, collections and resources were
adapted (`owner: int | str`, `owner_name`, the readable values next to the pks). The SDK schemas of the classifications and
the AI classifications still fail for the same reason.

#### 15. Return the species and standard attributes of a classificator

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** **Solved** (checked on the 1 Dec 2026 image)

**Problem (new API, 27 Nov build).** The classificator row had the name, the owner, `static_attrs_order`,
`dynamic_attrs_order` and links to the admin, but not its species, tracked species or standard attributes, so a client
could not know which species an import into a project accepts (#85).

**Now (1 Dec 2026 image).** `GET /api/v2/classificators/<pk>/` and the list rows have 22 keys:

- `species` and `tracked_species` as lists of objects `{pk, taxon_id, latin_name, english_name, taxon_rank}` (the
  `SpeciesRef` schema, shared with the species of the observations). The OpenAPI says that an empty `species` means
  that every species is offered.
- One boolean per standard attribute (`observation_type`, `is_setup`, `sex`, `age`, `count`, `count_new`, `behaviour`,
  `individual_id`, `classification_confidence`), `custom_attributes`, `description`, `created_date` and
  `group_level_annotations`, next to the attribute orders.
- `owner` is the pk and `owner_name` the display name (#14); the web-page keys are gone.

```text
GET /api/v2/classificators/1/
→ 200 application/json  keys: age, behaviour, classification_confidence, count, count_new, created_date, custom_attributes,
  description, dynamic_attrs_order, group_level_annotations, individual_id, is_setup, name, observation_type, owner,
  owner_name, pk, sex, species (9 items), static_attrs_order, tracked_species (0 items), updated_date
```

**Left over, not a defect.** The model's `template` (`inline` or `tab`, how the web form is drawn) is not returned.
A `classificator` filter on `GET /api/v2/species/` (today `400 Unknown parameter`) would only repeat the `species` list
in pages; it is worth it only for classificators with very many species.

**In the SDK.** Works on the new API since 2 Dec 2026: `Classificator` takes `owner` as the pk (`owner_name` next to it),
`species` and `tracked_species` as lists of `Species` (which gain `taxon_id` and `taxon_rank`), the standard attributes
as booleans, `custom_attributes` and `created_date`; on v1 and v2 they stay at their defaults, as the old API does not
return them. `classificators.find()`, `where()` and `export()` checked against ninja and v1. The SDK does not read the
species of a classificator on v1 and v2 (the API does not return them), so an import cannot be checked against them
there (#85).

#### 16. Reject unknown species when saving a classificator

**Labels:** bug, media_classification  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Solved** (checked on 1 and 2 Dec 2026)

**Solved.** A classificator can only be saved in the admin (the API does not create or edit classificators: #7 is
dropped), and the admin no longer uses the v1 form that parsed a comma-separated list of pks: `ClassificatorAdmin` uses
the model form, with `species` and `tracked_species` as autocomplete fields. Those are `ModelMultipleChoiceField`s,
which check every pk against the database and reject the form if one does not exist; nothing is saved.

**Example (ninja, 27 Nov build, repeated on 2 Dec: the admin's own form, validated in `manage.py shell` without saving).**

```text
ClassificatorAdmin form for classificator 1, species=[1130, 999999], tracked_species=[999998]
→ is_valid() False
  species         -> Select a valid choice. 999999 is not one of the available choices.
  tracked_species -> Select a valid choice. 999998 is not one of the available choices.

species=[999999] only → the same error; the classificator keeps its 9 species.
```

**Proposal.** Keep it.

**In the SDK.** None. The SDK does not create classificators in any version (`classificators.create()` was removed on 2 Dec 2026),
so there is nothing to check on the client. On 2 Dec the classificator route also answers `405` to `POST`, `PATCH`, `PUT`
and `DELETE`.

#### 17. ~~Approve or reject a pending research project through the API~~ (dropped)

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** ~~**Open**~~ **Dropped**  
**Decision (1 Dec 2026, rechecked 2 Dec):** dropped on the new API, as a consequence of #1 and #2: the API will not create or update research projects, so no pending project is created through it, and the projects created in the admin are approved there too. The entry is kept for the record.  

**Problem (new API).** No route to approve or reject a research project (`POST .../approve/` is a `404`); it is done in
the admin.

**Example (ninja, 27 Nov build; on 2 Dec the route is a `404 application/problem+json`).**

```text
POST /api/v2/research/projects/1/approve/
→ 404 text/html  (HTML page: Page not found (404))
```

**Proposal.** `POST /api/v2/research/projects/<pk>/approve/` and `.../reject/` for administrators, or a writable
`status` in the `PATCH` of #2.

**In the SDK.** None, and none planned: *decision (2 Dec 2026): the SDK does not approve or reject research projects, in any Trapper
version, as it does not create or update them (#1, #2).* The SDK has no such method. On 2 Dec, `POST` and `PATCH` on
`/api/v2/research-projects/1/approve/` answer `404`, and on `/api/v2/research-projects/1/` `405`.

#### 18. Filter research projects by name, status and keyword, and reject unknown filters

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (it could do it fully)  
**On the new API:** **Partly** (checked on 1 and 2 Dec 2026)

**Problem (new API, 27 Nov build).** The list documented and applied `acronym`, `keywords`, `search`, `owner` and `pk`,
and a malformed value was a `400`; but `name` and `status` were not filters and were **ignored silently** (`?name=zzz`
returned every project), and `keywords` took a tag pk that no route lists.

**Now (1 and 2 Dec 2026).** Most of it is fixed (repeated on 2 Dec, same answers):

| Request | Answer | |
|---|---|---|
| `?name=zzz` | `200`, count 0 | works: exact and case-sensitive (before: every project) |
| `?status=true` / `?status=false` | `200`, count 1 / 0 | works; projects not yet reviewed match neither |
| `?status=zzz` | `400` "Must be a valid boolean." | |
| `?foo=bar` | `400` "Unknown parameter." | (#26) |
| `?pk=abc` | `400`, `field: pk.0` | before: ignored |
| `?keyword=mammals` | `200`, count 1 | new filter by keyword name: exact, case-sensitive, repeatable |
| `?keywords=mammals` | `400`, `field: keywords.0` "A valid integer is required." | the old filter takes a keyword pk |
| `?owner=sdktest` | `400` "Must be a valid boolean." | `owner` is still a boolean |
| `?owner=1` | `200`, count 2 (1 on 2 Dec, with one project) | read as `true` |

All the errors are in the format of #5 (the position of a bad `keywords` value is now `field: keywords.0`).

**What is still open.**

- **`owner` does not filter by owner.** It is a boolean: "`true`: only the projects the caller owns or holds a role
  in", which does not narrow a superuser's listing. (On 2 Dec, `luis`, a collaborator, got the one project with `owner=true`
  and with `owner=false` alike.) So `?owner=1` is read as `true` and returns every project, where
  anyone would expect, with the rule of #14, the projects of the user with pk 1.
- **`keywords` (by keyword pk) is redundant.** No route lists the keywords, so nobody can know a pk, and `keyword`
  (by name) does the job.

**Image of 3 Dec 2026.** The boolean `owner` is now **`is_mine`** (`true`: the projects the caller owns or holds a role in), as the proposal asked, so the name `owner` is free for the filter by owner; the list has no filter by owner pk (`owners`) yet. `keyword` is `keyword_names` (by name) and `keywords` (by pk) is still there.

**Proposal.**

- Remove the `keywords` filter; keep `keyword`.
- Make `owner` filter by owner, taking the user's pk (`?owner=1`, as #14 returns it), and rename today's boolean to
  `mine` (`?mine=true`: the projects the caller owns or holds a role in).

**In the SDK.** Works on the new API since 2 Dec 2026: `where(name=..., status=..., keyword=..., acronym=..., search=...)`
return the rows (checked against ninja), and an unknown parameter raises `BadRequestError` with `code="validation_error"` and
the item `foo: Unknown parameter.` in `errors`. On v1 and v2 `where()` now warns (`UnknownFilterWarning`) about a filter the
server ignores, `name`, `status` and `keyword` among them, as every project comes back; the SDK did not warn before.
`search=` and a comparison of the name in the client remain the way to look a project up by name there.

#### 19. Expose the valid values of the research project choice fields

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 1 and 2 Dec 2026)

*(Reworded on 1 Dec 2026: the v1 proposal hung on the create endpoint of #1, which is dropped on the new API. The
valid values are still needed to read (#3), to grant roles (#6) and to filter (#18).)*

**Problem (new API, 27 Nov build).** The API did not say which values a field with a fixed set of choices can take, its
**valid domain**, so clients copied the lists from Trapper's source and fell behind when a value was added. The whole
OpenAPI schema had **one** enum, the `status` of a team invitation; none of Trapper's own choice fields was declared as
one.

**Now (1 and 2 Dec 2026).** The OpenAPI schema of 2 Dec is identical to the one of 1 Dec. It has **22 enums**. The choice fields of the research project are declared and
documented, and each is returned with its stored code and a `<field>_label` (#3):

| Field | In the schema today |
|---|---|
| `sampling_design` | enum `ResearchProjectSamplingDesign` (1–6), with the meaning of each value in the description |
| `sensor_method` | enum `ResearchProjectSensorMethod` (1–3) |
| `animal_types` | enum `ResearchProjectAnimalTypes` (1–3) |
| `bait_use` | enum `BaitUse` (1–6) |
| roles in `project_roles` | enum `ResearchProjectRoleType` (1–3), plus `roles_labels` |
| `status` | `boolean` or `null`, the meaning in the description, plus `status_label` |

The other apps have their enums too: `CollectionStatus`, `ResourceStatus`, `ResourceType`, `DeploymentStatus`,
`ClassificationType`, `ObservationType`, `ObservationLevel`, `SpeciesSex`, `SpeciesAge`, `SpeciesBehaviour`,
`DeploymentCaptureMethod`, `DeploymentFeatureType`, `DeploymentViewQuality`, `CustomAttributeFieldType`,
`CustomAttributeTarget`, `ClassificationProjectStatus` and `ClassificationProjectRoleLevel`.

**What is still open.**

1. **The enums are not closed.** Every choice field is `anyOf: [<enum>, integer]`, so the schema accepts any integer.
   It tolerates a value added later, but a client generator treats the field as open and does not validate it. Decide
   whether the schema should be the closed enum (a new value then comes with a new release of the schema) or stay open
   and say so in the description.
2. **`status` is not an enum.** It is `boolean | null` with three states (approved, rejected, not yet decided); only
   the description and `status_label` say what each means.
3. **`DeploymentFeatureType` has inconsistent values.** Its enum mixes `road paved`, `trail hiking` and `nest site` (a
   space) with `road_dirt` (an underscore). The mix comes from the model: the `choices` of `Deployment.feature_type` in
   Trapper's code are the same (checked on 2 Dec). The test data does not tell more, every deployment has `none`. The
   values should follow one convention before clients start depending on them.

**Proposal.** Keep declaring every field with a fixed set of choices as an enumeration in its Pydantic schema (`Literal[...]`
or an `Enum`): Django Ninja publishes the valid domain as `enum` in the OpenAPI schema, with no extra endpoint. On top
of it, close the enums (point 1), give `status` a named three-state type or document it as such in the schema (point
2) and fix the values of `DeploymentFeatureType` (point 3). This entry covers only the **fixed** domains, the ones
defined in Trapper's code, which change only with a new release. The domains that depend on the data (the species of a
classificator, the keywords, the custom attributes) cannot go in the schema; they are in the entry of each (#15, #18).

**In the SDK.** The values are copied into `trapper_client.enums`. With the enums in the schema, the SDK can check them
against `/api/v2/openapi.json` instead of trusting its copy. *(SDK issue #134.)*


#### 20. Return the primary keys of the owner and the members of a research project

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 3 Dec 2026)

*(On the new API this entry is about `project_roles`, of research projects and of classification projects alike; the `owner` is covered by #14.)*

**Problem (new API, 27 Nov build).** Each member of `project_roles` came with no primary key at all: `user` was the member's **display name** and `username` the username, `roles` a **list of labels** (`["Expert"]`), and `profile` always `null`.

**Now (image of 3 Dec 2026).** A member is **one object per role assignment**, as the entry proposed (`5221c92e`), in research projects and in classification projects:

```text
GET /api/v2/research-projects/1/
→ "project_roles": [{"id": 4, "user": 4, "user_name": "ana", "role": 2, "role_label": "Expert"}, ...]

GET /api/v2/classification-projects/1/
→ "project_roles": [{"id": 2, "user": 4, "user_name": "ana", "is_superuser": false, "role": 2, "role_label": "Expert", "is_error_proof": false},
                    {"id": 1, "user": 1, "user_name": "sdktest", "is_superuser": true, "role": 1, "role_label": "Admin", "is_error_proof": false}]
```

- `id` is the pk of the role assignment and `user` the pk of the user (`user_name`: its display name, #14); `username` and `profile` are gone.
- `role` is **one** stored value (`1` admin, `2` expert, `3` collaborator; classification projects also `5`, citizen science) with `role_label` (the text in the request's language): a user has one role per project, so there is no list.
- `is_error_proof` (classification projects) is returned: the user's classifications are approved at once. "Error proof" is not a role.
- The schema declares them (`ResearchProjectRole`, `ClassificationProjectRole`) with the enums of #19.

**Proposal.** Nothing more on this issue (a separate `user_username` was not asked for; it would be needed only by the role routes of #6).

**In the SDK.** Members read on the new API since 3 Dec 2026: `user` (the pk), `user_name`, `role`, `role_label`, `is_error_proof` and `is_superuser` are typed, and `roles` and `roles_labels` are filled from `role` and `role_label`, so that code written for v1 and v2 keeps working. On v1 and v2 the members stay the names
and labels of the old API.

#### 21. Use one URL convention, and answer API paths with JSON

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 2 Dec 2026, image of 1 Dec, twice)

**Problem (new API, 27 Nov build).** One prefix and one convention: every path is under `/api/v2/` and ends with a slash;
without it the answer was a `301` to the slashed URL, which works for a `GET` but loses the body of a `POST`. A missing
object answered JSON, but a path that does not exist (`/api/v2/zzz/`), a pk that is not a number and the `405`s answered
the **HTML** 404 and 405 pages of the admin.

**Now (1 Dec 2026 image).** The convention is one: the 94 paths of the OpenAPI schema are all under `/api/v2/` and all
end with a slash. And the wrong requests are answered in JSON, in the format of #5:

| Request | Answer |
|---|---|
| `GET /api/v2/zzz/` | `404 application/problem+json`, `code: not_found` |
| `GET /api/v2/locations/abc/` | `404 application/problem+json` |
| `GET /api/v2/` | `404 application/problem+json` (there is still no root of the API) |
| `POST /api/v2/locations/`, `DELETE /api/v2/collections/1/` | `405 application/problem+json`, `code: method_not_allowed` |

**What is still open: the path without the final slash.** It is still redirected, and the redirect is not JSON:

| Request | Answer |
|---|---|
| `GET /api/v2/locations` | `308` → `/api/v2/locations/`, `text/html`, empty body |
| `GET /api/v2/locations?page=1` | `308` → `/api/v2/locations/?page=1` |
| `POST /api/v2/classifications/import` | `308` → `.../import/` |
| `GET /api/v2` | `301` → `/api/v2/`, `text/html` |

The `308` (it was a `301` on the 27 Nov build) keeps the method and the body, so a `POST` is no longer turned into a
`GET`. But it is still a redirect that a client has to follow, it answers the same before checking the credentials, and
it makes two spellings of every path work.

**Decision (2 Dec 2026).** **No redirect:** a path without the final slash is not accepted.

**Proposal.**

1. Answer a path under `/api/v2/` that lacks the slash with a JSON `404` (format of #5, `code: not_found`), whose
   `detail` says what to write, for example `"Paths of this API end with a slash: /api/v2/locations/."`. In Django this
   means removing `APPEND_SLASH` for `/api/` (the redirect comes from `CommonMiddleware`), so the request reaches the
   same JSON handler as any other unknown path. The same for `/api/v2`.
2. Keep the JSON answers of the table above.
3. **Optional:** `GET /api/v2/` answers something useful, such as the version of the API and the link to its OpenAPI
   schema, instead of a `404` (see #80).

**In the SDK.** Not affected, and it will not be when the redirect goes: checked on 2 Dec 2026 against ninja, every request of
`find()`, the lists, the exports, the geojson, the collections of a project and the resources of a collection goes out with the
final slash (`/api/v2/locations/1/`) and is answered at once, with no redirect.

#### 22. Create, update and delete locations through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No `POST` on `/api/v2/locations/` and no `PATCH`/`PUT`/`DELETE` on `/api/v2/locations/<pk>/`
(`405`). Locations are created by the admin import (#8) and edited in the admin. Outside citizen science,
teams and accounts the only writes of `/api/v2/` are `collections/process/`, `classifications/import/` and
`open-notebook/`; an unknown method answers `405` (a JSON problem since the 1 Dec image).

**Example (ninja, 2 Dec 2026; on the 27 Nov build the `405` was an HTML page).**

```text
POST /api/v2/locations/
→ 405 application/problem+json  {"status": 405, "code": "method_not_allowed", ...}

PATCH /api/v2/locations/6/      (and PUT, DELETE)
→ 405 application/problem+json

OPTIONS /api/v2/locations/
→ Allow: GET, HEAD
```

**Proposal.** `POST /api/v2/locations/` and `PATCH`/`PUT`/`DELETE /api/v2/locations/<pk>/`, with token authentication
and the owner/manager permissions; validate the timezone (#11). *(Wanted on the new API: decided on 1 Dec 2026, see the
table of #12.)*

**To discuss: may `timezone` and `ignore_DST` be changed after the location is created?** Not decided. Changing them is
not like changing any other field of a location, because other data depends on them (checked in the source on 1 Dec
2026, `common/utils/datetime_tools.py` and `common/admin_camera_time.py`):

- A camera records clock time, with no timezone. When a resource's `date_recorded` or a deployment's start and end are
  saved, that clock time is turned into **UTC** with the location's `timezone` and `ignore_DST`
  (`localize_clock_time()`), and stored in UTC.
- To show or export them as the camera's clock time, the same two fields are applied the other way
  (`to_clock_time()`).
- Today the admin lets them be changed, and changes only the field: `LocationAdmin.save_model()` saves it and nothing
  recomputes the stored times (still so on the 1 Dec image: it only sets the owner of a new location). So every time of the location's deployments and media is then shown and exported as a
  **different clock time**, no longer the camera's, and nothing records that it happened.
- The admin already does the opposite in a similar case: when a deployment is moved to another location,
  `CameraTimeFormMixin` turns its dates into UTC again with the new location's timezone, keeping the camera's clock
  time.

The options for the API:

1. **Not allowed:** both fields are set when the location is created, and a `PATCH`/`PUT` that changes them answers
   `400` in the format of #5, naming the field. Simple and safe, but a location created with the wrong timezone can
   only be corrected in the admin (or deleted and created again, with its deployments).
2. **Allowed, recomputing the times:** the change keeps the camera's clock time and, in the same transaction, turns
   into UTC again everything stored from it: the `date_recorded` of every resource of the location's deployments and
   the start and end of the deployments, and whatever is derived from those times (sequences, cached counts, data
   packages already built). It may touch many rows, so it may have to be an asynchronous task (#9), and it should be
   an explicit operation (for example `POST /api/v2/locations/<pk>/change-timezone/`) rather than a side effect of a
   `PATCH`.
3. **Allowed only while nothing depends on them:** the change is accepted while the location has no deployments (or
   none with media), and answers `409` afterwards.

Whichever is chosen, the admin should do the same, so that the API and the admin do not leave different data.

**In the SDK.** `locations.import_locations()` creates locations from a CSV, one row or many (it works on ninja through the admin,
see #11). There is no way to correct or delete one, and none can be added until the API has the routes.

#### 23. Return every field of a location, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Solved** (checked on 2 Dec 2026, image of 1 Dec, twice)

**Problem (new API, 27 Nov build).** The JSON row did not carry every field of the model (`ignore_DST`,
`coordinate_uncertainty`, `managers` and `research_projects_member` were missing), gave the owner as a display name and
the research project as its acronym, and the export gave some of the same data in another form. Worse, the value the
row gave for the research project, its acronym, broke the server when used as the filter: `GET
/api/v2/locations/?research_project=SDKT` answered `500 text/html`.

**Now (1 Dec 2026 image).** `GET /api/v2/locations/<pk>/` and the list rows have 18 keys, every field of the model:

- `ignore_DST`, `coordinate_uncertainty`, `managers` and `research_projects_member` (lists of pks), and `longitude` and
  `latitude` as numbers next to `coordinates` (#24).
- The relations follow #14: `owner` is the pk and `owner_name` the display name; `research_project` is the pk and
  `research_project_acronym` the acronym.
- The web-page keys (`update_data`, `delete_data`) are gone.
- The filters `research_project`, `owners`, `managers` and `research_projects_member` are declared in the OpenAPI
  schema, take primary keys (repeated or comma-separated), and answer `400` for a value that is not one:
  `?research_project=SDKT` gives `field: research_project.0`, "A valid integer is required." And the pk is what the row
  returns now.
- The export (`/api/v2/locations/export/`) agrees with the row: `researchProject` is the pk and `ignoreDST` the same
  value.

```text
GET /api/v2/locations/6/
→ 200 application/json
{"pk": 6, "name": "Sierra Morena - Arroyo Hondo", "date_created": "2026-11-25T17:30:01.346124Z", "description": null,
 "location_id": "sm-02", "is_public": false, "coordinates": "-6.1995, 38.221", "longitude": -6.1995, "latitude": 38.221,
 "coordinate_uncertainty": 10, "owner": 1, "owner_name": "sdktest", "managers": [], "research_project": 1,
 "research_project_acronym": "SDKT", "research_projects_member": [], "timezone": "Europe/Madrid", "ignore_DST": false}

GET /api/v2/locations/?research_project=SDKT
→ 400 application/problem+json  {"field": "research_project.0", "location": "query", "message": "A valid integer is required."}
```

**Image of 3 Dec 2026.** The boolean `owner` of the filters is `is_mine`, and `owners` takes pks (the naming problem is solved); `ignore_DST` is `ignore_dst`, `date_created` is `created_at`, and the key of the row is `id`. `research_projects_member` is still a filter.

**Proposals left over.**

- **Remove the `research_projects_member` filter** (the field stays in the row).
- **Drop the `habitat` column from the export.** The model of a location has no such field, so the column is always
  empty; it is not needed by the import either.
- `owner` is a boolean in the filters of the list ("the rows the caller owns or manages"), next to `owners`, which
  takes pks: the same naming problem as in #18.

**In the SDK.** Reads the full row on the new API since 2 Dec 2026: `Location` has `owner` (pk) and `owner_name`,
`research_project` (pk) and `research_project_acronym`, `managers`, `research_projects_member`, `coordinate_uncertainty` and
`ignore_DST`. `locations.export()` still returns `ignore_dst`, `habitat` and `research_project_id` as before (checked against
ninja, whose export agrees with the row).

#### 24. Return the coordinates of a location as numbers

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 2 Dec 2026, image of 1 Dec, twice)

**Problem (new API, 27 Nov build).** `coordinates` was one string, longitude first (`"-6.1995, 38.221"`), each half
rounded to five decimals, so a client had to split it, convert each half and know the order. And the same point came in
**three shapes** (the source says so in `geomap/schemas.py`): the string in the list and the detail, two numeric columns
in the export, and GeoJSON in `deployments/geojson/`, so the JSON and the export could disagree on the same location.

**Now (1 Dec 2026 image).** The list and the detail have `longitude` and `latitude` as **numbers**, "WGS 84 degrees, as
stored" according to the OpenAPI schema, not rounded. The string `coordinates` stays next to them, rounded to five
decimals. Checked with the six locations of the test instance (four decimals at most): `longitude` and `latitude` of
the row are the same values as the columns of the export. Checked also, twice, with a temporary location of nine decimals
(`-6.123456789, 38.987654321`; the second time on a fresh instance, the same values):

| Where | Value |
|---|---|
| `coordinates` (list and detail) | `"-6.12346, 38.98765"`, rounded to five decimals |
| `longitude`, `latitude` (list and detail) | `-6.123456789`, `38.987654321`, **as stored** |
| export, columns `longitude`, `latitude` | `-6.12346`, `38.98765`, rounded to five decimals |

So the numbers of the row are exact, and the string and the export are rounded: the three agree up to five decimals
and differ beyond them. The OpenAPI schema documents it (the export says "five decimals", the row says "as stored").

**Still open: no rounding.** Neither the JSON nor the CSV should round the coordinates: both should give the value as it is
stored, so that the row, the string `coordinates` and the export are the same number. The rounding to five decimals
(about 1.1 m) loses information that nothing needs to lose, and it is the only reason why the three shapes of the same
point can differ. In the code it is `round(..., 5)` in two places: the `coordinates` string
(`geomap/schemas.py`) and the `longitude` and `latitude` of the export (`geomap/api.py`).

```text
GET /api/v2/locations/6/
→ 200 application/json
{"pk": 6, "location_id": "sm-02", "coordinates": "-6.1995, 38.221", "longitude": -6.1995, "latitude": 38.221, ...}
```

**Left over, minor.**

- `coordinates` is not marked as `deprecated` in the OpenAPI schema; it was proposed to keep it during the transition
  of #80 and mark it.
- There is no GeoJSON `geometry` in the row (optional in the proposal), and the GeoJSON route exists only for
  deployments (`/api/v2/deployments/geojson/`, `[lon, lat]`), not for locations.

**In the SDK.** `Location.longitude` and `latitude` (properties) now give the row's own number on the new API, which is as stored
(`-6.123456789`), and read them from `coordinates` (rounded to five decimals) on v1 and v2, or when the row's number does not
agree with the string. Before, they were always read from the string, so on the new API they lost the decimals the row has.
The GeoJSON endpoint of locations (`client.locations_geojson`) works on Trapper v1 only. `locations.export()` still gives the
export's rounded columns (the server's rounding, see above).

#### 25. Filter the list of locations by area

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 1 and 2 Dec 2026)

**Solved.** The list applies `in_bbox` as v2 did, and, new in the image of 1 Dec, `radius`; both are documented in the
schema. Checked again on 2 Dec 2026 with the six locations of the test instance:

| `in_bbox` | Answer |
|---|---|
| `-6.6,36.9,-6.3,37.2` (Doñana) | `200`, the 4 `don-*` locations |
| `-6.3,38.1,-6.1,38.3` (Sierra Morena) | `200`, the 2 `sm-*` locations |
| `0,0,1,1` | `200`, count 0 |
| `-7,36,-5` (three numbers), `abc`, five numbers, separated by spaces | `400 problem+json`, `code: bad_request`, "Invalid bbox string supplied for parameter in_bbox" |
| `-5,39,-7,36` (corners swapped: west > east, south > north) | `200`, count 6: the corners are put in order, silently |

| `radius` (`longitude,latitude,metres`, centre `-6.4,37.05`) | Answer |
|---|---|
| `20000` | `200`, the 4 `don-*` (12.7 km the farthest) |
| `100` | `200`, count 0 |
| `300000` | `200`, the 6 locations (`sm-01` is 128 km away) |
| `0`, `200,37,100`, `a,b,c`, only two numbers | `400`, `field: radius`, "Use lon,lat,metres: lon in -180..180, lat in -90..90, metres above 0." |
| `radius` with `in_bbox` | `200`, both apply (AND) |

The distances are measured on the spheroid; the schema says a point exactly at the distance is included.

**Left over, minor.**

- The swapped corners are accepted without a word (a box with west > east could also mean one that crosses the antimeridian,
  which this one does not).
- The `in_bbox` error has the format of #5 but an empty `errors` list: the detail names the parameter, the item does not
  (`field: in_bbox` would be like the other filters, and like `radius`).

**Proposal.** Keep both filters; give the `in_bbox` error an `errors` item with `field: in_bbox`.

**In the SDK.** `client.locations.in_area(bbox=..., center=..., radius=...)` filters on the client, in every version, so its
result does not depend on the server: on v2 and the new API it also sends the box as `in_bbox`, and on the new API the
circle as `radius` (1 % larger, so that the client's own distance decides at the edge), to read fewer pages. Checked against
ninja: box, circle (9 km: 3 locations; 300 km: all six) and both together. The SDK warns when a filter the list does not
apply is passed (see entry 26). `client.locations_geojson.get(in_bbox=..., radius=...)` still works on Trapper v1 only.

#### 26. Reject the filters and the ordering the list does not apply

**Labels:** enhancement, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026, image of 1 Dec, twice)

**Problem (new API, 27 Nov build).** A bad `sort_by` was a `400`, but a parameter the list does not know was **ignored
silently** (`?foo=bar` returned every row on all 13 paged lists). Several lists read filters by hand that were not in
the OpenAPI schema, and a malformed value had three behaviours: a `400`, all the rows (a date or a flag that does not
parse was ignored) or none (a time that does not parse matched nothing).

**Now (1 Dec 2026 image).** Checked on every paged list of `/api/v2/` (repeated on 2 Dec with the 15 paged routes of the schema: users, species, research projects, resources,
collections, locations, deployments, classifications, user and AI classifications, classificators, classification
projects, sequences and teams):

- `?foo=bar` is a `400` on all of them (`"message": "Unknown parameter."`), and `?sort_by=bogus` too (`"Unknown
  ordering field."`; `teams` has no ordering, so it says "Unknown parameter."). `cs/inbox` answers `403` to the test
  user and was not checked.
- Every filter the lists read by hand is **declared in the OpenAPI schema** now: `research_project`, `owners`,
  `managers` and `research_projects_member` of the locations; `location`, `tags`, `sdate_*` and `edate_*` of the
  deployments; `project`, `deployment`, `collection`, `locations_map`, `rdate_*`, `rtime_*`, `ftype` and
  `avg_confidence_*` of the classifications; `owners` of the classificators.
- A malformed value is always a `400`, in the format of #5:

| Request | Answer |
|---|---|
| `?sdate_from=notadate` (deployments), `?rdate_from=notadate` (classifications) | `400` "Date has wrong format. Use YYYY-MM-DD." (before: ignored) |
| `?rtime_from=zz` | `400` "Time has wrong format. Use HH:MM." (before: matched nothing) |
| `?is_approved=maybe`, `?is_blank=maybe` | `400` "Must be a valid boolean." (before: ignored) |
| `?ftype=zzz` | `400` "Input should be 'V', 'I' or 'A'" |
| `?project=abc`, `?avg_confidence_min=abc`, `?owners=abc` | `400` "A valid integer/number is required." |
| `?sdate_from=2024-01-01`, `?rtime_from=10:00` | `200` |

- The filters on the custom attributes of a classificator: an attribute that the classificator does not have
  (`?project=1&nonexistent_attr=1`) is a `400` "Unknown parameter." The malformed value of an attribute that exists was
  not checked: the test dataset has no custom attributes.

**In the SDK.** On the new API the server rejects an unknown filter with a `400`, so the SDK shows that error: `BadRequestError` with
`code="validation_error"` and the item `foo: Unknown parameter.` in `errors` (since 2 Dec 2026). Where it knows the filters of
the new API (research projects, their collections and classification projects) `UnknownFilterWarning` also names them before the
request, saying that the server "answers 400"; on v1 and v2 it says that the server "ignores" them.

#### 27. Create, update and delete deployments through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No `POST` on `/api/v2/deployments/` and no `PATCH`/`PUT`/`DELETE` on `/api/v2/deployments/<pk>/`
(`405`). The only deployment writes are those of citizen-science projects (`PATCH`/`DELETE
/api/v2/cs/projects/<slug>/deployments/<pk>/`), which need a CS project slug. Outside citizen science, teams and accounts the
only writes of `/api/v2/` are `collections/process/`, `classifications/import/` and `open-notebook/`; an unknown method
answers `405` (a JSON problem since the 1 Dec image).

**Example (ninja, 2 Dec 2026; on the 27 Nov build the `405` was an HTML page).**

```text
POST /api/v2/deployments/        → 405 application/problem+json
PUT|PATCH|DELETE /api/v2/deployments/1/  → 405 application/problem+json
OPTIONS /api/v2/deployments/1/   → Allow: GET, HEAD
```

**Proposal.** `POST /api/v2/deployments/` and `PATCH`/`PUT`/`DELETE /api/v2/deployments/<pk>/` for every project, with
the permissions of the admin; apply an explicit `0`. *(Wanted on the new API: decided on 1 Dec 2026, see the table of
#12.)*

**Start from the citizen-science routes, which already do most of it** (checked in the source on 1 Dec 2026,
`geomap/api_cs.py` and `geomap/services.py`), and extend them to every project instead of designing new ones:

| CS route (`/api/v2/cs/projects/<slug>/deployments/<pk>/`) | What it does |
|---|---|
| `PATCH` | Changes the fields sent (`deployment_code`, dates, camera, bait, habitat, comments, ...), and can **move** the deployment to another location (`location_id`) or edit its own (`location`). Checks the permissions (superuser, owner, manager, admin of a classification project of the research project), and refuses a clock time that does not exist at the camera (spring forward). |
| `DELETE` | Deletes the deployment **with its resources**, then every collection they leave empty (with its links to classification and research projects), and the location when no other deployment uses it. Refused while one of its classifications is approved. |
| `PUT .../timestamps/` (it was `update_timestamps/` on the 27 Nov build) | Adds `time_offset` seconds to the recording time of every resource of the deployment (or of one media type); a background task then re-dates their classifications and rebuilds the sequences. |

`timestamps` is also the kind of explicit operation that recomputes stored times which #22 (option 2) talks
about: there is a precedent.

**To discuss:**

1. **Moving a deployment to another location.** The CS `PATCH` turns into UTC again only the dates **that are sent**
   (`localize_deployment_dates()`), with the new location's timezone. A deployment moved to a location with another
   timezone, without its dates in the request, keeps its stored start and end, and its resources keep their
   `date_recorded`: their clock time at the camera changes silently (the admin re-dates the deployment's own dates when
   it is moved, but not its resources'). Decide whether a move between different timezones is allowed and, if it is,
   what is recomputed (as in #22).
2. **What a `DELETE` deletes.** The CS one deletes in cascade the resources, the collections left empty and the
   location. For other projects it may be better to be more conservative: for example a `409` while the deployment has
   resources in collections of classification projects, as in #42 and #6bis.
3. **Creating.** CS has no `POST` of a single deployment: they are made by the upload (`create-upload/`). Other
   projects need a `POST /api/v2/deployments/`.

**In the SDK.** `deployments.import_deployments(update=True)` with the CSV that `deployments.export(raw=True)` gives (it keeps `_id`),
and `deployments.wait_for_update()` to know when the new values are there. Checked against ninja on 2 Dec 2026: the round
trip works (export, import with `update=True`, nothing changes). For that the SDK now asks the new API for `format=trapper`,
because its default export (`camtrapdp`) leaves out `_id`, `timezone` and `ignoreDST`, which the import needs, and the
deployments without a start or end date. There is no way to create or delete a single deployment, and a `0` cannot be
written.

#### 28. Return every field of a deployment, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Solved** (checked on 2 Dec 2026, image of 1 Dec, twice)

**Problem (new API, 27 Nov build).** A deployment had three shapes, each with its own subset of the about 30 fields of
the model: a JSON of 16 keys (with the web-page keys), a CSV of 27 columns and a citizen-science JSON of 35 keys. The
fields `view_quality`, `capture_method`, `status` and `managers` were in none of them, the relations followed a mixed
rule (`location` a pk, `research_project` an acronym, `owner` a name), and the timestamp flag had three names.

**Now (1 Dec 2026 image).** `GET /api/v2/deployments/<pk>/` and the list rows have **42 keys** (39 when it was first counted: the `*_label` of `capture_method`, `feature_type` and `view_quality` are there too), every field of the model:

- The fields that were missing: `date_created`, `comments`, `setup_by`, `camera_id`, `camera_model`, `camera_interval`,
  `camera_height`, `camera_depth`, `camera_tilt`, `camera_heading`, `session`, `array`, `habitat`,
  `detection_distance`, `is_incomplete` and `managers`, plus `timezone` and `ignore_DST` of the location.
- The fields with a fixed set of choices as value and `<field>_label`: `status` (`2`, `"Private"`), `capture_method`,
  `bait_type` (`1`, `"none"`), `feature_type` and `view_quality` (`"Good"`), with their enums in the schema (#19).
- The relations follow #14: `owner` and `research_project` are pks, with `owner_name` and `research_project_acronym`
  next to them; `location` is the pk with `location_id`.
- The web-page keys are gone, and `start_date` and `end_date` are in the location's time zone (`+01:00`, `+02:00`), the
  same as in the export (#30).

```text
GET /api/v2/deployments/1/
→ 200 application/json
{"pk": 1, "deployment_code": "don01-2024a", "deployment_id": "don01-2024a-don-01", "location": 1, "location_id": "don-01",
 "start_date": "2024-03-01T10:00:00+01:00", "end_date": "2024-04-15T09:30:00+02:00", "timezone": "Europe/Madrid",
 "ignore_DST": false, "owner": 1, "owner_name": "sdktest", "managers": [], "research_project": 1,
 "research_project_acronym": "SDKT", "status": 2, "status_label": "Private", "capture_method": 1, "bait_type": 1,
 "bait_type_label": "none", "view_quality": "Good", "feature_type": "none", ...}
```

**Left over.**

- **The export is not built from the same representation.** It has two formats: `format=camtrapdp` (the default: the
  Camtrap DP columns, 24, without the deployments that have no start or end date) and `format=trapper`, which adds
  `_id`, `timezone` and `ignoreDST` (27 columns). Neither has the owner, the research project, `status`, `view_quality`,
  `capture_method`, `managers`, `is_incomplete`, `session` or `array`, and `baitUse` is a boolean (`false`) where
  `bait_type` is `1` (`none`), so the bait type is lost (#29).
- **The timestamp flag still has two names, with opposite values:** `correct_tstamp: true` in the JSON is
  `timestampIssues: false` in the CSV (the Camtrap DP name).
- **The citizen-science shape was not checked again:** its route is now `/cs/projects/<slug>/deployments/` and it answers
  `403` until the account accepts the GDPR terms (the consent gate of every citizen-science route); it would have to be
  compared with the normal JSON (35 keys before).

**In the SDK.** `Deployment` reads the full row on the new API since 2 Dec 2026: `timezone`, `ignore_DST`, `status` and
`status_label`, `is_incomplete`, `comments`, `session`, `array`, `habitat` and `setup_by` are typed, and the rest (camera
fields, `*_label`, `managers`) stay available as extra attributes. The guide gives the join by `pk` between the shapes.

#### 29. Give `session`, `array` and the bait type their own columns in the deployment export

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (decided on 2 Dec 2026; the export is left as it is, see below)

**Problem (new API).** The export is the Camtrap DP `deployments` table, which has no `session`, `array` or bait type
columns, so they are still packed into other columns: `session` and `array` into `deploymentGroups`
(`session:S1 | array:A2`), and the bait type **appended to the tags** in `deploymentTags` (`baitType:scent`), with
`baitUse` as a boolean. The import parses `deploymentGroups` back into `session` and `array`, but does **not** take the
bait type out of `deploymentTags`: it reads the whole column as tags (`DeploymentImporter`, `geomap/tasks.py`). So what
Trapper exports cannot be imported again without losing the bait type, and the bait becomes a tag.

**Example (ninja, 27 Nov build).** Deployment 1 given `session=S1`, `array=A2` and bait `scent`, exported through the
API, and the same CSV imported with Trapper's own `DeploymentImporter` inside a transaction that was rolled back (the
deployment was then restored):

```text
GET /api/v2/deployments/export/?pk=1
→ 200 text/csv
...,timestampIssues,baitUse,featureType,habitat,deploymentGroups,deploymentTags,deploymentComments,_id,timezone,ignoreDST
...,false,true,"","",session:S1 | array:A2,baitType:scent,"",1,Europe/Madrid,false

DeploymentImporter(update=True), the same file
→ session 'S1', array 'A2' (recovered); bait type still scent, only because an update does not touch it;
  tags ['baitType:scent'] (a new tag)

DeploymentImporter(update=False), the same file as a new deployment
→ session 'S1', array 'A2' (recovered); bait type none (lost); tags ['baitType:scent']
```

(`timestampIssues`, which the export writes as the opposite of `correct_tstamp`, is turned back correctly by the
import.)

**Decision (2 Dec 2026).** Marked solved: the deployment JSON of #28 returns `session`, `array` and the bait type
(`bait_type: 1`, `bait_type_label: "none"`) as fields of their own, so a client no longer needs the export to read them.
Checked again on the 1 Dec image, and once more on 2 Dec (same answers), with `session=S1`, `array=A1` and bait `food` set on deployment 1 (restored afterwards):

```text
GET /api/v2/deployments/1/
→ {"session": "S1", "array": "A1", "bait_type": 3, "bait_type_label": "food", ...}

GET /api/v2/deployments/export/?pk=1&format=trapper&file_type=csv
→ ...,baitUse,featureType,habitat,deploymentGroups,deploymentTags,deploymentComments,_id,timezone,ignoreDST
  ...,true,"","",session:S1 | array:A1,baitType:food,"",1,Europe/Madrid,false
```

What is **not** changed, and stays as a known limit of the export: `session` and `array` are still packed into
`deploymentGroups` and the bait type into `deploymentTags`, and the importer (`DeploymentImporter`, `geomap/tasks.py`)
still does not take `baitType:<value>` out of the tags, so a deployment exported and imported again loses its bait type
and gets a `baitType:food` tag.

**Proposal.**

- Make the round trip work: either the import recognises a `baitType:<value>` tag in `deploymentTags`, sets the bait
  type from it and does not store it as a tag; or, cleaner, the bait type goes in a column of its own, a Trapper
  extension like `_id`, `timezone` and `ignoreDST` already are (none of them is Camtrap DP). The same columns would do
  for `session` and `array`, which is what this entry asked for.
- Say in the docs how `session`, `array` and the bait type are written into `deploymentGroups` and `deploymentTags`,
  as long as they are.

**In the SDK.** `deployments.find()` and `where()` give `session`, `array`, `bait_type` and `bait_type_label` on the new API (the
row of #28). `DeploymentExport` splits the packed columns: `session`, `array`, `tags` and `bait_type` (checked against ninja on
2 Dec 2026: `S1`, `A1`, `food`, and the tags without the bait). Re-importing an export with `deployments.import_deployments()`
still hits the bait-type problem above, which only Trapper can fix.

#### 30. Write the dates of a deployment in one format

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The JSON wrote `2024-03-01T10:00:00+01:00` and the export `2024-03-01T10:00:00+0100`
(no colon), and the GeoJSON feed, which is JSON too, also `+0100`, which is not RFC 3339 and which JavaScript's `Date` and
other strict parsers reject. `date_created` is in UTC with `Z`. Only the citizen-science JSON gave the location's `timezone`.

**Now (1 and 2 Dec 2026).** Every place that gives the dates of deployment 1 writes the same, with the colon:

| Endpoint | `start` / `end` |
|---|---|
| `GET /api/v2/deployments/1/` and the list (JSON) | `2024-03-01T10:00:00+01:00` / `2024-04-15T09:30:00+02:00` |
| `GET /api/v2/deployments/export/` (CSV, both formats) | `2024-03-01T10:00:00+01:00` / `2024-04-15T09:30:00+02:00` |
| `GET /api/v2/deployments/geojson/` | `2024-03-01T10:00:00+01:00` / `2024-04-15T09:30:00+02:00` |

The camera times (a deployment's dates, a resource's `date_recorded`: `2024-03-10T20:49:43+01:00`) carry the offset of the
camera location, and the system times (`date_created`, `date_uploaded`: `2026-12-02T21:31:04.431076Z`) are UTC with `Z`. The
schema says so: "Start of the deployment: the clock time at the camera, ISO 8601 with the offset of the location's time
zone" and "When the deployment was created, ISO 8601". The deployment JSON has the location's `timezone` (`Europe/Madrid`) next to
the dates, so the offset can be told from the name. The citizen-science route was not compared (it answers `403` until the
account accepts the GDPR terms).

**Proposal.** Nothing more on this issue.

**In the SDK.** The dates of `Deployment` and `DeploymentExport` are read as timezone-aware `datetime` (checked against ninja on 2 Dec
2026 with the export, which now has the colon, and with the JSON).

#### 31. Answer an empty export with an empty CSV, not a `400`

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** An export with no rows answered `400 {"non_field_errors": ["Empty queryset or you have
no permission to access the requested objects."]}` while the list with the same filter answered `count 0`, and the message
joined two different cases, "empty" and "no permission".

**Now (2 Dec 2026).** An export with no rows is a `200` with the header row only, as the proposal asked, on both exports:

| Request | Answer |
|---|---|
| `GET /api/v2/deployments/export/?pk=99999` (and `format=trapper`) | `200 text/csv`, the header row only |
| `GET /api/v2/deployments/export/?deployment_code=nothing` | `200 text/csv`, the header row only |
| `GET /api/v2/locations/export/?pk=99999` | `200 text/csv`, `locationID,longitude,latitude,timezone,ignoreDST,habitat,comments,_id,researchProject` |
| `GET /api/v2/locations/export/?pk=99999` (default `file_type`) | `200 application/gzip`, the same header row |
| `GET /api/v2/locations/export/?pk=1` | `200 text/csv`, the header and one row |
| `GET /api/v2/locations/export/?pk=1` as `plainuser`, who sees nothing | `200`, the header row only: no `403`, so the export does not say that the object exists |

The export and the list agree on the same filter: what the user may not see is not in either of them.

**Proposal.** Nothing more on this issue. The export of resources (#40) should follow the same policy when it is added.

**In the SDK.** `locations.export()` and `deployments.export()` give an empty list for an export with no rows (checked against
ninja on 2 Dec 2026), and with `raw=True` they write the header row only. On v1 and v2 the `400` is still there: the SDK
turns it into an empty result, and `deployments.wait_for_update()` counts it as "not there yet".

#### 32. Filter the list of deployments by collection

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The deployment list documented no collection filter and **ignored** `?collection=2` (7 of 7).
A deployment is linked to a collection only through its resources (`resource.deployment`, and a resource belongs to
collections), so a client could not get "the deployments of this collection" from the deployments API.

**Now (1 Dec 2026 image).** The list and the export have a **`collections`** filter (plural), documented in the schema:
"Primary keys of collections, the `pk` of `GET /api/v2/collections/`: the deployments with a resource in any of them.
Repeated or comma-separated". It answers `400` for a value that is not a pk and an empty list for one that does not exist
(#26):

| Request | Answer |
|---|---|
| `GET /api/v2/deployments/?collections=1` (Doñana) | `200`, deployments 1 to 5 |
| `GET /api/v2/deployments/?collections=2` (Sierra Morena) | `200`, deployments 6 and 7 (the resources of the collection are in those two) |
| `?collections=1&collections=2`, `?collections=1,2` | `200`, the seven |
| `?collections=99999` | `200`, count 0 |
| `?collections=abc` | `400`, `field: collections.0`, "A valid integer is required." |
| `GET /api/v2/deployments/export/?collections=2` | `200`, `_id` 6 and 7 (`?collections=99999`: the header only; `abc`: `400`) |
| `?collection=2` (singular) | `400`, `field: collection`, "Unknown parameter." (before: ignored) |

**What is still open.**

- **The GeoJSON feed has no `collections` filter** (`GET /api/v2/deployments/geojson/?collections=2` is a `400` "Unknown
  parameter."), so the list, the export and the feed do not give the same deployments for the same collection. The feed has
  its own filters (`classification_project`, `observation_type`, `species`).
- **The name is `collections`, not `collection`**, as the proposal wrote it: it is the name the resources and the
  locations use for the same relation (`resources/?collections=`), so it is consistent, and `?collection=` is rejected
  instead of ignored. Only worth saying in the docs.

**Proposal.** Give the GeoJSON feed the same `collections` filter as the list and the export.

**In the SDK.** `deployments.by_collection()`, `by_collection_with_counts()` and `export_by_collection()` use the `collections`
filter of the new API since 2 Dec 2026: only the deployments with a resource in the collection are asked for their count
(checked against ninja: deployments 6 and 7 with 3 and 5 resources, and the export of both). On v1 and v2 they ask the
resources API, one request per candidate deployment, as before (checked on v1).

#### 33. Filter the list of deployments by area in every version

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 1 and 2 Dec 2026)

**Solved.** `in_bbox` is applied to the deployment list and to the export, and, new in the image of 1 Dec, `radius` too
(`longitude,latitude,metres`, as on the locations of #25). Checked on 2 Dec 2026 with the seven deployments of the test
instance:

| Request | List | Export (`format=trapper`, `_id`) |
|---|---|---|
| `in_bbox=-7,36,-5,37.2` | 5 deployments (1 to 5) | |
| `in_bbox=-6.6,36.9,-6.3,37.2` (Doñana) | 1 to 5 | 1 to 5 |
| `in_bbox=-6.3,38.1,-6.1,38.3` (Sierra Morena) | 6 and 7 | 6 and 7 |
| `in_bbox=0,0,1,1` | none | |
| `in_bbox=abc` | `400` "Invalid bbox string supplied for parameter in_bbox" | |
| `radius=-6.4,37.05,20000` | 1 to 5 | 1 to 5 |
| `radius=-6.4,37.05,300000` | all seven | |

**Still open: the GeoJSON feed.** `deployments/geojson/` has coordinates (`Point`, `[lon, lat]`) but accepts neither `in_bbox` nor
`radius`: it answers `400` "Unknown parameter." (on the 27 Nov build it ignored them and gave all 7 features). Its own filters
are `classification_project`, `observation_type`, `species`, dates and `refresh`, and its description says that "the
listing's filters do not apply here". So a map client cannot ask the feed for the deployments of an area, and the list, the
export and the feed give different deployments for the same area.

**Proposal.** Keep it; accept `in_bbox` and `radius` on the GeoJSON feed too, so that the list, the export and the feed give the
same deployments for the same area (as asked for `collections` in #32).

**In the SDK.** `deployments.in_area()` finds the locations in the area and asks for their deployments; checked against ninja on
2 Dec 2026: the Sierra Morena box gives deployments 6 and 7, and a circle of 9 km around `-6.4,37.05` gives 1 to 4. The SDK
warns when a filter the list does not apply is passed (see entry 26).

#### 34. Create, update and delete resources through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No `PATCH`/`PUT`/`DELETE` on `/api/v2/resources/<pk>/` (`405`). Resources are created by a
package upload and edited in the admin. Outside citizen science, teams and accounts the only writes of `/api/v2/` are
`collections/process/`, `classifications/import/` and `open-notebook/`; an unknown method answers `405` (a JSON problem since
the 1 Dec image).

**Example (ninja, 2 Dec 2026; on the 27 Nov build the `405` was an HTML page).**

```text
POST /api/v2/resources/                       → 405 application/problem+json
PUT|PATCH|DELETE /api/v2/resources/1/         → 405 application/problem+json
OPTIONS /api/v2/resources/1/                  → Allow: GET, HEAD
```

**Proposal.** `PATCH`/`PUT`/`DELETE /api/v2/resources/<pk>/` with the admin's permissions.

**In the SDK.** None: resources can be read and downloaded, not changed, and there is nothing to call until the API has the routes. The
resources are created by the package upload (`collections/process/`, #46), which the SDK still reaches through the old routes
on the new API (SDK issue #134).

#### 35. Return every field of a resource, and its related objects as keys

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The resource row had the same 18 keys as v2: no deployment, no collections, no status, no
upload date, size or checksum, and `resources/location/<pk>/`, the one route that gave the deployment of a resource (as its text
id), was removed. A resource that was not classified could not be placed.

**Now (1 and 2 Dec 2026).** `GET /api/v2/resources/<pk>/` and the list rows have **34 keys**:

- The relations as pks, with the readable value next to them (#14): `deployment` (`1`) and `deployment_id` (`"don01-2024a"`),
  `collections` (`[1]`), `managers`, `owner` (`1`) and `owner_name` (`"sdktest"`).
- What was missing: `status` and `status_label` (`"Private"`), `date_uploaded`, `file_size`, `file_checksum_hash`,
  `humans_blurred`, `description`, the image and video fields (`file_width`, `file_height`, `file_duration`, `file_fps`) and
  `temperature` and `pressure`.
- The choices as stored value plus label: `resource_type` (`"I"`) with `resource_type_label` (`"Image"`), and
  `observation_type` with `observation_type_labels`; `species` as objects (#15).
- The list filters `deployment` and `collections` take pks (`?deployment=7` gives 5, `?collections=2` gives 8), so the route
  that was removed is not needed: from a resource to its deployment is a field, and from a deployment to its resources is a
  filter. `resources/location/<pk>/` is still gone (`404`).

```text
GET /api/v2/resources/1/
→ 200 application/json
{"pk": 1, "name": "don01-2024a_0004", "deployment": 1, "deployment_id": "don01-2024a", "collections": [1],
 "owner": 1, "owner_name": "sdktest", "status": "Private", "status_label": "Private", "date_uploaded": "2026-12-02T21:31:19.817562Z",
 "file_size": 322, "file_checksum_hash": "48d65aa5...", "resource_type": "I", "resource_type_label": "Image", ...}
```

**Left over, minor.**

- `resources/` has no `owners` filter (`400` "Unknown parameter."), while the locations, deployments, collections and classificators
  have one; so the resources of a user cannot be asked for.
- `status` is the text (`"Private"`), not a stored code with its `_label` as the deployments have (`status: 2`); the same text is
  in `status_label`.

**Proposal.** Nothing more on this issue; add `owners` to the resources' filters.

**In the SDK.** `Resource` reads the full row on the new API since 2 Dec 2026: `deployment` and `deployment_id`, `collections`,
`managers`, `status` and `status_label`, `date_uploaded`, `file_size`, `file_checksum_hash`, `humans_blurred` and
`resource_type_label` are typed (checked against ninja: resource 1 gives deployment 1, collections `[1]` and `Private`). On v1 and v2 they stay
empty, as the old API does not return them. `resources.where(deployments=...)` and `where_by_collection()` go from a
deployment or a collection to its resources.

#### 36. Serve the files of a resource with the API token

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** Unchanged: the `url`/`url_original` of the row (`/storage/resource/media/1/file/`) answer `404`
with the token, and so do `pfile/` (preview) and `tfile/` (thumbnail). The media table's signed URLs (`?rt=<resource token>`)
answer the file to **anyone** who has the URL, with no credentials, and only for the resources of a classification project.

**Example (ninja, 2 Dec 2026).** The media table moved to `GET /api/v2/classifications/export/media/?project=<pk>`:

```text
GET /storage/resource/media/1/file/        (with the token; also without credentials)
→ 404 text/html  (HTML page: Page not found (404))

GET /api/v2/classifications/export/media/?project=1&file_type=csv
→ 200 text/csv
mediaID,deploymentID,...,filePath,filePublic,fileName,fileMediatype,...
1,don01-2024a,...,http://localhost:11280/storage/resource/media/1/file/?rt=fu5nqoo0IvEWPYYo9VLeLupmdZI1P9rh0EdD8J2GU90,true,...

GET <that filePath>                         with no credentials  → 200 image/jpeg, 322 bytes
GET <that filePath>                         with the token       → 200 image/jpeg, 322 bytes
GET <that filePath> with a wrong rt         → 404
GET /api/v2/resources/1/file/ (and preview/, thumbnail/)  → 404 application/problem+json: the routes of the proposal are not there
```

**Proposal.** `GET /api/v2/resources/<pk>/file/` (and `preview/`, `thumbnail/`) with token authentication, and
`401`/`403`/`404` told apart; signed URLs with an expiry if they stay.

**In the SDK.** `resources.download()` logs in with a web session (`user_name`/`user_password`) and streams the file to disk,
retrying network failures with tenacity: checked against ninja on 2 Dec 2026, it saved resource 1 (a 322-byte JPEG). The
download of a project's media with only a token (`classification_media.download_project_media_files()` and
`download_collection_media_files()`) uses those signed URLs, and since 2 Dec 2026 reads the media table from
`classifications/export/media/` on the new API (a CSV, read in one request): checked against ninja, a collection of 8 images
was downloaded whole, in parallel, and the project's 26 media gave 24 files, the same ones as on v1: the 2 left out are the
private ones (humans or vehicles), which the table hides by default (`private_human`, `private_vehicle`).

#### 37. Do not answer `deployment__isnull` with a `500`

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Solved.** `?deployment__isnull=true` answers `200` (with 0 rows) instead of an HTML `500`. Checked on 2 Dec 2026:

```text
GET /api/v2/resources/?deployment__isnull=true   → 200 application/json  count 0
GET /api/v2/resources/?deployment__isnull=false  → 200 application/json  count 26 (every resource)
GET /api/v2/resources/?deployment__isnull=zzz    → 400 problem+json, field deployment__isnull
GET /api/v2/resources/?deployment__isnull=       → 200 count 26 (an empty value is not a filter)
```

The filter is documented in the schema ("`true`: only resources without a deployment; `false`: only resources with one"). The
count of `true` is always 0 because the `deployment` field of a resource is not nullable in the model (checked in the
database): a resource always has a deployment, so there is nothing to find with it.

**Proposal.** Keep it. Since it cannot match anything, the filter could be dropped from the schema.

**In the SDK.** `resources.where(deployment__isnull=True)` goes through without a warning on the new API and answers 0 rows (checked
against ninja on 2 Dec 2026); on v1 and v2 `UnknownFilterWarning` names it, and the guide no longer lists it.

#### 38. Read every list filter of a resource the same way

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The resource list read `deployment` as one pk per parameter and a comma list as a clear `400`,
while the sequences read comma lists: two conventions coexisted across lists.

**Now (1 and 2 Dec 2026).** The lists that take several pks read them **both ways**, repeated or comma-separated, and a value that
is not a pk is a `400` naming the position (`tags.0`, `deployment`). Checked on the new API:

| Request | Answer |
|---|---|
| `resources/?collections=1&collections=2`, `?collections=1,2` | `200`, count 26 both |
| `resources/?pk=1&pk=2`, `?pk=1,2` | `200`, count 2 both |
| `resources/?deployments=1&deployments=7`, `?deployments=1,7` | `200`, count 9 both (4 + 5) |
| `locations/?owners=1&owners=2`, `?owners=1,2`; `?pk=1,2` | `200`, 6 and 2 both ways |
| `deployments/?collections=1&collections=2`, `?collections=1,2`; `?pk=1,2` | `200`, 7 and 2 both ways |
| `classification-projects/?pk=1,2`, `sequences/?pk=1,2` (and repeated) | `200`, the same both ways |
| `resources/?tags=a,b`, `deployments/?tags=a&tags=b` | `400`, `field: tags.0`, "A valid integer is required." (`tags` takes pks) |

**What is still open: `deployment` (singular) in the resources.** It takes **one** pk, and a repeated parameter is not refused
or added up: the **last one wins**, silently.

| Request | Answer |
|---|---|
| `resources/?deployment=1` | `200`, count 4 |
| `resources/?deployment=7` | `200`, count 5 |
| `resources/?deployment=1&deployment=7` | `200`, count **5** (only the last) |
| `resources/?deployment=7&deployment=1` | `200`, count **4** |
| `resources/?deployment=1,7` | `400`, `field: deployment`, "A valid integer is required." |

The list has both `deployment` (one pk) and `deployments` (a list), so the same relation has two names and two conventions in
one list (and the 27 Nov build counted `deployment=1&deployment=2` as 3: it added up).

**Proposal.** Drop `deployment` from the resource list and keep `deployments`, as `collections`, `tags` and `managers` are
(plural, a list, repeated or comma-separated); or make the singular one refuse a repeated parameter with a `400`.

**In the SDK.** The list filters accept a list or a comma-separated string and are sent the way Trapper reads each one; on the
new API `resources.where(deployments=[1, 7])` gives the 9 resources, and `where(collections=[1, 2])` and `where(pk="1,2")` work
(checked against ninja on 2 Dec 2026). With the singular `deployment` a list gives only the last (the server's way): use
`deployments` for several. The SDK warns about `locations_map` on v2.

#### 39. Do not turn every model field of a resource into a filter

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** **Partly** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The list documented and applied every model field as a filter: `file_size`,
`file_checksum_hash`, `mime_type`, `temperature`, `pressure`, `file_width` and **`token`**, the secret of the signed file URLs.

**Now (1 and 2 Dec 2026).** The list documents **30 parameters**, and the ones that were never meant to be filters are gone. They
are a `400` "Unknown parameter." (#26), the secret one included:

| Request | Answer |
|---|---|
| `?token=<the rt of a signed URL>`, `?token=abc` | `400`, `field: token`, "Unknown parameter." (before: `200`, a filter on the secret) |
| `?file_size=322`, `?temperature=1`, `?pressure=1`, `?file_width=1` | `400`, "Unknown parameter." |
| `?mime_type=image/jpeg` | `200`, count 26 (kept, with `extra_mime_type`) |
| `?file_checksum_hash=48d65aa5...` | `200`, count 1 (kept) |

What the list filters by now: `name`, `search`, `pk`, `owner`, `managers`, `resource_type`, `status`, `mime_type`, `extra_mime_type`,
`file_checksum_hash`, `humans_blurred`, `deployment`, `deployments`, `deployment__isnull`, `collections`, `tags`, `species`,
`observation_type`, `timestamp_error`, and the date and time ranges (`rdate_*`, `udate_*`, `rtime_*`).

**What is left.** `file_checksum_hash` is still a filter: the proposal asked to drop it, next to `token`. It is not a secret (a
client that knows a checksum can ask which resource has it, which is how a duplicate is found), so it may stay if that is the
intent; the schema should then say so.

**Proposal.** Say in the schema what `file_checksum_hash` and `mime_type` are for (finding duplicates, filtering by type), or drop
them; nothing else.

**In the SDK.** On the new API the SDK knows the filters of the list (`known_filters["ninja"]`): `where(token=...)` or
`where(file_size=...)` raise the server's `BadRequestError` (`code="validation_error"`, `errors` with the field) and a warning
says that the new API "answers 400" to them, naming the ones it applies (checked against ninja on 2 Dec 2026). On v1 and v2
the guide lists the filters each version applies.

#### 40. Add an export endpoint for resources

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No resources export: `/api/v2/resources/export/` is a `404`.

**Example (ninja, 2 Dec 2026; the same as on the 27 Nov build, except that the `404` is now JSON).**

```text
GET /api/v2/resources/export/
→ 404 application/problem+json  {"status": 404, "code": "not_found", ...}
```

**Proposal.** `GET /api/v2/resources/export/` with the filters and columns of the list.

**In the SDK.** `resources.export()` builds the CSV from the JSON list, so it reads every page; it works on the new API (checked on 2 Dec
2026: all the resources, those of one deployment, and none for a deployment that does not exist). The columns are those of the
list, not an export format. With the route of the proposal, the exports of locations and deployments show how it would be read
(`file_type=csv`, one request): see #31.

#### 41. Download a set of resources through the API, asynchronously and by filters

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No route to download a set of resources (the v1 *data package* of resources is gone too). The
only way is the media table of a classification project and one request per file.

**Example (ninja, 2 Dec 2026; the same as on the 27 Nov build, except that the `404` is now JSON).**

```text
POST /api/v2/resources/download/
→ 404 application/problem+json  {"status": 404, "code": "not_found", ...}
(the same for GET and POST on `resources/package/`, `resources/data-package/` and `collections/1/download/`; the only
 package route of the schema is `classification-projects/<pk>/packages/`)
```

**Proposal.** `POST /api/v2/resources/download/` taking the list's filters (or pks), answering a task id; the ZIP
downloadable with the token when ready.

**In the SDK.** For the resources of a classification project, `classification_media.download_project_media_files()` and
`download_collection_media_files()`: only a token, in parallel (`parallel=True`), with a ZIP (`compress=True`), choosing with the
filters of the media table; they work on the new API since 2 Dec 2026 (#36). For any deployment or collection,
`deployments.download_resources()` and `collections.download_resources()` (and `resources.download_many()`): one file at a time with a
web session, choosing with the filters of the resource list or a `filter_fn`, skipping what is already on disk, and reporting what
failed; sequential, so slow for thousands of files. Checked against ninja on 2 Dec 2026: the 5 files of a deployment, the 8 of a
collection and the 5 of `download_many`, 18 in all, none failed.

#### 42. Create, update and delete collections, and add or remove their resources, through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No `POST` on `/api/v2/collections/`, no `PATCH`/`PUT`/`DELETE` on its detail, and no way to add
or remove resources (`405` or `404`). A collection with data can only come from a package (#46). Outside citizen science, teams
and accounts the only writes of `/api/v2/` are `collections/process/`, `classifications/import/` and `open-notebook/`;
an unknown method answers `405` (a JSON problem since the 1 Dec image).

**Example (ninja, 2 Dec 2026; on the 27 Nov build the `405` was an HTML page).**

```text
POST /api/v2/collections/                       → 405 application/problem+json
PUT|PATCH|DELETE /api/v2/collections/1/         → 405 application/problem+json
POST /api/v2/collections/1/resources/           → 404 application/problem+json  (no such route)
OPTIONS /api/v2/collections/1/                  → Allow: GET, HEAD
```

The only write of the schema about collections is `POST /api/v2/collections/process/`.

The API is lopsided: it **creates** collections (`POST /api/v2/collections/process/` turns an uploaded package into one,
#46, and the citizen-science upload makes its own), but cannot **delete** one. A client that creates a collection by
mistake, or a test that creates one, has to ask someone with admin access to remove it. The same goes for the links of
a collection with its projects: if they can be made through the API (#6bis), the collection itself should be deletable
through the API too.

**Proposal.** `POST /api/v2/collections/`, `PATCH`/`PUT`/`DELETE /api/v2/collections/<pk>/` and `POST`/`DELETE
/api/v2/collections/<pk>/resources/`. **`DELETE /api/v2/collections/<pk>/` is the one most needed**, as the counterpart
of `collections/process/`. What it should do follows the models (checked in the source on 1 Dec 2026):

- The resources are **not** deleted: `Collection.resources` is a many-to-many, so only the membership goes.
- Its links with research projects (`ResearchProjectCollection`, `on_delete=CASCADE`) go with it.
- If one of those links is used by a classification project (`ClassificationProjectCollection.collection`,
  `on_delete=PROTECT`), the delete is refused: answer **`409`** in the error format of #5, naming the classification
  projects that use it, instead of the `500` an unhandled `ProtectedError` would give. Removing it from those
  projects first is then the client's decision, and the classifications made on it are never deleted as a side effect
  (which is what the `GET` of #13 did on v1).
- Only the collection's owner, its managers and the staff can delete it; anyone else gets `403`. Answer `204` on
  success.

**In the SDK.** None for these: there is no method to create, change or delete a collection, and none can be added until the API has the
routes. A collection with resources can be created from a package (`get_uploader()` and `collections.trigger_collection()`, see
entry 46).

#### 43. Return every field of a collection, and how many resources it has

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The row had nine keys (no dates, no managers, no resource count), while the list filtered by
`resources_count` and `total_size`, which the row did not return.

**Now (1 and 2 Dec 2026).** `GET /api/v2/collections/<pk>/` and the list rows have **20 keys**:

- `resources_count` (`18`) and `total_size` (`5796`, bytes), the two the list filters by.
- The dates: `date_created`, and `period_begin` and `period_end` (the earliest and the latest recording, in UTC), plus the
  citizen-science ones (`date_start_cs_collection_upload`, `date_complete_cs_collection_upload`).
- The relations as pks (#14): `owner` (`1`) with `owner_name`, `managers`, `research_projects` (`[1]`) and `derived_from_project`;
  `status` with `status_label`; `is_derived`, `cs_deployment` and `is_complete_cs_collection`.
- The web-page keys (`update_data`, `detail_data`, `delete_data`) and `owner_profile` are gone.

```text
GET /api/v2/collections/1/
→ 200 application/json
{"pk": 1, "name": "Doñana primavera 2024", "owner": 1, "owner_name": "sdktest", "managers": [], "status": "Private",
 "status_label": "Private", "description": "", "resources_count": 18, "total_size": 5796,
 "date_created": "2026-12-02T21:31:19.704232Z", "period_begin": "2024-03-12T18:19:34Z", "period_end": "2024-06-01T04:45:57Z",
 "research_projects": [1], "is_derived": false, "derived_from_project": null, "cs_deployment": null, ...}
```

The list filters (24 parameters, all declared, `foo=1` is a `400`): `resources_count=18` and `total_size=5796` give the collection
with those values, `research_projects=1`, `owners=1` and `status=Private` give both collections, and `name` is exact (`name=Sierra` finds
none).

**Left over, minor.** There is no bounding box of the collection's resources (the first entry asked for one with the dates). A
collection could have `period_begin`/`period_end` as dates in the cameras' local time; they are UTC.

**Proposal.** Nothing more on this issue.

**In the SDK.** `Collection` reads the full row on the new API since 2 Dec 2026: `resources_count`, `total_size`, `date_created`,
`period_begin`, `period_end`, `research_projects`, `managers`, `is_derived` and the status label are typed (checked against
ninja: collection 1 gives 18 resources and 5796 bytes). On v1 and v2 they stay empty, and the number of resources there is
`resources.get_by_collection(pk, page_size=1).pagination.count`.

#### 44. Give the collection endpoints one shape

**Labels:** enhancement, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Solved.** The collections have **one** route, the list (`GET /api/v2/collections/`, paged, with the detail at
`collections/<pk>/`). The other shapes are gone, and the schema has no more: `collections/map/`, `collections/ondemand/` and, new in
the image of 1 Dec, `collections/append/` (a plain list of `pk` and `name`, unpaginated) answer `404 problem+json`.

**Example (ninja, 2 Dec 2026).**

```text
GET /api/v2/collections/            → 200 application/json  paged, count 2, 20 keys per row (#43)
GET /api/v2/collections/append/     → 404 application/problem+json   (it was a plain list of {"pk", "name"})
GET /api/v2/collections/map/        → 404 application/problem+json
GET /api/v2/collections/ondemand/   → 404 application/problem+json
```

The collections the user may append to are not a route of their own any more; the list has `owner` ("owned or managed by the caller"),
`managers` and `owners` to ask for them.

**Proposal.** Nothing more on this issue.

**In the SDK.** `collections.where_map()`, `get_map()`, `where_append()`, `get_append()` and the ones of the on-demand list raise
`UnsupportedVersionError` on the new API, saying to use `where(owner=True)` (checked against ninja on 2 Dec 2026: the list with
`owner=True` gives the 2 collections); on v1 they still wrap the plain list as one page, and `where_ondemand()` raises
`UnsupportedVersionError` on v2.

#### 45. Reject a collection `status` that does not exist

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** `?status=Bogus` was an empty `200`, not a `400`; only `Private` (exact case) matched, and the valid
values were not in the schema as an enum.

**Now (1 and 2 Dec 2026).** `status` is a declared choice: the schema has the enum `CollectionStatus` (`Private`, `OnDemand`, `Public`,
`Archived`) and says "in any letter case". A value that is not one is a `400` naming the valid ones:

| Request | Answer |
|---|---|
| `?status=Private`, `private`, `PRIVATE` | `200`, count 2 (any letter case) |
| `?status=Public`, `?status=OnDemand` | `200`, count 0 |
| `?status=Bogus`, `?status=1`, `?status=2` | `400`, `field: status`, "Input should be 'Private', 'OnDemand', 'Public' or 'Archived'" |
| `?status=` | `200`, count 2 (an empty value is not a filter) |

**Proposal.** Nothing more on this issue.

**In the SDK.** `CollectionStatus` resolves `status` in any case and raises `ValueError` listing the valid values before the request;
`pk`, `owners` and `research_projects` accept a list or a comma-separated string and are sent the way Trapper reads each one
(checked against ninja on 2 Dec 2026: `where(status="private")` gives the 2 collections and `"Public"` none). `UnknownFilterWarning`
names what the list ignores on v1 and v2 (`locations_map` is ignored on v2).

#### 46. Create a collection from a package through the API, and follow the task

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Partly** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** `POST /api/v2/collections/process/` started the task but there was no way to follow it (#9), and the
errors came in the `{"data": ...}` envelope.

**Now (1 and 2 Dec 2026).** The two steps work through the API with only a token (the upload through `tusd`, then the process), and the errors
are RFC 9457 problems (#5). Checked end to end on 2 Dec 2026 with a package of one collection and one image (`project_id: 1`):

```text
POST /api/v2/collections/process/   {}
→ 400 problem+json  errors: [{"field": "yaml_file", "location": "body", "message": "This field is required."},
                             {"field": "zip_file", "location": "body", "message": "This field is required."}]

POST /api/v2/collections/process/   {"yaml_file": "nope.yaml", "zip_file": "nope.zip"}
→ 404 problem+json  "The requested files were not found in your upload directory. Check the file names, and that the upload finished."

POST /api/v2/collections/process/   (both files uploaded)
→ 200 {"data": {"message": "The Celery task has been started successfully. Your data package is now being processed.",
                "task_id": "5b1e62d2-4ac4-46dd-8aa5-190fd2641062"}}
```

and `GET /api/v2/collections/?name=tmp46` found the collection, with its resource, a few seconds later. Without a token it is a `401`.

**What is still open.**

- **No way to follow the task:** the schema has no route with the state of a task (`task_id` is a bare id), so the client polls the
  list for the collection (#9).
- **The success answer keeps the old envelope** (`{"data": {"message", "task_id"}}`), while the errors are problems.
- **The request is not declared in the schema:** the operation has no `requestBody`, so `yaml_file`, `zip_file`, `remove_zip`,
  `extract_metadata` and `trigger_ai_pipeline` are only in the description. An invalid `trigger_ai_pipeline` is not reported while the
  files do not exist.
- **The schema of the YAML** is not served by the API.

**Proposal.** `GET .../tasks/<id>/` with the state and the per-file errors, the request declared in the schema (with the flags as booleans),
and the schema of the YAML served by the API.

**In the SDK.** The guide describes the YAML and the requirements; `get_uploader()` and `collections.trigger_collection()` do the two
steps. Since 2 Dec 2026 both work on the new API: `trigger_collection()` posts to `api/v2/collections/process/` and `upload_auth()`
reads `api/v2/collections/upload-auth/` (before, the first answered `404` and the SDK could not start the task). Checked against ninja
with the package above: the upload with `TusUploader`, the process and the collection with its resource. An e2e test tries
again for a few seconds, because the collection appears after the task ends.

#### 47. Read the boolean parameters of the media table as booleans

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** Not checkable on the test data of that image: no final classification was a human, so no file was
private whatever `private_human` said. The legacy table read the booleans with `== "True"`: `true` was false.

**Now (2 Dec 2026).** The test data has two private media (7 and 8, human classifications), so the parameters can be checked. The
table is `GET /api/v2/classifications/export/media/?project=1&file_type=csv`, and the parameters are booleans, in any case:

| Request | Rows | Private (`filePublic` false) |
|---|---|---|
| (none), `private_human=True`, `true`, `TRUE`, `1` | 26 | 7 and 8 |
| `private_human=False`, `false` | 26 | none: the humans are shown |
| `private_vehicle=true` or `false` alone | 26 | 7 and 8 (they are humans, not vehicles) |
| `private_human=false&private_vehicle=false` | 26 | none |
| `private_human=zzz` | `400`, `field: private_human`, "Must be a valid boolean." | |
| `trapper_url=false` | `400`, "Unknown parameter." (the parameter was dropped: the URLs are always absolute) | |
| `trapper_url_token=false` | 26 | all, as the URL has no `rt` token to open the file |

**Proposal.** Nothing more on this issue.

**In the SDK.** `private_human`, `private_vehicle` and `trapper_url_token` take a boolean (or the text `true`/`false`, in any case); on v1 and
v2 they are sent as the text `True`/`False`, the only one those servers read as true, and on the new API as booleans, and anything else
is a `ValueError` before the request. `trapper_url` is not sent on the new API. Checked on 2 Dec 2026 against ninja and v1: the same 2
private media by default, none with `private_human=False`.

#### 48. Answer an empty media or results table with an empty list, not a `400`

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** An empty media or results table answered `400 {"non_field_errors": ["Empty queryset or you have no
permission to access the requested objects."]}`, while the list answered `count 0`, and the message joined "empty" and "no permission".

**Now (2 Dec 2026).** An empty table is a `200` with the header row only, on every export of the new API, and a missing permission is a `403`,
as #31 and the proposal asked:

| Request (`project=1`, `file_type=csv`) | Answer |
|---|---|
| `classifications/export/media/?deployment=99999`, `?species=99999` | `200 text/csv`, the header only |
| `classifications/export/observations/?deployment=99999` | `200`, the header only |
| `classifications/export/trap-rates/?deployment=99999` | `200`, the header only |
| `user-classifications/export/observations/?deployment=99999`, `ai-classifications/export/observations/?deployment=99999` | `200`, the header only |
| `classifications/export/media/?project=999` (a project that does not exist) | `404 problem+json`, "No ClassificationProject matches..." |
| `classifications/export/media/` and `.../observations/` as `plainuser` (no role in the project) | `403 problem+json`, "You do not have permission to perform this action." |
| the same as `luis` (a collaborator) | `200`, the table (26 media rows, 26 observations) |

**Proposal.** Nothing more on this issue.

**In the SDK.** On the new API the results and media components get the header-only answer as an empty result (`export_project_media()` gives `[]`,
`get_project_media()` a page with count 0 and `download_project_media_files()` downloads nothing and reports `ok`: checked against ninja on 2 Dec
2026), and a missing permission is a `ForbiddenError` with `status=403` and the problem in `errors`, so the two can be told apart. On v1 and v2
the `400` is still read as an empty result, which hides a missing permission too.

#### 49. Let the media table be read in pages

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Partly** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The media table (and the results tables) ignored `page`/`page_size`: page 2 of 5 rows was the whole
table (26 rows).

**Now (1 and 2 Dec 2026).** The tables are downloads, `GET /api/v2/classifications/export/media/` and `.../export/observations/`, as
`media.<file_type>` (`csv.gz` by default, `csv` or `parquet`), and they say so: they are not paged and **no longer pretend to be**.

| Request | Answer |
|---|---|
| `export/media/?project=1&page=2`, `?page_size=5`, `?limit=5` | `400 problem+json`, `field: page` (or `page_size`, `limit`), "Unknown parameter." (before: ignored, the whole table) |
| `export/observations/?project=1&page_size=5` | `400`, the same |
| `export/media/?project=1&file_type=csv` | `200 text/csv`, the whole table (26 rows) |
| `GET /api/v2/classifications/?project=1&page_size=5&page=2` | `200`, a **paged** JSON list: `pagination {"page": 2, "pages": 6, "count": 26}`, 14 keys per row (no `filePath`) |

So the rows of the classifications can be read in pages, but the media table (the one with `filePath`, the URL of the file) can only be read whole;
the schema says that it takes the filters of the classifications list, so a big project is split with `deployment`, `collection` or the date
ranges.

**What is still open.** The media table cannot be read in pages, and nothing says how big it can get. The `parquet` and `csv.gz` formats make
the file smaller but not paged.

**Proposal.** Paginate the media table like the other lists (with `count`), or add `filePath` to the paged list of the classifications, or
document a limit and say how to split a project.

**In the SDK.** `classification_media.get_project_media(page, page_size)` downloads the whole table (one request, as a CSV) and cuts the page on the
client, so the page is right but it does not save anything; filtering by `deployment` and by `collection` makes the answer smaller. *(Not
checked: how long a table of tens of thousands of rows takes.)*

#### 50. Say in the media table what each image shows, and fill `exifData`

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** Unchanged: the same eleven columns (`mediaID`, `deploymentID`, `captureMethod`, `timestamp`, `filePath`, `filePublic`, `fileName`,
`fileMediatype`, `exifData`, `favorite`, `mediaComments`), `exifData` and `mediaComments` empty in the 26 rows of the test project, and nothing about
what the file shows.

**Example (ninja, 2 Dec 2026).**

```text
GET /api/v2/classifications/export/media/?project=1&file_type=csv&deployment=1
→ 200 text/csv
mediaID,deploymentID,captureMethod,timestamp,filePath,filePublic,fileName,fileMediatype,exifData,favorite,mediaComments
1,don01-2024a,activityDetection,2024-03-19T13:30:31+01:00,http://localhost:11280/storage/resource/media/1/file/?rt=fu5nqoo0IvEWPYYo9VLeLupmdZI1P9rh0EdD8J2GU90,true,don01-2024a_0004,image/jpeg,,false,""
```

The timestamp has the colon now (#30). What each image shows is in the paged JSON list `GET /api/v2/classifications/?project=1` (the `dynamic_attrs`
of each row: `observation_type`, `species`, `count`, `sex`, `age`, `bbox`, ...) and in the observations export, which are joined to the media table by the
resource's pk (`mediaID`), but the media table itself says nothing about it.

**Proposal.** An option to add `observationType` and `scientificName` to the media rows, or one table with the media and its observations, and either fill
`exifData` or drop the column.

**In the SDK.** The guide has the join by `mediaID` (the media table with `where_project_media()`, and the results with `where_project_results()`).
Both read the new API since 2 Dec 2026 (#36 for the media; the results from `classifications/export/observations/`, a CSV read in one request,
with the same `ClassificationRecordExport` models): checked against ninja, the 26 media and the 26 observation rows join by `mediaID` with nothing left
over. One thing to know there: a media with no classification has a row of its own, with `observationID: "final-<pk>"` and
`observationType: unclassified` (4 of the 26 rows), so the id is an `int` or that text, and the SDK takes both.

#### 51. Filter by the collection's own pk, not by its link to the classification project

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The lists filtered by collection, but the project's collection sub-route keyed its rows by the **link** pk
(`classification-projects/<pk>/collections/<project_collection_pk>/`) next to `collection_pk`; on the test data both were equal, so the
filters could not be told apart.

**Now (1 and 2 Dec 2026).** Both pks are named and filterable, each by its own parameter. Checked with the two pks **different** (a temporary
second classification project, `tmp51`, linked to collection 2: the link has pk 4, the collection pk 2; removed afterwards):

| Request | Answer |
|---|---|
| `classifications/?project=2&collection=2` (the collection's pk) | `200`, count 8 |
| `classifications/?project=2&project_collection=4` (the link's pk) | `200`, count 8 |
| `classifications/?project=2&project_collection=2` (the collection's pk, as a link) | `200`, count 0 |
| `classifications/?project=2&collection=4` (the link's pk, as a collection) | `200`, count 0 |
| `classifications/export/media/?project=2&collection=2`, `...&project_collection=4` | 8 rows each |
| `classification-projects/2/collections/` | `[{"pk": 4, "collection": 2, "name": "Sierra Morena primavera 2024", ...}]` |
| `classification-projects/2/collections/4/` (the link's pk) | `200`, the row |
| `classification-projects/2/collections/2/` (the collection's pk) | `404 problem+json`, "No ClassificationProjectCollection matches..." |

So `collection` is the storage collection's pk everywhere, as in the rest of the API, and `project_collection` is the link's; the sub-route's `pk` is
the link's and the row names the collection in `collection` (the `collection_pk` of the old API).

**Proposal.** Nothing more on this issue.

**In the SDK.** `where_collection_media()` and `get_collection_media()` take the collection's pk and, on the new API, send it as `collection` without
looking up the link; `find_collection_in_project()` gives the link's pk from the collection's (checked against ninja on 2 Dec 2026 with the temporary
project: 8 media for collection 2, link 4). On v1 and v2 they translate the collection's pk into its link, as before; `where_project_media(collection=...)`
and `where_project_results(collection=...)` take the pk that the server reads (the link's on v1 and v2, the collection's on the new API).

#### 52. Make `private_species` of the media table work

**Labels:** bug, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** No `500` any more, but whether `?private_species=3140` hid the files of that species could not be seen: no final
classification was approved with that species in that image's data.

**Now (2 Dec 2026).** The test project now has final classifications of nine species, so it can be seen. `private_species` takes primary keys of
species (repeated or comma-separated), the schema says "the same for media with an observation of one of them", and a pk that names no species is a `400`.
On `classifications/export/media/?project=1&file_type=csv` (26 rows; media 7 and 8 are private by default, they are humans; media 2, 17, 20 and 24 have a
lynx, `Lynx pardinus`, pk 632):

| Request | Private (`filePublic` false) |
|---|---|
| (none) | 7, 8 |
| `private_species=632` | 2, 7, 8, 17, 20, 24: the four of the lynx |
| `private_species=632&private_species=3136` (lynx and rabbit), `private_species=632,3136` | 1, 2, 3, 7, 8, 9, 17, 20, 24 |
| `private_species=706` (a species with no media) | 7, 8 |
| `private_species=` | 7, 8 (an empty value is not a filter) |
| `private_species=999999` | `400`, `field: private_species`, "Invalid pk "999999" - object does not exist." |
| `private_species=abc` | `400`, `field: private_species.0`, "A valid integer is required." |

**Proposal.** Nothing more on this issue.

**In the SDK.** `private_species` takes a list or a comma-separated string of pks (checked against ninja on 2 Dec 2026: `[632]` leaves 2, 7, 8, 17, 20 and
24 private, and `"632,3136"` the nine of the table above); the files of those media are then left out of `download_project_media_files()`. On v1 and v2 the
server answers `500` with any value (the SDK warns), so there it is not usable: filter the rows on the client with the results table.

#### 53. Create, update and approve classifications through the API

**Labels:** enhancement, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** No `POST`/`PATCH` on `/api/v2/classifications/` or its detail (`405`, a JSON problem since the 1 Dec image). Classifying, correcting
and approving exist only in citizen-science projects (`/api/v2/cs-classifications/<slug>/classify/...`, `.../approve/`)
and in the admin; for any other project the CSV import is the only write.

**Example (ninja, 2 Dec 2026; on the 27 Nov build the `405` was an HTML page).**

```text
POST /api/v2/classifications/                     → 405 application/problem+json
PUT|PATCH|DELETE /api/v2/classifications/22/      → 405 application/problem+json
POST /api/v2/user-classifications/                → 405;  PATCH /api/v2/user-classifications/1/ → 405
POST /api/v2/classifications/22/approve/          → 404;  POST /api/v2/ai-classifications/22/approve/ → 404
OPTIONS /api/v2/classifications/                  → Allow: GET, HEAD
```

The writes of the schema about classifications are the citizen-science ones (`cs-classifications/<slug>/classify/`, `feedback/`, `.../approve/`,
`group-annotations/`, and their `DELETE`s) and `POST /api/v2/classifications/import/`.

**Proposal.** `POST`/`PATCH /api/v2/classifications/<pk>/` (observations and approval) for every project, with the
permissions of the admin, and bulk approval by ids or filters.

**In the SDK.** `classification_results.import_classifications()`: the guide describes the export, edit and import cycle, and it works on the new API since 2 Dec 2026
(the export of the results is read from `classifications/export/observations/`, and the import posts to `classifications/import/`, #10). It cannot create a
classification for a resource that has none (those appear in the results as `final-<pk>` rows, #50).

#### 54. Return in the classification list the fields the results table has

**Labels:** enhancement, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The list row gained `classified`, `classified_ai` and `bboxes`, but its observations were still `{"value": <text>}` (the count
`"1"`, the species a text `"Vulpes vulpes (Red Fox) [species]"`), with no pk of the species or of the project (`classification_project` was a name).

**Now (1 and 2 Dec 2026).** `GET /api/v2/classifications/?project=1` (14 keys per row) and the lists of user and AI classifications give typed values:

- **The project as a pk** with its name: `project: 1` and `project_name: "Mamíferos de Doñana y Sierra Morena"`, plus `collection` and `project_collection`
  (#51); `owner` as a pk with `owner_name` in the user and AI lists (#14).
- **The observations as typed values**, the fields of the results table: `observation_type`, `observation_level`, `species` (an object:
  `{"pk": 15, "taxon_id": "T56G", "latin_name": "Cervus elaphus", "english_name": "Red Deer", "taxon_rank": "species"}`, or `null`), `count` and `count_new`
  (numbers), `sex`, `age`, `behaviour`, `individual_id`, `bbox` (`[0.1, 0.1, 0.3, 0.3]` or `null`), `first_frame_index`, `distance`, `confidence`
  (a fraction, `0.93`), `attr_confidence` and `attrs` (the custom attributes).
- **The state:** `approved`, `classified`, `classified_ai`, `bboxes` and `is_setup`; the user rows have `is_feedback` and `final_classification`, the AI rows
  `ai_provider` (a pk) with `ai_provider_name`, `ai_run` and `created_at`.
- The web-page keys are gone.

```text
GET /api/v2/classifications/?project=1&page_size=1
→ 200 {"pk": 22, "resource": {"pk": 22, "deployment": 7, "deployment_id": "sm02-2024a", ...}, "collection": 2, "project_collection": 2,
       "project": 1, "project_name": "...", "approved": true, "classified": true, "classified_ai": false, "bboxes": false,
       "dynamic_attrs": [{"id": 2, "observation_type": "animal", "species": {"pk": 15, "latin_name": "Cervus elaphus", ...},
                          "count": 1, "sex": "female", "age": "adult", "bbox": null, "confidence": null, ...}], ...}
```

**Proposal.** Nothing more on this issue.

**In the SDK.** The three lists (`classification_results`, `user_classifications`, `ai_classifications`) read the new API since 2 Dec 2026 (checked against ninja:
26, 27 and 2 rows): an observation gives `species` (the latin name, as on v1 and v2) and `species_ref` (the object), `count` as the text of the number, and
`sex`, `age`, `bbox` and `confidence` as fields; `owner` is the pk with `owner_name`, and `project` with `project_name` replace `classification_project`. The
guide says which one to use for what: the results table to know what an image shows.

#### 55. Document the format of the results table that can be imported, and what `observationID` is

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The import was documented (fields, roles, flags), and `_id` is the pk of an **approved** final classification, but the results table
had two formats (28 columns by default, 32 with `camtrapdp=False`), nothing said which one is imported, and `observationID` was a row counter.

**Now (1 and 2 Dec 2026).** The schema says it, and the table agrees:

- **Two named formats**, `?format=camtrapdp` (the default: 28 columns, the Camtrap DP observations table, without the rows of deployments that lack a start or an end
  date) and `?format=trapper` (32 columns: the same plus `countNew`, `englishName`, `bboxes` and `_id`). "In TRAPPER's format it is the file
  `POST /api/v2/classifications/import/` reads, with `_id` the final classification's primary key." The flag `camtrapdp=False` is gone (`400` "Unknown parameter.").
- **`observationID` is the observation's own pk**, "the `id` of the observation in the classification listings" (checked: media 1, 2 and 3 have the
  observations 6, 7 and 11 in `classifications/?project=1`, and the same ids in the table), and "a classification without an observation has one row with the id
  `final-<_id>`" (#50).
- `split_custom_attrs=true` puts each custom attribute in a column of its own (Trapper's format only; with Camtrap DP it is a `400`) and the import cannot read it back.
- The import documents its form: `project_id`, `approve`, `import_bboxes`, `import_expert_classifications`, `import_ai_classifications`, `overwrite` and
  `ai_provider_id`, who may import, and the errors (#10).

**The cycle works** (checked on 2 Dec 2026): `export?format=trapper&file_type=csv` (26 rows), the same file posted to `classifications/import/` with
`overwrite=true` (`201`, a task), and the table afterwards has the same 26 observations (same media, species, counts and sexes). One thing to know: the import
with `overwrite` creates the observations again, so their `observationID`s change (6, 7, 11 became 30, 31, 32...): the id is stable between two exports, not across an import.

**Proposal.** Nothing more on this issue.

**In the SDK.** `ClassificationResultRecordCamtrapDP` and `ClassificationResultRecordTrapper` are the two formats. On the new API, since 2 Dec 2026, `camtrapdp=False`
is sent as `format=trapper` and `camtrapdp=True` as `format=camtrapdp`, `export_project_results(raw=True)` saves the CSV exactly as Trapper sends it (the file to import,
with `_id`), and `import_classifications(overwrite=True)` sends the new API's `overwrite` flag (it raises `UnsupportedVersionError` elsewhere; v1 has
`overwrite_attrs`). The guide says to use `camtrapdp=False` and `raw=True` for the cycle of exporting, editing and importing.

#### 56. Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** Not checked with a bad row: the AI table gives one row per box (`bboxX..bboxHeight`), as v2, but a row in the v1 shape could still be imported
(#75), so whether it broke the export was not known.

**Now (1 and 2 Dec 2026).** Both parts of the proposal are met:

- **One shape, enforced when it is saved.** The table of the observations (`media_classification_classificationdynamicattrs`) has a database check on `bboxes`: a value
  that is not one flat box of four numbers is refused by the database itself (`IntegrityError`, "violates check constraint"). Tried on 2 Dec with an observation of the
  test project, inside a rolled-back transaction:

| `bboxes` written | Result |
|---|---|
| `[[0.1, 0.1, 0.2, 0.2]]` (the v1 shape, nested), `"abc"`, `[0.1, 0.1]`, `[0.1, 0.1, 0.2, 0.2, 0.3]`, `{"x": 1}` | refused by the database |
| `[0.1, 0.1, 0.2, 0.2]` (flat), `null` | accepted |
| `[2, 2, 2, 2]` (out of range) | **accepted**: the check does not look at the range (#75) |

- **One bad row does not fail the table.** With the observation set to the out-of-range box `[2, 2, 2, 2]`, every table kept answering `200` with all its rows: the observations
  (`format=camtrapdp` and `trapper`, 26 rows), the media (26), the user observations (27), the AI observations (2) and the trap rates; the observation was restored afterwards.

**Left over (see #75).** The range of the box (0 to 1) is not checked, neither in the database nor in the import.

**Proposal.** Nothing more on this issue.

**In the SDK.** The guide has the table of boxes per version. `ClassificationResultRecordTrapper` reads both shapes (the v1 list and the v2 box) as a list of `BBox`, and the row class is picked by the `_id`
column, so a row it cannot read is an error and not a row of the wrong class. On the new API the table has one flat box per row, as v2.

#### 57. Do not fetch the Camtrap DP schema from the internet in every classification import

**Labels:** bug, api  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** Unchanged in spirit: building the data package downloads the Camtrap DP profile from GitHub (the
server log shows `https://raw.githubusercontent.com/tdwg/camtrap-dp/1.0.2/camtrap-dp-profile.json` on each build). A
server without internet access cannot build packages.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/classifications/package/1/
→ 200 {"data": {"message": "Package successfully generated and saved to cache...", "package": "http://.../accounts/data-package/1/?rt=..."}}
server log: https://raw.githubusercontent.com/tdwg/camtrap-dp/1.0.2/camtrap-dp-profile.json
```

**Checked again on 2 Dec 2026**, blocking `raw.githubusercontent.com` and `github.com` in the container's `/etc/hosts` (removed afterwards; the exports answered `200` again):

| Request (GitHub unreachable) | Answer |
|---|---|
| `GET /api/v2/deployments/export/`, `GET /api/v2/deployments/geojson/` | `500` |
| `GET /api/v2/classifications/export/observations/?project=1`, `.../export/media/?project=1` | `500` |
| `POST /api/v2/classifications/import/` | `500` |
| `GET /api/v2/classification-projects/1/packages/?clear_cache=true` | `400` "The data package could not be built with these options." (a server failure answered as a `400`, #5) |
| `GET /api/v2/locations/export/`, `GET /api/v2/locations/` | `200` (they do not use the schema) |

So the **observations and media exports** also need GitHub, not only the deployments one, and the answer is a bare `500` with no `errors`.

**It is not only the import and the package** (checked on 1 Dec 2026, with the container unable to resolve DNS after a
change of network): every operation that touches a Camtrap DP table reads its schema from GitHub on each request, and
fails with a bare `500` when it cannot. The server log shows
`requests.exceptions.ConnectionError: HTTPSConnectionPool(host='raw.githubusercontent.com' ...
/tdwg/camtrap-dp/1.0.2/deployments-table-schema.json`, after the 8 s the connection takes to give up.

| Request (server with no DNS) | Answer |
|---|---|
| `GET /api/v2/deployments/export/` (any filter) | `500`, after 8 s |
| `GET /api/v2/deployments/geojson/` (any filter) | `500`, after 8 s |
| `POST /api/v2/classifications/import/` | `500`, after 16 s |
| `GET /api/v2/locations/export/`, the lists, the detail routes | `200` (they do not use the schema) |

With the DNS restored, the same requests answer `200`. So a deployment of Trapper without internet access, or with
GitHub down, loses its exports, its map feed, its imports and its packages, and the clients only see a `500` with no
explanation. The settings that hold the URLs (`CAMTRAP_PACKAGE_SCHEMAS`, `..._DEPLOYMENTS`, `..._OBSERVATIONS`,
`..._VERSION`) point to `raw.githubusercontent.com`.

**Proposal.** Ship the schemas with Trapper (they are small JSON files, pinned to a version), or at least cache them, and read them from disk; answer a failure through the task state (#9) or as a `503` in the format of #5, not a bare `500`.

**In the SDK.** None: the import returns the message and the `task_id`, and the failure can only be seen in the task
result, or because the classifications did not change. *(On the new API: the SDK reads `/api/v2/` since its ninja phase
1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the old routes,
which are gone: SDK issue #134.)*

#### 58. Answer `classified` and `classified_ai` in the results and media tables

**Labels:** bug, api  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Solved.** `classified` and `classified_ai` are filters of the list and of the three tables (observations, media, trap rates), and a value that is not a boolean is a `400`.
Checked on 2 Dec 2026 with the 26 media of the test project (`project=1`, the tables as `file_type=csv`):

| Filter | List | Observations | Media | Trap rates |
|---|---|---|---|---|
| `classified=true` | 25 | 25 | 25 | 17 |
| `classified=false` | 1 | 1 | 1 | 1 |
| `classified_ai=true` | 2 | 2 | 2 | 2 |
| `classified_ai=false` | 24 | 24 | 24 | 16 |
| `classified=maybe` | `400` | `400` | `400` | `400` |

The list and the tables agree on the same filter, and the error is "Must be a valid boolean." (`field: classified`).

**Proposal.** Keep it.

**In the SDK.** The guides say it. *(No workaround needed: the filters work on the new API; on v1 and v2 filter on the client with the list, which has them.)*

#### 59. Call the filter for an approved classification the same in v1 and v2

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Solved.** One name: `approved` and its alias `is_approved` both filter (1 approved row in this image's data); `status`
is not a filter (it is ignored, #26).

**Checked again on 2 Dec 2026** (`classifications/?project=1`, 26 rows): `approved=true` and `is_approved=true` both give 22, `approved=false` and `is_approved=false` give
4, `approved=maybe` is a `400` ("Must be a valid boolean."), and `status=true` and `status_ai=true` are now a `400` "Unknown parameter." (on the 27 Nov build they were ignored: 26 rows).
One thing to watch: on the user classifications `approved=true` gives 22 but `is_approved=true` gives 0, not an error, so the alias does not mean the same there (why was not investigated); the AI classifications give 0 for both, none being approved.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/classifications/?approved=true
→ 200 application/json  count 1

GET /api/v2/classifications/?is_approved=true
→ 200 application/json  count 1

GET /api/v2/classifications/?status=true
→ 200 application/json  count 26
```

**Proposal.** Keep it.

**In the SDK.** `approved=True` is sent as `status` on v1, so the one name works on both; `status` on v2 and any other
name the server version ignores are warned about (`UnknownFilterWarning`). *(On the new API: the SDK reads `/api/v2/`
since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and
calls the old routes, which are gone: SDK issue #134.)*

#### 60. Make `approved` work in the AI results table of v2

**Labels:** bug, api  
**Fixed by the SDK:** partly (it could do it fully)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Solved.** `approved` answers the AI results table (`200`) and agrees with the list. Checked on 2 Dec 2026 (`project=1`, 2 AI classifications, none approved):

| Request | AI results table (`ai-classifications/export/observations/`) | List (`ai-classifications/`) |
|---|---|---|
| (none), `approved=false` | 2 rows | 2 |
| `approved=true` | 0 rows | 0 |
| `approved=maybe` | `400`, "Must be a valid boolean." | `400`, the same |

**Proposal.** Keep it.

**In the SDK.** `ai_classifications.export(approved=...)` works on the new API since 2 Dec 2026 (the table is read from `ai-classifications/export/observations/`; `camtrapdp=False` is its
`format=trapper` and `raw=True` saves the CSV as it comes: checked against ninja, 2 rows with `approved=False` and none with `True`). It still emits an `UnknownFilterWarning` on Trapper v2 (the
old API answers `500`), where there is no workaround for the filter itself: filter the list.

#### 61. Return the same fields in the AI classification list of v1 and v2

**Labels:** api, consistency  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The AI row had no `owner`, `owner_profile`, `classification` or `created_at`, and `ai_provider` was the provider's **name**
(`"DeepFaune Classifier v1.2"`) while the list filtered `ai_provider` by pk; no AI run either.

**Now (1 and 2 Dec 2026).** `GET /api/v2/ai-classifications/?project=1` has **19 keys** per row, with the relations as pks and the readable value next to them (#14):

- `owner` (`1`) and `owner_name` (`"sdktest"`): who requested the run.
- `created_at` (`"2026-12-02T21:32:55.728864Z"`) and `updated_at`.
- `ai_provider` (`1`, the pk) and `ai_provider_name` (`"DeepFaune Classifier v1.2"`), so the pk is what `?ai_provider=1` filters by (it gives the 2 rows; `zzz` is a `400`
  in `ai_provider.0`), and `ai_run` (`"c50da90a-c144-4c0b-b33b-566720bec64a"`), the run that made the row.
- `final_classification` (the pk of the final classification it belongs to), `project` and `project_name`, `collection` and `project_collection`.
- The observations as typed values with `confidence` as a fraction (#54, #62); the web-page keys are gone.

**Left over, minor.** There is no model version of its own: it is inside the provider's name (`... v1.2`).

**Proposal.** Nothing more on this issue; a `model_version` next to `ai_provider_name` if clients need it apart.

**In the SDK.** `AIClassification` reads the new row since 2 Dec 2026: `owner` (pk) and `owner_name`, `ai_provider` (a pk) and `ai_provider_name`, `ai_run`, `final_classification`, `project` and
`project_name` are typed; on v1 and v2 the fields that version does not send stay `None` (checked against ninja: 2 rows, provider 1, `DeepFaune Classifier v1.2`).

#### 62. Use one scale for the confidence of an AI classification

**Labels:** api, consistency  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The list gave the confidence as a **percentage** inside each attribute (`{"value": "animal", "confidence": 93.0}`), the AI results table as a
fraction (`classificationProbability` `0.93`), and the `confidence` filter read a fraction.

**Now (1 and 2 Dec 2026).** One scale, a fraction from 0 to 1, as a number, everywhere:

| Where | Value (the two AI classifications of the test project) |
|---|---|
| list, `dynamic_attrs[].confidence` | `0.93` and `0.41`, with `attr_confidence {"species": 0.93}` and `{"species": 0.41}` |
| AI results table, `classificationProbability` | `0.93` and `0.41` |
| filter `?confidence=0.9` | 1 row (the 0.93 one); `0.95` gives 0, `90` gives 0, `1` gives 0, `zzz` a `400` "A valid number is required." |

The schema says it: `confidence` is "from 0 to 1" ("only classifications with an observation whose confidence is at least this value"), as are `avg_confidence_min` and `avg_confidence_max`.

**Proposal.** Nothing more on this issue.

**In the SDK.** `classification_confidence` is the fraction as text (`"0.93"`) on both versions: on the new API it reads `confidence` (`0.93`), on v2 it divides the percentage by 100, and on v1 it takes the text
as it comes (checked against ninja on 2 Dec 2026 with the two AI rows).

#### 63. Filter the user and AI lists by deployment or collection without the project

**Labels:** api, usability  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The lists took `deployment` and `collection` without `project` and answered (0 rows on the data of then), while the tables had the project in their path; the
proposal was to check them against what the user can see, or to answer a `400` naming `project`.

**Now (2 Dec 2026).** Without `project` the three lists answer with what the user can see, and nothing else:

| Request | `classifications/` | `user-classifications/` | `ai-classifications/` |
|---|---|---|---|
| (no filter) | 26 | 27 | 2 |
| `?deployment=1` | 4 | 4 | 2 |
| `?collection=1` | 18 | 20 | 2 |
| `?deployment=1` as `plainuser` (no role in any project) | 0 | 0 | 0 |

So the filters are checked against the caller's own rows: a user with no role gets none, as with the list without filters, and no row of another project is given away.

**Proposal.** Nothing more on this issue.

**In the SDK.** On the new API the SDK does not ask for `project` (it raises a `ValueError` that asks for it only on v1 and v2, where the server answers an error that reads as if the deployment did not exist):
checked against ninja, `where(deployment=1)` gives 4, 4 and 2 rows in the three lists.

#### 64. Apply the same filters to the user and AI lists in v1 and v2

**Labels:** api, consistency  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** Worse in the documentation: the schema of the AI list documented only `confidence`, `owner`, `search`, `pk` and `dynamic_attrs`, while the code also applied
`ai_provider`, `species`, `project`, the dates..., so a client generated from the schema could not use them.

**Now (2 Dec 2026).** The three lists (`classifications/`, `user-classifications/`, `ai-classifications/`) declare **the same filters** in the schema, 47 in the classifications list, and each of the other two adds only
what is its own:

| List | Parameters | What it adds to the 47 |
|---|---|---|
| `classifications/` | 47 | |
| `user-classifications/` | 49 | `user`, `feedback` |
| `ai-classifications/` | 51 | `ai_provider`, `confidence`, `user`, `feedback` |

An undeclared parameter is a `400` "Unknown parameter." (#26): `user-classifications/?ai_provider=99` and `?is_feedback=true` on the AI list are refused, not ignored. The shared ones work on both: with `project=1`,
`species=15` gives 3 user rows and 0 AI rows, `sex=female` 3 and 0, `deployment=1` 4 and 2, `rdate_from=2030-01-01` 0 and 0, `owner=true` 27 and 2; `ai-classifications/?ai_provider=99` gives 0.

**Proposal.** Nothing more on this issue.

**In the SDK.** `UnknownFilterWarning` for a filter the server's version does not apply; on the new API the server answers the `400`, with the field in `errors`.

#### 65. Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null`

**Labels:** api, cross-cutting  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** Only the exact text `True` gave Camtrap DP (28 columns); `camtrapdp=true` gave Trapper's format (32 columns), and the schema documented the parameter as a string.

**Now (2 Dec 2026).** The flag is gone and the table has a named choice, `format` (#55):

| Request (`classifications/export/observations/?project=1&file_type=csv`) | Answer |
|---|---|
| `format=camtrapdp` (the default) | `200`, 28 columns |
| `format=trapper` | `200`, 32 columns |
| `format=zzz`, `format=TRAPPER` | `400`, `field: format`, "Input should be 'camtrapdp' or 'trapper'" |
| `camtrapdp=true`, `camtrapdp=True` | `400`, "Unknown parameter." |

The other booleans of the tables are read as booleans in any case (`private_human`, `classified`, `approved`: #47, #58, #59, with a `400` for a value that is not one). "No species" is `null`
in the JSON (the observations of a blank or a human classification have `species: null`) and an empty cell in the CSV, not the text `"None"`.

**Proposal.** Nothing more on this issue (`format` is case-sensitive, which the schema says by listing the two values).

**In the SDK.** `camtrapdp=True` or `False` is sent as `format=camtrapdp` or `format=trapper` on the new API, and as `True`/`False` on v1 and v2 (checked on 2 Dec 2026); `"None"` is read as `None` there.

#### 66. Read the list parameters of the data package (`keywords`, `licenses`, `private_species`)

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 2 and 3 Dec 2026)

**Problem (new API).** Unchanged: a list of keywords fails (`keywords=a&keywords=b` → the package is rejected with `'b'
is not of type 'array'`: only the last value is read, as a string), and `private_species=3` answers a polars error text
(`'is_in' cannot check for List(String) values in Int32 data`).

**Checked again on 2 Dec 2026** on `GET /api/v2/classification-projects/1/packages/` (the route moved from `classifications/package/<pk>/`), which declares **only** `project_pk` in the schema: every option of the
package is undeclared (`keywords`, `licenses`, `private_species`, `format`...). A package with no option is built (`200`, `clear_cache=true` rebuilds it) and every option I tried answers the same bare `400`
"The data package could not be built with these options." with an empty `errors`: `keywords=a&keywords=b`, `keywords=a,b`, `licenses=CC0-1.0`, `licenses=zzz`, `private_species=632`, `private_species=632,3136`, `private_species=abc`,
`private_species=999999`. Only `format=camtrapdp` answers (`200`, "Package available in the cache"). So the list parameters still do not work, and a bad value, an undeclared one and a valid one cannot be told apart (#5).

**Image of 3 Dec 2026.** The description of `GET /api/v2/classification-projects/<id>/packages/` now lists the options of the package: `export_format` (`camtrapdp` or `trapper`), `export_filetype` (`csv.gz` or `parquet`), `approved_only`, `exclude_blank`,
`all_deployments`, `filter_deployments`, `include_events`, `events_count_var`, `trapper_url_token`, `private_human`, `private_vehicle`, `clear_cache`, `get_released` and the metadata (`name`, `version`, `title`...), with "a flag is on for `true`, `1` or `yes`".
`keywords`, `licenses` and `private_species` are not among them, and they still answer the same bare `400 bad_request` ("The data package could not be built with these options.", empty `errors`): an option the package does not take is not told
apart from one with a bad value. The options are only in the description: the schema declares the project and nothing else (no query parameters).

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/classifications/package/1/?keywords=a&keywords=b
→ 400 application/json
{"data":{"message":"Bad request","errors":"[package-error] The data package has an error: descriptor is not valid (The data package has an error: 'b' is not of type 'array' at property 'keywords')","package":null}}

GET /api/v2/classifications/package/1/?private_species=3
→ 400 application/json
{"data":{"message":"Bad request","errors":"'is_in' cannot check for List(String) values in Int32 data","package":null}}
```

**Proposal.** Read them with `query_params.getlist` (repeated parameters, or comma-separated), and `licenses` as names
of licenses.

**In the SDK.** A `ValueError` that says so, before the request. *(On the new API: the SDK reads `/api/v2/` since its
ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the
old routes, which are gone: SDK issue #134.)*

#### 67. Make `release` and `get_released` of the data package work, and never cache two packages for one key

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 3 Dec 2026)

**Problem (new API, 27 Nov build, reproduced on 29 Nov and 2 Dec).** Two requests with `get_released=true` built packages 2 and 3 next to the cached package 1, with the same cache key, and from then on **every** request for the package answered `400`
(`get() returned more than one UserDataPackage -- it returned 3!`), `clear_cache=true` included. Only deleting rows in the admin repaired it.

**Now (image of 3 Dec 2026, `db03280d`: "survive duplicates").** The same sequence on `GET /api/v2/classification-projects/1/packages/` of a project with no package:

| Request, in this order | Answer |
|---|---|
| `clear_cache=true` | `200`, "Package successfully generated and saved to cache." |
| `get_released=true` | `200`, generated (a package of its own: it asks for the latest released one, and there is none) |
| `get_released=true` again | `200` |
| (no option) | `200`, **"Package available in the cache. Set clear_cache=True to rebuild it."** (before: `400`) |
| `clear_cache=true` | `200`, rebuilt |

At the end the table of packages (`accounts.UserDataPackage`) held 2 rows, one per option set, not three for one key: the duplicates do not make the next requests fail any more. (The package of the release itself, `release`, is not an option of the schema's list.)

**Proposal.** Nothing more on this issue; a unique constraint on the key would stop a duplicate from being written.

**In the SDK.** `classification_package.get_project_package()` reads the answer on the new API (checked on 3 Dec 2026: the package is built, then served from the cache, and its ZIP downloaded). On v1 and v2 a duplicate still makes every request fail: delete the rows in the admin.

#### 68. Do not fail the data package of a project with no admin

**Labels:** bug, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 2 and 3 Dec 2026)

**Problem (new API).** The package lists as contributors the admins of the classification project; a project with no admin has none, and the package cannot be built. Not checked on the 1 Dec image: the project of the test data has an admin.

**Example (ninja, 2 Dec 2026).** The roles of classification project 1 were `(sdktest, Admin)`, `(ana, Expert)` and `(luis, Collaborator)`; with the admin role deleted (and restored afterwards):

```text
GET /api/v2/classification-projects/1/packages/?clear_cache=true
→ 400 application/problem+json
{"status": 400, "title": "Bad Request", "detail": "The data package could not be built with these options.", "code": "bad_request", "errors": []}
```

With the admin back, the same request is a `200` ("Package successfully generated and saved to cache."). The answer says nothing about the cause (in the earlier build the log said `FrictionlessException ... [] should be non-empty at property 'contributors'`),
and "with these options" points to the options, when the request had none: a server-side failure answered as a `400` (#5).

On the image of 3 Dec 2026 the answer is the same (`400 bad_request`, empty `errors`, `clear_cache=true`); the schema now says that a `400` "includes a project with nothing to export", which does not tell this case.

**Proposal.** Fall back to the project's owner (or the research project's) when there is no admin, or answer a `400` that names the cause (the project has no admin), in the format of #5.

**In the SDK.** The error adds "give the project an admin role"; the download says when there is no proxy. On the new API `classification_package.get_project_package()` and `download_project_package()` use `classification-projects/<pk>/packages/` since 2 Dec 2026 (checked: the package is built and its ZIP downloaded; `keywords=[...]` is refused
before the request, as the server cannot read lists, #66).

#### 69. Limit the sequences to what the user can see, and fix their `search`

**Labels:** bug, security, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Solved.** A user sees only the sequences of the projects where they have a role, the list is paged, and `deployment` takes pks. Checked on 2 Dec 2026 with the 26 sequences of the test project:

| Request | Answer |
|---|---|
| `GET /api/v2/sequences/` as `sdktest` (admin) and as `luis` (collaborator) | `200`, count 26 |
| the same as `plainuser` (no role in any project) | `200`, count 0 |
| `?deployment=1` | `200`, count 4 |
| `?deployment=1,7`, `?deployment=1&deployment=7` | `200`, count 9 both |
| `?deployment=abc` | `400`, `field: deployment.0`, "A valid integer is required." |
| `?search=x` | `400`, "Unknown parameter." |
| `?page_size=2&page=2` | `200`, `{"page": 2, "pages": 13, "count": 26}` |

The row has `pk`, `sequence_id`, `sequence_uuid`, `created_at` and `resources` (the pks). The `search` of the list is gone: it was the broken filter of the entry, and it is refused now instead of ignored (#26).

**Proposal.** Keep it.

**In the SDK.** `deployment` is sent comma-separated and `resources` without repeats; `search` is warned about on v1 and v2, and on the new API the server refuses it with a `400`.

#### 70. Do not show every account and its email to every user, and let the user list be filtered

**Labels:** security, privacy, api  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** A user who is not staff got `"email": null` for the others and the list had `username` and `search` filters, but it still listed **every account** of the server to every user
(6 of 6 for a user in no project).

**Now (1 and 2 Dec 2026).** The list no longer enumerates the accounts for an ordinary user (the schema says so):

- **Staff and superusers** get the full listing (`sdktest`: 6 accounts, with their e-mail addresses, "ordered by username").
- **Any other caller must send `search` or `username`**, else `400` ("This field is required.", `field: search`), and gets **at most 20 active accounts other than their own**, the exact username first and then the others by username.
- **`email` is `null` except on the caller's own row** (a superuser gets every address).
- **`search`** is "a case-insensitive substring of the username" for them; "a term of one or two characters matches a whole user" only (no browsing by a single letter); **`username`** is the exact username.

Checked as `plainuser`:

| Request | Answer |
|---|---|
| `GET /api/v2/users/` | `400`, `field: search`, "This field is required." |
| `?search=ana`, `?search=Ana` | `200`, `ana` with `email: null` |
| `?search=rp_` | `200`, `rp_staff` and `rp_user`, `email: null` |
| `?search=an`, `?search=a`, `?search=@` | `200`, count 0 (a term this short finds nothing) |
| `?search=ana@example.org` | `200`, count 0 (the e-mail is not searched) |
| `?username=ana` | `200`, 1 row, `email: null` |
| `?username=plainuser` (their own) | `200`, count 0 (their own row is left out) |
| `?foo=1` | `400`, "Unknown parameter." |

**Proposal.** Nothing more on this issue.

**In the SDK.** `users.where()` without `search` or `username` raises the server's `BadRequestError` for an ordinary user (it gives the 6 accounts to staff); `where(search="ana")` and `where(username="ana")` work for everyone (checked against ninja
as `sdktest` and as `plainuser`). The docs show the client-side lookup for v1 and v2, where the list is complete.

#### 71. Order every list by a unique key, so that its pages do not repeat or skip rows

**Labels:** bug, api, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** `?sort_by=pk` paged without repeats, but the **default** order was still not unique (the recording time), so ties could repeat or skip rows when paging, as on v2 (36 rows gave 35 different).

**Now (1 and 2 Dec 2026).** Every `sort_by` of the schema says "Rows that tie are ordered by `pk`", and it is true. Checked on 2 Dec 2026:

- Every list of the new API read in pages of 3 gives each row once: locations (6), deployments (7), resources (26), collections (2), classifications (26), user classifications (27), AI classifications (2), classificators (1), research projects (1),
  classification projects (1), sequences (26), users (6) and species (a page of the search, 180 rows read, 180 different).
- **With ties forced:** `date_recorded` of 20 of the 26 resources set to the same value (and restored afterwards), the resources read in pages of 3 give 26 different rows with the default order, with `sort_by=date_recorded` and with
  `sort_by=date_recorded&reverse=true`.

**Proposal.** Nothing more on this issue.

**In the SDK.** The lists of v1 and v2 (classifications, resources and the resources of a collection, species, user and AI classifications) are read in pages of 500 (one request when it fits), also by `export()`; a longer one drops the
repeated rows and warns (`UnstableOrderWarning`): the rows a page skipped cannot be read. On the new API the SDK sends `sort_by=pk` where the default order is not unique, which is no longer needed.

#### 73. Link each collection of a package to its own classification project

**Labels:** bug  
**Fixed by the SDK:** no (it could do it fully)  
**On the new API:** **Open** (checked on 2 Dec 2026)

**Problem (new API).** A package can define several collections, each with its own `project_id`; the process links **every** collection of the package to the project of the **last** one (the `project_id` of the others is checked but not used).

**Example (ninja, 2 Dec 2026).** One package (`tmp73_pkg.yaml` and `.zip`) with two collections, uploaded with `TusUploader` and processed with `POST /api/v2/collections/process/` (`200`, a task), in a test instance with two classification projects (1, the
real one, and a temporary one, 3):

```text
collections:
  - name: tmp73 A   project_id: 1   (deployment don01-2024a, one image)
  - name: tmp73 B   project_id: 3   (deployment sm02-2024a, one image)

ClassificationProjectCollection rows after the task:
  (link 5, project 3, "tmp73 A")      <- should be project 1
  (link 6, project 3, "tmp73 B")
```

Both collections were created, and both linked to project 3. The temporary project, the two collections and their resources were deleted afterwards.

**Proposal.** Keep the `project_id` per collection definition: link each collection to its own project (and refuse the package, with an error naming the collection, when a project does not exist or the user may not use it).

**In the SDK.** The docstring of `collections.trigger_collection()` says to put one collection per package, which avoids it (the SDK itself builds packages of one collection).

#### 74. Do not drop rows from a list when its cached count is stale (v1)

**Labels:** bug, cache  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** Not checked with stale data: the count of the location list matched its rows. The paginator is a new one (`common/pagination.py`). (On v1 a stale count cut the list: the rows past the cached number of pages were never given.)

**Now (2 Dec 2026).** Checked with a stale cache: a seventh location created with the ORM while the list was cached (6 rows, 2 pages of 3):

| Request (`locations/?page_size=3`) | Answer |
|---|---|
| before | page 1 `[6, 5, 4]`, page 2 `[3, 2, 1]`, `count: 6`, `pages: 2` |
| after creating location 11 (cached) | page 1 `[11, 6, 5]`, page 2 `[4, 3, 2]`, **page 3 `[1]`**; the pagination still says `count: 6`, `pages: 2` |
| `clear_cache=true` | `count: 7`, `pages: 3` |
| after deleting it (cached) | `count: 7`, `pages: 3`, page 3 `[]`; with `clear_cache=true`, `count: 6`, `pages: 2` |

So **no row is dropped**: the page is cut from the real rows, and the one past the cached last page is still given. What stays stale is the `count` and `pages` (#78).

**Proposal.** Nothing more on this issue; see #78 for the count.

**In the SDK.** `where()` and `get_all()` read all 7 rows with the stale count (checked against ninja on 2 Dec 2026). `classification_projects.create()` returns the project it created; on v1 the docs say not to look it up in the list right after.

#### 75. Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2)

**Labels:** bug, data integrity  
**Fixed by the SDK:** yes  
**On the new API:** **Partly** (checked on 2 Dec 2026)

**Problem (new API, 27 Nov build).** The import validated the table but not the shape of `bboxes`: a row in the v1 shape (`[[0.1,0.1,0.2,0.2]]`) was imported, and the box broke every export of the project as on v2.

**Now (1 and 2 Dec 2026).** The shape is validated, and the database refuses a wrong one (#56). Imported on 2 Dec 2026 as `POST /api/v2/classifications/import/` (`project_id=1`, `overwrite=true`) with one row whose `bboxes` is:

| `bboxes` | Answer |
|---|---|
| `abc` | `400`, `field: bboxes`, `row: 2`, `location: file`, "Type error in the cell "abc" in row "2" and field "bboxes"..." |
| `{"x":1}`, `[0.1, 0.1]` | `400`, the same, per cell |
| `[[0.1,0.1,0.2,0.2],[0.3,0.3,0.1,0.1]]` (two boxes in one row) | `400`, the same |
| `[[0.1,0.1,0.2,0.2]]` (one box, nested) | `201`: accepted and stored **flat**, `[0.1, 0.1, 0.2, 0.2]` |
| `[0.1,0.1,0.2,0.2]` (flat) | `201`, stored |
| `[2,2,2,2]`, `[-1,0,0.1,0.1]` | `201`: **accepted**, the range is not checked |

All the tables still answered `200` with such a box stored (#56). The imported rows were replaced by the original table afterwards (same 26 observations).

**What is still open.** The range of a box (0 to 1, "normalised") is not checked: a box of `[2,2,2,2]` or with a negative value is stored. It is the one case the database check does not catch either.

**Proposal.** Reject a value outside 0 to 1 on import (and in the database check).

**In the SDK.** `classification_results.import_classifications()` checks the `bboxes` column before sending (`check_table=True`): one flat box per row on v2 and the new API, a list of boxes on v1, valid JSON on both; otherwise `ValueError`
naming the rows. It does not check the range.

#### 76. Let the experts and collaborators of a classification project import their classifications, or say why not

**Labels:** api, permissions, errors  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 3 Dec 2026)

**Problem (new API, 27 Nov build).** An expert of the project (`ana`) got `400 {"data": {"message": "Bad request", "errors": {"project": []}}}`: an empty list of errors, where v1 and v2 at least said "Select a valid choice". The schema says that only the owner, an admin or a superuser may import.

**Now (image of 3 Dec 2026, `db03280d`).** The refusal says what it is and names the role needed:

```text
POST /api/v2/classifications/import/   project=1, a valid table
  as sdktest (admin)                     → 201, the task
  as ana (expert), luis (collaborator), plainuser (no role)
                                         → 403 application/problem+json
{"status": 403, "title": "Forbidden", "detail": "Only the project's owner or an admin may import classifications.", "code": "permission_denied", "errors": []}
```

Whether experts and collaborators **should** be able to import their own classifications (the first half of the proposal) is a design decision that was not taken: the answer is now the second half, a `403` that names the role needed.

**Proposal.** Nothing more on this issue; an expert import of their own classifications (approval left to the admins) stays an option.

**In the SDK.** `import_classifications()` raises `ForbiddenError` with `status=403`, `code="permission_denied"` and the message above (checked against ninja as the four accounts), and adds that Trapper accepts the import only from an admin of the project. The form of the new API takes `project` and `ai_provider`: the SDK sends them with
those names there. *(No workaround for the permission itself: an admin has to import, or give the role.)*

#### 77. Page the lists of sequences, the classifications map and the resources of a location

**Labels:** api, performance  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Solved** (checked on 3 Dec 2026)

**Problem (new API, 27 Nov build).** The sequences were paged. `resources/location/<pk>/` was gone, and `classifications/map/` still answered one plain list with every row (26 with `page_size=3`), documented as unpaginated.

**Now (image of 3 Dec 2026).** No list is unpaginated any more:

| Request | Answer |
|---|---|
| `GET /api/v2/sequences/?page_size=3&page=2` | `200`, `{"page": 2, "pages": 9, "count": 26}` |
| `GET /api/v2/resources/?page_size=3&page=2` | `200`, `{"page": 2, "pages": 9, "count": 26}` |
| `GET /api/v2/classifications/map/`, with or without `page_size` | `404` (the route is gone; `classifications/` is the paged list with the same rows and filters, #54) |
| `GET /api/v2/resources/location/1/`, `GET /api/v2/locations/1/resources/` | `404` (the resources of a location are those of its deployments: `resources/?deployments=...`, #35) |

**Proposal.** Nothing more on this issue.

**In the SDK.** On the new API `client.classifications_map` raises `UnsupportedVersionError` (use `classification_results.where(project=...)`, which is paged), and `resources.where_by_location()`, `get_by_location()`, `get_all_by_location()` and `find_by_location()` read the
resources of the deployments of the location, through `?deployments=` (checked against ninja on 3 Dec 2026: location 1 gives its 7 resources, one that does not exist none, and a resource of another location is a `NotFoundError`); on v1 and v2 they use their own routes, and the map is read as one page, as before.

#### 78. Refresh the cached count of a list when rows are added

**Labels:** bug, cache, cross-cutting  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 3 Dec 2026)

**Problem (new API).** Seen on 29 Nov: after an import added a user classification, `user-classifications/` answered
`count: 6` and returned 7 rows (the page is sliced with the real queryset, as on v2). Lists have a `clear_cache`
parameter now, which a client has to know about.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/user-classifications/?page_size=50   (just after an import added one)
→ 200 {"pagination": {"page": 1, "page_size": 50, "pages": 1, "count": 6}, "results": [... 7 rows ...]}

Today, with the cache expired: GET /api/v2/locations/ → count 6, rows read 6.
```

**Checked again on 3 Dec 2026 (image of `107a948d`)**, with a location created with the ORM while the list was cached (`GET /api/v2/locations/?page_size=3`): the rows are right and the count is not.

| Request | Answer |
|---|---|
| before | page 1 `{"pages": 2, "count": 6}`, `[6, 5, 4]` |
| after creating location 7 | page 1 `{"pages": 2, "count": 6}`, `[7, 6, 5]`; **page 3** `{"pages": 2, "count": 6}`, `[1]` |
| the same list as `luis` | `{"pages": 2, "count": 6}` |
| `?clear_cache=true` | `{"pages": 3, "count": 7}` (the schema: "Any non-empty value recomputes the cached row count of this query for the caller") |

The rows are never lost (the page is cut from the real rows, #74), so a client that reads past `pages` gets every row. What is stale is the number (`count`, `pages`): a client that trusts `pages` or shows a total says 6 when there are 7, until the cache expires or the caller passes `clear_cache`.

**Proposal.** Bump a version per model (or per list) when a row is created or deleted, as the project version does, or
do not cache counts this small; and slice the page with the real queryset, not the cached count (as v2 does).

**In the SDK.** `get_all()`, `where()` and `export()` keep asking for the next page while the last one came back full,
past the `pages` the server gives, until a page is short, empty or a `404`: on v2 they get every row (before, they
stopped at `pages` and lost the last ones). A count read from `pagination` can still be low. *(On the new API: the SDK
reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the
new API yet and calls the old routes, which are gone: SDK issue #134.)*

#### 79. Page large lists with a cursor

**Labels:** enhancement, api, performance  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open** (checked on 3 Dec 2026)

**Problem (new API).** The new paginator keeps page numbers (`?page=`, `page_size` capped at 500) and adds `sort_by`,
which with `sort_by=pk` stops the repeats of an unstable order (#71), and `all_filtered=true`, which returns only the
matching primary keys (all of them, in one answer). Neither is a cursor: a client that wants the rows still reads page
after page with growing offsets, and a row added or deleted during the read shifts every later page.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/species/?page_size=500&page=1    → 200 in 0.091 s
GET /api/v2/species/?page_size=500&page=26   → 200 in 0.111 s
GET /api/v2/species/?page_size=500&page=53   → 200 in 0.129 s
(26,457 species, 53 pages; median of three requests each)

GET /api/v2/species/?all_filtered=true
→ 200 [17513, 23084, 4670, 16902, 6087, 1762, ...]   (every pk at once, no rows)
```

**Checked again on 3 Dec 2026 (image of `107a948d`).** Same paginator, with two changes:

| Request | Answer |
|---|---|
| `species/?page_size=500&page=1`, `page=26`, `page=53` (of 53, 26,457 species, `sort_by=id`; median of three) | `200`, 0.027 s, 0.031 s and 0.028 s: the depth does not show at this size (earlier 0.09 to 0.13 s) |
| `?all_filtered=true` (`species/`, `locations/`) | `400`, "Unknown parameter.": **it was removed** (it returned every matching pk in one answer) |
| `?after=100&limit=5`, `?cursor=abc`, `?limit=5`, `?offset=5` | `400`, "Unknown parameter.": there is no cursor |
| `?page_size=501` and `?page_size=0` | `200`, silently `page_size` 500 and 10 (#83) |

The shift is real. Reading `locations/?page_size=3&sort_by=id&reverse=true` (newest first): page 1 gives `[6, 5, 4]`; a location is created; page 2 gives `[4, 3, 2]`: row 4 is **read twice** (and the new one is never read). The same happens in the other direction when a row is deleted: one row is skipped.

**Proposal.** A **cursor by key** for the lists that can be large (classifications, user and AI classifications, resources, species, sequences): `?after=<id>&limit=<n>`, answered with the rows with `id` greater than `after`, in `id` order, and a `next`
link to the following page (or none at the end). Keep `page` for the web grids if they need it, and give the limit a documented maximum (#83).

*Why it fixes it.* The rows are asked for by what the client already read, not by position, so a row added or deleted while it reads cannot shift the next page: nothing is read twice and nothing is skipped (the case of this entry). The cursor needs no `count`
either, which removes the stale number of #78.

*Is it efficient?* Yes, and more than page numbers. The cursor is `WHERE id > <after> ORDER BY id LIMIT <n>`: the database goes straight to `<after>` in the primary-key index and reads the next `<n>` rows, so it costs the same at any depth. A page number is an `OFFSET`:
the database has to walk and discard every row before the page, so the cost grows with the position (and `COUNT(*)`, which the paginator also needs, is expensive on a big table, which is why it is cached, #78). With the 26,457 species of the test instance the difference does not show
(about 28 ms from page 1 to page 53); it would on a table of hundreds of thousands of rows. What the cursor keeps for sure at any size is the correctness above. Conditions:

- The order must be unique and indexed: `id` is both. To order by another column that repeats (a date), the cursor has to carry the column **and** the `id` (`(date, id) > (last date, last id)`), with a composite index, or it stops being fast.
- A filter that the index does not cover can make the database read more rows than it returns; `OFFSET` has the same cost.
- A client cannot jump to "page 40"; for that, the page numbers stay.

*Other ways, and why not.* An **opaque cursor** (the server returns a `next` token, as Stripe and GitHub do) is the same idea and lets a list be ordered by any field without the client knowing how; it is a good way to write it. A **complete export file** in one request (the `export/` routes, `csv.gz` or `parquet`) gives a
consistent copy, but it cannot be read in parts, and those routes download the Camtrap DP schema from GitHub on each request (#57). An **`as_of`** instant that makes the server ignore what was created or deleted after it would keep the page numbers, but needs the deletion dates, which Trapper does not keep.
Leaving the numbered pages with a unique order (`sort_by=id`, what the SDK does) works while the data does not change during the read.

*This is not a bug of Django or of Django Ninja:* `OFFSET` pagination behaves like this in any framework; Trapper chose its paginator (`common/pagination.py`), and a cursor is a plain filter on the key, so Django can do it without anything special.

**In the SDK.** Lists that can be long are read in pages of 500 (one request when the list fits) and the repeated rows
of an unstable order are dropped with an `UnstableOrderWarning` (#71); on the new API it sends `sort_by=id`. The rows a
page skipped cannot be read, and the number of requests cannot be reduced. *(On the new API: the SDK reads `/api/v2/`
since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and
calls the old routes, which are gone: SDK issue #134.)*

#### 80. Give clients a transition when routes are removed, and version the API

**Labels:** api, compatibility  
**Fixed by the SDK:** partly (no more can be done on the client)  
**On the new API:** **Open**

**Problem (new API).** The new API has a version in its prefix, `/api/v2/`, but the 27 Nov image **removed every old
route at once** (the DRF API is gone): `/media_classification/api/...`, `/geomap/api/...`, `/storage/api/...`, and also
`/api/cs/version/`, the route clients used to find out the version (it moved to `/api/v2/cs/version/`). There was no
transition: no period with both, no redirect, no `Deprecation` header. Every client written for v1 or v2 stops working,
and one that detects the version as the SDK did (old version route first) concludes it is talking to a v1 server. Within
the new API, six operations were removed between the images of 18 and 27 Nov (`collections/map/`, `resources/location/`,
the `GET` invitations). It is also not said whether `v2` is the version of Trapper (2.x) or of the API contract.

**Example (ninja, 27 Nov build).**

```text
GET /media_classification/api/classifications   (old route)
→ 404 text/html  (HTML page: Page not found (404))

GET /api/cs/version/
→ 404 text/html  (HTML page: Page not found (404))

GET /api/v2/cs/version/
→ 200 application/json
{"version":"2.0.0a4"}
```

**Proposal.** A versioning policy written down and applied: (1) say what `v2` in `/api/v2/` stands for, the version of
the API contract or of Trapper, and what the next breaking change will be called; (2) once released, change `/api/v2/`
only by adding (new routes, new optional fields); (3) before removing or renaming a route, serve both for a stated
period, mark the old one with `Deprecation` and `Sunset` headers and a link to the replacement, and list it in a
changelog of the API; (4) keep one stable route that tells a client the version of the server and of the API (the old
`/api/cs/version/`, or a `GET /api/` that answers `{"trapper": ..., "api": ...}`) at the same path in every version.

**In the SDK.** It detects the version at run time (`api/cs/version/`, then `storage/api/upload-auth/`, then
`api/v2/probe/auth/`) and keeps one table of routes per version, so it can follow changes once it knows them; it raises
`UnsupportedVersionError` for a route a version removed. It cannot know of a removal in advance. *(On the new API: the
SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect
the new API yet and calls the old routes, which are gone: SDK issue #134.)*

#### 81. Do not put exception texts in error responses

**Labels:** bug, api, errors  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On the new API:** **Open**

**Problem (new API).** Unchanged, and one more: a data package for a project with no approved classification answers an
`AttributeError` text, which says neither that there is nothing to export nor what to do.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/classifications/package/1/   (a project with nothing approved)
→ 400 application/json
{"data":{"message":"Bad request","errors":"'NoneType' object has no attribute 'get_download_url'","package":null}}

GET /api/v2/classifications/package/1/?private_species=3
→ 400 application/json
{"data":{"message":"Bad request","errors":"'is_in' cannot check for List(String) values in Int32 data","package":null}}

GET /api/v2/classifications/package/1/   (#67)
→ 400 application/json
{"data":{"message":"Bad request","errors":"get() returned more than one UserDataPackage -- it returned 3!","package":null}}
```

**Proposal.** Catch the exceptions of the package builder and of the table views, log them with a request id, and answer
a message written for the client (`"keywords must be a list"`, `"no approved classification matches"`, `"two cached
packages for this request; ask an administrator"`) with a stable error code; never the text of a Python or polars
exception.

**In the SDK.** For the cases it knows (#66, #67, #68) the SDK adds an explanation to the error or refuses the parameter
before sending it; the others reach the caller as they come. *(On the new API: the SDK reads `/api/v2/` since its ninja
phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the old
routes, which are gone: SDK issue #134.)*

#### 82. Reject unknown values of the classification import flags

**Labels:** bug, api  
**Fixed by the SDK:** yes  
**On the new API:** **Solved** (checked on 3 Dec 2026)

**Problem (new API, 27 Nov build).** The import documented its flags (`approve`, `import_bboxes`, `import_expert_classifications`, `import_ai_classifications`, `overwrite`) as on for `true`, `1`, `yes` or `on`; anything else was read as off **without an error**: `approve=maybe` was accepted, the import ran and nothing was approved.

**Now (image of 3 Dec 2026, `db03280d`).** The flags are booleans, declared in the schema of the form ("a flag takes `true` or `false`, or `1`, `0`, `yes`, `no`, `on`, `off`, in any letter case"), and a value that is not one is a `400`:

```text
POST /api/v2/classifications/import/   (project=1, file=<a valid table>, approve=maybe)
→ 400 application/problem+json
{"status": 400, "code": "validation_error", "errors": [{"field": "approve", "location": "body", "message": "Must be a valid boolean."}]}
```

Any other field (`project_id`, the old name) is a `400` "Unknown parameter." too, so a typo cannot change what the import does.

**Proposal.** Nothing more on this issue.

**In the SDK.** `import_classifications()` takes Python booleans and sends them in the form Trapper reads, so a wrong value cannot be sent by mistake; on the new API it sends the fields as `project` and `ai_provider`.

#### 83. Say when `page_size` is capped

**Labels:** api, usability  
**Fixed by the SDK:** yes  
**On the new API:** **Open**

**Problem (new API).** As on v2. The OpenAPI schema does not give the maximum either, while it does reject other
out-of-range values (`page=0` is a `400`).

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/species/?page_size=5000
→ 200 {"pagination": {"page": 1, "page_size": 500, "pages": 53, "count": 26457}, ...}   (500 rows)

GET /api/v2/species/?page=0
→ 400 {"page": ["Ensure this value is greater than or equal to 1."]}
```

**Proposal.** Document the maximum in every list (in the OpenAPI schema as `maximum: 500`), and either answer `400` for
a larger value or keep capping it but say so (the `page_size` of the answer already shows the value used; a `Warning`
header or a note in the docs is enough).

**In the SDK.** It never asks for more than 500 and reads the rest in further pages. *(On the new API: the SDK reads
`/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API
yet and calls the old routes, which are gone: SDK issue #134.)*

#### 84. Publish the API schema without login

**Labels:** api, documentation  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On the new API:** **Open**

**Problem (new API).** As on v1 and v2: `/api/v2/openapi.json` answers `401` without credentials. The new schema is much
better (every operation is described), which makes it more useful to publish.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/openapi.json   (no credentials)
→ 401 application/json
{"detail": "Authentication credentials were not provided."}

GET /api/v2/openapi.json   (with a token)
→ 200 application/json   (108 paths, 119 operations, 132 schemas)
```

**Proposal.** Serve the schema and its docs page to anonymous users (it describes the API, it does not expose data), and
publish the schema of each release with Trapper's documentation, so that clients can be generated and checked against it
before connecting to a server.

**In the SDK.** None: the SDK's tables of routes and schemas are written by hand from the servers. *(On the new API: the
SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect
the new API yet and calls the old routes, which are gone: SDK issue #134.)*

#### 85. Check the species of an import against the project's classificator

**Labels:** bug, data integrity  
**Fixed by the SDK:** no (it could do it partly)  
**On the new API:** **Open**

**Problem (new API).** The import validates `scientificName` against a list built from the **file itself**: the names in
the table that exist anywhere in the species table (26,457 taxa), plus *Homo sapiens* (`classification_import.py`,
`get_species()` and `get_schema()`). The project's classificator is not consulted. So a species the project does not use
(*Capreolus capreolus*, which is not among the 9 of the classificator) passes the validation, and the error for an
unknown name lists as "valid" only the names of that same file, which reads as if the classificator had those species.

**Example (ninja, 27 Nov build).**

```text
POST /api/v2/classifications/import/   (project_id=1; rows: Capreolus capreolus, and Vulpes vulpes with sex "unknownsex")
→ 400 ... only one error:
   sex | The cell "unknownsex" ... constraint "enum" is "['female', 'male']"
   (nothing about Capreolus capreolus, which is not in the classificator)

POST /api/v2/classifications/import/   (rows: Unicornus fakeus, and Vulpes vulpes)
→ 400 ... scientificName | The cell "Unicornus fakeus" ... constraint "enum" is "['Homo sapiens', 'Vulpes vulpes']"
   (the "valid" list is the file's own names, not the 9 species of the classificator)
```

**Proposal.** Validate `scientificName` against the species of the project's classificator (and its tracked species), as
the web form does, and name them in the error. If a species outside it must be importable (an AI model with more
classes, for example), make that an explicit option of the import.

**In the SDK.** None. The SDK could check the names before sending if the classificator's species were readable through
the API, which they are not (#15). *(On the new API: the SDK reads `/api/v2/` since its ninja phase 1, written against
the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the old routes, which are gone: SDK
issue #134.)*

#### 86. Expose AI providers, pipelines and runs through the API

**Labels:** enhancement, api, ai  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On the new API:** **Open**

**Problem (new API).** The 27 Nov image replaced the callbacks with **AI pipeline runs**: a pipeline (an ordered list of
stages, each a model with its settings) is selected by a classification project, a run is submitted to the "AI Manager"
and Trapper polls it every 10 seconds (`submitted → running → importing → done | partial | failed | canceled`),
importing batches as they finish. All of it is in the admin: the OpenAPI schema has **no route** for providers,
pipelines or runs, so a script cannot start an AI run on new media or know when it has finished. The AI row names its
provider by name (`"ai_provider": "DeepFaune Classifier v1.2"`) and not by run or model version.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/ai/pipelines/
→ 404 text/html

GET /api/v2/ai-classifications/?page_size=1
→ 200 {..., "ai_provider": "DeepFaune Classifier v1.2", ...}   (no pk, no run, no model version)
```

**Proposal.** Read routes for the AI providers and models (`GET /api/v2/ai/providers/`, with each model's name, version
and classes) and the pipelines (`GET /api/v2/ai/pipelines/`); `POST /api/v2/ai/runs/` to start a run on a project (and a
filter of its media), `GET /api/v2/ai/runs/<pk>/` for its state, batches and errors, and `POST .../cancel/`. Each AI
classification should then say which run, model and version produced it (see #61).

**In the SDK.** The SDK reads the AI classifications and filters them by `ai_provider` (a pk it cannot list); it cannot
start or follow an AI run. *(On the new API: the SDK reads `/api/v2/` since its ninja phase 1, written against the 18
Nov image; on the 27 Nov image it does not detect the new API yet and calls the old routes, which are gone: SDK issue
#134.)*

#### 87. Name the routes of the API consistently

**Labels:** api, consistency  
**Fixed by the SDK:** yes  
**On the new API:** **Open**

**Problem (new API).** The new API has one prefix and always a trailing slash, but its names were ported from the old
routes with their inconsistencies, and it is the moment to fix them before clients depend on them (#80):

- the same kind of thing named two ways: `research/projects/` (a namespace and a plural) and `classification-projects/`
  (one hyphenated noun);
- a project's collections keyed by the **link** pk: `classification-projects/<pk>/collections/<project_collection_pk>/`
  (#51), and the resources of a project's collection under yet another name,
  `classification-collections/<pk>/resources/`;
- the tables of a project hang from `classifications/` with the project's pk in the path:
  `classifications/results/<project_pk>/`, `classifications/media/<project_pk>/`,
  `classifications/package/<project_pk>/`;
- verbs in the paths instead of HTTP methods: `cs-classifications/<slug>/classify/<pk>/delete/` (a `DELETE`),
  `teams/create/` (a `POST`), `teams/<id>/members/invite/`, `.../members/leave/`, `cs/<slug>/create-upload/`;
- `snake_case` next to `kebab-case`: `update_timestamps`, `share_deployments`, `available_for_sharing`,
  `classify_video`, `public_stats`, but `refresh-cache`, `mark-as-favorite`, `request-new-species`.

**Example (ninja, 27 Nov build).**

```text
GET  /api/v2/research/projects/1/collections/
GET  /api/v2/classification-projects/1/collections/2/          (2 is the pk of the link, not of the collection)
GET  /api/v2/classification-collections/2/resources/
GET  /api/v2/classifications/results/1/                        (1 is a classification project)
DELETE /api/v2/cs-classifications/<slug>/classify/<pk>/delete/
POST /api/v2/teams/create/
PUT  /api/v2/cs-deployments/<slug>/<pk>/update_timestamps/     vs   POST /api/v2/cs/<slug>/dashboard/refresh-cache/
(from the OpenAPI schema of the 27 Nov image)
```

**Proposal.** Agree on a few rules and apply them to the whole of `/api/v2/` before it is released (after that, renaming
breaks clients, #80): (1) plural nouns, `kebab-case`, the same name for the same thing (`research-projects/` and
`classification-projects/`); (2) sub-resources under their parent and keyed by their own pk
(`classification-projects/<pk>/collections/<collection_pk>/`, #51); (3) the tables of a project under the project
(`classification-projects/<pk>/results/`, `.../media/`, `.../package/`); (4) actions as HTTP methods on the resource
(`DELETE .../classifications/<pk>/` instead of `.../classify/<pk>/delete/`, `POST teams/` instead of `teams/create/`),
and a verb only for a real action that is not a create, update or delete (`.../approve/`).

**In the SDK.** Each component knows the routes of each version, so a client of the SDK does not see the names; the
SDK's tables of routes grow with every inconsistency. *(On the new API: the SDK reads `/api/v2/` since its ninja phase
1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the old routes,
which are gone: SDK issue #134.)*

#### 88. Remove the operations that do nothing

**Labels:** api, cleanup  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On the new API:** **Open**

**Problem (new API).** The new API ported the same two routes with the four methods each, and its own schema says that
half of them do nothing useful: the `DELETE` without a pk "always" answers `400`, and the `GET`, `POST` and `PUT` with a
pk **ignore the pk** (the `GET` lists every sample of the deployment). A client generated from the schema gets eight
methods where four exist.

**Example (ninja, 27 Nov build).**

```text
(summaries in the OpenAPI schema of the 27 Nov image)
DELETE /api/v2/cs/{cs_project_slug}/media/calibration/        "Delete without a primary key (always 400)"
GET    /api/v2/cs/{cs_project_slug}/media/calibration/{pk}/   "List a deployment's calibration samples (the pk is ignored)"
POST   /api/v2/cs/{cs_project_slug}/media/calibration/{pk}/   "Create a calibration sample (the pk is ignored)"
PUT    /api/v2/cs/{cs_project_slug}/media/calibration/{pk}/   "Update a calibration sample (the pk is ignored)"
```

**Proposal.** Serve only the operations that mean something: `GET`/`POST` on the collection route (`.../calibration/`,
with the deployment as a filter) and `GET`/`PUT`/`DELETE` on the item route (`.../calibration/<pk>/`), so that a `PUT`
without a pk or a `DELETE` of the collection cannot be sent, and the schema does not list operations that cannot work.

**In the SDK.** The SDK does not cover the citizen science API. *(On the new API: the SDK reads `/api/v2/` since its
ninja phase 1, written against the 18 Nov image; on the 27 Nov image it does not detect the new API yet and calls the
old routes, which are gone: SDK issue #134.)*

#### 89. Describe the error answers and the CSV answers in the API schema

**Labels:** api, documentation  
**Fixed by the SDK:** no (only Trapper can fix it)  
**On the new API:** **Partly**

**Problem (new API).** Better, not complete: the descriptions of the operations say in words which errors they answer
("404 for an unknown project...", "400 with the form errors"), but only 11 of the 119 operations declare a 4xx answer in
the schema, and the six operations that answer CSV (the locations and deployments exports, the results, AI results,
media and trap-rate tables) declare a `200` with **no content type at all**.

**Example (ninja, 27 Nov build).**

```text
GET /api/v2/openapi.json   (with a token)
→ 119 operations: 11 declare a 4xx answer, 108 none
→ GET /api/v2/classifications/results/{project_pk}/   responses: {"200": {"description": "OK"}}   (no content: the answer is a gzipped CSV)
→ GET /api/v2/deployments/export/                     responses: {"200": {"description": "OK"}}   (a gzipped CSV)
```

**Proposal.** Declare in the schema, for every operation, the error answers it can give (`400`, `401`, `403`, `404`,
`409`) with the one error shape (#5), and for the tables and exports their real media type (`text/csv`, gzip) and their
columns; then a generated client knows what it will receive, and the docs page shows it.

**In the SDK.** The SDK's error classes and its CSV row models are written by hand from what the servers answered. *(On
the new API: the SDK reads `/api/v2/` since its ninja phase 1, written against the 18 Nov image; on the 27 Nov image it
does not detect the new API yet and calls the old routes, which are gone: SDK issue #134.)*

---

## Summary

The columns **v1**, **v2** and **ninja** say whether that version has the problem: *yes*, *no*, *partly*, or *?* when it
was not checked there, and for ninja also *solved* and *worse* (v1 1.7.4, v2 2.0.0a2 on the old routes, ninja the
`refactor-api-ninja` image of 27 Nov 2026, checked on 29-30 Nov). **SDK can** says whether the SDK can make up for it on
the client (by another route, a web form, a client-side filter or join, one more request): *yes*, *partly*, or *no* when
only Trapper can fix it. **SDK does** says whether it does it today (*partly*: it warns, explains the error or does part
of it; a note in the docs is *no*). How it does it is in *What the SDK does, entry by entry*, below.

| # | Title | Area | v1 | v2 | ninja | SDK can | SDK does |
|---|---|---|---|---|---|---|---|
| 1 | Add an endpoint to create research projects | research | yes | yes | **dropped** | yes | **no, by decision** |
| 2 | Add update and delete endpoints for research projects | research | yes | yes | **dropped** | yes | no, by decision |
| 3 | Return every research project field from the API | research | yes | yes | **solved** | partly | no |
| 4 | Let owners see their own pending research projects | research | yes | yes | **dropped** | partly | partly |
| 5 | Answer rejected create/update requests with a JSON `400` | cross-cutting | yes | ? | partly | partly | partly |
| 6 | Manage research project roles and collections through the API | research | yes | yes | yes | yes | no |
| 7 | Add create endpoints for classification projects and classificators | media_classification | yes | yes | **dropped** | yes | yes |
| 8 | Import locations and deployments through the API | geomap | yes | yes | yes | yes | yes |
| 9 | Expose the outcome of asynchronous imports | cross-cutting | yes | yes | yes | partly | partly |
| 10 | Answer an invalid classification import with a `400` and the report | media_classification | yes | yes | solved | partly | partly |
| 11 | Reject a blank `timezone` and `research_project` on import | geomap | yes | ? | solved | yes | yes |
| 12 | Accept token authentication for every write operation | cross-cutting | yes | yes | partly | yes | yes |
| 13 | Do not delete on a `GET` request | media_classification | yes | ? | solved | partly | partly |
| 14 | Return primary keys, not names, for the related objects of a classification project | media_classification | yes | yes | partly | yes | yes |
| 15 | Return the species and standard attributes of a classificator | media_classification | yes | yes | **solved** | partly | no |
| 16 | Reject unknown species when saving a classificator | media_classification | yes | ? | solved | yes | no |
| 17 | Approve or reject a pending research project through the API | research | yes | yes | **dropped** | partly | no, by decision |
| 18 | Filter research projects by name, status and keyword, and reject unknown filters | research | yes | yes | partly | yes | partly |
| 19 | Expose the valid values of the research project choice fields | research | yes | yes | partly | yes | yes |
| 20 | Return the primary keys of the owner and the members of a research project | research | yes | yes | solved | partly | partly |
| 21 | Use one URL convention, and answer API paths with JSON | cross-cutting | yes | yes | partly | yes | yes |
| 22 | Create, update and delete locations through the API | geomap | yes | yes | yes | partly | partly |
| 23 | Return every field of a location, and its related objects as keys | geomap | yes | yes | **solved** | yes | no |
| 24 | Return the coordinates of a location as numbers | geomap | yes | yes | partly | yes | yes |
| 25 | Filter the list of locations by area | geomap | yes | partly | solved | yes | yes |
| 26 | Reject the filters and the ordering the list does not apply | cross-cutting | yes | yes | **solved** | partly | partly |
| 27 | Create, update and delete deployments through the API | geomap | yes | yes | yes | partly | partly |
| 28 | Return every field of a deployment, and its related objects as keys | geomap | yes | yes | **solved** | yes | no |
| 29 | Give `session`, `array` and the bait type their own columns in the deployment export | geomap | ? | yes | **solved** | yes | yes |
| 30 | Write the dates of a deployment in one format | geomap | yes | yes | solved | yes | yes |
| 31 | Answer an empty export with an empty CSV, not a `400` | cross-cutting | yes | yes | solved | partly | partly |
| 32 | Filter the list of deployments by collection | geomap | yes | yes | partly | yes | yes |
| 33 | Filter the list of deployments by area in every version | geomap | yes | partly | solved | yes | yes |
| 34 | Create, update and delete resources through the API | storage | yes | yes | yes | partly | no |
| 35 | Return every field of a resource, and its related objects as keys | storage | yes | yes | solved | partly | partly |
| 36 | Serve the files of a resource with the API token | storage | yes | yes | yes | yes | yes |
| 37 | Do not answer `deployment__isnull` with a `500` | storage | yes | yes | solved | yes | yes |
| 38 | Read every list filter of a resource the same way | storage | yes | yes | partly | yes | yes |
| 39 | Do not turn every model field of a resource into a filter | storage | yes | yes | partly | partly | no |
| 40 | Add an export endpoint for resources | storage | yes | yes | yes | yes | yes |
| 41 | Download a set of resources through the API, asynchronously and by filters | storage | yes | yes | yes | partly | partly |
| 42 | Create, update and delete collections, and add or remove their resources, through the API | storage | yes | yes | yes | partly | no |
| 43 | Return every field of a collection, and how many resources it has | storage | yes | yes | solved | partly | partly |
| 44 | Give the collection endpoints one shape | storage | yes | yes | solved | yes | yes |
| 45 | Reject a collection `status` that does not exist | storage | yes | yes | solved | yes | yes |
| 46 | Create a collection from a package through the API, and follow the task | storage | yes | yes | partly | partly | partly |
| 47 | Read the boolean parameters of the media table as booleans | media_classification | yes | yes | solved | yes | yes |
| 48 | Answer an empty media or results table with an empty list, not a `400` | media_classification | yes | yes | solved | partly | partly |
| 49 | Let the media table be read in pages | media_classification | yes | yes | partly | partly | partly |
| 50 | Say in the media table what each image shows, and fill `exifData` | media_classification | yes | yes | yes | yes | no |
| 51 | Filter by the collection's own pk, not by its link to the classification project | media_classification | yes | ? | solved | yes | yes |
| 52 | Make `private_species` of the media table work | media_classification | yes | yes | solved | yes | yes |
| 53 | Create, update and approve classifications through the API | media_classification | yes | yes | yes | partly | partly |
| 54 | Return in the classification list the fields the results table has | media_classification | yes | yes | solved | yes | yes |
| 55 | Document the format of the results table that can be imported, and what `observationID` is | media_classification | yes | yes | solved | yes | yes |
| 56 | Use one shape for `bboxes` in both versions, and do not fail the whole results table for one row | media_classification | yes | yes | solved | yes | yes |
| 57 | Do not fetch the Camtrap DP schema from the internet in every classification import | media_classification | ? | yes | yes | no | no |
| 58 | Answer `classified` and `classified_ai` in the results and media tables | media_classification | no | yes | solved | yes | no |
| 59 | Call the filter for an approved classification the same in v1 and v2 | media_classification | yes | yes | solved | yes | yes |
| 60 | Make `approved` work in the AI results table of v2 | media_classification | no | yes | solved | yes | partly |
| 61 | Return the same fields in the AI classification list of v1 and v2 | media_classification | no | yes | solved | partly | partly |
| 62 | Use one scale for the confidence of an AI classification | media_classification | yes | yes | solved | yes | yes |
| 63 | Filter the user and AI lists by deployment or collection without the project | media_classification | yes | yes | solved | partly | partly |
| 64 | Apply the same filters to the user and AI lists in v1 and v2 | media_classification | yes | yes | solved | partly | partly |
| 65 | Read `camtrapdp` (and every boolean) as a boolean, and say "no species" with `null` | cross-cutting | yes | yes | solved | yes | yes |
| 66 | Read the list parameters of the data package (`keywords`, `licenses`, `private_species`) | media_classification | yes | yes | yes | partly | partly |
| 67 | Make `release` and `get_released` of the data package work, and never cache two packages for one key | media_classification | ? | yes | solved | partly | partly |
| 68 | Do not fail the data package of a project with no admin | media_classification | yes | ? | yes | partly | partly |
| 69 | Limit the sequences to what the user can see, and fix their `search` | media_classification | yes | yes | solved | partly | partly |
| 70 | Do not show every account and its email to every user, and let the user list be filtered | accounts | yes | yes | solved | partly | partly |
| 71 | Order every list by a unique key, so that its pages do not repeat or skip rows | cross-cutting | yes | yes | solved | partly | partly |
| 73 | Link each collection of a package to its own classification project | storage | yes | yes | yes | yes | no |
| 74 | Do not drop rows from a list when its cached count is stale (v1) | media_classification | yes | no | solved | partly | partly |
| 75 | Check the shape of `bboxes` on import, so that it cannot break every export of the project (v2) | media_classification | partly | yes | partly | yes | yes |
| 76 | Let the experts and collaborators of a classification project import their classifications, or say why not | media_classification | yes | yes | solved | partly | partly |
| 77 | Page the lists of sequences, the classifications map and the resources of a location | cross-cutting | yes | yes | solved | partly | partly |
| 78 | Refresh the cached count of a list when rows are added | cross-cutting | yes | yes | yes | partly | partly |
| 79 | Page large lists with a cursor | cross-cutting | yes | yes | yes | partly | partly |
| 80 | Give clients a transition when routes are removed, and version the API | cross-cutting | yes | yes | yes | partly | partly |
| 81 | Do not put exception texts in error responses | cross-cutting | yes | yes | yes | no | no |
| 82 | Reject unknown values of the classification import flags | media_classification | ? | ? | solved | yes | yes |
| 83 | Say when `page_size` is capped | cross-cutting | yes | yes | yes | yes | yes |
| 84 | Publish the API schema without login | cross-cutting | yes | yes | yes | no | no |
| 85 | Check the species of an import against the project's classificator | media_classification | ? | ? | yes | partly | no |
| 86 | Expose AI providers, pipelines and runs through the API | media_classification | yes | yes | yes | no | no |
| 87 | Name the routes of the API consistently | cross-cutting | yes | yes | yes | yes | yes |
| 88 | Remove the operations that do nothing | citizen_science | no | ? | yes | no | no |
| 89 | Describe the error answers and the CSV answers in the API schema | cross-cutting | yes | yes | partly | no | no |

---

### Checked with the test datasets (2026-11-25)

The e2e suite (`tests/e2e`, with the writes enabled) was run on four local instances made by `uv run cli trapper up`:
Trapper v1 (`latest`, v1.7.4) and v2 (`2.0.0a2`), each with each test dataset. The datasets are built by
`dev/trapper/seed/dataset1.py` and `dataset2.py`, and `dev/trapper/seed/e2e_env.py` gives the tests their variables.

- **Dataset 1** ("Mamíferos de Doñana y Sierra Morena"): 6 locations, 7 deployments, 26 images in two collections of one
  classification project (Citizen Science on v2), 9 species; 22 approved classifications, 4 pending (3 with
  classifications by an expert and a collaborator that disagree), 2 AI classifications with boxes.
- **Dataset 2** ("Cabañeros 2025"): 12 locations, 14 deployments, 640 images in bursts of three in two collections and
  two classification projects, 12 species; 600 user classifications (55 pending), blanks, humans and vehicles, counts up
  to 4, sex and age, boxes; 66 AI rows from two providers; members with different roles. More than 500 rows in several
  lists, so it shows what paging does.

The last run (after the SDK fixes below), `tests/e2e` with the writes enabled:

| | Dataset 1 | Dataset 2 |
|---|---|---|
| **v1** (1.7.4) | 443 passed, 37 skipped, 0 failed | 442 passed, 38 skipped, 0 failed |
| **v2** (2.0.0a2) | 436 passed, 44 skipped, 0 failed | 427 passed, 53 skipped, 0 failed |

The skipped tests are those of endpoints a version does not have (v1 has no project deployments; v2 removed maps, the
GeoJSON of locations and on-demand collections, and the v1-only writes: creating research projects, classification
projects and classificators), of data the datasets do not have (maps, deployment tags), and the paging checks of the
lists that are not paged (#49, #77). `UnstableOrderWarning` (#71) was raised on dataset 2 by the resources, the
resources of a collection, the user classifications and the final classifications, on both versions, and on v2 by
the species with either dataset (36228 of them).

What the runs found, besides the entries they confirmed (#71 on every list longer than a page, #73 and #74 while
seeding):

- **New in Trapper:** #76 (only an admin can import classifications), #77 (three lists are not paged) and #78 (the
  cached `count` of a list).
- **Fixed in the SDK:** the resources of a collection were read in the server's pages and repeated rows (540 → 517 on
  v1); a list whose cached `count` was low lost its last rows (18 locations read as 15); `export()` of a list read it
  in pages of 10 (the 36228 species of v2: 3623 requests and 203 s, now 73 and 5 s, and without repeated rows).

### What the SDK does, entry by entry

For each entry, what the SDK does about it today (the columns *SDK can* and *SDK does* of the index say how far it goes).

| # | What the SDK does |
|---|---|
| 1 | **none, by decision**: creating research projects is not supported in any version (`research_projects.create()` was removed) |
| 4 | `create()` returns `None` when the project cannot be read back |
| 5 | the HTML error is scraped into the exception |
| 7 | `classification_projects.create()`, `add_collections()`, `remove_collection()` (forms); `classificators.create()` was removed (2 Dec 2026) |
| 8 | `import_locations()`, `import_deployments()` (forms) |
| 9 | `wait_for_import()` polls; a failed import looks like a slow one |
| 10 | `check_table=True` catches the usual causes before sending; on the new API the error carries `code` and one item per bad cell (`e.errors_for("sex")`), on v1/v2 the `500` lists what to check |
| 11 | both arguments are mandatory |
| 12 | a web session where a token is refused |
| 13 | the `GET` is sent and the link checked afterwards |
| 14 | the research project's pk is looked up by name (v1, v2); the new API gives the pk |
| 16 | the docs say to check the keys with `client.species` |
| 18 | `search=` and a comparison on the client |
| 19 | `trapper_client.enums` |
| 20 | members matched by user name |
| 21 | each component knows its URL |
| 22 | create by import; no update or delete |
| 23 | the export has the missing fields; no join |
| 24 | `Location` reads `longitude`/`latitude`; `coordinates` stays a string |
| 25 | `locations.in_area()` on the client |
| 26 | `UnknownFilterWarning` |
| 27 | update by export, edit and import; no create or delete |
| 28 | the guide gives the join |
| 29 | `DeploymentExport` splits the columns |
| 30 | timezone-aware dates |
| 31 | the `400` is read as "nothing yet" where it matters |
| 32 | `deployments.by_collection()` (one request per deployment) |
| 33 | `deployments.in_area()` |
| 35 | from a deployment or collection to its resources, not back |
| 36 | token downloads for project media; a web session for the rest |
| 37 | warned, not sent |
| 38 | lists and comma strings sent the way each filter is read |
| 39 | the guide lists the real filters |
| 40 | `resources.export()` from the JSON list |
| 41 | only for the media of a classification project |
| 42 | (a collection can be created from a package, #46) |
| 43 | the number of resources, from the paged list |
| 44 | every shape read as a page |
| 45 | `CollectionStatus` |
| 46 | upload and trigger; the task cannot be followed |
| 47 | booleans sent as Trapper reads them |
| 48 | an empty table is an empty list; on v1 and v2 a missing permission looks the same, on the new API it is a `403` |
| 49 | narrower requests by deployment or collection |
| 50 | the guide gives the join by `mediaID` |
| 51 | the collection's pk is translated into its link |
| 52 | the guide says to filter on the client |
| 53 | the export, edit and import cycle; no new classifications |
| 54 | the guide says which to use |
| 55 | two row schemas and the documented cycle |
| 56 | both box shapes read; bad rows reported |
| 58 | the guides say it |
| 59 | `approved=` works on both versions |
| 60 | warned before the request |
| 61 | the missing fields are optional |
| 62 | one scale on both versions |
| 63 | a `ValueError` before the request |
| 64 | `UnknownFilterWarning` |
| 65 | `camtrapdp` sent as Trapper reads it; `"None"` read as `None` |
| 66 | a `ValueError` before the request |
| 67 | the error explains it |
| 68 | the error explains it |
| 69 | `search` warned; `deployment` sent the way it works |
| 70 | warned; client-side lookup in the docs |
| 71 | pages of 500 without repeats: complete up to 500 rows, rows a page skips are lost past that |
| 73 | the docs say one collection per package (the seeds do it) |
| 74 | `create()` returns the new project; rows already cut from a list cannot be read until the cache expires |
| 75 | the boxes are checked before sending |
| 76 | the error says only an admin may import |
| 77 | the plain list read as one page |
| 78 | v2: the reading goes on past a stale `pages` and gets every row; v1: the cut rows cannot be read (the `count` itself can be low on both) |
| 79 | pages of 500, repeated rows dropped and warned; `sort_by=pk` on the new API |
| 80 | version detected at run time; one table of routes per version |
| 81 | an explanation added for the known cases (#66-#68) |
| 82 | booleans sent as Trapper reads them |
| 83 | never asks for more than 500 |
| 84 | none |
| 85 | none |
| 86 | none |
| 87 | each component knows the routes of each version |
| 88 | none (citizen science is not covered) |
| 89 | error classes and row models written by hand |

In numbers, of 88 entries: the SDK **can** make up for 43 fully and 39 partly (6 only Trapper can fix), and **does** it
fully for 31 and partly for 34 (23 not done: 17 of them could be).

---

## Done

*(nothing yet)*
