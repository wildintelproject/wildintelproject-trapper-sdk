# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""``sdkcli``: the development CLI of the repository (``cli.py`` at its root).

``cli.py`` is a tool for working on the SDK (tests, docs, Trapper test instances, source dump) and needs the repository
and the development dependencies (typer, rich), so it is not part of the package. This entry point finds it when the SDK
is installed from a checkout (``uv run sdkcli ...``) and says what it is when it is not.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

PROG = "sdkcli"


def _repo_cli() -> Path:
    """Where ``cli.py`` is in a checkout: two levels over ``src/trapper_client``."""
    return Path(__file__).resolve().parents[2] / "cli.py"


def main() -> None:
    """Run the repository's CLI, or explain that this install has none."""
    path = _repo_cli()
    if not path.is_file():
        sys.exit(f"{PROG} is the development tool of the wildintel-trapper-sdk repository: "
                 "run it from a checkout (uv run sdkcli --help).")
    try:
        spec = importlib.util.spec_from_file_location("sdk_dev_cli", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except ModuleNotFoundError as exc:
        sys.exit(f"{PROG} needs the development dependencies ({exc.name} is missing): uv sync")
    module.app(prog_name=PROG)
