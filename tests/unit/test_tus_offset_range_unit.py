"""The offsets of the server must fit the file (#246)."""
import asyncio
from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client.components.tus_uploader import TusUploader, TusUploaderError


def _upload(tmp_path, head, patch):
    """Resume an upload of 10 bytes; return the methods requested."""
    path = tmp_path / "f"
    path.write_bytes(b"x" * 10)
    seen = []

    def handler(request):
        seen.append(request.method)
        if request.method == "HEAD":
            return httpx.Response(200, headers=head)
        if request.method == "POST":
            return httpx.Response(201, headers={"Location": "http://x/uploader/tus/new"})
        return patch(request)

    client = MagicMock(base_url="http://x", access_token="t", verify_ssl=True)
    uploader = TusUploader(client=client, transport=httpx.MockTransport(handler))
    uploader._save_state(path, "r", 10, "http://x/uploader/tus/old")
    asyncio.run(asyncio.wait_for(uploader.upload_file(path, "r"), 10))
    return seen


def _accept_all(request):
    sent = int(request.headers["Upload-Offset"]) + len(request.content)
    return httpx.Response(204, headers={"Upload-Offset": str(sent)})


@pytest.mark.parametrize("head", [{"Upload-Offset": "999"}, {"Upload-Offset": "4", "Upload-Length": "500"}])
def test_a_saved_upload_that_does_not_fit_starts_again(tmp_path, head):
    assert _upload(tmp_path, head, _accept_all) == ["HEAD", "POST", "PATCH"]


@pytest.mark.parametrize("head, expected", [
    ({"Upload-Offset": "10", "Upload-Length": "10"}, ["HEAD"]),
    ({"Upload-Offset": "4"}, ["HEAD", "PATCH"]),
])
def test_a_saved_upload_that_fits_is_resumed(tmp_path, head, expected):
    assert _upload(tmp_path, head, _accept_all) == expected


@pytest.mark.parametrize("answer", ["0", "4", "999"])
def test_an_impossible_answer_to_a_chunk(tmp_path, answer):
    with pytest.raises(TusUploaderError, match="offset"):
        _upload(tmp_path, {"Upload-Offset": "4"}, lambda r: httpx.Response(204, headers={"Upload-Offset": answer}))
    assert (tmp_path / "f.tusmeta.json").exists()


def test_an_offset_beyond_the_file_after_a_conflict(tmp_path):
    answers = iter(["4", "999"])
    path = tmp_path / "f"
    path.write_bytes(b"x" * 10)

    def handler(request):
        if request.method == "HEAD":
            return httpx.Response(200, headers={"Upload-Offset": next(answers)})
        return httpx.Response(409)

    uploader = TusUploader(client=object())

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            offset = await uploader._offset(http, "http://x/u", 10)
            await uploader._send(http, path, "http://x/u", 10, offset)

    with pytest.raises(TusUploaderError, match="999"):
        asyncio.run(go())
