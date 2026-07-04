"""Pool real PostgreSQL connections via psycopg2.

Requires: pip install psycopg2-binary
Requires: a running Postgres server (see README for local setup).
Run: python examples/postgres_pool.py

Configure the connection via environment variables (see connect_fn below)
rather than hardcoding credentials -- standard practice for anything that
touches a real database.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

try:
    import psycopg2
    import psycopg2.extensions
except ImportError as exc:  # pragma: no cover
    raise SystemExit("This example requires psycopg2: pip install psycopg2-binary") from exc

from connpool import ConnectionPool, PoolConfig

PG_DSN = os.environ.get(
    "CONNPOOL_EXAMPLE_PG_DSN",
    "host=localhost dbname=connpool_test user=postgres password=postgres",
)


def create_fn() -> psycopg2.extensions.connection:
    conn = psycopg2.connect(PG_DSN)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS events (id SERIAL PRIMARY KEY, msg TEXT)")
    return conn


def close_fn(conn: psycopg2.extensions.connection) -> None:
    conn.close()


def validate_fn(conn: psycopg2.extensions.connection) -> bool:
    if conn.closed:
        return False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        return True
    except psycopg2.Error:
        return False


def main() -> None:
    pool: ConnectionPool[psycopg2.extensions.connection] = ConnectionPool(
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

    def insert_event(i: int) -> None:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO events (msg) VALUES (%s)", (f"event-{i}",))

    print("Inserting 100 rows from 10 concurrent threads...")
    with ThreadPoolExecutor(max_workers=10) as executor:
        list(executor.map(insert_event, range(100)))

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM events")
            count = cur.fetchone()[0]

    print(f"Inserted {count} rows. Pool stats: {pool.stats()}")
    pool.close()


if __name__ == "__main__":
    main()