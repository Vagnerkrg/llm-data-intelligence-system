"""Alert rules engine: evaluation, deduplication, suppression and
incident correlation.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Rules are declarative data, evaluated against a ``Signals``
snapshot — one point-in-time view of the platform (error rate,
latency, service and dependency health, resource usage, certificate
expiry, security denials, cost budget). The engine never scrapes
anything itself: the platform builds the snapshot, the engine
decides which alerts fire.

Lifecycle:

- a rule whose condition holds creates (or refreshes) one firing
  alert, keyed by a fingerprint (rule + the failing dependency when
  the rule is dependency-scoped), so the same incident never
  produces a second alert;
- when the condition clears, the alert resolves and is kept in a
  bounded resolved history;
- a suppression silences a rule until a deadline — the rule is
  evaluated but produces no firing alert while suppressed;
- incident correlation groups firing alerts that share a
  correlation id, an execution id or a dependency into one incident.

Every rule carries a severity, an owner and a runbook name, so an
alert always says who owns it and where the procedure lives.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from src.observability.domain.enums import ErrorSeverity
from src.observability.services.config import ObservabilityConfig


@dataclass(frozen=True)
class Signals:
    """One point-in-time view of the platform for alert evaluation."""

    error_rate: float = 0.0
    p95_latency_ms: float = 0.0
    service_up: bool = True
    dependencies: Dict[str, bool] = field(default_factory=dict)
    cpu_percent: float = 0.0
    memory_percent: float = 0.0
    disk_percent: float = 0.0
    cert_days_left: Optional[int] = None
    security_denied_count: int = 0
    cost_budget_ratio: Optional[float] = None
    correlation_id: Optional[str] = None
    execution_id: Optional[str] = None


@dataclass(frozen=True)
class AlertRule:
    """One declarative alert rule."""

    key: str
    name: str
    signal: str
    threshold: float
    comparison: str  # "gt" | "lt" | "eq"
    severity: ErrorSeverity
    owner: str
    description: str
    runbook: str


@dataclass
class Alert:
    """One firing (or resolved) alert."""

    rule_key: str
    fingerprint: str
    severity: ErrorSeverity
    state: str  # "firing" | "resolved"
    started_at: datetime
    last_seen: datetime
    last_value: float
    labels: Dict[str, str] = field(default_factory=dict)
    acknowledged: bool = False


@dataclass(frozen=True)
class Incident:
    """Firing alerts grouped by a shared correlation key."""

    key: str
    rule_keys: List[str]
    severity: ErrorSeverity
    started_at: datetime
    alert_count: int


def default_alert_rules(
    config: Optional[ObservabilityConfig] = None,
) -> List[AlertRule]:
    """Return the default alert catalog (issue #159)."""
    cfg = config or ObservabilityConfig()
    return [
        AlertRule(
            key="high_error_rate",
            name="High Error Rate",
            signal="error_rate",
            threshold=cfg.high_error_rate,
            comparison="gt",
            severity=ErrorSeverity.CRITICAL,
            owner="platform",
            description="Error rate above the SLO budget.",
            runbook="high-error-rate",
        ),
        AlertRule(
            key="high_latency",
            name="High Latency",
            signal="p95_latency_ms",
            threshold=cfg.high_latency_ms,
            comparison="gt",
            severity=ErrorSeverity.WARNING,
            owner="platform",
            description="p95 execution latency above the SLO.",
            runbook="high-latency",
        ),
        AlertRule(
            key="service_down",
            name="Service Down",
            signal="service_up",
            threshold=1.0,
            comparison="lt",
            severity=ErrorSeverity.CRITICAL,
            owner="platform",
            description="The API service does not answer health checks.",
            runbook="api-failure",
        ),
        AlertRule(
            key="dependency_failure",
            name="Dependency Failure",
            signal="dependency:any",
            threshold=1.0,
            comparison="lt",
            severity=ErrorSeverity.ERROR,
            owner="platform",
            description="At least one dependency is down.",
            runbook="api-failure",
        ),
        AlertRule(
            key="database_failure",
            name="Database Failure",
            signal="dependency:database",
            threshold=1.0,
            comparison="lt",
            severity=ErrorSeverity.CRITICAL,
            owner="platform",
            description="The database dependency is down.",
            runbook="database-failure",
        ),
        AlertRule(
            key="queue_failure",
            name="Queue Failure",
            signal="dependency:queue",
            threshold=1.0,
            comparison="lt",
            severity=ErrorSeverity.ERROR,
            owner="platform",
            description="The queue dependency is down.",
            runbook="queue-failure",
        ),
        AlertRule(
            key="cache_failure",
            name="Cache Failure",
            signal="dependency:cache",
            threshold=1.0,
            comparison="lt",
            severity=ErrorSeverity.ERROR,
            owner="platform",
            description="The cache dependency is down.",
            runbook="cache-failure",
        ),
        AlertRule(
            key="provider_failure",
            name="Provider Failure",
            signal="dependency:provider",
            threshold=1.0,
            comparison="lt",
            severity=ErrorSeverity.ERROR,
            owner="platform",
            description="The cloud provider dependency is down.",
            runbook="provider-failure",
        ),
        AlertRule(
            key="high_cpu",
            name="High CPU",
            signal="cpu_percent",
            threshold=cfg.high_cpu_percent,
            comparison="gt",
            severity=ErrorSeverity.WARNING,
            owner="platform",
            description="CPU usage above the safe threshold.",
            runbook="high-latency",
        ),
        AlertRule(
            key="high_memory",
            name="High Memory",
            signal="memory_percent",
            threshold=cfg.high_memory_percent,
            comparison="gt",
            severity=ErrorSeverity.WARNING,
            owner="platform",
            description="Memory usage above the safe threshold.",
            runbook="high-latency",
        ),
        AlertRule(
            key="storage_exhaustion",
            name="Storage Exhaustion",
            signal="disk_percent",
            threshold=cfg.storage_exhaustion_percent,
            comparison="gt",
            severity=ErrorSeverity.CRITICAL,
            owner="platform",
            description="Disk usage above the safe threshold.",
            runbook="api-failure",
        ),
        AlertRule(
            key="certificate_expiration",
            name="Certificate Expiration",
            signal="cert_days_left",
            threshold=float(cfg.cert_warning_days),
            comparison="lt",
            severity=ErrorSeverity.WARNING,
            owner="platform",
            description="A TLS certificate expires soon.",
            runbook="security-incident",
        ),
        AlertRule(
            key="security_alert",
            name="Security Alert",
            signal="security_denied_count",
            threshold=float(cfg.security_denied_threshold),
            comparison="gt",
            severity=ErrorSeverity.ERROR,
            owner="security",
            description="Denied security attempts above the threshold.",
            runbook="security-incident",
        ),
    ]


_SEVERITY_ORDER = {
    ErrorSeverity.INFO: 0,
    ErrorSeverity.WARNING: 1,
    ErrorSeverity.ERROR: 2,
    ErrorSeverity.CRITICAL: 3,
}


def _signal_value(signals: Signals, signal: str) -> Optional[float]:
    """Resolve one rule signal against the snapshot."""
    if signal == "error_rate":
        return signals.error_rate
    if signal == "p95_latency_ms":
        return signals.p95_latency_ms
    if signal == "service_up":
        return 1.0 if signals.service_up else 0.0
    if signal == "dependency:any":
        if not signals.dependencies:
            return None
        return 1.0 if all(signals.dependencies.values()) else 0.0
    if signal.startswith("dependency:"):
        name = signal.split(":", 1)[1]
        if name not in signals.dependencies:
            return None
        return 1.0 if signals.dependencies[name] else 0.0
    if signal == "cpu_percent":
        return signals.cpu_percent
    if signal == "memory_percent":
        return signals.memory_percent
    if signal == "disk_percent":
        return signals.disk_percent
    if signal == "cert_days_left":
        if signals.cert_days_left is None:
            return None
        return float(signals.cert_days_left)
    if signal == "security_denied_count":
        return float(signals.security_denied_count)
    if signal == "cost_budget_ratio":
        return signals.cost_budget_ratio
    raise ValueError(f"unknown alert signal {signal!r}.")


def _condition_holds(value: float, rule: AlertRule) -> bool:
    """Evaluate one rule comparison."""
    if rule.comparison == "gt":
        return value > rule.threshold
    if rule.comparison == "lt":
        return value < rule.threshold
    if rule.comparison == "eq":
        return value == rule.threshold
    raise ValueError(f"unknown comparison {rule.comparison!r}.")


class AlertManager:
    """Evaluate alert rules and track firing alerts."""

    def __init__(
        self,
        rules: Optional[List[AlertRule]] = None,
        config: Optional[ObservabilityConfig] = None,
    ) -> None:
        self.rules = list(rules) if rules is not None else default_alert_rules(config)
        self._firing: Dict[str, Alert] = {}
        self._resolved: List[Alert] = []
        self._suppressions: Dict[str, datetime] = {}

    def evaluate(
        self,
        signals: Signals,
        now: Optional[datetime] = None,
    ) -> List[Alert]:
        """Evaluate all rules against the snapshot.

        Returns the currently firing alerts. Rules without data in
        the snapshot (for example a dependency that is not
        registered yet) are skipped, never fired.
        """
        moment = now or datetime.now(timezone.utc)
        self._expire_suppressions(moment)

        for rule in self.rules:
            value = _signal_value(signals, rule.signal)
            if value is None:
                continue
            fingerprint = self._fingerprint(rule, signals)
            if rule.key in self._suppressions:
                self._resolve_if_firing(fingerprint, moment)
                continue
            if _condition_holds(value, rule):
                self._fire(rule, fingerprint, value, signals, moment)
            else:
                self._resolve_if_firing(fingerprint, moment)

        return self.firing_alerts()

    def firing_alerts(self) -> List[Alert]:
        """Return the currently firing alerts."""
        return sorted(
            self._firing.values(),
            key=lambda alert: (
                -_SEVERITY_ORDER[alert.severity],
                alert.started_at,
            ),
        )

    def resolved_alerts(self) -> List[Alert]:
        """Return recently resolved alerts (bounded history)."""
        return list(self._resolved)

    def suppress(
        self,
        rule_key: str,
        minutes: int,
        now: Optional[datetime] = None,
    ) -> datetime:
        """Silence one rule for ``minutes`` minutes."""
        if minutes <= 0:
            raise ValueError("suppression must last at least one minute.")
        if rule_key not in {rule.key for rule in self.rules}:
            raise ValueError(f"unknown alert rule {rule_key!r}.")
        moment = now or datetime.now(timezone.utc)
        until = moment + timedelta(minutes=minutes)
        self._suppressions[rule_key] = until
        return until

    def suppressions(self) -> Dict[str, datetime]:
        """Return active suppressions by rule key."""
        self._expire_suppressions(datetime.now(timezone.utc))
        return dict(self._suppressions)

    def acknowledge(self, fingerprint: str) -> bool:
        """Acknowledge one firing alert. Returns False if unknown."""
        alert = self._firing.get(fingerprint)
        if alert is None:
            return False
        alert.acknowledged = True
        return True

    def correlate(self, alerts: Optional[List[Alert]] = None) -> List[Incident]:
        """Group firing alerts into incidents by shared correlation key."""
        target = alerts if alerts is not None else self.firing_alerts()
        groups: Dict[str, List[Alert]] = {}
        for alert in target:
            key = (
                alert.labels.get("correlation_id")
                or alert.labels.get("execution_id")
                or alert.labels.get("dependency")
                or "platform"
            )
            groups.setdefault(key, []).append(alert)
        incidents: List[Incident] = []
        for key, group in groups.items():
            severity = max(
                (alert.severity for alert in group),
                key=lambda item: _SEVERITY_ORDER[item],
            )
            incidents.append(
                Incident(
                    key=key,
                    rule_keys=sorted({alert.rule_key for alert in group}),
                    severity=severity,
                    started_at=min(alert.started_at for alert in group),
                    alert_count=len(group),
                )
            )
        return sorted(
            incidents,
            key=lambda incident: (
                -_SEVERITY_ORDER[incident.severity],
                incident.started_at,
            ),
        )

    def _fingerprint(self, rule: AlertRule, signals: Signals) -> str:
        """Build the deduplication fingerprint for one rule firing."""
        if rule.signal.startswith("dependency:"):
            name = rule.signal.split(":", 1)[1]
            return f"{rule.key}:{name}"
        if rule.signal == "dependency:any":
            down = sorted(
                name
                for name, ok in signals.dependencies.items()
                if not ok
            )
            return f"{rule.key}:{','.join(down)}"
        return rule.key

    def _fire(
        self,
        rule: AlertRule,
        fingerprint: str,
        value: float,
        signals: Signals,
        moment: datetime,
    ) -> None:
        """Create or refresh one firing alert."""
        existing = self._firing.get(fingerprint)
        labels: Dict[str, str] = {}
        if signals.correlation_id:
            labels["correlation_id"] = signals.correlation_id
        if signals.execution_id:
            labels["execution_id"] = signals.execution_id
        if rule.signal.startswith("dependency:"):
            labels["dependency"] = rule.signal.split(":", 1)[1]
        if existing is not None:
            existing.last_seen = moment
            existing.last_value = value
            existing.labels.update(labels)
            return
        self._firing[fingerprint] = Alert(
            rule_key=rule.key,
            fingerprint=fingerprint,
            severity=rule.severity,
            state="firing",
            started_at=moment,
            last_seen=moment,
            last_value=value,
            labels=labels,
        )

    def _resolve_if_firing(
        self,
        fingerprint: str,
        moment: datetime,
    ) -> None:
        """Move a firing alert to the resolved history."""
        alert = self._firing.pop(fingerprint, None)
        if alert is None:
            return
        alert.state = "resolved"
        alert.last_seen = moment
        self._resolved.append(alert)
        self._resolved = self._resolved[-100:]

    def _expire_suppressions(self, moment: datetime) -> None:
        """Drop suppressions whose deadline passed."""
        expired = [
            key
            for key, until in self._suppressions.items()
            if until <= moment
        ]
        for key in expired:
            del self._suppressions[key]
