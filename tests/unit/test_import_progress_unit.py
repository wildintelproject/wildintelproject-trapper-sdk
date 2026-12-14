"""The imports report their chunks with the standard progress events. No server needed."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from trapper_client.components.classifications import ClassificationsComponent
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.locations import LocationsComponent


@pytest.fixture
def table(tmp_path):
    path = tmp_path / "rows.csv"
    path.write_text("_id,name\n" + "".join(f"{n},{'x' * 40}\n" for n in range(40)), encoding="utf-8")
    return path


def _events():
    seen = []
    return seen, lambda event, data: seen.append((event, dict(data)))


def _locations():
    comp = LocationsComponent(MagicMock(api_flavor="legacy"))
    comp._import_locations_once = MagicMock(return_value=True)
    return comp, lambda comp, file, cb, **kw: comp.import_locations(file=file, research_project=1, timezone="UTC",
                                                                    progress_callback=cb, **kw)


def _deployments():
    comp = DeploymentsComponent(MagicMock(api_flavor="legacy"))
    comp._import_deployments_once = MagicMock(return_value=True)
    return comp, lambda comp, file, cb, **kw: comp.import_deployments(file=file, research_project=1, timezone="UTC",
                                                                      progress_callback=cb, **kw)


def _classifications():
    comp = ClassificationsComponent(MagicMock(api_flavor="legacy"))
    comp._import_classifications_once = MagicMock(return_value={})
    return comp, lambda comp, file, cb, **kw: comp.import_classifications(project_id=1, file=file, check_table=False,
                                                                          progress_callback=cb, **kw)


KINDS = [_locations, _deployments, _classifications]


@pytest.mark.parametrize("kind", KINDS)
def test_one_request_is_one_chunk(table, kind):
    comp, run = kind()
    seen, callback = _events()

    run(comp, table, callback)

    assert [e for e, _ in seen] == ["start", "advance", "finish"]
    assert seen[0][1] == {"task": "import", "total": 1, "unit": "chunks", "done": 0}
    assert seen[-1][1]["ok"] is True and seen[-1][1]["done"] == 1


@pytest.mark.parametrize("kind", KINDS)
def test_a_split_import_counts_each_chunk(table, kind):
    comp, run = kind()
    seen, callback = _events()

    run(comp, table, callback, split=True, chunk_size=300, delay=0)

    chunks = [d for e, d in seen if e == "advance"]
    assert len(chunks) > 2
    assert seen[0][1]["total"] == len(chunks) and [d["chunk"] for d in chunks] == list(range(len(chunks)))
    assert seen[-1][0] == "finish" and seen[-1][1]["ok"] is True and seen[-1][1]["done"] == len(chunks)


@pytest.mark.parametrize("kind", KINDS)
def test_a_chunk_that_raises_finishes_not_ok(table, kind):
    comp, run = kind()
    once = next(name for name in vars(comp) if name.endswith("_once"))
    getattr(comp, once).side_effect = RuntimeError("refused")
    seen, callback = _events()

    with pytest.raises(RuntimeError):
        run(comp, table, callback, split=True, chunk_size=300, delay=0)

    assert seen[-1][0] == "finish" and seen[-1][1]["ok"] is False


def test_a_locations_chunk_that_is_not_accepted_is_not_ok(table):
    comp, run = _locations()
    comp._import_locations_once.return_value = False
    seen, callback = _events()

    assert run(comp, table, callback, split=True, chunk_size=300, delay=0, raise_on_error=False) is False

    assert seen[-1][1]["ok"] is False
