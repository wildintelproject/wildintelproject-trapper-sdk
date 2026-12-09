"""The package says it is typed (PEP 561, #252)."""
from pathlib import Path

import trapper_client


def test_marker():
    assert (Path(trapper_client.__file__).parent / "py.typed").is_file()
