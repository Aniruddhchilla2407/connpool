from __future__ import annotations


def test_health_check_disabled_by_default_hands_out_dead_connection(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, health_check_on_acquire=False)
    conn = pool.acquire()
    conn.alive = False
    pool.release(conn)

    # health_check_on_acquire=False -> pool doesn't bother validating,
    # so it happily hands back the (now-dead) connection.
    same = pool.acquire()
    assert same is conn
    assert counters.validated == 0
    pool.release(same)


def test_health_check_enabled_discards_dead_connection(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, health_check_on_acquire=True)
    conn = pool.acquire()
    conn.alive = False
    pool.release(conn)

    fresh = pool.acquire()
    assert fresh is not conn
    assert fresh.alive
    assert counters.closed >= 1
    pool.release(fresh)


def test_health_check_validator_exception_treated_as_unhealthy(
    make_pool, create_fn, close_fn, counters
):
    from connpool import ConnectionPool, PoolConfig

    def flaky_validate(conn):
        if not conn.alive:
            raise RuntimeError("connection object is corrupted")
        return True

    pool = ConnectionPool(
        create_fn=create_fn,
        close_fn=close_fn,
        validate_fn=flaky_validate,
        config=PoolConfig(min_size=1, max_size=2, health_check_on_acquire=True),
    )
    try:
        conn = pool.acquire()
        conn.alive = False
        pool.release(conn)

        fresh = pool.acquire()  # must not raise even though validate_fn raises
        assert fresh is not conn
        pool.release(fresh)
    finally:
        pool.close()


def test_healthy_connections_are_not_discarded(make_pool, counters):
    pool = make_pool(min_size=1, max_size=2, health_check_on_acquire=True)
    conn = pool.acquire()
    pool.release(conn)
    same = pool.acquire()
    assert same is conn
    assert counters.closed == 0
    pool.release(same)


def test_close_fn_exception_does_not_propagate(make_pool):
    from connpool import ConnectionPool, PoolConfig

    def create_fn():
        class C:
            alive = True

        return C()

    def bad_close_fn(conn):
        raise RuntimeError("close failed")

    pool = ConnectionPool(
        create_fn=create_fn,
        close_fn=bad_close_fn,
        config=PoolConfig(min_size=1, max_size=1),
    )
    conn = pool.acquire()
    pool.release(conn)
    pool.close()  # must not raise despite close_fn always raising
