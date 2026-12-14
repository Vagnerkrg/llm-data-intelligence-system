"""Declared service registry and discovery (logical names only)."""
from __future__ import annotations

from src.service_comm.versioning import is_compatible, parse_version

# Kinds that must never be publicly exposed.
PRIVATE_ONLY_KINDS = {"database", "storage", "cache", "agent-runtime",
                      "cognitive", "observability"}
VALID_VISIBILITY = {"public", "private"}
VALID_PROTOCOLS = {"https", "http", "grpc", "amqp", "redis", "postgres"}


def validate_registry(services: list) -> dict:
    if not services:
        return {"status": "insufficient data", "services": 0,
                "violations": [], "warnings": []}
    violations, warnings, seen = [], [], set()
    for svc in services:
        name = svc.get("name")
        if not name:
            violations.append("service without declared name")
            continue
        if name in seen:
            violations.append(f"duplicate service name: {name}")
        seen.add(name)
        visibility = svc.get("visibility", "private")
        if visibility not in VALID_VISIBILITY:
            violations.append(f"{name}: invalid visibility {visibility!r}")
        if svc.get("kind") in PRIVATE_ONLY_KINDS and visibility == "public":
            violations.append(
                f"{name}: kind {svc.get('kind')} must stay private")
        protocol = svc.get("protocol")
        if protocol and protocol not in VALID_PROTOCOLS:
            warnings.append(f"{name}: undeclared protocol {protocol!r}")
        if visibility == "public" and protocol == "http":
            violations.append(f"{name}: public service without TLS")
        if parse_version(svc.get("version")) is None:
            warnings.append(f"{name}: version not declared/invalid")
        for ep in svc.get("endpoints", []) or []:
            if parse_version(ep.get("version")) is None:
                warnings.append(
                    f"{name}.{ep.get('name')}: endpoint version missing")
    return {"status": "violations" if violations else "ok",
            "services": len(seen), "violations": violations,
            "warnings": warnings}


def discover(services: list, name: str,
             requires_version: str | None = None) -> dict:
    """Resolve a logical service name from the declared registry.

    No DNS, no sockets: undeclared service = insufficient data.
    """
    matches = [s for s in services if s.get("name") == name]
    if not matches:
        return {"status": "insufficient data", "service": name,
                "reason": "service not declared in registry"}
    svc = matches[0]
    result = {"status": "found", "service": name,
              "version": svc.get("version"),
              "visibility": svc.get("visibility", "private"),
              "healthy": svc.get("healthy"),
              "endpoints": [e.get("name")
                            for e in svc.get("endpoints", []) or []]}
    if svc.get("healthy") is False:
        result["status"] = "unhealthy"
    if requires_version:
        compat = is_compatible(svc.get("version"), requires_version)
        result["compatibility"] = compat
        if compat["status"] == "incompatible":
            result["status"] = "incompatible"
    return result
