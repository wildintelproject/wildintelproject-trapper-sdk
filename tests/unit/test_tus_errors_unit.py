"""What comes out of the v2 uploader is a ``TusUploaderError`` (#226)."""
import asyncio

import httpx
import pytest

from trapper_client.components.tus_uploader import TusUploader, TusUploaderError


def _offset(handler):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await TusUploader(client=object())._offset(http, "http://x/u")

    return asyncio.run(go())


def _down(request):
    raise httpx.ConnectError("down")


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch):
    async def nothing(seconds):
        return None

    monkeypatch.setattr(TusUploader._attempt.retry, "sleep", nothing)


@pytest.mark.parametrize("handler", [
    _down,
    lambda r: httpx.Response(503),
    lambda r: httpx.Response(200),
    lambda r: httpx.Response(200, headers={"Upload-Offset": "x"}),
])
def test_errors(handler):
    with pytest.raises(TusUploaderError):
        _offset(handler)


def test_a_server_error_is_still_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, headers={"Upload-Offset": "4"})

    assert _offset(handler) == 4 and len(calls) == 3
