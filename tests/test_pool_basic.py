from __future__ import annotations

import pytest

from connpool import PoolClosed


def test_min_size_created_eagerly(make_pool, counters):
    pool = make_pool(min_size=3, max_size=5)
    assert counters.created == 3
    stats = pool.stats()
    assert stats.total == 3
    assert stats.idle == 3
    assert stats.in_use == 0


def test_acquire_returns_a_connection(make_pool):
    pool = make_pool(min_size=1, max_size=5)
    conn = pool.acquire()
    assert conn.alive is True
    assert pool.stats().in_use == 1
    pool.release(conn)
    assert pool.stats().in_use == 0


def test_release_reuses_connection_object(make_pool, counters):
    pool = make_pool(min_size=1, max_size=5)
    c1 = pool.acquire()
    pool.release(c1)
    c2 = pool.acquire()
    assert c1 is c2, "expected the same connection object to be reused"
    assert counters.created == 1
    pool.release(c2)


def test_pool_grows_beyond_min_up_to_max(make_pool, counters):
    pool = make_pool(min_size=1, max_size=3)
    held = [pool.acquire() for _ in range(3)]
    assert counters.created == 3
    assert pool.stats().total == 3
    assert pool.stats().in_use == 3
    for c in held:
        pool.release(c)


def test_connection_context_manager_releases_on_success(make_pool):
    pool = make_pool(min_size=1, max_size=3)
    with pool.connection() as conn:
        assert pool.stats().in_use == 1
        assert conn.alive
    assert pool.stats().in_use == 0
    assert pool.stats().idle == 1


def test_connection_context_manager_releases_on_exception(make_pool):
    pool = make_pool(min_size=1, max_size=3)
    with pytest.raises(RuntimeError):
        with pool.connection():
            assert pool.stats().in_use == 1
            raise RuntimeError("boom")
    assert pool.stats().in_use == 0


def test_release_of_foreign_connection_raises(make_pool):
    pool = make_pool(min_size=1, max_size=3)

    class NotFromThisPool:
        pass

    with pytest.raises(ValueError):
        pool.release(NotFromThisPool())


def test_double_release_raises(make_pool):
    pool = make_pool(min_size=1, max_size=3)
    conn = pool.acquire()
    pool.release(conn)
    with pytest.raises(ValueError):
        pool.release(conn)


def test_close_rejects_further_acquire(make_pool):
    pool = make_pool(min_size=1, max_size=3)
    pool.close()
    with pytest.raises(PoolClosed):
        pool.acquire()


def test_close_is_idempotent(make_pool):
    pool = make_pool(min_size=1, max_size=3)
    pool.close()
    pool.close()  # must not raise


def test_close_closes_idle_connections(make_pool, counters):
    pool = make_pool(min_size=2, max_size=3)
    assert counters.closed == 0
    pool.close()
    assert counters.closed == 2


def test_min_size_zero_creates_lazily(make_pool, counters):
    pool = make_pool(min_size=0, max_size=2)
    assert counters.created == 0
    conn = pool.acquire()
    assert counters.created == 1
    pool.release(conn)


def test_pool_config_rejects_invalid_sizes():
    from connpool import PoolConfig

    with pytest.raises(ValueError):
        PoolConfig(min_size=-1)
    with pytest.raises(ValueError):
        PoolConfig(max_size=0)
    with pytest.raises(ValueError):
        PoolConfig(min_size=5, max_size=2)
