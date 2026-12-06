"""Dashboards as code.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Dashboards are defined once, in code, as panels over canonical
metric names — never by clicking in a UI. The same definition
renders two ways: the observability API returns it as JSON, and
``to_grafana_json`` exports a minimal Grafana dashboard (title,
panels, Prometheus expressions) that a free, self-hosted Grafana
can import without edits.

Panels that reference metrics from issues not landed yet (queue
and cache from #158, managed data from #157/#156) are defined
with the metric name they will use and marked forward-compatible:
the dashboard exists before the data does, and starts showing
data the moment the metric lands. No panel invents a metric that
has no owner issue.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Panel:
    """One panel of a dashboard."""

    title: str
    metric: str
    visualization: str  # "timeseries" | "stat" | "table" | "gauge"
    description: str
    threshold: Optional[float] = None

    def to_dict(self) -> Dict[str, object]:
        """Return a JSON-compatible dictionary."""
        payload: Dict[str, object] = {
            "title": self.title,
            "metric": self.metric,
            "visualization": self.visualization,
            "description": self.description,
        }
        if self.threshold is not None:
            payload["threshold"] = self.threshold
        return payload


@dataclass(frozen=True)
class Dashboard:
    """One dashboard definition."""

    key: str
    title: str
    description: str
    panels: List[Panel] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        """Return a JSON-compatible dictionary."""
        return {
            "key": self.key,
            "title": self.title,
            "description": self.description,
            "panels": [panel.to_dict() for panel in self.panels],
        }

    def to_json(self) -> str:
        """Return a JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def to_grafana_json(self) -> Dict[str, object]:
        """Return a minimal Grafana dashboard definition."""
        return {
            "title": self.title,
            "uid": f"llm-{self.key}",
            "tags": ["llm", "observability"],
            "timezone": "browser",
            "panels": [
                {
                    "title": panel.title,
                    "type": _grafana_type(panel.visualization),
                    "targets": [{"expr": panel.metric}],
                    "description": panel.description,
                }
                for panel in self.panels
            ],
        }


def _grafana_type(visualization: str) -> str:
    """Map a panel visualization to a Grafana panel type."""
    mapping = {
        "timeseries": "timeseries",
        "stat": "stat",
        "table": "table",
        "gauge": "gauge",
    }
    if visualization not in mapping:
        raise ValueError(
            f"unknown visualization {visualization!r}."
        )
    return mapping[visualization]


