"""connpool — a generic, thread-safe connection pool for Python.

Works with any connection type (database, HTTP, Redis, or anything
else) via a simple create/close/validate function interface.

    from connpool import ConnectionPool, PoolConfig

    pool = ConnectionPool(
        create_fn=lambda: my_lib.connect(...),
        close_fn=lambda c: c.close(),
        config=PoolConfig(min_size=2, max_size=10),
    )

    with pool.connection() as conn:
        conn.do_something()

    pool.close()
"""

from .config import PoolConfig
from .exceptions import (
    ConnectionCreationError,
    PoolClosed,
    PoolError,
    PoolExhausted,
    PoolTimeout,
)
from .pool import ConnectionPool
from .stats import PoolStats

__version__ = "0.1.0"

__all__ = [
    "ConnectionPool",
    "PoolConfig",
    "PoolStats",
    "PoolError",
    "PoolClosed",
    "PoolTimeout",
    "PoolExhausted",
    "ConnectionCreationError",
    "__version__",
]
