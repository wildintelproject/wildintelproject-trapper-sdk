"""``ai_runs.wait()``: a real client on a mocked transport; no server needed."""
from __future__ import annotations

import httpx
import pytest

from trapper_client import TrapperClient, err
from trapper_client.schemas import AIRun, AIRunStatus

RUN = "343c806d-2cc1-4022-89b2-8180cdd6545b"


def run(status, **extra):
    return {"id": RUN, "name": "night run", "kind": "pipeline", "status": status, "project": 1,
            "created_at": "2026-12-14T13:55:02Z", **extra}


def _client(*answers, version="v2"):
    """Each request gets the next answer (the last one is repeated); ``sent`` collects the paths."""
    queue, sent = list(answers), []

    def handler(request):
        sent.append(request.url.path)
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        status, payload = answer if isinstance(answer, tuple) else (200, answer)
        return httpx.Response(status, json=payload)

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


def test_wait_polls_until_the_run_ends():
    client, sent = _client(run("submitted"), run("running"), run("importing"), run("done", media_imported=4))

    done = client.ai_runs.wait(RUN, interval=0)

    assert done.status == AIRunStatus.DONE and done.ended and done.media_imported == 4
    assert sent == [f"/api/v2/ai-runs/{RUN}/"] * 4


def test_a_run_that_was_passed_is_read_again():
    client, sent = _client(run("done"))
    stale = AIRun.model_validate(run("running"))

    assert client.ai_runs.wait(stale, interval=0).status == "done" and len(sent) == 1


def test_a_partial_run_is_returned_without_error():
    client, _ = _client(run("partial", media_failed=2, error="2 media failed"))

    done = client.ai_runs.wait(RUN, interval=0)

    assert done.status == AIRunStatus.PARTIAL and done.media_failed == 2


@pytest.mark.parametrize("status", [AIRunStatus.FAILED, AIRunStatus.CANCELED])
def test_a_failed_or_canceled_run_raises_and_says_why(status):
    client, _ = _client(run(status, error="the worker died"))

    with pytest.raises(err.TaskFailedError, match=f"{status}.*the worker died") as caught:
        client.ai_runs.wait(RUN, interval=0)

    assert isinstance(caught.value.task, AIRun) and caught.value.task.pk == RUN and caught.value.task.status == status
    assert client.ai_runs.wait(RUN, interval=0, raise_on_failure=False).status == status


def test_wait_times_out_or_returns_the_last_state():
    client, _ = _client(run("running"))

    with pytest.raises(TimeoutError, match="still running"):
        client.ai_runs.wait(RUN, timeout=0.05, interval=0.01)

    assert client.ai_runs.wait(RUN, timeout=0.05, interval=0.01, raise_on_timeout=False).status == "running"


def test_a_long_interval_does_not_go_past_the_timeout():
    client, sent = _client(run("running"))

    client.ai_runs.wait(RUN, timeout=0.05, interval=60, raise_on_timeout=False)

    assert len(sent) == 2


@pytest.mark.parametrize("value", [None, "", "  ", 7])
def test_no_run_is_an_error_before_any_request(value):
    client, sent = _client(run("done"))

    with pytest.raises(ValueError, match="ai_run"):
        client.ai_runs.wait(value)

    assert sent == []


def test_a_run_that_is_not_there_is_not_found():
    client, _ = _client((404, {"status": 404, "title": "Not Found", "detail": "no run"}))

    with pytest.raises(err.NotFoundError):
        client.ai_runs.wait(RUN, interval=0)


def test_v1_has_no_runs():
    client, sent = _client(run("done"), version="v1")

    with pytest.raises(err.UnsupportedVersionError):
        client.ai_runs.wait(RUN)

    assert sent == []


@pytest.mark.parametrize("status, ended, succeeded", [
    ("submitted", False, False), ("running", False, False), ("importing", False, False),
    ("done", True, True), ("partial", True, False), ("failed", True, False), ("canceled", True, False),
])
def test_what_each_status_says(status, ended, succeeded):
    read = AIRun.model_validate(run(status))

    assert (read.ended, read.succeeded) == (ended, succeeded)


def test_the_error_of_the_server_does_not_put_secrets_in_the_message():
    client, _ = _client(run("failed", name="token=SECRET3", error="GET https://trapper.test/f?rt=SECRET1 password='SECRET2' Authorization: Token SECRET4"))

    with pytest.raises(err.TaskFailedError) as caught:
        client.ai_runs.wait(RUN, interval=0)

    assert "SECRET" not in str(caught.value) and "failed" in str(caught.value)
