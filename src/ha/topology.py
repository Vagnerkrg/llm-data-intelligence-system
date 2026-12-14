"""Redundancy assessment over a declared topology.

A zone is a failure domain (provider-neutral concept). A service is
redundant when it has at least ``min_replicas`` healthy replicas
spread over at least ``min_zones`` zones, so losing one replica or
one whole zone still leaves a healthy replica serving.
"""
from __future__ import annotations


def _replicas(service: dict) -> list[dict]:
    replicas = service.get("replicas") or []
    return [r for r in replicas if isinstance(r, dict)]


def assess_service(service: dict, min_replicas: int = 2,
                   min_zones: int = 2) -> dict:
    replicas = _replicas(service)
    healthy = [r for r in replicas if r.get("healthy", True)]
    zones = sorted({str(r.get("zone") or "zone-unknown") for r in healthy})
    findings = []
    if not replicas:
        findings.append("no replicas declared")
    if len(healthy) < min_replicas:
        findings.append(
            f"only {len(healthy)} healthy replica(s), minimum is {min_replicas}")
    if healthy and len(zones) < min_zones:
        findings.append(
            f"healthy replicas in {len(zones)} zone(s), minimum is {min_zones} "
            "(single zone is a single point of failure)")
    # Survives losing the largest zone?
    per_zone: dict[str, int] = {}
    for r in healthy:
        zone = str(r.get("zone") or "zone-unknown")
        per_zone[zone] = per_zone.get(zone, 0) + 1
    survives_zone_loss = bool(healthy) and (
        len(healthy) - max(per_zone.values(), default=0)) >= 1
    if healthy and not survives_zone_loss:
        findings.append("losing the largest zone leaves no healthy replica")
    if not replicas:
        status = "insufficient data"
    elif findings:
        status = "at risk"
    else:
        status = "redundant"
    return {
        "service": service.get("name") or "unnamed",
        "status": status,
        "replicas_declared": len(replicas),
        "replicas_healthy": len(healthy),
        "zones_healthy": zones,
        "survives_single_replica_loss": len(healthy) >= 2,
        "survives_zone_loss": survives_zone_loss,
        "findings": findings,
    }


def assess_topology(services: list, min_replicas: int = 2,
                    min_zones: int = 2) -> dict:
    assessed = [assess_service(s, min_replicas, min_zones)
                for s in services if isinstance(s, dict)]
    if not assessed:
        status = "insufficient data"
    elif any(a["status"] == "insufficient data" for a in assessed):
        status = "insufficient data"
    elif any(a["status"] == "at risk" for a in assessed):
        status = "at risk"
    else:
        status = "redundant"
    return {"status": status, "services": assessed}
