# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Work done by several threads at once, with a limit: the part that the downloads and the per-deployment counts share."""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Callable, Dict, Iterable, Iterator, Optional, Tuple, TypeVar

Item = TypeVar("Item")
Result = TypeVar("Result")


def run_concurrently(
    items: Iterable[Item],
    work: Callable[[Item], Result],
    max_workers: int,
    *,
    thread_name_prefix: str = "trapper",
) -> Iterator[Tuple[Item, Optional[Result], Optional[Exception]]]:
    """Call ``work(item)`` for each item in up to ``max_workers`` threads and give each outcome as it finishes.

    ``items`` is read lazily, with at most ``2 * max_workers`` jobs submitted and not yet collected (a window, not the
    whole iterator), so it can be a generator that does something for each item it hands over. The outcomes come in the
    order the jobs finish, not the order of the items.

    When the caller stops (an exception in its loop, or it closes the generator), the jobs that have not started are
    cancelled; the ones running are waited for.

    Args:
        items: What to call ``work`` with.
        work: The job; it runs in a worker thread.
        max_workers: How many threads work at once (at least 1).
        thread_name_prefix: Prefix of the names of the threads.

    Yields:
        ``(item, result, None)`` when ``work`` returned, or ``(item, None, error)`` when it raised an ``Exception``.

    Raises:
        BaseException: One that is not an ``Exception`` (``KeyboardInterrupt``) raised by a job, as it is.
    """
    max_workers = max(1, max_workers)
    running: Dict[Future, Item] = {}

    def collect(finished: set) -> Iterator[Tuple[Item, Optional[Result], Optional[Exception]]]:
        for future in finished:
            item = running.pop(future)
            error = future.exception()
            if error is None:
                yield item, future.result(), None
            elif isinstance(error, Exception):
                yield item, None, error
            else:
                raise error

    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix=thread_name_prefix) as pool:
        try:
            for item in items:
                running[pool.submit(work, item)] = item
                while len(running) >= 2 * max_workers:
                    yield from collect(wait(running, return_when=FIRST_COMPLETED).done)
            while running:
                yield from collect(wait(running, return_when=FIRST_COMPLETED).done)
        except BaseException:
            for future in running:
                future.cancel()  # what has not started never will; what is running is waited for on exit
            raise
