"""The rows of the new API (ninja) validate: relations as primary keys, the readable value next to them."""
from trapper_client.schemas import Collection, Deployment, Location, Resource


def test_location():
    row = Location.model_validate({
        "pk": 6, "name": "Arroyo", "location_id": "sm-02", "coordinates": "-6.1995, 38.221", "longitude": -6.1995,
        "latitude": 38.221, "coordinate_uncertainty": 10, "research_projects_member": [2], "owner": 1, "owner_name": "sdktest", "managers": [], "research_project": 1,
        "research_project_acronym": "SDKT", "timezone": "Europe/Madrid", "ignore_DST": False,
    })
    assert (row.owner, row.owner_name, row.research_project, row.research_project_acronym) == (1, "sdktest", 1, "SDKT")
    assert (row.longitude, row.latitude) == (-6.1995, 38.221)
    assert row.coordinate_uncertainty == 10 and row.research_projects_member == [2]


def test_location_of_v1_and_v2_keeps_its_names():
    row = Location.model_validate({"pk": 1, "owner": "sdktest", "research_project": "SDKT", "coordinates": "-6.4, 37.0"})
    assert (row.owner, row.research_project, row.owner_name) == ("sdktest", "SDKT", None)


def test_deployment():
    row = Deployment.model_validate({
        "pk": 1, "deployment_id": "don01-2024a", "location": 1, "location_id": "don-01", "owner": 1,
        "owner_name": "sdktest", "managers": [], "research_project": 1, "research_project_acronym": "SDKT",
        "start_date": "2024-03-01T10:00:00+01:00", "status": 2, "status_label": "Private",
    })
    assert (row.owner, row.owner_name, row.research_project, row.research_project_acronym) == (1, "sdktest", 1, "SDKT")
    assert row.status == 2 and row.status_label == "Private"
    full = Deployment.model_validate({"pk": 1, "timezone": "Europe/Madrid", "ignore_DST": False, "session": "S1", "array": "A2"})
    assert (full.timezone, full.ignore_DST, full.session, full.array) == ("Europe/Madrid", False, "S1", "A2")


def test_collection():
    row = Collection.model_validate({
        "pk": 1, "name": "C", "owner": 1, "owner_name": "sdktest", "status": "Private", "status_label": "Private",
    })
    assert (row.owner, row.owner_name, row.status_label) == (1, "sdktest", "Private")
    full = Collection.model_validate({"pk": 1, "name": "C", "resources_count": 18, "total_size": 5796,
                                      "research_projects": [1], "period_begin": "2024-03-12T18:19:34Z", "managers": [2]})
    assert (full.resources_count, full.total_size, full.research_projects, full.managers) == (18, 5796, [1], [2])
    assert Collection.model_validate({"pk": 1, "name": "C", "owner": "sdktest", "status": "Private"}).owner == "sdktest"


def test_resource():
    row = Resource.model_validate({
        "pk": 22, "name": "r", "owner": 1, "owner_name": "sdktest", "resource_type": "I", "observation_type": [1],
        "species": [{"pk": 15, "latin_name": "Cervus elaphus"}],
    })
    assert (row.owner, row.owner_name, row.observation_type) == (1, "sdktest", [1])
    full = Resource.model_validate({"pk": 1, "deployment": 7, "deployment_id": "sm02", "collections": [2], "status": "Private",
                                    "file_size": 322, "file_checksum_hash": "ab", "humans_blurred": False})
    assert (full.deployment, full.deployment_id, full.collections, full.file_size) == (7, "sm02", [2], 322)
    assert row.species[0].latin_name == "Cervus elaphus"
    # a row read without with_pk names the pk of the species ``id``
    assert Resource.model_validate({"pk": 1, "species": [{"id": 15}]}).species[0].pk == 15
    assert Resource.model_validate({"pk": 1, "owner": "u", "species": ["fox"]}).species == ["fox"]


# ── the routes ───────────────────────────────────────────────────────────────

from unittest.mock import MagicMock  # noqa: E402

from trapper_client.components.deployments import DeploymentsComponent  # noqa: E402
from trapper_client.components.locations import LocationsComponent  # noqa: E402
from trapper_client.components.resources import ResourcesComponent  # noqa: E402


def _client(flavor):
    client = MagicMock()
    client.server_version, client.api_flavor = "v2", flavor
    return client


def test_the_resources_of_a_collection_are_a_filter_on_the_new_api():
    endpoint, query = ResourcesComponent(_client("ninja"))._in_collection(5, {"status": "Public"})
    assert endpoint == "api/v2/resources/" and query == {"status": "Public", "collections": 5}
    endpoint, query = ResourcesComponent(_client("legacy"))._in_collection(5, None)
    assert endpoint == "storage/api/resources/collection/5" and query is None


