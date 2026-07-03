"""Pool real sqlite3 connections.

sqlite3 connections aren't thread-safe to share across threads by
default, which makes them a good demonstration of why you'd want a
pool: each thread gets its own connection, checked out and returned
automatically.

Run: python examples/sqlite_pool.py
"""

from __future__ import annotations

import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor

from connpool import ConnectionPool, PoolConfig


def main() -> None:
    db_path = tempfile.mktemp(suffix=".db")

    def create_fn() -> sqlite3.Connection:
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, msg TEXT)")
        return conn

    def close_fn(conn: sqlite3.Connection) -> None:
        conn.close()

    def validate_fn(conn: sqlite3.Connection) -> bool:
        try:
            conn.execute("SELECT 1")
            return True
        except sqlite3.Error:
            return False

    pool: ConnectionPool[sqlite3.Connection] = ConnectionPool(
        create_fn=create_fn,
        close_fn=close_fn,
        validate_fn=validate_fn,
        config=PoolConfig(
            min_size=2,
            max_size=8,
            acquire_timeout=5.0,
            health_check_on_acquire=True,
        ),
    )

    def insert_event(i: int) -> None:
        with pool.connection() as conn:
            conn.execute("INSERT INTO events (msg) VALUES (?)", (f"event-{i}",))
            conn.commit()

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(insert_event, range(50)))

    with pool.connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    print(f"Inserted {count} rows using pool: {pool.stats()}")

    pool.close()


if __name__ == "__main__":
    main()