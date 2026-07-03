"""Benchmark connpool's throughput vs a naive single-lock 'pool'.

Motivation: a lock-per-checkout naive pool (grab a global lock, hand
out the one shared connection, release the lock) serializes all
access — throughput is bounded by 1/latency regardless of thread
count. connpool allows up to max_size connections to be in flight
concurrently, so throughput should scale with max_size until you hit
the ceiling imposed by the workload itself.

Run: python benchmarks/bench_throughput.py
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from connpool import ConnectionPool, PoolConfig

SIMULATED_WORK_SECONDS = 0.005
NUM_OPERATIONS = 400
THREAD_COUNTS = [1, 4, 8, 16, 32]


class FakeConnection:
    def __init__(self, cid: int) -> None:
        self.id = cid

    def do_work(self) -> None:
        time.sleep(SIMULATED_WORK_SECONDS)


def bench_connpool(max_size: int, num_threads: int, num_ops: int) -> float:
    counter = {"n": 0}

    def create_fn() -> FakeConnection:
        counter["n"] += 1
        return FakeConnection(counter["n"])

    pool: ConnectionPool[FakeConnection] = ConnectionPool(
        create_fn=create_fn,
        config=PoolConfig(min_size=max_size, max_size=max_size, acquire_timeout=30.0),
    )

    def worker(_: int) -> None:
        with pool.connection() as conn:
            conn.do_work()

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=num_threads) as ex:
        list(ex.map(worker, range(num_ops)))
    elapsed = time.perf_counter() - start

    pool.close()
    return elapsed


def bench_naive_single_lock(num_threads: int, num_ops: int) -> float:
    """A pool with exactly one connection guarded by one lock.

    This models the "just wrap it in a global Lock" approach people
    reach for before adopting a real pool: correct, but serializes
    every single operation regardless of thread count.
    """
    lock = threading.Lock()
    conn = FakeConnection(1)

    def worker(_: int) -> None:
        with lock:
            conn.do_work()

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=num_threads) as ex:
        list(ex.map(worker, range(num_ops)))
    elapsed = time.perf_counter() - start
    return elapsed


def main() -> None:
    print(f"Simulated per-operation work: {SIMULATED_WORK_SECONDS * 1000:.1f}ms")
    print(f"Operations per run: {NUM_OPERATIONS}\n")

    header = f"{'threads':>8} | {'naive (1 lock)':>16} | {'connpool (max=8)':>18} | {'speedup':>8}"
    print(header)
    print("-" * len(header))

    for n in THREAD_COUNTS:
        naive_time = bench_naive_single_lock(n, NUM_OPERATIONS)
        pool_time = bench_connpool(max_size=8, num_threads=n, num_ops=NUM_OPERATIONS)
        speedup = naive_time / pool_time if pool_time > 0 else float("inf")
        print(f"{n:>8} | {naive_time:>14.3f}s | {pool_time:>16.3f}s | {speedup:>7.2f}x")

    print(
        "\nNote: naive throughput is capped at ~1/work_time regardless of "
        "thread count (full serialization). connpool throughput scales "
        "with max_size until threads > max_size, at which point additional "
        "threads queue up rather than corrupting shared state."
    )


if __name__ == "__main__":
    main()