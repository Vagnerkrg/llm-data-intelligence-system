"""Performance engineering configuration (V1.32 #151).

Load-testing budgets, caps and storage live here, read from the
environment only — the same fail-closed, explicit-input style as
``src.config.runtime`` (ADR-019-001), but kept in this package on
purpose: the cache/queue configuration of #158 is still unmerged and
its ``RuntimeConfig`` extension would conflict with this change.
When #158 merges, these variables may move into ``RuntimeConfig``;
the names and defaults stay the same.

Design rules:

- Nothing runs at import time; :func:`load_performance_config`
  takes an optional mapping so tests never touch ``os.environ``.
- Invalid scalars fall back to their defaults (the same lenient
  behaviour as the runtime config); hard requirements are enforced
  by :func:`validate_performance_config`.
- Budgets are honest defaults for a local, free setup: p95 latency
  2000 ms (the same threshold as the #159 SLOs), p99 5000 ms,
  error rate 1%, throughput floor 1 req/s. They are budgets, not
  measurements — a run with no samples never "passes" by default.
- Caps keep a load run bounded on a laptop or a small runner:
  at most 200 virtual users and 600 s per run unless explicitly
  raised. A run that would exceed a cap is rejected, never
  silently trimmed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

# ---------------------------------------------------------------------------
# Environment variable names
# ---------------------------------------------------------------------------

ENV_VAR_DATA_DIR = "LLM_PERF_DATA_DIR"
ENV_VAR_P95_LATENCY_MS = "LLM_PERF_P95_LATENCY_MS"
ENV_VAR_P99_LATENCY_MS = "LLM_PERF_P99_LATENCY_MS"
ENV_VAR_MAX_ERROR_RATE = "LLM_PERF_MAX_ERROR_RATE"
ENV_VAR_MIN_THROUGHPUT_RPS = "LLM_PERF_MIN_THROUGHPUT_RPS"
ENV_VAR_MAX_CPU_PERCENT = "LLM_PERF_MAX_CPU_PERCENT"
ENV_VAR_MAX_MEMORY_PERCENT = "LLM_PERF_MAX_MEMORY_PERCENT"
ENV_VAR_SLO_LATENCY_MS = "LLM_PERF_SLO_LATENCY_MS"
ENV_VAR_SLO_LATENCY_FRACTION = "LLM_PERF_SLO_LATENCY_FRACTION"
ENV_VAR_REGRESSION_LATENCY_PCT = "LLM_PERF_REGRESSION_LATENCY_PCT"
ENV_VAR_REGRESSION_ERROR_DELTA = "LLM_PERF_REGRESSION_ERROR_DELTA"
ENV_VAR_MAX_VIRTUAL_USERS = "LLM_PERF_MAX_VIRTUAL_USERS"
ENV_VAR_MAX_DURATION_SECONDS = "LLM_PERF_MAX_DURATION_SECONDS"
ENV_VAR_RETENTION_DAYS = "LLM_PERF_RETENTION_DAYS"

DEFAULT_DATA_DIR = "data/performance"
DEFAULT_P95_LATENCY_MS = 2000.0
DEFAULT_P99_LATENCY_MS = 5000.0
DEFAULT_MAX_ERROR_RATE = 0.01
DEFAULT_MIN_THROUGHPUT_RPS = 1.0
DEFAULT_MAX_CPU_PERCENT = 90.0
DEFAULT_MAX_MEMORY_PERCENT = 90.0
DEFAULT_SLO_LATENCY_MS = 2000.0
DEFAULT_SLO_LATENCY_FRACTION = 0.95
DEFAULT_REGRESSION_LATENCY_PCT = 0.25
DEFAULT_REGRESSION_ERROR_DELTA = 0.02
DEFAULT_MAX_VIRTUAL_USERS = 200
DEFAULT_MAX_DURATION_SECONDS = 600
DEFAULT_RETENTION_DAYS = 90

# A warning fires when a metric is this close to its budget
# (80% of the way there). The gate stays PASS below it.
WARNING_RATIO = 0.8


@dataclass(frozen=True)
class PerformanceConfig:
    """Validated snapshot of the performance engineering configuration."""

    data_dir: str = DEFAULT_DATA_DIR
    p95_latency_ms: float = DEFAULT_P95_LATENCY_MS
    p99_latency_ms: float = DEFAULT_P99_LATENCY_MS
    max_error_rate: float = DEFAULT_MAX_ERROR_RATE
    min_throughput_rps: float = DEFAULT_MIN_THROUGHPUT_RPS
    max_cpu_percent: float = DEFAULT_MAX_CPU_PERCENT
    max_memory_percent: float = DEFAULT_MAX_MEMORY_PERCENT
    slo_latency_ms: float = DEFAULT_SLO_LATENCY_MS
    slo_latency_fraction: float = DEFAULT_SLO_LATENCY_FRACTION
    regression_latency_pct: float = DEFAULT_REGRESSION_LATENCY_PCT
    regression_error_delta: float = DEFAULT_REGRESSION_ERROR_DELTA
    max_virtual_users: int = DEFAULT_MAX_VIRTUAL_USERS
    max_duration_seconds: int = DEFAULT_MAX_DURATION_SECONDS
    retention_days: int = DEFAULT_RETENTION_DAYS


def _parse_float(raw: str | None, *, default: float) -> float:
    if raw is None:
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def _parse_int(raw: str | None, *, default: int) -> int:
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def load_performance_config(
    env: Mapping[str, str] | None = None,
) -> PerformanceConfig:
    """Build a :class:`PerformanceConfig` from ``env`` (default: ``os.environ``)."""
    source: Mapping[str, str] = os.environ if env is None else env
    return PerformanceConfig(
        data_dir=(source.get(ENV_VAR_DATA_DIR) or DEFAULT_DATA_DIR).strip()
        or DEFAULT_DATA_DIR,
        p95_latency_ms=_parse_float(
            source.get(ENV_VAR_P95_LATENCY_MS), default=DEFAULT_P95_LATENCY_MS
        ),
        p99_latency_ms=_parse_float(
            source.get(ENV_VAR_P99_LATENCY_MS), default=DEFAULT_P99_LATENCY_MS
        ),
        max_error_rate=_parse_float(
            source.get(ENV_VAR_MAX_ERROR_RATE), default=DEFAULT_MAX_ERROR_RATE
        ),
        min_throughput_rps=_parse_float(
            source.get(ENV_VAR_MIN_THROUGHPUT_RPS),
            default=DEFAULT_MIN_THROUGHPUT_RPS,
        ),
        max_cpu_percent=_parse_float(
            source.get(ENV_VAR_MAX_CPU_PERCENT), default=DEFAULT_MAX_CPU_PERCENT
        ),
        max_memory_percent=_parse_float(
            source.get(ENV_VAR_MAX_MEMORY_PERCENT),
            default=DEFAULT_MAX_MEMORY_PERCENT,
        ),
        slo_latency_ms=_parse_float(
            source.get(ENV_VAR_SLO_LATENCY_MS), default=DEFAULT_SLO_LATENCY_MS
        ),
        slo_latency_fraction=_parse_float(
            source.get(ENV_VAR_SLO_LATENCY_FRACTION),
            default=DEFAULT_SLO_LATENCY_FRACTION,
        ),
        regression_latency_pct=_parse_float(
            source.get(ENV_VAR_REGRESSION_LATENCY_PCT),
            default=DEFAULT_REGRESSION_LATENCY_PCT,
        ),
        regression_error_delta=_parse_float(
            source.get(ENV_VAR_REGRESSION_ERROR_DELTA),
            default=DEFAULT_REGRESSION_ERROR_DELTA,
        ),
        max_virtual_users=_parse_int(
            source.get(ENV_VAR_MAX_VIRTUAL_USERS),
            default=DEFAULT_MAX_VIRTUAL_USERS,
        ),
        max_duration_seconds=_parse_int(
            source.get(ENV_VAR_MAX_DURATION_SECONDS),
            default=DEFAULT_MAX_DURATION_SECONDS,
        ),
        retention_days=_parse_int(
            source.get(ENV_VAR_RETENTION_DAYS), default=DEFAULT_RETENTION_DAYS
        ),
    )


def validate_performance_config(config: PerformanceConfig) -> list[str]:
    """List every configuration violation in ``config`` (empty = valid)."""
    violations: list[str] = []
    if config.p95_latency_ms <= 0:
        violations.append(
            f"{ENV_VAR_P95_LATENCY_MS} must be positive, "
            f"got {config.p95_latency_ms}"
        )
    if config.p99_latency_ms < config.p95_latency_ms:
        violations.append(
            f"{ENV_VAR_P99_LATENCY_MS} ({config.p99_latency_ms}) must not be "
            f"below {ENV_VAR_P95_LATENCY_MS} ({config.p95_latency_ms})"
        )
    if not 0.0 <= config.max_error_rate <= 1.0:
        violations.append(
            f"{ENV_VAR_MAX_ERROR_RATE} must be between 0 and 1, "
            f"got {config.max_error_rate}"
        )
    if config.min_throughput_rps < 0:
        violations.append(
            f"{ENV_VAR_MIN_THROUGHPUT_RPS} must not be negative, "
            f"got {config.min_throughput_rps}"
        )
    if not 0.0 < config.max_cpu_percent <= 100.0:
        violations.append(
            f"{ENV_VAR_MAX_CPU_PERCENT} must be between 0 (exclusive) and "
            f"100, got {config.max_cpu_percent}"
        )
    if not 0.0 < config.max_memory_percent <= 100.0:
        violations.append(
            f"{ENV_VAR_MAX_MEMORY_PERCENT} must be between 0 (exclusive) "
            f"and 100, got {config.max_memory_percent}"
        )
    if config.slo_latency_ms <= 0:
        violations.append(
            f"{ENV_VAR_SLO_LATENCY_MS} must be positive, "
            f"got {config.slo_latency_ms}"
        )
    if not 0.0 < config.slo_latency_fraction <= 1.0:
        violations.append(
            f"{ENV_VAR_SLO_LATENCY_FRACTION} must be between 0 (exclusive) "
            f"and 1, got {config.slo_latency_fraction}"
        )
    if not 0.0 < config.regression_latency_pct <= 1.0:
        violations.append(
            f"{ENV_VAR_REGRESSION_LATENCY_PCT} must be between 0 "
            f"(exclusive) and 1, got {config.regression_latency_pct}"
        )
    if not 0.0 < config.regression_error_delta <= 1.0:
        violations.append(
            f"{ENV_VAR_REGRESSION_ERROR_DELTA} must be between 0 "
            f"(exclusive) and 1, got {config.regression_error_delta}"
        )
    if config.max_virtual_users < 1:
        violations.append(
            f"{ENV_VAR_MAX_VIRTUAL_USERS} must be at least 1, "
            f"got {config.max_virtual_users}"
        )
    if config.max_duration_seconds < 1:
        violations.append(
            f"{ENV_VAR_MAX_DURATION_SECONDS} must be at least 1, "
            f"got {config.max_duration_seconds}"
        )
    if config.retention_days < 1:
        violations.append(
            f"{ENV_VAR_RETENTION_DAYS} must be at least 1, "
            f"got {config.retention_days}"
        )
    if not config.data_dir:
        violations.append(f"{ENV_VAR_DATA_DIR} must not be empty")
    return violations


def ensure_performance_config(config: PerformanceConfig) -> None:
    """Raise ``ValueError`` listing every violation, or return silently."""
    violations = validate_performance_config(config)
    if violations:
        joined = "; ".join(violations)
        raise ValueError(f"invalid performance configuration: {joined}")