def test_the_export_and_geojson_routes():
    for flavor, locations, deployments, geojson in (
        ("ninja", "api/v2/locations/export/", "api/v2/deployments/export/", "api/v2/deployments/geojson/"),
        ("legacy", "/geomap/api/locations/export/", "geomap/api/deployments/export/", "api/deployments/geojson/"),
    ):
        client = _client(flavor)
        assert LocationsComponent(client).export_endpoint == locations
        assert DeploymentsComponent(client).export_endpoint == deployments
        assert DeploymentsComponent(client).geojson_endpoint == geojson


def test_the_export_of_the_new_api_is_a_csv_file_read_in_one_request():
    client = _client("ninja")
    client._extract_csv_text.return_value = "locationID,longitude,latitude,habitat,_id\nA,-6.1,37.2,,7\n"
    client.make_request.return_value = MagicMock(status_code=200)
    rows = LocationsComponent(client).export()
    assert [r.location_id for r in rows] == ["A"]
    assert client.make_request.call_args.kwargs["query"]["file_type"] == "csv"


def test_the_coordinates_of_the_row_are_not_rounded_like_the_string():
    row = Location.model_validate({
        "pk": 1, "coordinates": "-6.12346, 38.98765", "longitude": -6.123456789, "latitude": 38.987654321,
    })
    assert (row.longitude, row.latitude) == (-6.123456789, 38.987654321)
    old = Location.model_validate({"pk": 1, "coordinates": "-6.12346, 38.98765"})
    assert (old.longitude, old.latitude) == (-6.12346, 38.98765)


def test_in_area_sends_the_box_and_the_circle_to_the_new_api():
    client = _client("ninja")
    component = LocationsComponent(client)
    seen = {}
    component.where = lambda **kw: seen.update(kw) or iter(())
    list(component.in_area(bbox=(-7.0, 36.0, -5.0, 37.2), center=(-6.4, 37.05), radius=20000))
    assert seen["in_bbox"] == "-7.0,36.0,-5.0,37.2"
    assert seen["radius"] == "-6.4,37.05,20200.0"


def test_in_area_does_not_send_the_circle_to_v2():
    component = LocationsComponent(_client("legacy"))
    seen = {}
    component.where = lambda **kw: seen.update(kw) or iter(())
    list(component.in_area(center=(-6.4, 37.05), radius=20000))
    assert "radius" not in seen


def test_the_media_table_of_a_project_on_the_new_api():
    from trapper_client.components.classification_media import ClassificationMediaComponent

    client = _client("ninja")
    client._extract_csv_text.return_value = (
        "mediaID,deploymentID,captureMethod,timestamp,filePath,filePublic,fileName,fileMediatype,exifData,favorite,mediaComments\n"
        "1,dep,activityDetection,2024-03-19T13:30:31+01:00,http://x/storage/resource/media/1/file/?rt=abc,true,f,image/jpeg,,false,\n"
    )
    client.make_request.return_value = MagicMock(status_code=200)
    component = ClassificationMediaComponent(client)

    page = component.get_project_media(7, page_size=5, deployment=3)
    assert page.pagination.count == 1 and page.results[0].mediaID == 1 and page.results[0].filePublic is True
    query = client.make_request.call_args.kwargs["query"]
    assert client.make_request.call_args.args[0] == "api/v2/classifications/export/media/"
    assert query["project"] == 7 and query["deployment"] == 3 and query["file_type"] == "csv"
    assert "trapper_url" not in query

    component.get_collection_media(7, 2)
    assert client.make_request.call_args.kwargs["query"]["collection"] == 2
    assert component._media_rows(component._ninja_rows(7, {})) == [(1, "http://x/storage/resource/media/1/file/?rt=abc")]


def test_the_removed_collection_routes_are_refused_on_the_new_api():
    import pytest
    from trapper_client import err
    from trapper_client.components.collections import CollectionsComponent

    component = CollectionsComponent(_client("ninja"))
    for method in (component.where_append, component.where_map, component.get_append, component.get_map,
                   component.get_all_append):
        with pytest.raises(err.UnsupportedVersionError, match="owner=True"):
            method()


def test_the_package_is_processed_on_the_route_of_each_api():
    from trapper_client.components.collections import CollectionsComponent

    for flavor, route in (("ninja", "api/v2/collections/process/"), ("legacy", "/storage/api/collection/process/")):
        client = _client(flavor)
        CollectionsComponent(client).trigger_collection({"yaml_file": "a.yaml", "zip_file": "a.zip"})
        assert client.post.call_args.kwargs["endpoint"] == route


