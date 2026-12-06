"""Performance alerts (V1.32 #151).

Six declarative rules, one per signal the issue lists: latency,
throughput, resource saturation, performance regression, provider
latency and database latency. A rule fires only when its signal
is actually present — an alert never fires on missing data — and
every firing carries a fingerprint so the same condition is not
reported twice inside its cooldown window. Rules can be
suppressed or acknowledged by key, like the #158/#159 alert
managers. Alerting is in-process and local: no provider, no
webhook, no cost.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from src.performance.config import PerformanceConfig
from src.performance.harness import LoadRun

SEVERITY_HIGH = "high"
SEVERITY_MEDIUM = "medium"
SEVERITY_LOW = "low"

DEFAULT_COOLDOWN_SECONDS = 300

# Owner and runbook live with the rule so an alert is always
# actionable without looking the rule up elsewhere.
RULES: list[dict[str, object]] = [
    {
        "key": "latency",
        "name": "Latency Alert",
        "signal": "p95 latency above budget",
        "severity": SEVERITY_HIGH,
        "owner": "performance",
        "runbook": "docs/performance/operations.md#latency-alert",
    },
    {
        "key": "throughput",
        "name": "Throughput Alert",
        "signal": "throughput below floor",
        "severity": SEVERITY_MEDIUM,
        "owner": "performance",
        "runbook": "docs/performance/operations.md#throughput-alert",
    },
    {
        "key": "resource_saturation",
        "name": "Resource Saturation Alert",
        "signal": "CPU or memory above ceiling",
        "severity": SEVERITY_HIGH,
        "owner": "performance",
        "runbook": "docs/performance/operations.md#resource-saturation-alert",
    },
    {
        "key": "performance_regression",
        "name": "Performance Regression Alert",
        "signal": "p95 or error rate regressed against baseline",
        "severity": SEVERITY_HIGH,
        "owner": "performance",
        "runbook": "docs/performance/operations.md#performance-regression-alert",
    },
    {
        "key": "provider_latency",
        "name": "Provider Latency Alert",
        "signal": "provider stage p95 above 1000 ms",
        "severity": SEVERITY_MEDIUM,
        "owner": "performance",
        "runbook": "docs/performance/operations.md#provider-latency-alert",
    },
    {
        "key": "database_latency",
        "name": "Database Latency Alert",
        "signal": "database stage p95 above 500 ms",
        "severity": SEVERITY_MEDIUM,
        "owner": "performance",
        "runbook": "docs/performance/operations.md#database-latency-alert",
    },
]

PROVIDER_LATENCY_BUDGET_MS = 1000.0
DATABASE_LATENCY_BUDGET_MS = 500.0


@dataclass(frozen=True)
class AlertRule:
    """One declarative alert rule."""

    key: str
    name: str
    signal: str
    severity: str
    owner: str
    runbook: str
    cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "name": self.name,
            "signal": self.signal,
            "severity": self.severity,
            "owner": self.owner,
            "runbook": self.runbook,
            "cooldown_seconds": self.cooldown_seconds,
        }


@dataclass
class Alert:
    """One fired alert."""

    key: str
    name: str
    severity: str
    message: str
    run_id: str
    fingerprint: str
    fired_at: float = field(default_factory=time.time)
    acknowledged: bool = False
    suppressed: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "name": self.name,
            "severity": self.severity,
            "message": self.message,
            "run_id": self.run_id,
            "fingerprint": self.fingerprint,
            "fired_at": self.fired_at,
            "acknowledged": self.acknowledged,
            "suppressed": self.suppressed,
        }


def default_rules() -> list[AlertRule]:
    """The six rules of issue #151, in issue order."""
    return [AlertRule(**rule) for rule in RULES]  # type: ignore[arg-type]


def _fingerprint(key: str, run_id: str, detail: str) -> str:
    raw = f"{key}:{run_id}:{detail}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


