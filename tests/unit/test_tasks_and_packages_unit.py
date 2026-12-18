"""Trapper 0fa1787: tasks, AI providers, the import that queues a task and the data package built by a task.

A real client on a mocked transport; no server needed.
"""
from __future__ import annotations

import json
import warnings
from contextlib import contextmanager

import httpx
import pytest

from trapper_client import TrapperClient, err
from trapper_client.components.tasks import task_id_of
from trapper_client.schemas import AIProvider, DataPackage, Task, TaskStatus

TID = "343c806d-2cc1-4022-89b2-8180cdd6545b"
URL = "/accounts/data-package/3/?rt=abc"


def task(status="SUCCESS", **extra):
    return {"task_id": TID, "name": "data_package", "status": status, "created_at": "2026-12-14T13:55:02.202297Z",
            "started_at": None, "finished_at": None, "result": None, "error": None, **extra}


PACKAGE = {"id": 3, "is_released": False, "created_at": "2026-12-14T13:55:02Z", "format": "camtrapdp",
           "file_type": "csv.gz", "download_url": URL, "owner": 1, "owner_name": "sdktest"}


def _client(routes, version="v2"):
    """``routes``: ``{(method, path): answer or [answers] or callable}``; ``sent`` collects (method, path, query, body)."""
    sent = []
    queues = {key: list(value) if isinstance(value, list) else value for key, value in routes.items()}

    def handler(request):
        body = json.loads(request.content) if request.content and request.headers.get(
            "content-type", "").startswith("application/json") else None
        sent.append((request.method, request.url.path, dict(request.url.params), body))
        key = (request.method, request.url.path)
        if key not in queues:
            return httpx.Response(404, json={"status": 404, "title": "Not Found", "code": "not_found", "detail": "no route"})
        answer = queues[key]
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        status, payload = answer if isinstance(answer, tuple) else (200, answer)
        return httpx.Response(status, json=payload)

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


