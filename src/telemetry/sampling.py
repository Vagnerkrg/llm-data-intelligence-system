"""Sampling policy: head/tail, error retention (declared rates)."""
from __future__ import annotations


def assess_sampling(signals: list[dict]) -> dict:
    traces = [s for s in signals if s.get("kind") == "trace"]
    if not traces:
        return {"status": "insufficient data",
                "detail": "no traces declared"}
    issues = []
    declared = {}
    for trace in traces:
        rate = trace.get("sampling_rate")
        declared[trace.get("name")] = rate
        if rate is None:
            issues.append(f"{trace.get('name')}: sampling_rate not "
                          "declared (defaulting to 100% is a cost "
                          "decision, declare it)")
        elif not (0.0 <= float(rate) <= 1.0):
            issues.append(f"{trace.get('name')}: sampling_rate "
                          "outside [0, 1]")
        if rate is not None and float(rate) < 1.0 \
                and not trace.get("keep_errors"):
            issues.append(f"{trace.get('name')}: sampled traces must "
                          "keep error traces (keep_errors)")
        if trace.get("strategy", "head") not in ("head", "tail"):
            issues.append(f"{trace.get('name')}: strategy must be "
                          "head or tail")
    return {"status": "ok" if not issues else "violations",
            "declared_rates": declared, "issues": issues}
