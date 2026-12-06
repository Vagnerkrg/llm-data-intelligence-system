"""Configuration for the cloud observability platform.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

One dataclass holds every tunable default of the observability
platform: SLO targets, alert thresholds, retention windows and the
monitoring budget. Defaults are documented in the ADR; every value
can be overridden by constructing the config explicitly, so tests
and operators never depend on module-level constants changing.

Nothing here is a secret: thresholds and retention windows are
operational settings, not credentials.
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# SLO defaults (issue #159)
# ---------------------------------------------------------------------------

DEFAULT_LATENCY_THRESHOLD_MS = 2000.0
DEFAULT_LATENCY_TARGET = 0.95
DEFAULT_ERROR_RATE_TARGET = 0.99
DEFAULT_SUCCESS_TARGET = 0.99
DEFAULT_SLO_WINDOW_DAYS = 30

# ---------------------------------------------------------------------------
# Alert defaults (issue #159)
# ---------------------------------------------------------------------------

DEFAULT_HIGH_ERROR_RATE = 0.05
DEFAULT_HIGH_LATENCY_MS = 2000.0
DEFAULT_HIGH_CPU_PERCENT = 85.0
DEFAULT_HIGH_MEMORY_PERCENT = 85.0
DEFAULT_STORAGE_EXHAUSTION_PERCENT = 90.0
DEFAULT_CERT_WARNING_DAYS = 14
DEFAULT_SECURITY_DENIED_THRESHOLD = 10

# ---------------------------------------------------------------------------
# Retention defaults in days (issue #159)
# ---------------------------------------------------------------------------

DEFAULT_RETENTION_LOGS_DAYS = 30
DEFAULT_RETENTION_METRICS_DAYS = 90
DEFAULT_RETENTION_TRACES_DAYS = 30
DEFAULT_RETENTION_ALERTS_DAYS = 90
DEFAULT_RETENTION_AUDIT_DAYS = 365

# ---------------------------------------------------------------------------
# Regression detection defaults (issue #159)
# ---------------------------------------------------------------------------

DEFAULT_REGRESSION_MIN_SAMPLES = 30
DEFAULT_REGRESSION_ERROR_RATE_DELTA = 0.02
DEFAULT_REGRESSION_LATENCY_RATIO = 0.25


@dataclass(frozen=True)
class ObservabilityConfig:
    """Tunable defaults of the observability platform."""

    # SLOs
    latency_threshold_ms: float = DEFAULT_LATENCY_THRESHOLD_MS
    latency_target: float = DEFAULT_LATENCY_TARGET
    error_rate_target: float = DEFAULT_ERROR_RATE_TARGET
    success_target: float = DEFAULT_SUCCESS_TARGET
    slo_window_days: int = DEFAULT_SLO_WINDOW_DAYS

    # Alerts
    high_error_rate: float = DEFAULT_HIGH_ERROR_RATE
    high_latency_ms: float = DEFAULT_HIGH_LATENCY_MS
    high_cpu_percent: float = DEFAULT_HIGH_CPU_PERCENT
    high_memory_percent: float = DEFAULT_HIGH_MEMORY_PERCENT
    storage_exhaustion_percent: float = DEFAULT_STORAGE_EXHAUSTION_PERCENT
    cert_warning_days: int = DEFAULT_CERT_WARNING_DAYS
    security_denied_threshold: int = DEFAULT_SECURITY_DENIED_THRESHOLD

    # Retention (days per signal)
    retention_days: dict[str, int] = field(
        default_factory=lambda: {
            "logs": DEFAULT_RETENTION_LOGS_DAYS,
            "metrics": DEFAULT_RETENTION_METRICS_DAYS,
            "traces": DEFAULT_RETENTION_TRACES_DAYS,
            "alerts": DEFAULT_RETENTION_ALERTS_DAYS,
            "audit": DEFAULT_RETENTION_AUDIT_DAYS,
        }
    )

    # Regression detection
    regression_min_samples: int = DEFAULT_REGRESSION_MIN_SAMPLES
    regression_error_rate_delta: float = DEFAULT_REGRESSION_ERROR_RATE_DELTA
    regression_latency_ratio: float = DEFAULT_REGRESSION_LATENCY_RATIO

    # Cost monitoring: 0.0 means the local stack is free. A budget of
    # None means "no budget configured" instead of "zero budget".
    monitoring_budget: float | None = None
