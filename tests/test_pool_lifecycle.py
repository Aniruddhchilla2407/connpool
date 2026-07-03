from __future__ import annotations

import time


def test_idle_timeout_recycles_stale_idle_connection(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, idle_timeout=0.15, max_lifetime=None)
    conn = pool.acquire()
    pool.release(conn)

    time.sleep(0.25)
    fresh = pool.acquire()
    assert fresh is not conn
    assert counters.closed >= 1
    pool.release(fresh)


def test_connection_within_idle_timeout_is_reused(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, idle_timeout=5.0)
    conn = pool.acquire()
    pool.release(conn)
    same = pool.acquire()
    assert same is conn
    assert counters.closed == 0
    pool.release(same)


def test_max_lifetime_recycles_old_connection_on_release(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, idle_timeout=None, max_lifetime=0.15)
    conn = pool.acquire()
    time.sleep(0.25)
    pool.release(conn)  # released past max_lifetime -> should be closed, not pooled
    assert counters.closed >= 1
    assert pool.stats().idle == 0

    fresh = pool.acquire()
    assert fresh is not conn
    pool.release(fresh)


def test_reap_idle_proactively_closes_expired_connections(make_pool, counters):
    pool = make_pool(min_size=2, max_size=3, idle_timeout=0.15)
    time.sleep(0.25)
    reaped = pool.reap_idle()
    assert reaped == 2
    assert counters.closed == 2
    assert pool.stats().idle == 0
    assert pool.stats().total == 0


def test_reap_idle_leaves_fresh_connections_alone(make_pool, counters):
    pool = make_pool(min_size=2, max_size=3, idle_timeout=5.0)
    reaped = pool.reap_idle()
    assert reaped == 0
    assert pool.stats().idle == 2


def test_none_disables_idle_and_lifetime_recycling(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, idle_timeout=None, max_lifetime=None)
    conn = pool.acquire()
    pool.release(conn)
    time.sleep(0.2)
    same = pool.acquire()
    assert same is conn
    assert counters.closed == 0
    pool.release(same)
