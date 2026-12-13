"""Segmentation validation: private by default, deny by default."""
from __future__ import annotations

from src.networking.config import PUBLIC_SEGMENTS, SEGMENTS


def validate_topology(services: dict) -> dict:
    """Check declared service placement against segmentation rules."""
    violations = []
    for name, segment in sorted(services.items()):
        if segment not in SEGMENTS:
            violations.append({"service": name, "segment": segment,
                               "rule": "unknown segment"})
        elif segment in PUBLIC_SEGMENTS:
            violations.append({"service": name, "segment": segment,
                               "rule": "only edge components may be public"})
    data_public = [n for n, s in services.items()
                   if s == "private-data" and n in PUBLIC_SEGMENTS]
    return {
        "status": "ok" if not violations else "violations",
        "segments": {seg: sorted(n for n, s in services.items() if s == seg)
                     for seg in SEGMENTS},
        "violations": violations,
        "data_services_public": data_public,
        "rule": "data components must never be internet-facing",
    }


def check_egress(host: str, allowlist: tuple) -> dict:
    """Controlled egress: deny unless the host matches the allowlist."""
    host = (host or "").strip().lower()
    if not host:
        return {"host": host, "allowed": False, "reason": "empty host"}
    allowed = any(host == suffix or host.endswith("." + suffix)
                  for suffix in allowlist)
    return {"host": host, "allowed": allowed,
            "reason": "allowlisted" if allowed else "deny by default",
            "tls_required": True}
