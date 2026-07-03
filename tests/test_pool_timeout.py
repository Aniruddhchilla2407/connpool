from __future__ import annotations

import time

import pytest

from connpool import PoolExhausted, PoolTimeout


def test_acquire_blocks_until_release(make_pool):
    pool = make_pool(min_size=1, max_size=1, acquire_timeout=2.0)
    conn = pool.acquire()

    import threading

    result = {}

    def waiter():
        result["conn"] = pool.acquire()

    t = threading.Thread(target=waiter)
    t.start()
    time.sleep(0.1)
    assert "conn" not in result, "acquire() should still be blocked"

    pool.release(conn)
    t.join(timeout=2)
    assert result.get("conn") is conn, "waiter should get the released connection"
    pool.release(result["conn"])


def test_acquire_raises_pool_timeout_when_exhausted(make_pool):
    pool = make_pool(min_size=1, max_size=1)
    held = pool.acquire()
    start = time.monotonic()
    with pytest.raises(PoolTimeout):
        pool.acquire(timeout=0.3)
    elapsed = time.monotonic() - start
    assert 0.25 <= elapsed < 1.5, f"timeout fired at unexpected time: {elapsed}s"
    pool.release(held)


def test_acquire_non_blocking_raises_pool_exhausted(make_pool):
    pool = make_pool(min_size=1, max_size=1)
    held = pool.acquire()
    with pytest.raises(PoolExhausted):
        pool.acquire(block=False)
    pool.release(held)


def test_acquire_timeout_override_per_call(make_pool):
    pool = make_pool(min_size=1, max_size=1, acquire_timeout=10.0)
    held = pool.acquire()
    start = time.monotonic()
    with pytest.raises(PoolTimeout):
        pool.acquire(timeout=0.2)
    elapsed = time.monotonic() - start
    assert elapsed < 2.0, "per-call timeout override should take precedence over config"
    pool.release(held)


def test_acquire_timeout_none_waits_indefinitely_until_released(make_pool):
    pool = make_pool(min_size=1, max_size=1)
    conn = pool.acquire()

    import threading

    result = {}

    def waiter():
        result["conn"] = pool.acquire(timeout=None)

    t = threading.Thread(target=waiter)
    t.start()
    time.sleep(0.5)
    assert "conn" not in result
    pool.release(conn)
    t.join(timeout=2)
    assert result.get("conn") is conn
    pool.release(result["conn"])
