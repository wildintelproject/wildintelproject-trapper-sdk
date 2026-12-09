"""Both uploaders raise an ``UploaderError`` and fit ``UploaderProtocol`` (#250)."""
import asyncio
from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client import UploaderProtocol, err
from trapper_client.components.http_uploader import HTTPUploader, HTTPUploaderError
from trapper_client.components.tus_uploader import TusUploader, TusUploaderError


def test_one_except_catches_both():
    for error in (HTTPUploaderError("x", status=403), TusUploaderError("x", status=403)):
        assert isinstance(error, err.UploaderError) and isinstance(error, err.APIError)
        assert error.status == 403 and str(error) == "x"


@pytest.mark.parametrize("uploader", [HTTPUploader, TusUploader])
def test_both_fit_the_protocol(uploader):
    assert isinstance(uploader(client=MagicMock()), UploaderProtocol)


@pytest.mark.parametrize("uploader", [HTTPUploader, TusUploader])
def test_a_server_that_cannot_be_reached(tmp_path, monkeypatch, uploader):
    async def nothing(seconds):
        return None

    monkeypatch.setattr(TusUploader._attempt.retry, "sleep", nothing)
    monkeypatch.setattr(HTTPUploader._upload_chunk.retry, "sleep", nothing)
    path = tmp_path / "x.zip"
    path.write_bytes(b"x" * 10)

    def down(request):
        raise httpx.ConnectError("down")

    client = MagicMock(base_url="http://x", access_token="t", user_name="u", user_password="p",
                       verify_ssl=True, server_version="v1")
    built = uploader(client=client, transport=httpx.MockTransport(down))
    with pytest.raises(err.UploaderError, match="down"):
        asyncio.run(built.upload_file(path, "x.zip"))
