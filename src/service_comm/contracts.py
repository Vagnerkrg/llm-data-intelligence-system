"""Consumer/provider contract checks from declared endpoints."""
from __future__ import annotations

from src.service_comm.versioning import is_compatible

IDEMPOTENT_METHODS = {"GET", "HEAD", "PUT", "DELETE", "OPTIONS"}


def check_contract(services: list, consumer: str, provider: str,
                   endpoint: str, requires_version: str | None = None,
                   method: str | None = None) -> dict:
    by_name = {s.get("name"): s for s in services}
    if consumer not in by_name or provider not in by_name:
        return {"status": "insufficient data",
                "reason": "consumer or provider not declared"}
    endpoints = {e.get("name"): e
                 for e in by_name[provider].get("endpoints", []) or []}
    if endpoint not in endpoints:
        return {"status": "broken",
                "reason": f"endpoint {endpoint} not declared by {provider}"}
    ep = endpoints[endpoint]
    if method and ep.get("method", "").upper() != method.upper():
        return {"status": "broken",
                "reason": f"method mismatch: declared {ep.get('method')}"}
    result = {"status": "ok", "consumer": consumer, "provider": provider,
              "endpoint": endpoint, "endpoint_version": ep.get("version"),
              "idempotent": ep.get("method", "").upper()
              in IDEMPOTENT_METHODS}
    if requires_version:
        compat = is_compatible(ep.get("version"), requires_version)
        result["compatibility"] = compat
        if compat["status"] != "compatible":
            result["status"] = compat["status"]
    return result
