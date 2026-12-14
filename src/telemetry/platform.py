"""Telemetry policy facade (issue #135)."""
from __future__ import annotations

from .cardinality import assess_cardinality
from .config import TelemetryConfig
from .correlation import assess_correlation
from .pipeline import validate_pipeline
from .retention import assess_retention
from .sampling import assess_sampling
from .signals import validate_catalog
from .store import TelemetryStore


class TelemetryPlatform:
    def __init__(self, config: TelemetryConfig | None = None):
        self.config = config or TelemetryConfig.from_env()
        self.store = TelemetryStore(self.config.data_dir)

    def assess(self, signals: list[dict] | None = None,
               pipeline: dict | None = None) -> dict:
        signals = self.config.signals if signals is None else signals
        pipeline = self.config.pipeline if pipeline is None else pipeline
        sections = {
            "catalog": validate_catalog(signals),
            "pipeline": validate_pipeline(pipeline),
            "cardinality": assess_cardinality(
                signals, self.config.max_cardinality_per_metric,
                self.config.max_total_series),
            "sampling": assess_sampling(signals),
            "retention": assess_retention(signals),
            "correlation": assess_correlation(signals, pipeline),
        }
        statuses = [s["status"] for s in sections.values()]
        if any(s in ("violations", "over budget") for s in statuses):
            verdict = "violations"
        elif any(s == "insufficient data" for s in statuses):
            verdict = "insufficient data"
        else:
            verdict = "ok"
        result = {"verdict": verdict, "sections": sections,
                  "cost_monthly": self.config.cost_monthly,
                  "environment": self.config.environment}
        self.store.record("assess", {"verdict": verdict})
        return result

    def dashboard(self) -> dict:
        result = self.assess()
        return {"verdict": result["verdict"],
                "signals_declared": len(self.config.signals),
                "section_status": {
                    name: section["status"]
                    for name, section in result["sections"].items()},
                "cost_monthly": self.config.cost_monthly}