class AlertManager:
    """Evaluates rules against runs; dedups by fingerprint + cooldown."""

    def __init__(
        self,
        rules: list[AlertRule] | None = None,
        *,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
    ) -> None:
        self.rules = list(rules) if rules is not None else default_rules()
        self.cooldown_seconds = cooldown_seconds
        self._fired: list[Alert] = []
        self._last_fired_at: dict[str, float] = {}
        self._suppressed_keys: set[str] = set()

    def evaluate(
        self,
        run: LoadRun,
        config: PerformanceConfig,
        *,
        baseline_p95_ms: float | None = None,
        baseline_error_rate: float | None = None,
    ) -> list[Alert]:
        """Evaluate every rule against ``run``; return newly fired alerts.

        Rules whose signal is absent (no samples, no stage data, no
        baseline) do not fire. A rule already fired inside its
        cooldown window does not fire again for the same run.
        """
        fired: list[Alert] = []
        metrics = run.metrics
        rules = {rule.key: rule for rule in self.rules}

        def _fire(rule: AlertRule, message: str, detail: str) -> None:
            if rule.key in self._suppressed_keys:
                return
            fingerprint = _fingerprint(rule.key, run.run_id, detail)
            last = self._last_fired_at.get(fingerprint)
            now = time.time()
            if last is not None and now - last < rule.cooldown_seconds:
                return
            self._last_fired_at[fingerprint] = now
            alert = Alert(
                key=rule.key,
                name=rule.name,
                severity=rule.severity,
                message=message,
                run_id=run.run_id,
                fingerprint=fingerprint,
            )
            self._fired.append(alert)
            fired.append(alert)

        if "latency" in rules and metrics.latency.count > 0:
            p95 = metrics.latency.p95_ms
            if p95 > config.p95_latency_ms:
                _fire(
                    rules["latency"],
                    f"p95 latency {p95:.1f} ms above budget "
                    f"{config.p95_latency_ms:.1f} ms",
                    f"p95={p95:.1f}",
                )

        if "throughput" in rules and metrics.requests > 0:
            if metrics.throughput_rps < config.min_throughput_rps:
                _fire(
                    rules["throughput"],
                    f"throughput {metrics.throughput_rps:.2f} req/s below "
                    f"floor {config.min_throughput_rps:.2f} req/s",
                    f"rps={metrics.throughput_rps:.2f}",
                )

        if "resource_saturation" in rules:
            resources = metrics.resources_end
            if resources is not None:
                if resources.cpu_percent > config.max_cpu_percent:
                    _fire(
                        rules["resource_saturation"],
                        f"CPU {resources.cpu_percent:.1f}% above ceiling "
                        f"{config.max_cpu_percent:.1f}%",
                        f"cpu={resources.cpu_percent:.1f}",
                    )
                elif (
                    resources.memory_percent > 0
                    and resources.memory_percent > config.max_memory_percent
                ):
                    _fire(
                        rules["resource_saturation"],
                        f"memory {resources.memory_percent:.1f}% above "
                        f"ceiling {config.max_memory_percent:.1f}%",
                        f"mem={resources.memory_percent:.1f}",
                    )

        if "performance_regression" in rules:
            if (
                baseline_p95_ms is not None
                and baseline_p95_ms > 0
                and metrics.latency.count > 0
            ):
                change = (metrics.latency.p95_ms - baseline_p95_ms) / baseline_p95_ms
                if change >= config.regression_latency_pct:
                    _fire(
                        rules["performance_regression"],
                        f"p95 latency regressed {change * 100:.1f}% "
                        f"against baseline",
                        f"p95-change={change:.3f}",
                    )
            if baseline_error_rate is not None and metrics.requests > 0:
                delta = metrics.error_rate - baseline_error_rate
                if delta >= config.regression_error_delta:
                    _fire(
                        rules["performance_regression"],
                        f"error rate regressed {delta * 100:.1f} points "
                        f"against baseline",
                        f"error-delta={delta:.3f}",
                    )

        stages = metrics.stages
        if "provider_latency" in rules and "provider" in stages:
            provider_p95 = stages["provider"].p95_ms
            if provider_p95 > PROVIDER_LATENCY_BUDGET_MS:
                _fire(
                    rules["provider_latency"],
                    f"provider stage p95 {provider_p95:.1f} ms above "
                    f"{PROVIDER_LATENCY_BUDGET_MS:.0f} ms",
                    f"provider-p95={provider_p95:.1f}",
                )
        if "database_latency" in rules and "database" in stages:
            db_p95 = stages["database"].p95_ms
            if db_p95 > DATABASE_LATENCY_BUDGET_MS:
                _fire(
                    rules["database_latency"],
                    f"database stage p95 {db_p95:.1f} ms above "
                    f"{DATABASE_LATENCY_BUDGET_MS:.0f} ms",
                    f"db-p95={db_p95:.1f}",
                )
        return fired

    def suppress(self, key: str) -> bool:
        """Suppress rule ``key`` (``False`` when the key is unknown)."""
        if key not in {rule.key for rule in self.rules}:
            return False
        self._suppressed_keys.add(key)
        return True

    def acknowledge(self, fingerprint: str) -> bool:
        """Acknowledge the fired alert ``fingerprint`` (``False`` if unknown)."""
        for alert in self._fired:
            if alert.fingerprint == fingerprint:
                alert.acknowledged = True
                return True
        return False

    def fired_alerts(self) -> list[Alert]:
        """Fired alerts, most recent first."""
        return list(reversed(self._fired))

    def active_alerts(self) -> list[Alert]:
        """Fired alerts that are neither acknowledged nor suppressed."""
        return [
            alert
            for alert in self._fired
            if not alert.acknowledged and alert.key not in self._suppressed_keys
        ]
