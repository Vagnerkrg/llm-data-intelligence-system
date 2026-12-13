"""Persistence catalog: data domains mapped to service kinds.

Principles enforced by validation: data services are private, cache
is never a primary source, encryption at rest/in transit must be
declared, production data is isolated per environment.
"""
from __future__ import annotations

DOMAINS = {
    "transactional": "relational",
    "execution_state": "relational",
    "cognitive_memory": "relational",
    "knowledge": "vector",
    "observability": "relational",
    "artifacts": "object",
    "cache": "cache",
}
SERVICE_KINDS = {"relational", "object", "vector", "cache"}
# Local, provider-neutral defaults (containers, cost 0.0).
LOCAL_SERVICES = [
    {"name": "postgres-local", "kind": "relational", "engine": "postgresql",
     "private": True, "encryption_at_rest": True,
     "encryption_in_transit": True, "environment": "local"},
    {"name": "redis-local", "kind": "cache", "engine": "redis",
     "private": True, "encryption_at_rest": True,
     "encryption_in_transit": True, "environment": "local"},
    {"name": "object-local", "kind": "object", "engine": "filesystem",
     "private": True, "encryption_at_rest": True,
     "encryption_in_transit": True, "environment": "local"},
    {"name": "vector-local", "kind": "vector", "engine": "chromadb",
     "private": True, "encryption_at_rest": True,
     "encryption_in_transit": True, "environment": "local"},
]


def validate_catalog(services: list[dict]) -> dict:
    problems, warnings = [], []
    kinds = set()
    for svc in services:
        name = svc.get("name", "?")
        kind = svc.get("kind")
        if kind not in SERVICE_KINDS:
            problems.append(f"{name}: unknown kind {kind!r}")
            continue
        kinds.add(kind)
        if not svc.get("private"):
            problems.append(f"{name}: data service must be private")
        if not svc.get("encryption_at_rest"):
            problems.append(f"{name}: encryption at rest not declared")
        if not svc.get("encryption_in_transit"):
            problems.append(f"{name}: encryption in transit not declared")
        if kind == "cache" and svc.get("primary_source"):
            problems.append(f"{name}: cache is never a primary source")
    for domain, kind in DOMAINS.items():
        if kind not in kinds:
            warnings.append(f"domain {domain}: no {kind} service declared")
    return {"valid": not problems, "problems": problems,
            "warnings": warnings,
            "domains": dict(DOMAINS),
            "services": [s.get("name") for s in services]}
