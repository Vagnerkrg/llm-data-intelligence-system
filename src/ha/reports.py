"""Text reports for the HA model."""
from __future__ import annotations

REPORT_NAMES = ("summary",)


def build_report(name: str, dashboard: dict) -> dict:
    if name not in REPORT_NAMES:
        return {"status": "unknown report", "available": list(REPORT_NAMES)}
    lines = [f"HA status: {dashboard.get('ha_status')}"]
    for service in dashboard.get("services", []):
        lines.append(
            f"- {service['service']}: {service['status']} "
            f"({service['replicas_healthy']}/"
            f"{service['replicas_declared']} healthy, zones: "
            f"{', '.join(service['zones_healthy']) or 'none'})")
        for finding in service.get("findings", []):
            lines.append(f"  ! {finding}")
    if not dashboard.get("services"):
        lines.append("- no services declared (insufficient data)")
    lines.append("Monthly cost: 0.0 (local model, recommendation-only)")
    return {"report": name, "text": "\n".join(lines)}
