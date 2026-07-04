"""Shared fixtures for the connpool test suite.

FakeConnection is deliberately simple (an id + an `alive` flag) so
tests can assert on pool *behavior* (did it reuse this object, did it
close that one) without any real I/O or external service.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

import pytest

from connpool import ConnectionPool, PoolConfig


@dataclass
class FakeConnection:
    id: int
    alive: bool = True


class Counters:
    """Thread-safe counters so concurrency tests can assert totals safely."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.created = 0
        self.closed = 0
        self.validated = 0

    def next_id(self) -> int:
        with self._lock:
            self.created += 1
            return self.created

    def record_close(self) -> None:
        with self._lock:
            self.closed += 1

    def record_validate(self) -> None:
        with self._lock:
            self.validated += 1


@pytest.fixture
def counters() -> Counters:
    return Counters()


@pytest.fixture
def create_fn(counters: Counters) -> Callable[[], FakeConnection]:
    def _create() -> FakeConnection:
        return FakeConnection(id=counters.next_id())

    return _create


@pytest.fixture
def close_fn(counters: Counters) -> Callable[[FakeConnection], None]:
    def _close(conn: FakeConnection) -> None:
        conn.alive = False
        counters.record_close()

    return _close


@pytest.fixture
def validate_fn(counters: Counters) -> Callable[[FakeConnection], bool]:
    def _validate(conn: FakeConnection) -> bool:
        counters.record_validate()
        return conn.alive

    return _validate


@pytest.fixture
def make_pool(create_fn, close_fn, validate_fn):
    """Factory fixture: make_pool(**config_overrides) -> ConnectionPool.

    Lets each test build a pool with exactly the config knobs it needs
    while sharing the same create/close/validate wiring (and therefore
    the same Counters instance) across the test.
    """
    pools: list[ConnectionPool[FakeConnection]] = []

    def _make(**overrides) -> ConnectionPool[FakeConnection]:
        config = PoolConfig(**overrides)
        pool = ConnectionPool(
            create_fn=create_fn,
            close_fn=close_fn,
            validate_fn=validate_fn,
            config=config,
        )
        pools.append(pool)
        return pool

    yield _make

    for pool in pools:
        pool.close()
