"""Signal catalog validation: logs, metrics, traces (declared only)."""
from __future__ import annotations

KINDS = {"log", "metric", "trace"}
METRIC_TYPES = {"counter", "gauge", "histogram", "summary"}
LOG_LEVELS = {"debug", "info", "warning", "error", "critical"}
# Fields/labels that must never appear in telemetry: secrets and
# unbounded identifiers (cardinality + privacy).
FORBIDDEN_FIELDS = {
    "password", "token", "api_key", "secret", "authorization",
    "cookie", "cpf", "email", "phone",
}
HIGH_CARDINALITY_LABELS = {
    "user_id", "request_id", "trace_id", "session_id", "email",
    "ip", "url", "path_raw", "prompt", "document_id",
}
CORRELATION_FIELDS = {"trace_id", "request_id"}


def validate_signal(signal: dict) -> list[str]:
    """Return policy violations for one declared signal."""
    issues = []
    name = signal.get("name")
    kind = signal.get("kind")
    if not name:
        issues.append("signal without name")
    if kind not in KINDS:
        issues.append(f"{name}: kind must be one of {sorted(KINDS)}")
        return issues
    if not signal.get("owner"):
        issues.append(f"{name}: owner is required")
    if not signal.get("purpose"):
        issues.append(f"{name}: purpose is required (no telemetry "
                      "without a question it answers)")

    if kind == "log":
        if signal.get("level", "info") not in LOG_LEVELS:
            issues.append(f"{name}: invalid log level")
        if not signal.get("structured"):
            issues.append(f"{name}: logs must be structured")
        fields = set(signal.get("fields") or [])
        bad = fields & FORBIDDEN_FIELDS
        if bad:
            issues.append(f"{name}: forbidden log fields {sorted(bad)}")
        if not (fields & CORRELATION_FIELDS):
            issues.append(f"{name}: log needs a correlation field "
                          "(trace_id or request_id)")

    if kind == "metric":
        if signal.get("metric_type") not in METRIC_TYPES:
            issues.append(f"{name}: metric_type must be one of "
                          f"{sorted(METRIC_TYPES)}")
        if not signal.get("unit"):
            issues.append(f"{name}: unit is required")
        labels = signal.get("labels") or {}
        bad = set(labels) & (HIGH_CARDINALITY_LABELS | FORBIDDEN_FIELDS)
        if bad:
            issues.append(f"{name}: high-cardinality/forbidden labels "
                          f"{sorted(bad)}")
        for label, cardinality in labels.items():
            if not isinstance(cardinality, int) or cardinality < 1:
                issues.append(f"{name}: label {label} needs a declared "
                              "positive cardinality")

    if kind == "trace":
        rate = signal.get("sampling_rate")
        if rate is not None and not (0.0 <= float(rate) <= 1.0):
            issues.append(f"{name}: sampling_rate must be within [0, 1]")
        attrs = set(signal.get("attributes") or [])
        bad = attrs & FORBIDDEN_FIELDS
        if bad:
            issues.append(f"{name}: forbidden span attributes {sorted(bad)}")
    return issues


def validate_catalog(signals: list[dict]) -> dict:
    if not signals:
        return {"status": "insufficient data", "signals": 0,
                "issues": ["no signals declared"]}
    names = [s.get("name") for s in signals]
    issues = []
    duplicates = {n for n in names if names.count(n) > 1}
    if duplicates:
        issues.append(f"duplicate signal names {sorted(duplicates)}")
    for signal in signals:
        issues.extend(validate_signal(signal))
    by_kind = {k: sum(1 for s in signals if s.get("kind") == k)
               for k in sorted(KINDS)}
    return {"status": "ok" if not issues else "violations",
            "signals": len(signals), "by_kind": by_kind,
            "issues": issues}