def test_the_results_of_a_project_on_the_new_api():
    from trapper_client.components.classifications import ClassificationsComponent

    client = _client("ninja")
    header = ("observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,cameraSetupType,"
              "scientificName,count,lifeStage,sex,behavior,individualID,individualPositionRadius,individualPositionAngle,"
              "individualSpeed,bboxX,bboxY,bboxWidth,bboxHeight,classificationMethod,classifiedBy,classificationTimestamp,"
              "classificationProbability,observationTags,observationComments\n")
    row = "{id},dep,{media},ev,2024-03-19T13:30:31+01:00,2024-03-19T13:30:31+01:00,media,{type},,,1,,,,,,,,,,,,human,u,,,,\n"
    client._extract_csv_text.return_value = header + row.format(id=6, media=1, type="animal") + row.format(
        id="final-6", media=2, type="unclassified")
    client.make_request.return_value = MagicMock(status_code=200)
    component = ClassificationsComponent(client)

    page = component.get_project_results(7, page=1, page_size=1)
    assert (page.pagination.count, page.pagination.pages, len(page.results)) == (2, 2, 1)
    assert page.results[0].observationID == 6
    rows = list(component.where_project_results(7, deployment=3))
    assert [r.observationID for r in rows] == [6, "final-6"]
    assert client.make_request.call_args.args[0] == "api/v2/classifications/export/observations/"
    assert client.make_request.call_args.kwargs["query"]["project"] == 7


def test_the_classification_lists_of_the_new_api():
    from trapper_client.schemas import AIClassification, Classification, UserClassification

    resource = {"pk": 22, "name": "r", "resource_type": "I", "thumbnail_url": "/t", "url": "/u", "mime": "image/jpeg",
                "date_recorded": "2024-03-10T20:49:43+01:00", "deployment": 7, "deployment_id": "sm02"}
    species = {"pk": 15, "taxon_id": "T56G", "latin_name": "Cervus elaphus", "english_name": "Red Deer", "taxon_rank": "species"}
    attr = {"id": 2, "observation_type": "animal", "species": species, "count": 1, "sex": "female", "age": "adult",
            "bbox": [0.1, 0.1, 0.3, 0.3], "confidence": 0.93}
    base = {"pk": 1, "resource": resource, "collection": 2, "project_collection": 2, "updated_at": "2026-12-02T21:32:01Z",
            "is_setup": False, "static_attrs": {}, "approved": True, "project": 1, "project_name": "P", "dynamic_attrs": [attr]}

    row = Classification.model_validate({**base, "classified": True, "classified_ai": False, "bboxes": False})
    assert (row.project, row.project_name, row.classification_project) == (1, "P", None)
    assert (row.dynamic_attrs[0].observation_type.value, row.dynamic_attrs[0].species.value,
            row.dynamic_attrs[0].count.value) == ("animal", "Cervus elaphus", "1")
    assert row.dynamic_attrs[0].sex == "female"

    user = UserClassification.model_validate({**base, "owner": 1, "owner_name": "sdktest", "final_classification": 22,
                                               "is_feedback": False})
    assert (user.owner, user.owner_name, user.final_classification) == (1, "sdktest", 22)
    obs = user.dynamic_attrs[0]
    assert (obs.species, obs.species_ref.pk, obs.count, obs.classification_confidence) == ("Cervus elaphus", 15, "1", "0.93")

    ai = AIClassification.model_validate({**base, "owner": 1, "ai_provider": 1, "ai_provider_name": "DeepFaune", "ai_run": "x"})
    assert (ai.ai_provider, ai.ai_provider_name, ai.ai_run) == (1, "DeepFaune", "x")


def test_the_results_table_flag_and_the_overwrite_of_the_import_on_the_new_api():
    import pytest
    from trapper_client import err
    from trapper_client.components.classifications import ClassificationsComponent

    client = _client("ninja")
    client._extract_csv_text.return_value = "observationID,deploymentID\n"
    client.make_request.return_value = MagicMock(status_code=200)
    component = ClassificationsComponent(client)
    component.get_project_results(7, camtrapdp=False)
    assert client.make_request.call_args.kwargs["query"]["format"] == "trapper"
    assert "camtrapdp" not in client.make_request.call_args.kwargs["query"]
    component.get_project_results(7, camtrapdp=True)
    assert client.make_request.call_args.kwargs["query"]["format"] == "camtrapdp"

    with pytest.raises(err.UnsupportedVersionError, match="overwrite_attrs"):
        ClassificationsComponent(_client("legacy")).import_classifications(project_id=1, file="x.csv", overwrite=True, check_table=False)


