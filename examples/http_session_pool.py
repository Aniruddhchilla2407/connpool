"""Pool requests.Session objects.

Each Session keeps its own connection pool (via urllib3) under the
hood, so reusing Session objects across requests to the same host
avoids repeated TCP/TLS handshakes. This wraps that in connpool so
you get bounded concurrency, timeouts, and health checks on top.

Requires: pip install requests
Run: python examples/http_session_pool.py
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

try:
    import requests
except ImportError as exc:  # pragma: no cover
    raise SystemExit("This example requires the 'requests' package: pip install requests") from exc

from connpool import ConnectionPool, PoolConfig


def create_fn() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": "connpool-example/0.1"})
    return session


def close_fn(session: requests.Session) -> None:
    session.close()


def validate_fn(session: requests.Session) -> bool:
    # Cheap check: session object still has an open adapter.
    return session.adapters is not None


def main() -> None:
    pool: ConnectionPool[requests.Session] = ConnectionPool(
        create_fn=create_fn,
        close_fn=close_fn,
        validate_fn=validate_fn,
        config=PoolConfig(min_size=2, max_size=6, acquire_timeout=10.0),
    )

    urls = [f"https://httpbin.org/get?i={i}" for i in range(12)]

    def fetch(url: str) -> int:
        with pool.connection() as session:
            resp = session.get(url, timeout=10)
            return resp.status_code

    with ThreadPoolExecutor(max_workers=6) as executor:
        statuses = list(executor.map(fetch, urls))

    print(f"Fetched {len(statuses)} URLs, statuses: {statuses}")
    print(f"Pool stats: {pool.stats()}")
    pool.close()


if __name__ == "__main__":
    main()