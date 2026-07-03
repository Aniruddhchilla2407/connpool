# connpool

A generic, thread-safe connection pool for Python. Works with any connection
type — database connections, HTTP sessions, Redis clients, or anything else —
through a simple `create` / `close` / `validate` function interface.

[![CI](https://github.com/Aniruddhchilla2407/connpool/actions/workflows/ci.yml/badge.svg)](https://github.com/Aniruddhchilla2407/connpool/actions/workflows/ci.yml)
<!-- [![PyPI](https://img.shields.io/pypi/v/connpool.svg)](https://pypi.org/project/connpool/)
[![Python versions](https://img.shields.io/pypi/pyversions/connpool.svg)](https://pypi.org/project/connpool/) -->

## Why

Most connection pools are tied to a specific library — SQLAlchemy pools
database connections, `urllib3` pools HTTP connections, `redis-py` pools
Redis clients. If you need to pool something else (a gRPC channel, a
third-party SDK client, an in-house RPC connection), you either write
one-off pooling code or pull in a library-specific pool that doesn't fit.

`connpool` is the generic version: you give it three functions
(how to create a connection, how to close one, and optionally how to check
if one is still healthy), and it handles sizing, blocking/timeout
semantics, thread safety, and connection recycling.

## Install

```bash
pip install connpool
```

## Quickstart

```python
import sqlite3
from connpool import ConnectionPool, PoolConfig

pool = ConnectionPool(
    create_fn=lambda: sqlite3.connect("app.db", check_same_thread=False),
    close_fn=lambda conn: conn.close(),
    config=PoolConfig(min_size=2, max_size=10, acquire_timeout=5.0),
)

with pool.connection() as conn:
    conn.execute("SELECT 1")

pool.close()
```

## Features

- **Generic** — works with any connection type via `create_fn` / `close_fn` / `validate_fn`.
- **Thread-safe** — built on `threading.Condition`; connections are never handed to two threads at once.
- **Bounded** — `min_size` / `max_size` control how many connections exist at all.
- **Blocking with timeouts** — `acquire()` blocks until a connection frees up, with a configurable timeout, or raises immediately in non-blocking mode.
- **Connection recycling** — `idle_timeout` and `max_lifetime` automatically retire stale connections; a background-safe `reap_idle()` lets you proactively sweep them.
- **Health checks** — optional `validate_fn` runs on checkout so callers never receive a dead connection.
- **Context-manager API** — `with pool.connection() as conn:` guarantees release even on exceptions.
- **Zero required dependencies**, fully typed (passes `mypy --strict`).

## API

### `ConnectionPool(create_fn, close_fn=None, validate_fn=None, config=None)`

| Argument | Description |
|---|---|
| `create_fn` | `() -> T`, creates a new connection. Called synchronously during pool construction (for `min_size`) and on-demand while growing. |
| `close_fn` | `(T) -> None`, tears a connection down. Exceptions are swallowed (best-effort cleanup). |
| `validate_fn` | `(T) -> bool`, returns whether a connection is still healthy. Used when `health_check_on_acquire=True`. |
| `config` | A `PoolConfig` instance. |

### `PoolConfig`

| Field | Default | Description |
|---|---|---|
| `min_size` | `1` | Connections created eagerly at pool startup. |
| `max_size` | `10` | Hard ceiling on total connections. |
| `acquire_timeout` | `30.0` | Seconds `acquire()` blocks before raising `PoolTimeout`. `None` = wait forever. |
| `idle_timeout` | `300.0` | Seconds a connection may sit idle before being recycled. `None` disables. |
| `max_lifetime` | `3600.0` | Max age of a connection regardless of use. `None` disables. |
| `health_check_on_acquire` | `False` | Run `validate_fn` before handing out a connection. |

### Methods

- `pool.acquire(timeout=..., block=True) -> T` — check out a connection.
- `pool.release(conn) -> None` — return a connection.
- `pool.connection(timeout=..., block=True)` — context manager wrapping acquire/release.
- `pool.reap_idle() -> int` — proactively close expired idle connections; returns count reaped.
- `pool.close()` — close the pool; idle connections close immediately, in-use ones close on release.
- `pool.stats() -> PoolStats` — live snapshot (`total`, `in_use`, `idle`, `waiters`, etc).

### Exceptions

All inherit from `PoolError`: `PoolClosed`, `PoolTimeout`, `PoolExhausted`, `ConnectionCreationError`.

## Examples

See [`examples/`](examples/) for pooling `sqlite3` connections and `requests.Session` objects.

## Benchmarks

See [`benchmarks/bench_throughput.py`](benchmarks/bench_throughput.py) — compares `connpool` against a naive single-lock approach under concurrent load.

## Development

```bash
git clone https://github.com/Aniruddhchilla2407/connpool.git
cd connpool
pip install -e ".[dev]"
pytest
mypy --strict src/connpool
ruff check src tests
```

## License

MIT — see [LICENSE](LICENSE).