def test_the_rows_of_the_new_api_have_id_and_the_sdk_reads_them_as_pk():
    from trapper_client.api_client_base import with_pk
    from trapper_client.schemas import ClassificationProject, ResearchProject

    row = with_pk({"id": 4, "resource": {"id": 22, "name": "r"}, "dynamic_attrs": [{"id": 6, "species": {"id": 15}}], "other": 1})
    assert row["pk"] == 4 and row["resource"]["pk"] == 22 and row["dynamic_attrs"][0]["species"]["pk"] == 15
    assert with_pk({"id": 1, "pk": 9})["pk"] == 9  # an existing pk is left as it is

    project = ResearchProject.model_validate(with_pk({
        "id": 1, "name": "N", "created_at": "2026-12-02T21:31:19Z", "keyword_names": ["a"], "status_changed_at": None,
        "project_roles": [{"id": 4, "user": 4, "user_name": "ana", "role": 2, "role_label": "Expert"}],
    }))
    assert project.pk == 1 and project.keywords == ["a"] and project.date_created is not None
    assert project.project_roles[0].roles == [2] and project.project_roles[0].role == 2

    cp = ClassificationProject.model_validate(with_pk({
        "id": 1, "name": "N", "owner": 1, "classificator": 1, "research_project": 1, "status": 1, "is_active": True,
        "project_roles": [{"id": 1, "user": 1, "user_name": "sdktest", "is_superuser": True, "role": 1, "role_label": "Admin",
                           "is_error_proof": False}],
    }))
    assert cp.pk == 1 and cp.project_roles[0].is_error_proof is False and cp.classificator_removed is None


def test_the_filters_of_the_sdk_are_sent_with_the_names_of_the_new_api():
    from trapper_client.components.resources import ResourcesComponent

    component = ResourcesComponent(_client("ninja"))
    q = component._ninja_names({"owner": True, "pk": "1,2", "humans_blurred": False, "deployment__isnull": True,
                                "timestamp_error": False, "sort_by": "-pk", "name": "x"})
    assert q == {"is_mine": True, "id": "1,2", "is_blurred": False, "has_deployment": False,
                 "is_within_deployment": True, "sort_by": "-id", "name": "x"}
    assert ResourcesComponent(_client("legacy"))._ninja_names({"owner": True}) == {"owner": True}


def test_the_resources_of_a_location_are_those_of_its_deployments_on_the_new_api():
    client = _client("ninja")
    client.deployments.where.return_value = [MagicMock(pk=3), MagicMock(pk=5)]
    endpoint, query = ResourcesComponent(client)._in_location(9, {"status": "Public"})
    assert endpoint == "api/v2/resources/" and query == {"status": "Public", "deployments": [3, 5]}
    client.deployments.where.return_value = []
    assert ResourcesComponent(client)._in_location(9, None)[1] == {"deployments": [0]}
    endpoint, query = ResourcesComponent(_client("legacy"))._in_location(9, None)
    assert endpoint == "storage/api/resources/location/9" and query is None


def test_the_classifications_map_is_refused_on_the_new_api():
    import pytest
    from trapper_client import err
    from trapper_client.components.classifications_map import ClassificationsMapComponent

    with pytest.raises(err.UnsupportedVersionError, match="classification_results"):
        ClassificationsMapComponent(_client("ninja")).where(project=1)


def test_the_species_of_an_import_are_checked_against_the_classificator_on_the_new_api(tmp_path):
    import pytest
    from trapper_client.components.classifications import ClassificationsComponent

    client = _client("ninja")
    client.classification_projects.find.return_value = MagicMock(classificator=1)
    client.classificators.find.return_value = MagicMock(species=[MagicMock(latin_name="Lynx pardinus")])
    table = tmp_path / "t.csv"
    table.write_text("_id,scientificName\n1,Lynx pardinus\n2,Capreolus capreolus\n3,\n4,Homo sapiens\n")
    with pytest.raises(ValueError, match="row 3: 'Capreolus capreolus'"):
        ClassificationsComponent(client)._check_species(table, 1)
    client.classificators.find.return_value = MagicMock(species=[])      # an empty classificator offers every species
    ClassificationsComponent(client)._check_species(table, 1)


def test_a_classificator_that_cannot_be_read_is_said_and_the_check_is_left_to_the_server(tmp_path, caplog):
    import logging
    from trapper_client.components.classifications import ClassificationsComponent

    client = _client("ninja")
    client.classification_projects.find.side_effect = RuntimeError("boom")
    table = tmp_path / "t.csv"
    table.write_text("_id,scientificName\n1,Capreolus capreolus\n")
    with caplog.at_level(logging.WARNING, logger="trapper_client.components.classifications"):
        ClassificationsComponent(client)._check_species(table, 7)     # no error: the server decides
    assert "species of t.csv not checked" in caplog.text and "project 7" in caplog.text and "boom" in caplog.text
