"""A file written again within the same second does not resume the old upload (#228)."""
import os
from unittest.mock import MagicMock

from trapper_client.components.tus_uploader import TusUploader


def test_the_state_tells_apart_changes_within_a_second(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"a" * 10)
    os.utime(path, ns=(1_000_000_000_100, 1_000_000_000_100))
    uploader = TusUploader(client=MagicMock(base_url="http://x"))
    uploader._save_state(path, "r", 10, "http://x/uploader/tus/u")
    assert uploader._load_state(path, "r", 10) == "http://x/uploader/tus/u"

    path.write_bytes(b"b" * 10)
    os.utime(path, ns=(1_000_000_000_900, 1_000_000_000_900))
    assert uploader._load_state(path, "r", 10) is None


def test_a_stored_url_of_another_server_is_not_resumed(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"a" * 10)
    uploader = TusUploader(client=MagicMock(base_url="http://x"))
    for url in ("http://evil.test/uploader/tus/u", "http://x.evil.test/uploader/tus/u", "http://x@evil.test/uploader/tus/u",
                "http://x/other/u", "//evil.test/uploader/tus/u", 7, None):
        uploader._save_state(path, "r", 10, url)
        assert uploader._load_state(path, "r", 10) is None, url


def test_a_server_under_a_prefix_keeps_its_prefix_once(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"a" * 10)
    uploader = TusUploader(client=MagicMock(base_url="https://host/trapper"))
    want = "https://host/trapper/uploader/tus/abc"
    for location in ("/trapper/uploader/tus/abc", "/uploader/tus/abc", "abc", want, "http://inner:1080/uploader/tus/abc"):
        assert uploader._resolve_location(location) == want, location
    uploader._save_state(path, "r", 10, want)
    assert uploader._load_state(path, "r", 10) == want
    assert uploader._resolve_location("//evil.test/x") .startswith("https://host/trapper/")
