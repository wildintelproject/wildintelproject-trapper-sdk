# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""One way to follow the long operations of the SDK: downloads, uploads and imports in chunks.

Every such operation takes ``progress_callback=callback`` where ``callback(event, data)`` is called with these
**standard events**, always in this order: one ``"start"``, any number of ``"advance"``, one ``"finish"``.

=========== ==============================================================================================
event       ``data``
=========== ==============================================================================================
``start``   ``task`` (``"download"``, ``"upload"``, ``"import"``, ``"export"``), ``total`` (``None`` if not known),
            ``unit`` (``"files"``, ``"bytes"``, ``"chunks"``, ``"classifications"``)
``advance`` ``task``, ``n`` (what was done now), ``done`` (all so far), ``total``, ``unit`` and what the
            operation says about it (a download: ``status``, ``path``, ``resource``, ``error``)
``finish``  ``task``, ``ok`` (``False`` if something failed or the operation stopped), ``done``, ``total``,
            ``unit``
=========== ==============================================================================================

The operations also send the events of their own that they always had (``"downloaded"``, ``"chunk_progress"``...):
a callback that only reads the three above works with all of them, and one that ignores what it does not know
is not bothered by the others.

``tqdm_progress()`` and ``rich_progress()`` are callbacks ready to use; ``ProgressCallback`` is the type of any.

Example::

    from trapper_client.progress import tqdm_progress

    client.resources.download_many(resources, "./imgs", progress_callback=tqdm_progress())
"""
from __future__ import annotations

import contextlib
from typing import Any, Callable, Iterator, Mapping, Optional, Protocol, runtime_checkable

__all__ = ["ProgressCallback", "Progress", "tqdm_progress", "rich_progress", "START", "ADVANCE", "FINISH"]

START, ADVANCE, FINISH = "start", "advance", "finish"


@runtime_checkable
class ProgressCallback(Protocol):
    """What ``progress_callback=`` takes: anything called as ``callback(event, data)``."""

    def __call__(self, event: str, data: Mapping[str, Any]) -> None:
        """React to one event (see the module's table)."""


class Progress:
    """The standard events of one operation. With no callback every method does nothing.

    Args:
        callback: The ``progress_callback`` of the operation (or ``None``).
        task: ``"download"``, ``"upload"``, ``"import"`` or ``"export"``.
        total: How much there is to do, if known.
        unit: What is counted: ``"files"``, ``"bytes"``, ``"chunks"``, ``"classifications"``.
        done: What was done before this run (a resumed upload).
    """

    def __init__(self, callback: Optional[Callable[[str, Mapping[str, Any]], None]], task: str,
                 total: Optional[int] = None, unit: str = "items", done: int = 0) -> None:
        self.callback, self.task, self.total, self.unit, self.done = callback, task, total, unit, done
        self._finished = False

    def _send(self, event: str, **data: Any) -> None:
        if self.callback:
            self.callback(event, {"task": self.task, "total": self.total, "unit": self.unit, **data})

    def start(self, total: Optional[int] = None) -> None:
        """Say that the operation begins (``total`` may be given now if it was not known)."""
        if total is not None:
            self.total = total
        self._send(START, done=self.done)

    def advance(self, n: int = 1, **extra: Any) -> None:
        """Say that ``n`` more were done; ``extra`` goes in the event as it is."""
        self.done += n
        self._send(ADVANCE, n=n, done=self.done, **extra)

    def finish(self, ok: bool = True, **extra: Any) -> None:
        """Say that the operation ended (once: a second call does nothing)."""
        if not self._finished:
            self._finished = True
            self._send(FINISH, ok=ok, done=self.done, **extra)


def tqdm_progress(**options: Any) -> Callable[[str, Mapping[str, Any]], None]:
    """A callback that draws a ``tqdm`` bar (``pip install tqdm``); ``options`` go to ``tqdm``.

    Bytes are shown as bytes (``B``, scaled); the bar closes by itself at ``finish``.

    Returns:
        The callback, for ``progress_callback=``.

    Raises:
        ImportError: ``tqdm`` is not installed.
    """
    try:
        from tqdm import tqdm
    except ImportError as exc:
        raise ImportError('tqdm is needed for this: pip install tqdm') from exc

    bar: dict[str, Any] = {}

    def callback(event: str, data: Mapping[str, Any]) -> None:
        if event == START:
            kwargs = {"total": data.get("total"), "desc": data.get("task"), **options}
            if data.get("unit") == "bytes":
                kwargs.update(unit="B", unit_scale=True, unit_divisor=1024)
            else:
                kwargs.setdefault("unit", str(data.get("unit") or "it"))
            bar["bar"] = tqdm(initial=data.get("done") or 0, **kwargs)
        elif event == ADVANCE and "bar" in bar:
            if data.get("total") and not bar["bar"].total:
                bar["bar"].total = data["total"]
            bar["bar"].update(data.get("n") or 0)
        elif event == FINISH and "bar" in bar:
            bar.pop("bar").close()

    return callback


@contextlib.contextmanager
def rich_progress(**options: Any) -> Iterator[Callable[[str, Mapping[str, Any]], None]]:
    """A callback that draws a ``rich`` bar, as a context manager (``pip install rich``).

    Example::

        with rich_progress() as progress:
            client.resources.download_many(resources, "./imgs", progress_callback=progress)

    Yields:
        The callback, for ``progress_callback=``.

    Raises:
        ImportError: ``rich`` is not installed.
    """
    try:
        from rich.progress import BarColumn, MofNCompleteColumn, Progress as RichProgress, TaskProgressColumn, TextColumn
        from rich.progress import TimeRemainingColumn
    except ImportError as exc:
        raise ImportError('rich is needed for this: pip install rich') from exc

    columns = [TextColumn("{task.description}"), BarColumn(), TaskProgressColumn(), MofNCompleteColumn(),
               TimeRemainingColumn()]
    tasks: dict[str, Any] = {}
    with RichProgress(*columns, **options) as display:
        def callback(event: str, data: Mapping[str, Any]) -> None:
            if event == START:
                tasks["id"] = display.add_task(str(data.get("task")), total=data.get("total"),
                                               completed=data.get("done") or 0)
            elif event == ADVANCE and "id" in tasks:
                display.update(tasks["id"], advance=data.get("n") or 0, total=data.get("total"))
            elif event == FINISH and "id" in tasks:
                display.update(tasks.pop("id"), completed=data.get("done") or 0, total=data.get("total"))

        yield callback
