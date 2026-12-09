"""Repeated ``409`` answers do not loop for ever (#225)."""
import asyncio

import httpx
import pytest

from trapper_client.components.tus_uploader import MAX_CONFLICTS, TusUploader, TusUploaderError


def _send(tmp_path, handler):
    path = tmp_path / "f"
    path.write_bytes(b"x" * 10)
    uploader = TusUploader(client=object(), chunk_size=4)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            await uploader._send(http, path, "http://x/u", 10, 0)

    asyncio.run(asyncio.wait_for(go(), 10))


def test_it_gives_up(tmp_path):
    sent = []

    def handler(request):
        if request.method == "PATCH":
            sent.append(1)
            return httpx.Response(409)
        return httpx.Response(200, headers={"Upload-Offset": "0"})

    with pytest.raises(TusUploaderError, match="409"):
        _send(tmp_path, handler)
    assert len(sent) == MAX_CONFLICTS + 1


def test_conflicts_that_are_not_in_a_row_do_not_count(tmp_path):
    held, calls = [0], []

    def handler(request):
        if request.method == "HEAD":
            return httpx.Response(200, headers={"Upload-Offset": str(held[0])})
        calls.append(1)
        if len(calls) % MAX_CONFLICTS:
            return httpx.Response(409)
        held[0] = min(10, held[0] + 4)
        return httpx.Response(204, headers={"Upload-Offset": str(held[0])})

    _send(tmp_path, handler)
    assert held == [10]
