"""Pipeline policy: stages, redaction, backpressure, exporter.

Declared model only — no collector runs, nothing is exported.
"""
from __future__ import annotations

REQUIRED_ORDER = ["collect", "redact", "sample", "export", "store"]
EXPORTERS = {"otlp", "file", "stdout", "prometheus_text"}
BACKPRESSURE = {"drop_oldest", "drop_newest", "block_with_timeout"}


def validate_pipeline(pipeline: dict) -> dict:
    if not pipeline:
        return {"status": "insufficient data",
                "issues": ["no pipeline declared"]}
    issues = []
    stages = pipeline.get("stages") or []
    positions = {stage: stages.index(stage) for stage in REQUIRED_ORDER
                 if stage in stages}
    for stage in ("collect", "redact", "export"):
        if stage not in positions:
            issues.append(f"missing required stage: {stage}")
    if ("redact" in positions and "export" in positions
            and positions["redact"] > positions["export"]):
        issues.append("redaction must happen before export")
    if ("sample" in positions and "export" in positions
            and positions["sample"] > positions["export"]):
        issues.append("sampling must happen before export "
                      "(do not pay to move data you will drop)")
    exporter = pipeline.get("exporter")
    if exporter not in EXPORTERS:
        issues.append(f"exporter must be provider-neutral, one of "
                      f"{sorted(EXPORTERS)}")
    if pipeline.get("endpoint_credentials"):
        issues.append("exporter credentials must come from the secret "
                      "store, never declared inline")
    backpressure = pipeline.get("backpressure")
    if backpressure not in BACKPRESSURE:
        issues.append("backpressure policy must be declared: "
                      f"{sorted(BACKPRESSURE)}")
    capacity = pipeline.get("queue_capacity")
    if capacity is None:
        issues.append("queue_capacity not declared "
                      "(unbounded queues are not allowed)")
    elif not isinstance(capacity, int) or capacity < 1:
        issues.append("queue_capacity must be a positive integer")
    return {"status": "ok" if not issues else "violations",
            "stages": stages, "exporter": exporter,
            "backpressure": backpressure, "issues": issues}
