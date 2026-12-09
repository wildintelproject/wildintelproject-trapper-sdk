"""A file written again within the same second does not resume the old upload (#228)."""
import os
from unittest.mock import MagicMock

from trapper_client.components.tus_uploader import TusUploader


def test_the_state_tells_apart_changes_within_a_second(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"a" * 10)
    os.utime(path, ns=(1_000_000_000_100, 1_000_000_000_100))
    uploader = TusUploader(client=MagicMock(base_url="http://x"))
    uploader._save_state(path, "r", 10, "http://x/u")
    assert uploader._load_state(path, "r", 10) == "http://x/u"

    path.write_bytes(b"b" * 10)
    os.utime(path, ns=(1_000_000_000_900, 1_000_000_000_900))
    assert uploader._load_state(path, "r", 10) is None
