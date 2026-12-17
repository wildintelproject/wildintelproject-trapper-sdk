"""``import_deployments(apply_capture_method=True)``: set what Trapper's importer ignores."""

from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.deployments import DeploymentsComponent

TABLE = "deploymentID,locationID,captureMethod\nDon 01,01,timeLapse\ndon-02,02,activityDetection\ndon-03,03,\n"


@pytest.fixture
def client():
    client = MagicMock()
    client.api_flavor = "ninja"
    client.server_version = "v2"
    response = MagicMock(status_code=202)
    response.json.return_value = {"task_id": "t"}
    client.post_multipart.return_value = response
    return client


@pytest.fixture
def component(client):
    component = DeploymentsComponent(client)
    rows = [MagicMock(pk=i, deployment_id=f"don-0{i}") for i in (1, 2, 3)]
    component.where = MagicMock(return_value=rows)
    component.update = MagicMock()
    return component


def _table(tmp_path, text=TABLE):
    table = tmp_path / "d.csv"
    table.write_text(text)
    return table


def _set(component):
    return [(c.args[0], c.kwargs["capture_method"]) for c in component.update.call_args_list]


def _run(component, table, **kwargs):
    return component.import_deployments(table, "Europe/Madrid", 7, apply_capture_method=True, **kwargs)


def test_off_by_default(component, client, tmp_path):
    assert component.import_deployments(_table(tmp_path), "Europe/Madrid", 7)
    client.tasks.wait.assert_not_called()
    component.update.assert_not_called()


def test_waits_for_the_task_and_sets_only_timelapse(component, client, tmp_path):
    assert _run(component, _table(tmp_path), import_timeout=12)
    client.tasks.wait.assert_called_once_with("t", timeout=12)
    assert _set(component) == [(1, 2)]


def test_update_sets_both_by_id(component, tmp_path):
    table = _table(tmp_path, "_id,deploymentID,locationID,captureMethod\n5,a-x,x,timeLapse\n6,b-x,x,activityDetection\n7,c,x,\n")
    assert _run(component, table, update=True)
    assert _set(component) == [(5, 2), (6, 1)]
    component.where.assert_not_called()


@pytest.mark.parametrize("text", ["deploymentID\na\n", "deploymentID,captureMethod\na,motion\n"])
def test_bad_table_is_refused_before_sending(component, client, tmp_path, text):
    with pytest.raises(ValueError, match="captureMethod"):
        _run(component, _table(tmp_path, text))
    client.post_multipart.assert_not_called()


@pytest.mark.parametrize("flavor", ["legacy", "drf"])
def test_only_the_new_api(component, client, tmp_path, flavor):
    client.api_flavor = flavor
    with pytest.raises(err.UnsupportedVersionError):
        _run(component, _table(tmp_path))
    client.post_multipart.assert_not_called()


def test_a_failed_update_says_which_are_pending(component, tmp_path):
    table = _table(tmp_path, "deploymentID,locationID,captureMethod\ndon-01,01,timeLapse\nmissing-x,x,timeLapse\ndon-02,02,timeLapse\n")
    with pytest.raises(err.CaptureMethodError) as caught:
        _run(component, table)
    assert caught.value.pending == {"missing-x": "timeLapse"}
    assert _set(component) == [(1, 2), (2, 2)]
    assert _run(component, table, raise_on_error=False) is False


def test_failed_task(component, client, tmp_path):
    client.tasks.wait.side_effect = err.TaskFailedError("boom")
    with pytest.raises(err.TaskFailedError):
        _run(component, _table(tmp_path))
    assert _run(component, _table(tmp_path), raise_on_error=False) is False
    component.update.assert_not_called()


def test_each_chunk_is_applied(component, client, tmp_path):
    table = _table(tmp_path, "deploymentID,locationID,captureMethod\ndon-01,01,timeLapse\ndon-02,02,timeLapse\n")
    assert _run(component, table, split=True, delay=0, chunk_size=70)
    assert client.post_multipart.call_count == 2
    assert client.tasks.wait.call_count == 2
    assert _set(component) == [(1, 2), (2, 2)]


def test_a_row_that_would_be_renamed_is_refused(component, client, tmp_path):
    table = _table(tmp_path, "deploymentID,locationID,captureMethod\ndon-01,don,timeLapse\n")
    with pytest.raises(ValueError, match="rename"):
        _run(component, table)
    client.post_multipart.assert_not_called()
