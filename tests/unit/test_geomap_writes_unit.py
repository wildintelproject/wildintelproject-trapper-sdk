"""Writes of locations and deployments on the new API."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.locations import LocationsComponent


@pytest.fixture
def client():
    client = MagicMock()
    client.api_flavor = "ninja"
    client.server_version = "v2"
    return client


def _answer(client, method, status=200, body=None):
    response = MagicMock(status_code=status)
    response.json.return_value = body or {}
    getattr(client, method).return_value = response


def test_create_location_sends_the_names_of_the_new_api(client):
    _answer(client, "post", 201, {"id": 7})
    location = LocationsComponent(client).create("a", 1.0, 2.0, 3, ignore_DST=True, validate=False)
    assert client.post.call_args.args[0] == "api/v2/locations/"
    assert client.post.call_args.kwargs["body"] == {
        "location_id": "a", "longitude": 1.0, "latitude": 2.0, "research_project": 3, "ignore_dst": True,
    }
    assert location.pk == 7


def test_update_deployment_writes_dates_and_keeps_none(client):
    _answer(client, "patch", 200, {"id": 5})
    DeploymentsComponent(client).update(
        5, start_date=datetime(2024, 3, 1, 10), tags=["x"], comments=None, validate=False
    )
    assert client.patch.call_args.args[0] == "api/v2/deployments/5/"
    assert client.patch.call_args.kwargs["body"] == {
        "start_date": "2024-03-01T10:00:00", "tags": ["x"], "comments": None,
    }


def test_update_without_fields_is_refused(client):
    with pytest.raises(ValueError):
        LocationsComponent(client).update(1)
    client.patch.assert_not_called()


def test_delete_deployment_gives_the_task_only_with_cascade(client):
    component = DeploymentsComponent(client)
    _answer(client, "delete", 204)
    assert component.delete(5) is None
    assert client.delete.call_args.kwargs["query"] is None
    _answer(client, "delete", 202, {"task_id": "t"})
    assert component.delete(5, cascade=True) == "t"
    assert client.delete.call_args.kwargs["query"] == {"cascade": "true"}


def test_shift_timestamps(client):
    _answer(client, "post", 202, {"task_id": "t", "message": "m"})
    component = DeploymentsComponent(client)
    component.shift_timestamps(5, timedelta(hours=-1), media_type="I")
    assert client.post.call_args.args[0] == "api/v2/deployments/5/shift-timestamps/"
    assert client.post.call_args.kwargs["body"] == {"time_offset": -3600, "media_type": "I"}
    with pytest.raises(ValueError):
        component.shift_timestamps(5, timedelta(seconds=1.5))


@pytest.mark.parametrize("component, method, args", [
    (LocationsComponent, "create", ("a", 0, 0, 1)),
    (LocationsComponent, "update", (1,)),
    (LocationsComponent, "delete", (1,)),
    (DeploymentsComponent, "create", ("a", 1, None)),
    (DeploymentsComponent, "delete", (1,)),
    (DeploymentsComponent, "shift_timestamps", (1, 60)),
])
def test_v1_has_no_write_routes(component, method, args):
    client = MagicMock()
    client.api_flavor = "legacy"
    with pytest.raises(err.UnsupportedVersionError):
        getattr(component(client), method)(*args)


def test_import_deployments_posts_to_the_api_with_the_token(client, tmp_path):
    _answer(client, "post_multipart", 202)
    table = tmp_path / "d.csv"
    table.write_text("deploymentID\n")
    assert DeploymentsComponent(client).import_deployments(table, "Europe/Madrid", 1, create_locations=True)
    call = client.post_multipart.call_args
    assert call.args[0] == "api/v2/deployments/import/"
    assert call.kwargs["data"] == {
        "timezone": "Europe/Madrid", "research_project": 1, "update": "false",
        "create_locations": "true", "ignore_dst": "false",
    }
    assert call.kwargs["files"]["file"][0] == "d.csv"
    client.session_post_multipart.assert_not_called()


def test_an_import_warns_of_the_columns_trapper_does_not_read(client, tmp_path):
    _answer(client, "post_multipart", 202, {"task_id": "t", "ignored_columns": ["extraCol", "notes"]})
    table = tmp_path / "d.csv"
    table.write_text("deploymentID\n")

    with pytest.warns(err.IgnoredColumnsWarning, match="extraCol, notes") as caught:
        assert DeploymentsComponent(client).import_deployments(table, "Europe/Madrid", 1)
    assert caught[0].filename == __file__


def test_a_location_import_warns_of_the_columns_trapper_does_not_read(client, tmp_path):
    _answer(client, "post_multipart", 202, {"task_id": "t", "ignored_columns": ["extra"]})
    table = tmp_path / "l.csv"
    table.write_text("name\n")

    with pytest.warns(err.IgnoredColumnsWarning, match="extra"):
        assert LocationsComponent(client).import_locations(table, 1, "Europe/Madrid")


def test_an_import_without_ignored_columns_is_silent(client, tmp_path, recwarn):
    _answer(client, "post_multipart", 202, {"task_id": "t", "ignored_columns": []})
    table = tmp_path / "d.csv"
    table.write_text("deploymentID\n")

    assert DeploymentsComponent(client).import_deployments(table, "Europe/Madrid", 1)
    assert not [w for w in recwarn.list if issubclass(w.category, (err.IgnoredColumnsWarning, DeprecationWarning))]


def test_apply_capture_method_is_deprecated_and_ignored(client, tmp_path):
    _answer(client, "post_multipart", 202, {"task_id": "t"})
    table = tmp_path / "d.csv"
    table.write_text("deploymentID,captureMethod\n")

    with pytest.warns(DeprecationWarning, match="captureMethod") as caught:
        assert DeploymentsComponent(client).import_deployments(table, "Europe/Madrid", 1, apply_capture_method=True)
    assert caught[0].filename == __file__
    client.tasks.wait.assert_not_called()
    client.make_request.assert_not_called()


def test_import_gpx_is_named_so_that_the_server_reads_it_as_gpx(client, tmp_path):
    _answer(client, "post_multipart", 202)
    points = tmp_path / "points.xml"
    points.write_text("<gpx/>")
    LocationsComponent(client).import_locations(None, 1, "Europe/Madrid", gpx_file=points)
    assert client.post_multipart.call_args.kwargs["files"]["file"][0] == "points.xml.gpx"


def test_refused_import_without_raising_is_false(client, tmp_path):
    _answer(client, "post_multipart", 400)
    table = tmp_path / "l.csv"
    table.write_text("locationID\n")
    assert LocationsComponent(client).import_locations(table, 1, "Europe/Madrid", raise_on_error=False) is False
