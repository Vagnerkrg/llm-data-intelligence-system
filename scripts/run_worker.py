#!/usr/bin/env python3
"""Run the async processing workers (V1.32 #158).

Starts ``LLM_WORKER_COUNT`` workers against the configured queue
backend (memory by default; Redis when the deployment runs the
local Redis container). The process handles SIGINT/SIGTERM with a
graceful shutdown: workers stop taking new jobs and finish the job
in flight (up to the shutdown timeout); anything still running
returns through its lease, never silently lost.

Usage:
    python scripts/run_worker.py [--workers N] [--queues a,b]

Configuration comes from the environment (see .env.example and
``python -m src.config.runtime``); invalid cache/queue config stops
the process before any worker starts.
"""

from __future__ import annotations

import argparse
import signal
import sys
import threading

from src.api.dependencies import get_async_platform


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="worker count (default: LLM_WORKER_COUNT)",
    )
    parser.add_argument(
        "--queues",
        default=None,
        help="comma-separated queues to consume (default: default)",
    )
    args = parser.parse_args(argv)

    platform = get_async_platform()
    if args.workers is not None:
        from src.queue.workers import WorkerPool

        platform.worker_pool = WorkerPool(
            platform.queue_backend,
            worker_count=args.workers,
            queues=(
                [q.strip() for q in args.queues.split(",")]
                if args.queues
                else ["default"]
            ),
            registry=platform._registry,
            metrics_sink=platform._on_worker_event,
        )
    elif args.queues:
        from src.queue.workers import WorkerPool

        platform.worker_pool = WorkerPool(
            platform.queue_backend,
            worker_count=platform.queue_config.worker_count,
            queues=[q.strip() for q in args.queues.split(",")],
            registry=platform._registry,
            metrics_sink=platform._on_worker_event,
        )

    print(
        f"workers starting: {platform.worker_pool.worker_count} worker(s), "
        f"queues={platform.worker_pool.queues}, "
        f"queue_backend={platform.queue_backend.backend_name}, "
        f"cache_backend={platform.cache.backend_name}"
    )
    platform.start_workers()

    stopped = threading.Event()

    def _stop(_signum, _frame) -> None:  # noqa: ANN001 - signal handler
        print("shutdown requested; waiting for the job in flight ...")
        stopped.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    stopped.wait()

    results = platform.stop_workers()
    clean = all(results)
    print(f"workers stopped (clean={clean})")
    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
