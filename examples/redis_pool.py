"""Pool real Redis client connections via redis-py.

Note: redis-py already ships its own internal connection pool
(redis.ConnectionPool), used automatically under the hood. This example
pools redis.Redis *client* objects with connpool anyway, to demonstrate
the same generic interface working against a genuinely different kind
of connection (an in-memory key-value store) than the earlier SQL
examples -- the point being connpool doesn't care what's behind
create_fn/close_fn/validate_fn.

Requires: pip install redis
Requires: a running Redis server (see README for local setup).
Run: python examples/redis_pool.py
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

try:
    import redis
except ImportError as exc:  # pragma: no cover
    raise SystemExit("This example requires redis-py: pip install redis") from exc

from connpool import ConnectionPool, PoolConfig

REDIS_URL = os.environ.get("CONNPOOL_EXAMPLE_REDIS_URL", "redis://localhost:6379/0")


def create_fn() -> redis.Redis:
    return redis.Redis.from_url(REDIS_URL, socket_connect_timeout=5)


def close_fn(client: redis.Redis) -> None:
    client.close()


def validate_fn(client: redis.Redis) -> bool:
    try:
        return bool(client.ping())
    except redis.RedisError:
        return False


def main() -> None:
    pool: ConnectionPool[redis.Redis] = ConnectionPool(
        create_fn=create_fn,
        close_fn=close_fn,
        validate_fn=validate_fn,
        config=PoolConfig(
            min_size=2,
            max_size=10,
            acquire_timeout=5.0,
            health_check_on_acquire=True,
        ),
    )

    def set_key(i: int) -> None:
        with pool.connection() as client:
            client.set(f"connpool:example:{i}", f"value-{i}", ex=60)

    print("Writing 200 keys from 20 concurrent threads...")
    with ThreadPoolExecutor(max_workers=20) as executor:
        list(executor.map(set_key, range(200)))

    with pool.connection() as client:
        sample = client.get("connpool:example:0")

    print(f"Sample readback: {sample!r}")
    print(f"Pool stats: {pool.stats()}")
    pool.close()


if __name__ == "__main__":
    main()