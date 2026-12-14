"""Validação de declarações de saúde (issue #127).

Nada é sondado: definições, observações, métricas e verificações são
declaradas pelo operador. Sem declaração fresca, o estado é unknown /
"insufficient data" — nunca healthy por suposição.
"""
from __future__ import annotations
import re
from datetime import datetime, timezone
from .config import CHECK_TYPES, COMPONENTS

_SECRET = re.compile(r"(secret|password|passwd|token|api[_-]?key|credential|private[_-]?key|authorization)", re.I)
METRIC_FIELDS = ("requests", "errors", "latency_p95_ms", "throughput_rps",
                 "active_executions", "failed_executions", "timeouts",
                 "cpu_percent", "memory_percent", "storage_percent",
                 "dependency_failures", "uptime_seconds")
VERIFICATION_KINDS = ("deployment_health", "smoke", "availability", "api",
                      "ui", "cognitive", "monitoring", "alert", "failure", "recovery")

def reject_secret_fields(payload, _path=""):
    if isinstance(payload, dict):
        for key, value in payload.items():
            if _SECRET.search(str(key)):
                raise ValueError(f"secret-like field rejected: {_path}{key}")
            reject_secret_fields(value, f"{_path}{key}.")
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            reject_secret_fields(item, _path)
    return payload

def parse_time(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp required (ISO-8601)")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def _req(payload, *fields):
    for f in fields:
        if payload.get(f) in (None, "", []):
            raise ValueError(f"{f} is required")

def validate_check(payload, max_timeout_ms):
    reject_secret_fields(payload)
    _req(payload, "component", "check_type", "name", "owner", "declared_by")
    if payload["component"] not in COMPONENTS:
        raise ValueError(f"unknown component: {payload['component']}")
    if payload["check_type"] not in CHECK_TYPES:
        raise ValueError(f"unknown check_type: {payload['check_type']}")
    timeout = int(payload.get("timeout_ms", 1000))
    if timeout <= 0 or timeout > max_timeout_ms:
        raise ValueError("timeout_ms must be positive and within the configured cap (checks stay fast)")
    link = payload.get("runbook_link")
    if link and not (str(link).startswith("https://") or str(link).startswith("docs/")):
        raise ValueError("runbook_link must be https:// or docs/ path")
    return {**payload, "timeout_ms": timeout, "critical": bool(payload.get("critical", True))}

def validate_observation(payload):
    reject_secret_fields(payload)
    _req(payload, "component", "check_type", "status", "observed_at", "declared_by")
    if payload["component"] not in COMPONENTS:
        raise ValueError(f"unknown component: {payload['component']}")
    if payload["check_type"] not in CHECK_TYPES:
        raise ValueError(f"unknown check_type: {payload['check_type']}")
    if payload["status"] not in ("pass", "fail", "degraded"):
        raise ValueError("status must be pass, fail or degraded")
    parse_time(payload["observed_at"])
    if payload.get("latency_ms") is not None and float(payload["latency_ms"]) < 0:
        raise ValueError("latency_ms cannot be negative")
    return dict(payload)

def validate_metrics(payload):
    reject_secret_fields(payload)
    _req(payload, "observed_at", "declared_by")
    parse_time(payload["observed_at"])
    present = [f for f in METRIC_FIELDS if payload.get(f) is not None]
    if not present:
        raise ValueError("at least one declared metric is required")
    for f in present:
        if float(payload[f]) < 0:
            raise ValueError(f"{f} cannot be negative")
    if payload.get("errors") is not None and payload.get("requests") is not None \
            and float(payload["errors"]) > float(payload["requests"]):
        raise ValueError("errors cannot exceed requests")
    return dict(payload)

def validate_threshold(payload):
    reject_secret_fields(payload)
    _req(payload, "metric", "owner", "declared_by")
    if payload["metric"] not in METRIC_FIELDS and payload["metric"] not in ("error_rate", "success_rate"):
        raise ValueError(f"unknown metric: {payload['metric']}")
    if payload.get("warning") is None and payload.get("critical") is None:
        raise ValueError("warning and/or critical threshold required")
    direction = payload.get("direction", "above")
    if direction not in ("above", "below"):
        raise ValueError("direction must be above or below")
    w, c = payload.get("warning"), payload.get("critical")
    if w is not None and c is not None:
        if direction == "above" and float(c) < float(w):
            raise ValueError("critical must be >= warning when direction=above")
        if direction == "below" and float(c) > float(w):
            raise ValueError("critical must be <= warning when direction=below")
    return {**payload, "direction": direction}

def validate_verification(payload):
    reject_secret_fields(payload)
    _req(payload, "kind", "steps", "expected", "declared_by")
    if payload["kind"] not in VERIFICATION_KINDS:
        raise ValueError(f"unknown verification kind: {payload['kind']}")
    if not isinstance(payload["steps"], list) or not payload["steps"]:
        raise ValueError("steps must be a non-empty list")
    result = payload.get("result")
    if result is not None:
        if result not in ("pass", "fail"):
            raise ValueError("result must be pass or fail")
        _req(payload, "evidence", "verified_by", "verified_at")
        parse_time(payload["verified_at"])
    return dict(payload)
