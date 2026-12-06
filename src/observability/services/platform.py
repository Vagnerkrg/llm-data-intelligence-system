"""Observability platform facade.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

One object holds the platform state: the execution traces and
metrics from the V1.28 layer, the SLO evaluator, the alert
manager, the cost tracker and the health checker. The API reads
from this facade; tests construct it directly. It is deliberately
in-memory: persistence lives in the observability repository
behind the trace service, and the platform never invents data it
does not have.

Known boundary (documented in the ADR): executions triggered
through ``POST /api/v1/ask`` do not record into this facade yet —
wiring the execution path into the platform is follow-up work.
The facade accumulates what is recorded through
``record_execution`` (and what operators record through the cost
tracker), and every report says how many samples it is based on.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.observability.services.alerting import (
    Alert,
    AlertManager,
    Signals,
)
from src.observability.services.backup import (
    ExportReport,
    export_traces,
    import_traces,
)
from src.observability.services.config import ObservabilityConfig
from src.observability.services.cost import CostTracker
from src.observability.services.health import (
    HealthChecker,
    default_health_checker,
)
from src.observability.services.log_shipper import (
    ListSink,
    LogShipper,
    ShipReport,
    Sink,
)
from src.observability.services.metrics import MetricsService
from src.observability.services.prometheus import resource_snapshot
from src.observability.services.regression import (
    MetricWindow,
    RegressionReport,
    ReleaseMarker,
    ReleaseMonitor,
)
from src.observability.services.retention import RetentionEnforcer
from src.observability.services.slo import (
    ExecutionSample,
    SLIReport,
    evaluate_slos,
)
from src.observability.services.execution_trace import (
    ExecutionTraceService,
)


def percentile(values: List[float], ratio: float) -> float:
    """Return one percentile of the values (0 when empty)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = math.ceil(ratio * len(ordered)) - 1
    return ordered[max(0, min(index, len(ordered) - 1))]


class ObservabilityPlatform:
    """In-memory facade over the observability services."""

    def __init__(
        self,
        config: Optional[ObservabilityConfig] = None,
        trace_service: Optional[ExecutionTraceService] = None,
        metrics_service: Optional[MetricsService] = None,
        alert_manager: Optional[AlertManager] = None,
        cost_tracker: Optional[CostTracker] = None,
        health_checker: Optional[HealthChecker] = None,
    ) -> None:
        self.config = config or ObservabilityConfig()
        self.trace_service = trace_service or ExecutionTraceService()
        self.metrics_service = metrics_service or MetricsService(
            trace_service=self.trace_service,
        )
        self.alert_manager = alert_manager or AlertManager(
            config=self.config,
        )
        self.cost_tracker = cost_tracker or CostTracker(
            budget=self.config.monitoring_budget,
        )
        self.health_checker = (
            health_checker or default_health_checker()
        )
        self.release_monitor = ReleaseMonitor(config=self.config)
        self.retention_enforcer = RetentionEnforcer(config=self.config)
        self.log_shipper = LogShipper()
        self._samples: List[ExecutionSample] = []
        self._security_denied = 0

    def record_execution(
        self,
        execution_id: str,
        *,
        success: bool,
        duration_ms: float,
    ) -> None:
        """Record one finished execution (trace + metrics + sample)."""
        try:
            self.trace_service.get_trace(execution_id)
        except KeyError:
            self.trace_service.create_trace(execution_id=execution_id)
        self.metrics_service.record_execution_result(
            execution_id,
            successful=success,
            duration_ms=duration_ms,
        )
        self._samples.append(
            ExecutionSample(
                duration_ms=duration_ms,
                success=success,
                timestamp=datetime.now(timezone.utc),
            )
        )

    def record_security_denial(self) -> None:
        """Count one denied security attempt (alert signal)."""
        self._security_denied += 1

    def record_cost(
        self,
        signal: str,
        units: float,
        *,
        unit_price: Optional[float] = None,
    ) -> None:
        """Record monitoring usage for one cost signal."""
        self.cost_tracker.record(signal, units, unit_price=unit_price)

    def set_cost_budget(self, amount: Optional[float]) -> None:
        """Set the monitoring budget (None clears it)."""
        self.cost_tracker.set_budget(amount)

    def signals(self) -> Signals:
        """Build the current signals snapshot for alerting."""
        total = len(self._samples)
        failed = sum(1 for sample in self._samples if not sample.success)
        error_rate = failed / total if total else 0.0
        durations = [sample.duration_ms for sample in self._samples]
        resources = resource_snapshot()
        return Signals(
            error_rate=error_rate,
            p95_latency_ms=percentile(durations, 0.95),
            service_up=True,
            dependencies=self.health_checker.dependency_map(),
            cpu_percent=resources["cpu_percent"],
            memory_percent=resources["memory_percent"],
            disk_percent=resources["disk_percent"],
            cert_days_left=None,
            security_denied_count=self._security_denied,
            cost_budget_ratio=self.cost_tracker.budget_ratio(),
        )

    def evaluate_alerts(self) -> List[Alert]:
        """Evaluate the alert rules against current signals."""
        return self.alert_manager.evaluate(self.signals())

    def slo_report(self) -> List[SLIReport]:
        """Evaluate every SLO over the recorded samples."""
        return evaluate_slos(self._samples, config=self.config)

    def cost_report(self) -> Dict[str, object]:
        """Return the monitoring cost report."""
        return self.cost_tracker.report()

    def readiness(self) -> Dict[str, object]:
        """Return the dependency readiness report."""
        return self.health_checker.readiness()

    def sample_count(self) -> int:
        """Return how many executions the reports are based on."""
        return len(self._samples)

    def execution_samples(self) -> List[ExecutionSample]:
        """Return a copy of the recorded execution samples."""
        return list(self._samples)

    def record_deployment(self, marker: ReleaseMarker) -> None:
        """Record one deployment marker for release monitoring."""
        self.release_monitor.record_deployment(marker)

    def evaluate_release(
        self,
        before: MetricWindow,
        after: MetricWindow,
    ) -> RegressionReport:
        """Judge one release against its before/after windows."""
        return self.release_monitor.evaluate(
            self.release_monitor.markers()[-1]
            if self.release_monitor.markers()
            else ReleaseMarker(
                artifact_tag="unknown",
                environment="unknown",
                deployed_at=datetime.now(timezone.utc),
            ),
            before,
            after,
        )

    def enforce_retention(
        self,
        repository,
        now: Optional[datetime] = None,
    ) -> Dict[str, int]:
        """Delete expired traces and report what was deleted."""
        return self.retention_enforcer.enforce_traces(
            repository,
            now=now,
        )

    def export_traces(self, repository, path) -> ExportReport:
        """Write every trace in the repository to a JSONL file."""
        return export_traces(repository, path)

    def import_traces(self, repository, path) -> ExportReport:
        """Restore traces from a JSONL export file."""
        return import_traces(repository, path)

    def ship_log_file(self, path, sink: Sink) -> ShipReport:
        """Ship the lines of one JSONL log file to the sink."""
        return self.log_shipper.ship_file(path, sink)
