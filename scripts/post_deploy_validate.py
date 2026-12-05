#!/usr/bin/env python3
"""Post-deployment validation CLI.

V1.32 (#154) — compares a metric snapshot taken before the deployment
with one taken after it, using src/deployment/post_deploy.py.

Snapshots are JSON files with latency_p95_ms, error_rate and
throughput_rps. The --before snapshot is optional: a first deployment
has no baseline, so it validates against the absolute thresholds
only. The --after snapshot is required; when --collect-from is given,
the snapshot is collected from the live instance instead (a small
sample of GET /health calls, timed, plus the error rate observed
while sampling).

Usage:
    python scripts/post_deploy_validate.py --after after.json
    python scripts/post_deploy_validate.py --before before.json --after after.json
    python scripts/post_deploy_validate.py --collect-from http://localhost:8000

Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.deployment.post_deploy import (  # noqa: E402
    MetricSnapshot,
    validate_post_deploy,
)


def collect_snapshot(base_url: str, samples: int = 10) -> MetricSnapshot:
    """Collect a snapshot from a live instance (health endpoint only).

    The error rate is the fraction of failed samples; the throughput
    is samples per second of wall time. This is a smoke-grade sample,
    not a load test — load testing is issue #151.
    """
    latencies: list[float] = []
    failures = 0
    started = time.monotonic()
    for _ in range(samples):
        sample_start = time.monotonic()
        try:
            with urllib.request.urlopen(
                f"{base_url.rstrip('/')}/health", timeout=5
            ) as response:
                response.read()
                if response.status != 200:
                    failures += 1
                else:
                    latencies.append(
                        (time.monotonic() - sample_start) * 1000
                    )
        except (urllib.error.URLError, TimeoutError):
            failures += 1
    elapsed = max(time.monotonic() - started, 0.001)
    latencies.sort()
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0.0
    return MetricSnapshot(
        latency_p95_ms=p95,
        error_rate=failures / samples,
        throughput_rps=samples / elapsed,
    )


def _load_snapshot(path: str) -> MetricSnapshot:
    return MetricSnapshot.from_dict(
        json.loads(Path(path).read_text(encoding="utf-8"))
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", help="baseline snapshot JSON (optional)")
    parser.add_argument("--after", help="post-deploy snapshot JSON")
    parser.add_argument(
        "--collect-from",
        help="collect the --after snapshot from a live base URL",
    )
    args = parser.parse_args(argv)

    if args.after is None and args.collect_from is None:
        parser.error("one of --after or --collect-from is required")

    before = _load_snapshot(args.before) if args.before else None
    if args.collect_from:
        after = collect_snapshot(args.collect_from)
        print(f"collected snapshot from {args.collect_from}: {after}")
    else:
        after = _load_snapshot(args.after)

    report = validate_post_deploy(before, after)
    for check in report.checks:
        print(f"  {'PASS' if check.passed else 'FAIL'} {check.name} ({check.detail})")
    print(f"post-deploy validation: {'passed' if report.passed else 'FAILED'}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
