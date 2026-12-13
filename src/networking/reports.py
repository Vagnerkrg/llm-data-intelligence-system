"""Networking reports from declared inputs only."""
from __future__ import annotations

from src.networking.platform import NetworkingPlatform

REPORT_NAMES = ("health", "connectivity", "security", "load-balancer",
                "capacity", "tls")


def build_report(platform: NetworkingPlatform, name: str,
                 backends: list[dict] | None = None,
                 certificates: list[dict] | None = None) -> dict:
    if name == "health":
        return {"dashboard": platform.dashboard(),
                "metrics": platform.metrics()}
    if name == "connectivity":
        return {"segments": platform.dashboard()["segments"],
                "egress_allowlist": list(platform.config.egress_allowlist),
                "note": "Egress deny-by-default; TLS required."}
    if name == "security":
        dash = platform.dashboard()
        return {"violations": dash["violations"],
                "network_health": dash["network_health"],
                "rule": "private by default, deny by default, "
                        "least privilege, no secrets in network logs"}
    if name == "load-balancer":
        return platform.select_backend(backends or [])
    if name == "capacity":
        return platform.capacity()
    if name == "tls":
        return platform.certificates(certificates or [])
    return {"status": "failed", "reason": f"unknown report: {name}",
            "reports": list(REPORT_NAMES)}
