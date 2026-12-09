"""A refused request of the v1 uploader is an ``HTTPUploaderError``, and only a server error is retried (#214)."""
import httpx
import pytest

from trapper_client.components.http_uploader import HTTPUploaderError, _check, _may_pass


@pytest.mark.parametrize("status, again", [(400, False), (403, False), (409, False), (500, True), (503, True)])
def test_the_error_carries_the_status_that_decides_the_retry(status, again):
    with pytest.raises(HTTPUploaderError) as caught:
        _check(httpx.Response(status, text="why"), "chunk")
    assert caught.value.status == status and "why" in str(caught.value)
    assert _may_pass(caught.value) is again


def test_what_else_is_retried():
    assert _may_pass(httpx.ConnectError("x"))
    assert not _may_pass(HTTPUploaderError("rejected"))


@pytest.mark.parametrize("status", [200, 201, 204])
def test_an_accepted_request_raises_nothing(status):
    _check(httpx.Response(status), "chunk")
