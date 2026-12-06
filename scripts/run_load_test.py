#!/usr/bin/env python3
"""Run a load test from the command line (V1.32 #151).

Runs one scenario against the in-process ``noop`` target or an
HTTP URL, evaluates the performance gate, compares against the
stored baseline, and prints a summary (JSON with ``--output``).

Usage:
    python scripts/run_load_test.py [--scenario normal]
    python scripts/run_load_test.py --scenario stress --url http://localhost:8000/health
    python scripts/run_load_test.py --scenario gate --gate  # exit 1 on FAIL

Configuration comes from the environment (see .env.example,
``LLM_PERF_*``); an invalid configuration stops the process
before any run starts. HTTP targets are restricted to
localhost/127.0.0.1 — a load test must never be pointed at a
third-party host from this script.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from urllib.parse import urlparse

from src.performance.alerts import AlertManager, default_rules
from src.performance.baselines import BaselineStore, compare_to_baseline
from src.performance.config import ensure_performance_config, load_performance_config
from src.performance.gates import evaluate_gate
from src.performance.harness import LoadRunner, http_target, noop_target
from src.performance.platform import PerformancePlatform
from src.performance.scenarios import preset, preset_names


def _is_localhost_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        default="gate",
        choices=preset_names(),
        help="built-in scenario preset (default: gate)",
    )
    parser.add_argument(
        "--vus", type=int, default=None, help="virtual users (override)"
    )
    parser.add_argument(
        "--duration", type=int, default=None, help="duration in seconds (override)"
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=None,
        help="exact iteration count (deterministic runs, e.g. in CI)",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="HTTP target (localhost only); default is the noop target",
    )
    parser.add_argument(
        "--notes", default="", help="free-text note stored with the run"
    )
    parser.add_argument(
        "--gate",
        action="store_true",
        help="exit 1 when the gate verdict is FAIL",
    )
    parser.add_argument(
        "--promote-baseline",
        action="store_true",
        help="promote this run to the scenario baseline",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="write the full run JSON to this file",
    )
    args = parser.parse_args(argv)

    config = load_performance_config()
    try:
        ensure_performance_config(config)
    except ValueError as exc:
        print(f"invalid performance configuration: {exc}", file=sys.stderr)
        return 2

    scenario = preset(args.scenario)
    if args.vus is not None:
        scenario = replace(scenario, virtual_users=args.vus)
    if args.duration is not None:
        scenario = replace(
            scenario,
            duration_seconds=args.duration,
            ramp_up_seconds=min(scenario.ramp_up_seconds, args.duration),
        )
    if args.iterations is not None:
        scenario = replace(scenario, max_iterations=args.iterations)

    violations = scenario.validate(
        max_virtual_users=config.max_virtual_users,
        max_duration_seconds=config.max_duration_seconds,
    )
    if violations:
        print("invalid scenario: " + "; ".join(violations), file=sys.stderr)
        return 2

    if args.url is not None:
        if not _is_localhost_url(args.url):
            print(
                "refusing non-localhost URL: load targets must be local",
                file=sys.stderr,
            )
            return 2
        target = http_target(args.url)
        target_name = args.url
    else:
        target = noop_target
        target_name = "noop"

    platform = PerformancePlatform(config, persist=True)
    run = platform.run_scenario(
        scenario, target, target_name=target_name, notes=args.notes
    )
    gate = platform.gate_result(run.run_id)
    baseline = BaselineStore(config.data_dir).load(scenario.name)
    comparison = None
    if baseline is not None:
        comparison = compare_to_baseline(
            run,
            baseline,
            regression_latency_pct=config.regression_latency_pct,
            regression_error_delta=config.regression_error_delta,
        )
    alerts = AlertManager(default_rules()).evaluate(
        run,
        config,
        baseline_p95_ms=baseline.p95_ms if baseline else None,
        baseline_error_rate=baseline.error_rate if baseline else None,
    )

    metrics = run.metrics
    print(f"run: {run.run_id} ({scenario.name}, {scenario.kind})")
    print(
        f"requests: {metrics.requests}  errors: {metrics.errors} "
        f"({metrics.error_rate * 100:.2f}%)  "
        f"throughput: {metrics.throughput_rps:.2f} req/s"
    )
    print(
        f"latency ms: p50 {metrics.latency.p50_ms:.1f}  "
        f"p75 {metrics.latency.p75_ms:.1f}  "
        f"p95 {metrics.latency.p95_ms:.1f}  "
        f"p99 {metrics.latency.p99_ms:.1f}"
    )
    if gate is not None:
        print(f"gate: {gate.verdict}")
        for check in gate.checks:
            print(f"  {check.name}: {check.verdict} — {check.message}")
    if comparison is not None:
        print(
            "baseline: "
            + ("REGRESSION" if comparison.is_regression else "no regression")
        )
        for reason in comparison.reasons:
            print(f"  - {reason}")
    if alerts:
        print(f"alerts fired: {len(alerts)}")
        for alert in alerts:
            print(f"  [{alert.severity}] {alert.name}: {alert.message}")

    if args.promote_baseline:
        promoted = platform.promote_baseline(scenario.name)
        if promoted is not None:
            print(f"baseline promoted from run {promoted.run_id}")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(run.to_full_dict(), handle, indent=2, sort_keys=True)
        print(f"run written to {args.output}")

    if args.gate and gate is not None and gate.verdict == "FAIL":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
