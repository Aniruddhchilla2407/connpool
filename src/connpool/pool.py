"""Thread-safe, generic connection pool.

Design notes (read this before touching the locking logic):

- User-supplied callbacks (create_fn, close_fn, validate_fn) are NEVER
  invoked while holding self._lock. They may do I/O (open a socket,
  ping a server) and could take arbitrarily long or even re-enter the
  pool; holding the lock across them would let one slow/broken callback
  stall every other thread. Instead we "reserve" a slot count under the
  lock, release the lock, do the I/O, then re-acquire the lock briefly
  to record the result.

- threading.Condition (not a bare Lock) is used so acquire() can block
  efficiently until release() (or a slot becoming creatable) wakes it,
  rather than spin-polling.

- Every idle connection popped off the free list is checked for
  expiry (idle_timeout / max_lifetime) before being handed out, so
  callers never receive a stale connection. Expired connections are
  closed and the pool tries again rather than failing the caller.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Callable, Generic, TypeVar, Union

from ._slot import Slot
from .config import PoolConfig
from .exceptions import ConnectionCreationError, PoolClosed, PoolExhausted, PoolTimeout
from .stats import PoolStats

T = TypeVar("T")

CreateFn = Callable[[], T]
CloseFn = Callable[[T], None]
ValidateFn = Callable[[T], bool]


class _Unset:
    """Sentinel distinguishing 'argument not passed' from 'explicitly None'.

    acquire(timeout=None) means "wait forever" -- a real, meaningful value.
    So the default can't be None; it has to be this sentinel, meaning
    "fall back to config.acquire_timeout".
    """

    def __repr__(self) -> str:
        return "<unset>"


_UNSET = _Unset()
TimeoutArg = Union[float, None, _Unset]


class ConnectionPool(Generic[T]):
    """A generic, thread-safe pool of reusable connections.

    The pool has no idea what kind of connection it holds — a DB-API
    connection, an HTTP session, a Redis client, anything. It only
    needs three functions from the caller:

        create_fn()          -> new connection
        close_fn(conn)        -> tear a connection down (optional)
        validate_fn(conn)     -> bool, is this connection still healthy (optional)

    Example:
        >>> import sqlite3
        >>> pool = ConnectionPool(
        ...     create_fn=lambda: sqlite3.connect("app.db"),
        ...     close_fn=lambda c: c.close(),
        ...     config=PoolConfig(min_size=2, max_size=10),
        ... )
        >>> with pool.connection() as conn:
        ...     conn.execute("SELECT 1")
        >>> pool.close()
    """

    def __init__(
        self,
        create_fn: CreateFn[T],
        close_fn: CloseFn[T] | None = None,
        validate_fn: ValidateFn[T] | None = None,
        config: PoolConfig | None = None,
    ) -> None:
        self._create_fn = create_fn
        self._close_fn = close_fn
        self._validate_fn = validate_fn
        self._config = config or PoolConfig()

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)

        self._idle: list[Slot[T]] = []
        self._in_use: dict[int, Slot[T]] = {}  # keyed by id(conn)
        self._total = 0
        self._waiters = 0
        self._closed = False

        self._created_total = 0
        self._closed_total = 0

        self._fill_to_min()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def acquire(self, timeout: TimeoutArg = _UNSET, block: bool = True) -> T:
        """Check out a connection from the pool.

        Args:
            timeout: Max seconds to wait for a connection. Defaults to
                `config.acquire_timeout`. Pass a number to override it
                for this call, or None to wait indefinitely.
            block: If False, never wait — raise PoolExhausted immediately
                if no connection is free and the pool is already at
                max_size.

        Returns:
            A live connection of type T.

        Raises:
            PoolClosed: the pool has been closed.
            PoolTimeout: `block=True` and no connection became free
                within `timeout` seconds.
            PoolExhausted: `block=False` and the pool is at max_size
                with none free.
            ConnectionCreationError: create_fn() raised while growing
                the pool.
        """
        resolved_timeout: float | None = (
            self._config.acquire_timeout if isinstance(timeout, _Unset) else timeout
        )

        deadline = None if resolved_timeout is None else time.monotonic() + resolved_timeout

        while True:
            slot, reserved, expired = self._try_take_or_reserve_locked()

            for stale in expired:
                self._destroy_slot(stale)

            if slot is not None:
                if self._config.health_check_on_acquire and self._validate_fn is not None:
                    if not self._safe_validate(slot.conn):
                        self._destroy_slot(slot)
                        continue
                slot.mark_checked_out()
                with self._lock:
                    self._in_use[id(slot.conn)] = slot
                return slot.conn

            if reserved:
                try:
                    conn = self._create_fn()
                except Exception as exc:  # noqa: BLE001 - re-raised wrapped below
                    with self._cond:
                        self._total -= 1
                        self._cond.notify()
                    raise ConnectionCreationError(exc) from exc

                new_slot = Slot(conn)
                new_slot.mark_checked_out()
                with self._lock:
                    self._in_use[id(conn)] = new_slot
                    self._created_total += 1
                return conn

            # Nothing idle, pool already at max_size: wait or fail fast.
            if not block:
                raise PoolExhausted(self._config.max_size)

            with self._cond:
                if self._closed:
                    raise PoolClosed()
                remaining = None
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise PoolTimeout(resolved_timeout)  # type: ignore[arg-type]
                self._waiters += 1
                try:
                    self._cond.wait(remaining)
                finally:
                    self._waiters -= 1

    def release(self, conn: T) -> None:
        """Return a connection previously obtained from acquire() to the pool.

        Safe to call even if the pool has since been closed (the
        connection is simply closed instead of pooled). Raises
        ValueError if `conn` was not checked out from this pool.
        """
        with self._lock:
            slot = self._in_use.pop(id(conn), None)
            if slot is None:
                raise ValueError("connection was not acquired from this pool")
            slot.mark_returned()

            should_close = self._closed or slot.is_expired(
                self._config.idle_timeout, self._config.max_lifetime
            )
            if not should_close:
                self._idle.append(slot)
                self._cond.notify()
                return
            self._total -= 1

        # should_close path: do the (potentially slow) close outside the lock.
        self._safe_close(slot.conn)
        with self._lock:
            self._closed_total += 1
            self._cond.notify()

    @contextmanager
    def connection(self, timeout: TimeoutArg = _UNSET, block: bool = True) -> Iterator[T]:
        """Context-manager form of acquire()/release().

        Guarantees the connection is released even if the caller's
        code raises.

            with pool.connection() as conn:
                conn.execute(...)
        """
        conn = self.acquire(timeout=timeout, block=block)
        try:
            yield conn
        finally:
            self.release(conn)

    def reap_idle(self) -> int:
        """Close and drop any idle connections past idle_timeout/max_lifetime.

        Safe to call periodically from a background thread or scheduler
        to proactively trim stale connections rather than waiting for
        the next acquire() to discover them. Returns the number reaped.
        """
        with self._lock:
            keep: list[Slot[T]] = []
            expired: list[Slot[T]] = []
            for slot in self._idle:
                if slot.is_expired(self._config.idle_timeout, self._config.max_lifetime):
                    expired.append(slot)
                else:
                    keep.append(slot)
            self._idle = keep
            self._total -= len(expired)

        for slot in expired:
            self._destroy_slot(slot)
        return len(expired)

    def close(self) -> None:
        """Close the pool: close all idle connections and reject future acquire().

        In-use connections are closed as they're release()'d, not
        forcibly yanked from callers still using them.
        """
        with self._lock:
            if self._closed:
                return
            self._closed = True
            idle, self._idle = self._idle, []
            self._total -= len(idle)
            self._cond.notify_all()

        for slot in idle:
            self._safe_close(slot.conn)
            with self._lock:
                self._closed_total += 1

    def stats(self) -> PoolStats:
        """Return a point-in-time snapshot of pool metrics."""
        with self._lock:
            return PoolStats(
                total=self._total,
                in_use=len(self._in_use),
                idle=len(self._idle),
                waiters=self._waiters,
                min_size=self._config.min_size,
                max_size=self._config.max_size,
                created_total=self._created_total,
                closed_total=self._closed_total,
            )

    def __enter__(self) -> ConnectionPool[T]:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _fill_to_min(self) -> None:
        """Eagerly create min_size connections at construction time.

        Runs synchronously in __init__ — if create_fn() is broken,
        fail fast at pool creation rather than on the first caller's
        acquire().
        """
        for _ in range(self._config.min_size):
            conn = self._create_fn()
            slot: Slot[T] = Slot(conn)
            self._idle.append(slot)
            self._total += 1
            self._created_total += 1

    def _try_take_or_reserve_locked(
        self,
    ) -> tuple[Slot[T] | None, bool, list[Slot[T]]]:
        """Attempt to get a usable idle slot, or reserve room to create one.

        Returns (slot_or_None, reserved, expired_slots_discarded).
        At most one of (slot, reserved) is truthy. Expired idle slots
        encountered along the way are popped and returned for the
        caller to close outside the lock.
        """
        expired: list[Slot[T]] = []
        with self._lock:
            if self._closed:
                raise PoolClosed()

            while self._idle:
                candidate = self._idle.pop()
                if candidate.is_expired(self._config.idle_timeout, self._config.max_lifetime):
                    self._total -= 1
                    expired.append(candidate)
                    continue
                return candidate, False, expired

            if self._total < self._config.max_size:
                self._total += 1
                return None, True, expired

            return None, False, expired

    def _destroy_slot(self, slot: Slot[T]) -> None:
        """Close a slot's connection and record the closure. Lock-free call to user code."""
        self._safe_close(slot.conn)
        with self._lock:
            self._closed_total += 1
            self._cond.notify()

    def _safe_close(self, conn: T) -> None:
        if self._close_fn is None:
            return
        try:
            self._close_fn(conn)
        except Exception:  # noqa: BLE001 - best-effort cleanup, never propagate
            pass

    def _safe_validate(self, conn: T) -> bool:
        if self._validate_fn is None:
            return True
        try:
            return bool(self._validate_fn(conn))
        except Exception:  # noqa: BLE001 - a raising validator counts as "unhealthy"
            return False

    def __repr__(self) -> str:
        s = self.stats()
        return (
            f"ConnectionPool(total={s.total}, in_use={s.in_use}, "
            f"idle={s.idle}, waiters={s.waiters}, max_size={s.max_size})"
        )
