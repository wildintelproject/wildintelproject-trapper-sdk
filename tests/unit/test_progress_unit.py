"""The standard progress events, and the bars that read them. No server needed."""
from __future__ import annotations

import builtins
import importlib

import pytest

from trapper_client.progress import Progress, ProgressCallback, rich_progress, tqdm_progress


def _run(total=10, unit="bytes", **kwargs):
    seen = []
    progress = Progress(lambda e, d: seen.append((e, dict(d))), "upload", total, unit, **kwargs)
    return progress, seen


def test_the_events_come_in_order_with_what_is_done_so_far():
    progress, seen = _run()

    progress.start()
    progress.advance(4)
    progress.advance(6, chunk=1)
    progress.finish()

    assert [e for e, _ in seen] == ["start", "advance", "advance", "finish"]
    assert seen[0][1] == {"task": "upload", "total": 10, "unit": "bytes", "done": 0}
    assert seen[1][1] == {"task": "upload", "total": 10, "unit": "bytes", "n": 4, "done": 4}
    assert seen[2][1]["chunk"] == 1 and seen[2][1]["done"] == 10
    assert seen[3][1] == {"task": "upload", "total": 10, "unit": "bytes", "ok": True, "done": 10}


def test_a_run_that_resumes_starts_with_what_was_sent_before():
    progress, seen = _run(done=6)

    progress.start()
    progress.advance(4)

    assert seen[0][1]["done"] == 6 and seen[1][1]["done"] == 10


def test_the_total_can_be_given_at_start():
    progress, seen = _run(total=None, unit="chunks")

    progress.start(total=3)

    assert seen[0][1]["total"] == 3


def test_finish_is_said_once():
    progress, seen = _run()

    progress.finish(ok=False)
    progress.finish(ok=True)

    assert [e for e, _ in seen] == ["finish"] and seen[0][1]["ok"] is False


def test_without_a_callback_nothing_happens():
    progress = Progress(None, "download")

    progress.start()
    progress.advance()
    progress.finish()

    assert progress.done == 1


def test_a_function_is_a_progress_callback():
    assert isinstance(lambda event, data: None, ProgressCallback)


def test_tqdm_draws_a_bar_that_follows_the_events(capsys):
    pytest.importorskip("tqdm")
    callback = tqdm_progress(file=None, disable=True)

    callback("start", {"task": "download", "total": 3, "unit": "files", "done": 0})
    callback("advance", {"task": "download", "n": 1, "done": 1, "total": 3, "unit": "files"})
    callback("finish", {"task": "download", "ok": True, "done": 1, "total": 3, "unit": "files"})
    callback("advance", {"n": 1})  # after the finish: ignored


def test_tqdm_counts_bytes_as_bytes():
    pytest.importorskip("tqdm")
    from unittest.mock import patch

    with patch("tqdm.tqdm") as bar:
        callback = tqdm_progress()
        callback("start", {"task": "upload", "total": 100, "unit": "bytes", "done": 0})

    assert bar.call_args.kwargs["unit"] == "B" and bar.call_args.kwargs["unit_scale"] is True


def test_rich_draws_a_bar_that_follows_the_events():
    pytest.importorskip("rich")
    with rich_progress(disable=True) as callback:
        callback("start", {"task": "import", "total": 2, "unit": "chunks", "done": 0})
        callback("advance", {"task": "import", "n": 1, "done": 1, "total": 2, "unit": "chunks"})
        callback("finish", {"task": "import", "ok": True, "done": 1, "total": 2, "unit": "chunks"})


@pytest.mark.parametrize("bar, library", [(lambda: tqdm_progress(), "tqdm"), (lambda: rich_progress().__enter__(), "rich")])
def test_without_the_library_it_says_how_to_install_it(monkeypatch, bar, library):
    real = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name.split(".")[0] == library:
            raise ImportError(name=name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)

    with pytest.raises(ImportError, match=f"pip install {library}"):
        bar()
