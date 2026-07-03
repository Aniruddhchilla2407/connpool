"""Configuration for ConnectionPool.

Kept as a plain, validated dataclass rather than scattering keyword
arguments across ConnectionPool.__init__, so the config can be
constructed once, logged, and passed around independently of the pool.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PoolConfig:
    """Settings that control pool sizing, timeouts, and connection lifecycle.

    Attributes:
        min_size: Number of connections eagerly created when the pool starts.
            Must be >= 0.
        max_size: Hard ceiling on total connections (in-use + idle). Must be
            >= min_size and >= 1.
        acquire_timeout: Max seconds acquire() will block waiting for a free
            connection before raising PoolTimeout. None means wait forever.
        idle_timeout: If a connection has sat idle in the pool longer than
            this many seconds, it is closed and replaced on next use rather
            than handed out. None disables idle recycling.
        max_lifetime: Hard cap on a connection's total age (since creation),
            regardless of activity. Guards against servers that silently
            drop long-lived connections. None disables lifetime recycling.
        health_check_on_acquire: If True, validate_fn (if provided to the
            pool) is run on a connection before handing it to the caller.
            Failing connections are discarded and replaced.
        validate_timeout: Optional cap on how long validate_fn is allowed to
            run for a single check. None means no cap (caller's validate_fn
            controls its own timeout).
    """

    min_size: int = 1
    max_size: int = 10
    acquire_timeout: float | None = 30.0
    idle_timeout: float | None = 300.0
    max_lifetime: float | None = 3600.0
    health_check_on_acquire: bool = False
    validate_timeout: float | None = None

    def __post_init__(self) -> None:
        if self.min_size < 0:
            raise ValueError(f"min_size must be >= 0, got {self.min_size}")
        if self.max_size < 1:
            raise ValueError(f"max_size must be >= 1, got {self.max_size}")
        if self.min_size > self.max_size:
            raise ValueError(
                f"min_size ({self.min_size}) cannot exceed max_size ({self.max_size})"
            )
        if self.acquire_timeout is not None and self.acquire_timeout < 0:
            raise ValueError("acquire_timeout must be >= 0 or None")
        if self.idle_timeout is not None and self.idle_timeout <= 0:
            raise ValueError("idle_timeout must be > 0 or None")
        if self.max_lifetime is not None and self.max_lifetime <= 0:
            raise ValueError("max_lifetime must be > 0 or None")