@contextmanager
def warnings_off():
    """Fail on any warning inside the block."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        yield


# ── the Task schema and task_id_of ─────────────────────────────────────────────

def test_a_task_reads_its_id_as_pk_and_knows_when_it_ended():
    running, done = Task.model_validate(task("STARTED")), Task.model_validate(task("SUCCESS"))

    assert running.pk == running.task_id == TID and not running.ended and not running.succeeded
    assert done.ended and done.succeeded and done.created_at.year == 2026
    assert all(Task.model_validate(task(s)).ended for s in ("FAILURE", "REVOKED", "EXPIRED"))
    assert not any(Task.model_validate(task(s)).ended for s in ("PENDING", "STARTED", "RETRY"))
    assert TaskStatus.SUCCESS == "SUCCESS"


def test_task_id_of_reads_what_the_sdk_gives():
    from trapper_client.schemas.classifications import ClassificationImportResponse

    assert task_id_of(TID) == TID
    assert task_id_of(Task.model_validate(task())) == TID
    assert task_id_of({"task_id": TID, "message": "m"}) == TID
    assert task_id_of({"data": {"task_id": TID}}) == TID
    assert task_id_of(ClassificationImportResponse.model_validate({"data": {"task_id": TID}})) == TID
    assert task_id_of(httpx.Response(202, json={"task_id": TID})) == TID
    for nothing in ({"data": {"task_id": None}}, {}, ClassificationImportResponse.model_validate({"data": {}})):
        with pytest.raises(ValueError, match="no task id"):
            task_id_of(nothing)


# ── client.tasks ──────────────────────────────────────────────────────────────

def test_tasks_are_listed_and_found():
    client, sent = _client({("GET", "/api/v2/tasks/"): {"pagination": {"page": 1, "pages": 1, "page_size": 10, "count": 1},
                                                       "results": [task()]},
                            ("GET", f"/api/v2/tasks/{TID}/"): task()})

    assert [t.name for t in client.tasks.get(status="SUCCESS").results] == ["data_package"]
    assert client.tasks.find(TID).succeeded
    assert sent[0][2]["status"] == "SUCCESS"


def test_wait_polls_until_the_task_ends():
    client, sent = _client({("GET", f"/api/v2/tasks/{TID}/"): [task("PENDING"), task("STARTED"), task("SUCCESS", result={"message": "ok"})]})

    done = client.tasks.wait(TID, interval=0)

    assert done.result == {"message": "ok"} and len(sent) == 3


def test_wait_raises_when_the_task_fails_and_says_why():
    client, _ = _client({("GET", f"/api/v2/tasks/{TID}/"): task("FAILURE", error="ValueError: nothing to export")})

    with pytest.raises(err.TaskFailedError, match="ended as FAILURE: ValueError: nothing to export") as caught:
        client.tasks.wait(TID, interval=0)

    assert caught.value.task.status == "FAILURE" and isinstance(caught.value, err.APIError)


@pytest.mark.parametrize("status", ["REVOKED", "EXPIRED"])
def test_a_canceled_or_expired_task_is_not_a_success(status):
    client, _ = _client({("GET", f"/api/v2/tasks/{TID}/"): task(status)})

    with pytest.raises(err.TaskFailedError, match=status):
        client.tasks.wait(TID, interval=0)
    assert client.tasks.wait(TID, interval=0, raise_on_failure=False).status == status


def test_the_error_of_a_task_does_not_put_secrets_in_the_message():
    client, _ = _client({("GET", f"/api/v2/tasks/{TID}/"): task("FAILURE", name="token=SECRET3", error="password=SECRET2 ?rt=SECRET1")})

    with pytest.raises(err.TaskFailedError) as caught:
        client.tasks.wait(TID, interval=0)

    assert "SECRET" not in str(caught.value)


def test_wait_times_out_or_returns_the_last_state():
    client, _ = _client({("GET", f"/api/v2/tasks/{TID}/"): task("STARTED")})

    with pytest.raises(TimeoutError, match="still STARTED"):
        client.tasks.wait(TID, timeout=0.05, interval=0.01)
    assert client.tasks.wait(TID, timeout=0.05, interval=0.01, raise_on_timeout=False).status == "STARTED"


def test_tasks_need_the_new_api_and_a_task_id():
    client, sent = _client({}, version="v1")

    with pytest.raises(err.UnsupportedVersionError):
        client.tasks.wait(TID)
    assert sent == []
    with pytest.raises(ValueError, match="no task id"):
        _client({})[0].tasks.wait({})


# ── client.ai_providers ───────────────────────────────────────────────────────

def test_ai_providers_are_read_with_their_pk_and_kind():
    provider = {"id": 1, "name": "DeepFaune", "version": "1.2", "description": None, "provider_type": "detection",
                "kind": "external", "is_active": True, "license": None, "source": None}
    client, sent = _client({("GET", "/api/v2/ai-providers/"): {"pagination": {"page": 1, "pages": 1, "page_size": 10, "count": 1},
                                                              "results": [provider]},
                            ("GET", "/api/v2/ai-providers/1/"): provider})

    page = client.ai_providers.get(is_active=True, provider_type="detection")

    assert isinstance(page.results[0], AIProvider) and page.results[0].pk == 1 and page.results[0].kind == "external"
    assert sent[0][2]["is_active"] == "true" and sent[0][2]["provider_type"] == "detection"
    assert client.ai_providers.find(1).name == "DeepFaune"


# ── the classification import ─────────────────────────────────────────────────

def _import(answer, status, version="v2"):
    from pathlib import Path
    import tempfile
    path = Path(tempfile.mkdtemp()) / "t.csv"
    path.write_text("_id,classificationMethod\n1,human\n")
    route = "/api/v2/classifications/import/" if version == "v2" else "/media_classification/api/classifications/import/"
    client, _ = _client({("POST", route): (status, answer)}, version=version)
    return client.classification_results.import_classifications(project_id=1, file=path, check_table=False)


def test_the_new_import_answer_reads_like_the_old_one():
    result = _import({"task_id": TID, "message": "The import has started."}, 202)

    assert result.data.message == "The import has started." and result.data.task_id == TID


def test_the_old_import_answer_is_unchanged():
    result = _import({"data": {"message": "Done", "errors": None, "task_id": "abc"}}, 201, version="v1")

    assert result.data.task_id == "abc" and result.data.message == "Done"


# ── the data package ──────────────────────────────────────────────────────────

PKG = "/api/v2/classification-projects/1/packages/"


def test_a_package_that_exists_is_answered_at_once():
    client, sent = _client({("POST", PKG): (200, PACKAGE)})

    response = client.classification_package.get_project_package(1)

    assert response.data.package == URL and response.data.package_id == 3 and response.data.task_id is None
    assert [s[0] for s in sent] == ["POST"]


def test_a_package_is_built_by_a_task_that_is_waited_for():
    client, sent = _client({
        ("POST", PKG): (202, {"task_id": TID, "message": "The data package is being built."}),
        ("GET", f"/api/v2/tasks/{TID}/"): [task("STARTED"), task("SUCCESS", result={"message": "Generated.", "package": 3, "download_url": URL})],
    })

    response = client.classification_package.get_project_package(1, interval=0)

    assert response.data.package == URL and response.data.message == "Generated." and response.data.task_id == TID
    assert response.data.package_id == 3


def test_wait_false_gives_the_task_and_no_package():
    client, sent = _client({("POST", PKG): (202, {"task_id": TID, "message": "building"})})

    response = client.classification_package.get_project_package(1, wait=False)

    assert response.data.task_id == TID and response.data.package is None and len(sent) == 1


def test_the_options_go_in_the_body_with_the_names_of_the_new_api():
    client, sent = _client({("POST", PKG): (200, PACKAGE)})

    client.classification_package.get_project_package(
        1, export_format="trapper", export_filetype="parquet", clear_cache=True, keywords=["a", "b"], private_species=[7])

    assert sent[0][3] == {"format": "trapper", "file_type": "parquet", "clear_cache": True,
                          "keywords": ["a", "b"], "private_species": [7]}  # lists are real lists there


def test_get_released_is_gone_and_says_what_to_use():
    client, sent = _client({})

    with pytest.raises(ValueError, match="list_packages"):
        client.classification_package.get_project_package(1, get_released=True)
    assert sent == []


def test_a_failed_build_raises_or_is_returned():
    routes = {("POST", PKG): (202, {"task_id": TID, "message": "m"}),
              ("GET", f"/api/v2/tasks/{TID}/"): task("FAILURE", error="ValueError: nothing to export")}

    with pytest.raises(err.TaskFailedError, match="nothing to export"):
        _client(routes)[0].classification_package.get_project_package(1, interval=0)
    response = _client(routes)[0].classification_package.get_project_package(1, interval=0, raise_on_error=False)
    assert response.data.package is None and response.data.errors == "ValueError: nothing to export"


def test_a_refused_request_raises_the_problem():
    problem = {"status": 400, "title": "Bad Request", "code": "validation_error", "detail": "One or more values are not valid.",
               "errors": [{"field": "nonsense", "location": "body", "message": "Extra inputs are not permitted"}]}
    client, _ = _client({("POST", PKG): (400, problem)})

    with pytest.raises(err.BadRequestError, match="not valid"):
        client.classification_package.get_project_package(1, nonsense=1)


def test_the_old_api_still_asks_with_get_and_refuses_lists():
    client, sent = _client({("GET", "/media_classification/api/package/1/"): {"data": {"message": "ok", "package": "/p.zip"}}},
                           version="v1")

    assert client.classification_package.get_project_package(1).data.package == "/p.zip"
    assert sent[0][0] == "GET"
    with pytest.raises(ValueError, match="keywords"):
        client.classification_package.get_project_package(1, keywords=["a"])


def test_packages_are_listed_and_read_one_by_one():
    page = {"pagination": {"page": 1, "pages": 1, "page_size": 50, "count": 1}, "results": [PACKAGE]}
    client, sent = _client({("GET", PKG): page, ("GET", PKG + "3/"): PACKAGE})

    listed = list(client.classification_package.list_packages(1, is_released=False, is_mine=True))
    one = client.classification_package.get_package(1, 3)

    assert isinstance(listed[0], DataPackage) and listed[0].pk == 3 and one.download_url == URL
    assert sent[0][2]["is_released"] == "false" and sent[0][2]["is_mine"] == "true"


def test_listing_packages_needs_the_new_api():
    client, sent = _client({}, version="v1")

    with pytest.raises(err.UnsupportedVersionError):
        client.classification_package.list_packages(1)
    with pytest.raises(err.UnsupportedVersionError):
        client.classification_package.get_package(1, 3)
    assert sent == []


def test_a_package_of_the_listing_is_downloaded_by_its_address(tmp_path):
    client, _ = _client({("GET", "/accounts/data-package/3/"): None})
    client._client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"PK-zip")))

    path = client.classification_package.download_package(DataPackage.model_validate(PACKAGE), tmp_path / "p.zip")

    assert path.read_bytes() == b"PK-zip"


# ── the review of the package component ────────────────────────────────────────
def test_an_unvalidated_answer_keeps_its_fields_as_a_plain_dict_like_v1():
    client, _ = _client({("POST", PKG): (200, PACKAGE)})

    response = client.classification_package.get_project_package(1, validate=False)

    assert response.data["package"] == URL and response.data["message"] == "The package was already built."
    assert response.data["package_id"] == 3


def test_a_failed_task_returned_without_validation_keeps_its_error():
    routes = {("POST", PKG): (202, {"task_id": TID, "message": "m"}),
              ("GET", f"/api/v2/tasks/{TID}/"): task("FAILURE", error="ValueError: x")}

    response = _client(routes)[0].classification_package.get_project_package(
        1, interval=0, raise_on_error=False, validate=False)

    assert response.data["errors"] == "ValueError: x" and response.data["package"] is None


def test_an_html_answer_with_a_success_status_is_an_api_error():
    client = TrapperClient(base_url="https://trapper.test", access_token="T", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, text="<html>proxy</html>", headers={"content-type": "text/html"})))

    with pytest.raises(err.APIError, match="isn't JSON"):
        client.classification_package.get_project_package(1)


def test_a_project_id_that_is_not_a_number_is_refused_before_the_request():
    client, sent = _client({})

    with pytest.raises(TypeError):
        client.classification_package.get_project_package("1/../2")
    with pytest.raises(ValueError):
        client.classification_package.get_package(1, "3/../x")
    assert sent == []


def test_a_download_address_without_a_name_still_gets_a_file_name(tmp_path):
    client, _ = _client({})
    client._client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"PK")))

    path = client.classification_package.download_package("https://files.test/?rt=1", tmp_path)

    assert path.name == "package.zip" and path.read_bytes() == b"PK"


def test_the_token_of_the_client_is_not_sent_to_another_host(tmp_path):
    seen = []

    def handler(request):
        seen.append(dict(request.headers))
        return httpx.Response(200, content=b"PK")

    client, _ = _client({})
    client._client = httpx.Client(transport=httpx.MockTransport(handler))

    client.classification_package.download_package("https://bucket.example/p.zip?X-Amz-Signature=abc", tmp_path / "p.zip")

    assert "authorization" not in seen[0]


def test_the_new_api_checks_the_names_of_the_options():
    client, _ = _client({("POST", PKG): (200, PACKAGE)})

    with pytest.warns(err.UnknownFilterWarning, match="nope"):
        client.classification_package.get_project_package(1, nope=1)
    with warnings_off():
        client.classification_package.get_project_package(1, split_custom_attrs=True, format="trapper", private_species=[1])


def test_package_reads_format_from_its_options():
    pkg = DataPackage.model_validate({"id": 3, "is_released": False, "created_at": None, "download_url": URL,
                                      "options": {"format": "trapper", "file_type": "parquet"}})
    assert (pkg.format, pkg.file_type) == ("trapper", "parquet")
    assert pkg.options == {"format": "trapper", "file_type": "parquet"}
    assert DataPackage.model_validate({**PACKAGE, "options": None}).format == "camtrapdp"


def test_progress_task_shows_its_counts():
    t = Task.model_validate(task("PROGRESS", result={"done": 2, "total": 5}))
    assert TaskStatus.PROGRESS == "PROGRESS" and not t.ended and t.result == {"done": 2, "total": 5}


def test_ai_run_names_its_deployment():
    from trapper_client.schemas import AIRun
    run = AIRun.model_validate({"id": TID, "kind": "pipeline", "status": "success", "project": 1,
                                "created_at": "2026-12-14T13:55:02Z", "deployment": 4, "deployment_id": "D-4"})
    assert (run.deployment, run.deployment_id) == (4, "D-4")
