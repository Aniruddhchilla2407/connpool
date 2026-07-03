"""Minimal end-to-end example: pool a fake connection type.

Run: python examples/basic_usage.py
"""

from __future__ import annotations

import random
import time
from concurrent.futures import ThreadPoolExecutor

from connpool import ConnectionPool, PoolConfig


class DummyConnection:
    """Stands in for a real network connection (DB, HTTP, Redis, ...)."""

    _next_id = 0

    def __init__(self) -> None:
        DummyConnection._next_id += 1
        self.id = DummyConnection._next_id
        print(f"  [create] connection #{self.id}")

    def query(self, sql: str) -> str:
        time.sleep(random.uniform(0.01, 0.05))  # simulate network latency
        return f"connection #{self.id} ran: {sql}"

    def close(self) -> None:
        print(f"  [close]  connection #{self.id}")


def main() -> None:
    pool: ConnectionPool[DummyConnection] = ConnectionPool(
        create_fn=DummyConnection,
        close_fn=lambda c: c.close(),
        config=PoolConfig(min_size=2, max_size=5, acquire_timeout=5.0),
    )

    print(f"Pool ready: {pool.stats()}\n")

    def worker(task_id: int) -> None:
        with pool.connection() as conn:
            result = conn.query(f"SELECT * FROM tasks WHERE id = {task_id}")
            print(f"  task {task_id}: {result}")

    print("Running 10 concurrent tasks against a pool of max 5 connections...")
    with ThreadPoolExecutor(max_workers=10) as executor:
        executor.map(worker, range(10))

    print(f"\nFinal stats: {pool.stats()}")
    pool.close()
    print("Pool closed.")


if __name__ == "__main__":
    main()