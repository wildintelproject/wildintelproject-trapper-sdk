"""The ``dump-source`` command of cli.py: the code in one text file, or in parts of a size. No server needed."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from typer.testing import CliRunner

_SPEC = importlib.util.spec_from_file_location("sdk_cli", Path(__file__).resolve().parents[2] / "cli.py")
cli = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cli)

runner = CliRunner()


def _package(tmp_path: Path) -> Path:
    root = tmp_path / "pkg"
    (root / "sub" / "__pycache__").mkdir(parents=True)
    (root / "a.py").write_text("print('a')\n", encoding="utf-8")
    (root / "sub" / "b.py").write_text("x = 'ñ'\n", encoding="utf-8")
    (root / "sub" / "README.md").write_text("# Sub\n", encoding="utf-8")
    (root / "sub" / "__pycache__" / "b.cpython-312.pyc").write_bytes(b"\x00\x01")
    (root / "image.bin").write_bytes(b"\xff\xfe\x00\x80")
    return root


def test_it_has_every_text_file_with_its_name_and_no_compiled_or_binary_ones(tmp_path):
    (text,) = cli._build_parts(_package(tmp_path), None)

    assert [line for line in text.splitlines() if line.startswith("FILE:")] == [
        "FILE: pkg/a.py", "FILE: pkg/sub/README.md", "FILE: pkg/sub/b.py",
    ]
    assert "print('a')" in text and "x = 'ñ'" in text
    assert "pyc" not in text and "image.bin" not in text


def test_no_part_goes_over_the_limit_and_nothing_is_lost(tmp_path):
    root = tmp_path / "pkg"
    root.mkdir()
    for n in range(12):
        (root / f"m{n:02d}.py").write_text(f"# {n}\n" + "x = 1\n" * 40, encoding="utf-8")

    one = "".join(cli._build_parts(root, None))
    parts = cli._build_parts(root, 1000)

    assert len(parts) > 1
    assert all(len(p.encode("utf-8")) <= 1000 for p in parts)
    assert "".join(parts) == one
    assert sum(p.count("FILE:") for p in parts) == 12  # a file that fits is never cut


def test_a_file_over_the_limit_is_cut_at_line_ends(tmp_path):
    root = tmp_path / "pkg"
    root.mkdir()
    lines = [f"line_{n} = {n}\n" for n in range(200)]
    (root / "big.py").write_text("".join(lines), encoding="utf-8")

    parts = cli._build_parts(root, 700)

    assert len(parts) > 1 and all(len(p.encode("utf-8")) <= 700 for p in parts)
    body = "".join(line for p in parts for line in p.splitlines(keepends=True) if line.startswith("line_"))
    assert body == "".join(lines)
    assert "FILE: pkg/big.py (part 2)" in "".join(parts)


def test_a_line_longer_than_the_limit_is_cut_and_nothing_is_lost(tmp_path):
    root = tmp_path / "pkg"
    root.mkdir()
    (root / "wide.py").write_text("x = '" + "ñ" * 900 + "'\n", encoding="utf-8")

    parts = cli._build_parts(root, 400)

    assert all(len(p.encode("utf-8")) <= 400 for p in parts)
    assert "".join(p.split("=" * 80 + "\n")[-1].rstrip("\n") for p in parts) == "x = '" + "ñ" * 900 + "'"


def test_the_command_writes_one_file_or_numbered_parts(tmp_path):
    one = tmp_path / "out" / "source.txt"
    assert runner.invoke(cli.app, ["dump-source", "-o", str(one)]).exit_code == 0
    assert "FILE: trapper_client/__init__.py" in one.read_text(encoding="utf-8")

    parts = tmp_path / "parts" / "src.txt"
    assert runner.invoke(cli.app, ["dump-source", "-o", str(parts), "--split", "--max-kb", "100"]).exit_code == 0
    written = sorted(parts.parent.glob("src-*.txt"))
    assert len(written) > 1 and written[0].name == "src-001.txt"
    assert all(p.stat().st_size <= 100 * 1024 for p in written)
    assert "".join(p.read_text(encoding="utf-8") for p in written) == one.read_text(encoding="utf-8")