def default_dashboards() -> List[Dashboard]:
    """Return the dashboard catalog (issue #159)."""
    return [
        Dashboard(
            key="executive",
            title="Executive Dashboard",
            description="Service health and SLOs at a glance.",
            panels=[
                Panel(
                    title="Execution success rate",
                    metric="success_rate",
                    visualization="stat",
                    description="Share of successful executions.",
                    threshold=0.99,
                ),
                Panel(
                    title="Error budget remaining",
                    metric="error_budget_remaining",
                    visualization="gauge",
                    description="Remaining error budget for the window.",
                ),
                Panel(
                    title="Firing alerts",
                    metric="alerts_firing",
                    visualization="stat",
                    description="Alerts currently firing.",
                ),
            ],
        ),
        Dashboard(
            key="application",
            title="Application Dashboard",
            description="Executions, stages and outcomes.",
            panels=[
                Panel(
                    title="Executions total",
                    metric="executions_total",
                    visualization="timeseries",
                    description="Executions over time.",
                ),
                Panel(
                    title="Execution duration p95",
                    metric="execution_duration_ms",
                    visualization="timeseries",
                    description="p95 execution duration in ms.",
                    threshold=2000.0,
                ),
                Panel(
                    title="Executions failed",
                    metric="executions_failed",
                    visualization="timeseries",
                    description="Failed executions over time.",
                ),
            ],
        ),
        Dashboard(
            key="api",
            title="API Dashboard",
            description="API traffic, latency and errors.",
            panels=[
                Panel(
                    title="Request latency p95",
                    metric="execution_duration_ms",
                    visualization="timeseries",
                    description="p95 latency of API executions.",
                    threshold=2000.0,
                ),
                Panel(
                    title="Error rate",
                    metric="failure_rate",
                    visualization="timeseries",
                    description="Share of failed executions.",
                    threshold=0.01,
                ),
                Panel(
                    title="Rate limited requests",
                    metric="errors_total",
                    visualization="stat",
                    description="Total errors recorded.",
                ),
            ],
        ),
        Dashboard(
            key="cognitive",
            title="Cognitive Dashboard",
            description="Reasoning, planning, evaluation and learning.",
            panels=[
                Panel(
                    title="Reasoning duration",
                    metric="reasoning_duration_ms",
                    visualization="timeseries",
                    description="Reasoning stage duration in ms.",
                ),
                Panel(
                    title="Planning duration",
                    metric="planning_duration_ms",
                    visualization="timeseries",
                    description="Planning stage duration in ms.",
                ),
                Panel(
                    title="Evaluation score",
                    metric="evaluation_score",
                    visualization="timeseries",
                    description="Cognitive evaluation scores.",
                ),
                Panel(
                    title="Learning signals",
                    metric="learning_signals_total",
                    visualization="stat",
                    description="Learning signals generated.",
                ),
            ],
        ),
        Dashboard(
            key="infrastructure",
            title="Infrastructure Dashboard",
            description="Host resources and service availability.",
            panels=[
                Panel(
                    title="CPU usage",
                    metric="llm_process_cpu_percent",
                    visualization="timeseries",
                    description="Host CPU usage percent.",
                    threshold=85.0,
                ),
                Panel(
                    title="Memory usage",
                    metric="llm_process_memory_percent",
                    visualization="timeseries",
                    description="Host memory usage percent.",
                    threshold=85.0,
                ),
                Panel(
                    title="Disk usage",
                    metric="llm_process_disk_percent",
                    visualization="gauge",
                    description="Host disk usage percent.",
                    threshold=90.0,
                ),
            ],
        ),
        Dashboard(
            key="database",
            title="Database Dashboard",
            description="Database health and usage (forward-compatible).",
            panels=[
                Panel(
                    title="Database availability",
                    metric="database_up",
                    visualization="stat",
                    description="Database dependency status (1 = up).",
                ),
                Panel(
                    title="Database errors",
                    metric="database_errors_total",
                    visualization="timeseries",
                    description="Database errors over time.",
                ),
            ],
        ),
        Dashboard(
            key="queue",
            title="Queue Dashboard",
            description="Queue depth and failures (issue #158).",
            panels=[
                Panel(
                    title="Queue depth",
                    metric="queue_depth",
                    visualization="timeseries",
                    description="Messages waiting in the queue.",
                ),
                Panel(
                    title="Queue failures",
                    metric="queue_failures_total",
                    visualization="timeseries",
                    description="Queue failures over time.",
                ),
            ],
        ),
        Dashboard(
            key="cache",
            title="Cache Dashboard",
            description="Cache hits and evictions (issue #158).",
            panels=[
                Panel(
                    title="Cache hit rate",
                    metric="cache_hit_rate",
                    visualization="stat",
                    description="Share of cache hits.",
                ),
                Panel(
                    title="Cache evictions",
                    metric="cache_evictions_total",
                    visualization="timeseries",
                    description="Cache evictions over time.",
                ),
            ],
        ),
        Dashboard(
            key="security",
            title="Security Dashboard",
            description="Authentication, denials and audit events.",
            panels=[
                Panel(
                    title="Denied attempts",
                    metric="security_denied_total",
                    visualization="timeseries",
                    description="Denied security attempts over time.",
                ),
                Panel(
                    title="Audit events",
                    metric="audit_events_total",
                    visualization="stat",
                    description="Audit events recorded.",
                ),
            ],
        ),
        Dashboard(
            key="cost",
            title="Cost Dashboard",
            description="Monitoring usage and budget.",
            panels=[
                Panel(
                    title="Monitoring cost",
                    metric="monitoring_cost_total",
                    visualization="stat",
                    description="Accrued monitoring cost (local accounting).",
                ),
                Panel(
                    title="Budget usage",
                    metric="cost_budget_ratio",
                    visualization="gauge",
                    description="Share of the monitoring budget used.",
                    threshold=1.0,
                ),
                Panel(
                    title="Log volume",
                    metric="logs_total",
                    visualization="timeseries",
                    description="Log records shipped.",
                ),
            ],
        ),
    ]


def get_dashboard(key: str) -> Dashboard:
    """Return one dashboard by key, or raise ValueError."""
    for dashboard in default_dashboards():
        if dashboard.key == key:
            return dashboard
    raise ValueError(f"unknown dashboard {key!r}.")


def list_dashboards() -> List[Dashboard]:
    """Return the dashboard catalog."""
    return default_dashboards()
