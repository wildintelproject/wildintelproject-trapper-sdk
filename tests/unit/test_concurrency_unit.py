"""``run_concurrently``: the threads of the downloads and the counts, with a limit. No server needed."""
from __future__ import annotations

import threading
import time

import pytest

from trapper_client.components._concurrency import run_concurrently


def test_every_item_gives_its_result():
    outcomes = list(run_concurrently(range(20), lambda n: n * n, 4))

    assert sorted((item, result) for item, result, _ in outcomes) == [(n, n * n) for n in range(20)]
    assert all(error is None for _, _, error in outcomes)


def test_an_error_of_a_job_is_given_and_the_rest_go_on():
    def work(n):
        if n == 3:
            raise ValueError("three")
        return n

    outcomes = {item: (result, error) for item, result, error in run_concurrently(range(6), work, 2)}

    assert isinstance(outcomes[3][1], ValueError) and outcomes[3][0] is None
    assert [outcomes[n] for n in (0, 1, 2, 4, 5)] == [(n, None) for n in (0, 1, 2, 4, 5)]


def test_no_more_threads_than_the_limit_work_at_once():
    lock, active, peak = threading.Lock(), [0], [0]

    def work(_):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.01)
        with lock:
            active[0] -= 1

    list(run_concurrently(range(30), work, 3))

    assert 1 < peak[0] <= 3


def test_the_items_are_read_as_the_jobs_finish_not_all_at_once():
    read = []

    def items():
        for n in range(100):
            read.append(n)
            yield n

    outcomes = run_concurrently(items(), lambda n: n, 2)
    next(outcomes)

    assert len(read) <= 2 * 2 + 1  # the window is twice the workers
    outcomes.close()


def test_stopping_cancels_the_jobs_that_have_not_started():
    started = []

    def work(n):
        started.append(n)
        time.sleep(0.05)

    with pytest.raises(RuntimeError):
        for _ in run_concurrently(range(50), work, 1):
            raise RuntimeError("stop")

    assert len(started) < 50


def test_a_limit_below_one_is_one():
    assert [r for _, r, _ in run_concurrently([1, 2], lambda n: n, 0)] == [1, 2]
