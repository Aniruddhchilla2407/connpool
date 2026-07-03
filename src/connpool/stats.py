"""Live metrics snapshot for a ConnectionPool.

Exposed via ConnectionPool.stats() so callers can wire up monitoring
(log periodically, export to Prometheus, assert on in tests) without
reaching into pool internals.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PoolStats:
    """Point-in-time snapshot of pool state.

    Attributes:
        total: Total connections currently tracked by the pool (idle + in_use).
        in_use: Connections currently checked out to callers.
        idle: Connections sitting free, available for acquire().
        waiters: Threads currently blocked in acquire() waiting for a slot.
        min_size: Configured floor (for reference alongside live numbers).
        max_size: Configured ceiling (for reference alongside live numbers).
        created_total: Cumulative connections created since the pool started.
        closed_total: Cumulative connections closed (recycled or on shutdown).
    """

    total: int
    in_use: int
    idle: int
    waiters: int
    min_size: int
    max_size: int
    created_total: int
    closed_total: int
