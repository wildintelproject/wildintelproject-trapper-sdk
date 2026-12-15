"""An incomplete ``.uploadmeta.json`` is built again (#210)."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from trapper_client.components.http_uploader import CHUNK_SIZE, HTTPUploader, _UploadState


def _complete(path):
    return {"file": str(path), "remote": "r", "server": "http://x", "size": 10, "mtime_ns": path.stat().st_mtime_ns,
            "chunk_size": CHUNK_SIZE, "total_chunks": 1, "file_hash": "h", "chunk_hashes": ["c"], "completed": {}}


@pytest.mark.parametrize("change", [
    {"file_hash": None}, {"chunk_hashes": None}, {"chunk_hashes": []}, {"completed": None},
])
def test_incomplete_metadata_is_rebuilt(tmp_path, change):
    path = tmp_path / "p.zip"
    path.write_bytes(b"x" * 10)
    state = _UploadState(path=str(tmp_path / "p.uploadmeta.json"))
    meta = {k: v for k, v in {**_complete(path), **change}.items() if v is not None}
    (tmp_path / "p.uploadmeta.json").write_text(json.dumps(meta))

    uploader = HTTPUploader(client=SimpleNamespace(base_url="http://x"))
    file_hash, hashes = asyncio.run(uploader._load_or_create_metadata(state, path, "r", 10))

    assert file_hash != "h" and len(hashes) == 1 and state.meta["completed"] == {}


def test_progress_of_another_server_is_not_reused(tmp_path):
    path = tmp_path / "p.zip"
    path.write_bytes(b"x" * 10)
    state = _UploadState(path=str(tmp_path / "p.uploadmeta.json"))
    (tmp_path / "p.uploadmeta.json").write_text(json.dumps({**_complete(path), "completed": {"0": "c"}}))

    other = HTTPUploader(client=SimpleNamespace(base_url="http://other"))
    asyncio.run(other._load_or_create_metadata(state, path, "r", 10))
    assert state.meta["completed"] == {} and state.meta["server"] == "http://other"

    same = HTTPUploader(client=SimpleNamespace(base_url="http://other/"))
    state2 = _UploadState(path=str(tmp_path / "p.uploadmeta.json"))
    state2.meta = {}
    asyncio.run(same._load_or_create_metadata(state2, path, "r", 10))
    assert state2.meta["server"] == "http://other"
