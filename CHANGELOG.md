# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - Unreleased

### Added
- Initial release of `ConnectionPool`: generic, thread-safe connection pooling via `create_fn` / `close_fn` / `validate_fn`.
- `PoolConfig` with `min_size`, `max_size`, `acquire_timeout`, `idle_timeout`, `max_lifetime`, `health_check_on_acquire`.
- `pool.connection()` context manager for guaranteed release on exceptions.
- Idle and lifetime-based connection recycling, with `reap_idle()` for proactive cleanup.
- `PoolStats` snapshot via `pool.stats()`.
- Exception hierarchy: `PoolError`, `PoolClosed`, `PoolTimeout`, `PoolExhausted`, `ConnectionCreationError`.
- Full test suite (basic ops, timeouts, health checks, lifecycle, concurrency stress tests).
- Examples for `sqlite3` and `requests.Session` pooling.
- Throughput benchmark vs. a naive single-lock approach.