"""Telemetry policy configuration (LLM_TELEMETRY_*), stdlib."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _parse_json(raw: str, default):
    try:
        value = json.loads(raw) if raw.strip() else default
    except (ValueError, TypeError):
        return default
    return value if type(value) is type(default) else default


@dataclass
class TelemetryConfig:
    environment: str = "development"
    data_dir: str = "data/telemetry"
    # Declared signal catalog, e.g.:
    # [{"name": "http_requests_total", "kind": "metric",
    #   "metric_type": "counter", "unit": "1", "owner": "api",
    #   "purpose": "traffic volume",
    #   "labels": {"method": 7, "status_class": 5},
    #   "retention_days": 90},
    #  {"name": "app_log", "kind": "log", "level": "info",
    #   "structured": true, "owner": "api", "purpose": "diagnosis",
    #   "fields": ["timestamp", "level", "message", "trace_id"],
    #   "retention_days": 30},
    #  {"name": "ask_request", "kind": "trace", "owner": "api",
    #   "purpose": "request flow", "sampling_rate": 0.1,
    #   "keep_errors": true, "retention_days": 14}]
    signals: list = field(default_factory=list)
    # Declared pipeline, e.g. {"stages": ["collect", "redact",
    # "sample", "export", "store"], "exporter": "otlp",
    # "backpressure": "drop_oldest", "queue_capacity": 10000}
    pipeline: dict = field(default_factory=dict)
    # Declared budgets; None = not declared -> "insufficient data".
    max_cardinality_per_metric: int | None = None
    max_total_series: int | None = None
    cost_monthly: float = 0.0  # local model, no paid service

    @classmethod
    def from_env(cls) -> "TelemetryConfig":
        def _int(name):
            raw = os.environ.get(name, "").strip()
            try:
                return int(raw) if raw else None
            except ValueError:
                return None

        return cls(
            environment=os.environ.get("LLM_TELEMETRY_ENVIRONMENT",
                                       "development"),
            data_dir=os.environ.get("LLM_TELEMETRY_DATA_DIR",
                                    "data/telemetry"),
            signals=_parse_json(os.environ.get("LLM_TELEMETRY_SIGNALS", ""), []),
            pipeline=_parse_json(os.environ.get("LLM_TELEMETRY_PIPELINE", ""), {}),
            max_cardinality_per_metric=_int(
                "LLM_TELEMETRY_MAX_CARDINALITY_PER_METRIC"),
            max_total_series=_int("LLM_TELEMETRY_MAX_TOTAL_SERIES"),
        )
