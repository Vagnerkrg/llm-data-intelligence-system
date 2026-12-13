"""Autoscaling platform facade (V1.32 #160)."""
from __future__ import annotations

import time

from .alerts import evaluate_alerts
from .config import AutoscalingConfig, POOLS, load_autoscaling_config
from .controller import AutoscalingController
from .metrics import AutoscalingSample, utcnow_iso
from .reports import REPORT_NAMES, build_report
from .store import AutoscalingStore


class AutoscalingPlatform:
    def __init__(self, config: AutoscalingConfig | None = None):
        self.config = config or load_autoscaling_config()
        self.controller = AutoscalingController(self.config)
        self.store = AutoscalingStore(self.config.data_dir)
        self._failures = 0

    def record_sample(self, sample: AutoscalingSample) -> dict:
        sample.validate()
        data = sample.to_dict()
        data.setdefault("timestamp", utcnow_iso())
        self.store.record_sample(data)
        return {"recorded": True, "sample": data}

    def analyze(self, sample: AutoscalingSample | None = None,
                freeze: bool = False, now: float | None = None) -> dict:
        if sample is None:
            rows = self.store.samples()
            if not rows:
                return {"status": "insufficient data", "decisions": []}
            sample = AutoscalingSample.from_dict(rows[-1])
        else:
            self.record_sample(sample)
        now = time.time() if now is None else now
        decisions = []
        for pool in POOLS:
            decision = self.controller.decide(pool, sample, now,
                                              freeze=freeze)
            self.store.record_event(decision.to_dict())
            decisions.append(decision.to_dict())
        return {"status": "ok", "decisions": decisions,
                "alerts": evaluate_alerts(self.config, sample,
                                          self._failures)}

    def record_scaling_failure(self, pool: str, detail: str) -> dict:
        if pool not in POOLS:
            raise ValueError(f"unknown pool: {pool}")
        self._failures += 1
        event = {"pool": pool, "action": "scaling_failure",
                 "detail": detail, "timestamp": utcnow_iso()}
        self.store.record_event(event)
        return event

    def dashboard(self) -> dict:
        rows = self.store.samples()
        latest = rows[-1] if rows else {}
        events = self.store.events()
        total = sum(self.config.pool_limits(p).current_instances
                    for p in POOLS)
        return {
            "environment": self.config.environment,
            "current_instances": total,
            "desired_instances": {
                p: self.config.pool_limits(p).current_instances
                for p in POOLS},
            "cpu_percent": latest.get("cpu_percent"),
            "memory_percent": latest.get("memory_percent"),
            "queue_depth": latest.get("queue_depth"),
            "latency_p95_ms": latest.get("latency_p95_ms"),
            "throughput_per_minute": latest.get("throughput_per_minute"),
            "scaling_events": len(events),
            "scaling_failures": self._failures,
            "capacity": {p: {"min": self.config.pool_limits(p).min_instances,
                             "max": self.config.pool_limits(p).max_instances}
                         for p in POOLS},
            "cost_monthly": self.config.monthly_cost(total),
            "samples": len(rows),
            "status": "ok" if rows else "insufficient data",
        }

    def report(self, name: str) -> dict:
        if name not in REPORT_NAMES:
            raise ValueError(f"unknown autoscaling report: {name}")
        return build_report(name, self.config, self.store.samples(),
                            self.store.events())

    def recovery_plan(self, scenario: str) -> dict:
        return AutoscalingController.recovery_plan(scenario)
