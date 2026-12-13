"""``sdkcli``: the entry point of the development CLI. No server needed."""
from __future__ import annotations

import sys

import pytest

from trapper_client import _devcli


def test_it_runs_the_cli_of_the_checkout(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["sdkcli", "dump-source", "--help"])

    with pytest.raises(SystemExit) as exit_:
        _devcli.main()

    assert exit_.value.code == 0
    out = capsys.readouterr().out
    assert "sdkcli dump-source" in out and "--split" in out


def test_without_a_checkout_it_says_what_it_is(monkeypatch, tmp_path):
    monkeypatch.setattr(_devcli, "_repo_cli", lambda: tmp_path / "cli.py")

    with pytest.raises(SystemExit) as exit_:
        _devcli.main()

    assert "development tool" in str(exit_.value)
