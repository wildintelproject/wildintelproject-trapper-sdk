"""``split_csv_by_size()`` reads row by row and leaves nothing behind when it fails (#231)."""
import tracemalloc

import pytest

from trapper_client.csv_chunking import split_csv_by_size


def test_it_does_not_hold_the_whole_file(tmp_path):
    source = tmp_path / "big.csv"
    source.write_text("a,b\n" + ("x" * 100 + ",y\n") * 50_000)
    tracemalloc.start()
    chunks = split_csv_by_size(source, max_bytes=64 * 1024)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    try:
        assert sum(len(c.read_text().splitlines()) - 1 for c in chunks) == 50_000
        assert peak < source.stat().st_size / 2
    finally:
        for chunk in chunks:
            chunk.unlink()


def test_a_failure_leaves_no_temporary_files(tmp_path, monkeypatch):
    source = tmp_path / "bad.csv"
    source.write_bytes(b"a\n" + b"x\n" * 20_000 + b"\xff\n")
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(out))
    with pytest.raises(UnicodeDecodeError):
        split_csv_by_size(source, max_bytes=100)
    assert list(out.iterdir()) == []
