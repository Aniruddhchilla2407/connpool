"""Exception hierarchy for connpool.

All exceptions inherit from PoolError so callers can catch broadly
(`except PoolError`) or narrowly (`except PoolTimeout`) as needed.
"""

from __future__ import annotations


class PoolError(Exception):
    """Base class for all connpool exceptions."""


class PoolClosed(PoolError):
    """Raised when an operation is attempted on a pool that has been closed."""

    def __init__(self, message: str = "operation attempted on a closed pool") -> None:
        super().__init__(message)


class PoolTimeout(PoolError):
    """Raised when acquire() cannot obtain a connection within acquire_timeout."""

    def __init__(self, timeout: float) -> None:
        self.timeout = timeout
        super().__init__(f"timed out after {timeout}s waiting for a connection")


class PoolExhausted(PoolError):
    """Raised when the pool is at max_size and non-blocking acquire is requested.

    This is distinct from PoolTimeout: PoolTimeout means "we waited and gave up",
    PoolExhausted means "we were told not to wait at all" (block=False).
    """

    def __init__(self, max_size: int) -> None:
        self.max_size = max_size
        super().__init__(f"pool exhausted: all {max_size} connections in use")


class ConnectionCreationError(PoolError):
    """Raised when create_fn() raises while the pool is trying to grow.

    Wraps the original exception so the caller can inspect it via __cause__.
    """

    def __init__(self, original: BaseException) -> None:
        self.original = original
        super().__init__(f"failed to create a new connection: {original!r}")
