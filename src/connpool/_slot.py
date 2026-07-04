"""Internal wrapper around a raw connection object.

This module is private (leading underscore) — it's an implementation
detail of ConnectionPool, not part of the public API. Users never see
a Slot directly; acquire() hands them the raw connection (or a context
manager wrapping it).
"""

from __future__ import annotations

import time
from typing import Generic, TypeVar

T = TypeVar("T")


class Slot(Generic[T]):
    """Tracks lifecycle metadata for a single pooled connection.

    A Slot's raw `conn` is opaque to the pool — it's whatever create_fn()
    returned. Everything else here exists to answer two questions cheaply:
    "is this connection too old to keep using?" and "how long has it sat
    idle?"
    """

    __slots__ = ("conn", "created_at", "last_used_at", "in_use", "use_count")

    def __init__(self, conn: T) -> None:
        now = time.monotonic()
        self.conn: T = conn
        self.created_at: float = now
        self.last_used_at: float = now
        self.in_use: bool = False
        self.use_count: int = 0

    def mark_checked_out(self) -> None:
        self.in_use = True
        self.use_count += 1

    def mark_returned(self) -> None:
        self.in_use = False
        self.last_used_at = time.monotonic()

    def age(self) -> float:
        return time.monotonic() - self.created_at

    def idle_time(self) -> float:
        return time.monotonic() - self.last_used_at

    def is_expired(self, idle_timeout: float | None, max_lifetime: float | None) -> bool:
        """True if this slot should be discarded rather than reused.

        Only meaningful to call when the slot is idle (not in_use) — an
        in-use connection is never expired out from under its caller.
        """
        if max_lifetime is not None and self.age() > max_lifetime:
            return True
        if idle_timeout is not None and not self.in_use and self.idle_time() > idle_timeout:
            return True
        return False

    def __repr__(self) -> str:
        state = "in_use" if self.in_use else "idle"
        return (
            f"Slot({self.conn!r}, {state}, age={self.age():.1f}s, "
            f"use_count={self.use_count})"
        )