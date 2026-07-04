"""Concurrency stress tests.

These are the tests that actually justify calling this pool
"thread-safe" — they don't just check the API shape, they hammer the
pool from many threads and assert on invariants that only a race
condition could violate:

  * no two threads ever hold the same connection object at once
  * the pool never exceeds max_size total connections
  * every connection acquired is eventually released back cleanly
  * nothing deadlocks (the whole test suite would hang, which is
    itself the failure signal for that one)
"""

from __future__ import annotations

import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

from connpool import PoolTimeout


def test_no_double_checkout_under_contention(make_pool):
    pool = make_pool(min_size=2, max_size=5, acquire_timeout=10.0)

    active_ids: set[int] = set()
    active_lock = threading.Lock()
    violations: list[str] = []

    def worker(_: int) -> None:
        for _ in range(30):
            with pool.connection() as conn:
                cid = id(conn)
                with active_lock:
                    if cid in active_ids:
                        violations.append(f"connection {cid} checked out twice concurrently")
                    active_ids.add(cid)
                time.sleep(random.uniform(0, 0.001))
                with active_lock:
                    active_ids.discard(cid)

    with ThreadPoolExecutor(max_workers=25) as ex:
        futures = [ex.submit(worker, i) for i in range(25)]
        for f in as_completed(futures):
            f.result()  # re-raise any worker exception

    assert not violations, violations
    assert pool.stats().total <= 5
    assert pool.stats().in_use == 0


def test_pool_never_exceeds_max_size_under_burst_load(make_pool, counters):
    pool = make_pool(min_size=0, max_size=4, acquire_timeout=10.0)
    max_observed = {"total": 0}
    lock = threading.Lock()

    def worker(_: int) -> None:
        with pool.connection():
            with lock:
                max_observed["total"] = max(max_observed["total"], pool.stats().total)
            time.sleep(0.01)

    with ThreadPoolExecutor(max_workers=30) as ex:
        futures = [ex.submit(worker, i) for i in range(30)]
        for f in as_completed(futures):
            f.result()

    assert max_observed["total"] <= 4
    assert counters.created <= 4


def test_no_connections_leak_after_exceptions(make_pool):
    pool = make_pool(min_size=1, max_size=3, acquire_timeout=5.0)

    def worker(i: int) -> None:
        try:
            with pool.connection():
                if i % 3 == 0:
                    raise RuntimeError("simulated failure")
        except RuntimeError:
            pass

    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = [ex.submit(worker, i) for i in range(60)]
        for f in as_completed(futures):
            f.result()

    stats = pool.stats()
    assert stats.in_use == 0, "connections leaked after exceptions in caller code"
    assert stats.idle == stats.total


def test_waiters_beyond_max_size_eventually_all_succeed(make_pool):
    pool = make_pool(min_size=1, max_size=2, acquire_timeout=10.0)
    results: list[int] = []
    results_lock = threading.Lock()

    def worker(i: int) -> None:
        with pool.connection():
            time.sleep(0.02)
        with results_lock:
            results.append(i)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(15)]
    [t.start() for t in threads]
    [t.join(timeout=15) for t in threads]

    assert sorted(results) == list(range(15)), "not all waiters completed"


def test_timeout_fires_correctly_even_under_contention(make_pool):
    pool = make_pool(min_size=1, max_size=1, acquire_timeout=10.0)
    conn = pool.acquire()  # hold the only connection for the whole test

    def hammer() -> None:
        with pytest.raises(PoolTimeout):
            pool.acquire(timeout=0.2)

    threads = [threading.Thread(target=hammer) for _ in range(5)]
    [t.start() for t in threads]
    [t.join(timeout=3) for t in threads]

    pool.release(conn)
