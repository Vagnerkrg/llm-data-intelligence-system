"""Planned failover: a checklist, never an execution.

The plan names the surviving replicas/zones and the ordered steps a
human (or a future, separately approved automation) would take.
``executes`` is always False and approval is always required.
"""
from __future__ import annotations

from src.ha.topology import assess_service


def failover_plan(service: dict, failed_zone: str | None = None,
                  min_replicas: int = 2, min_zones: int = 2) -> dict:
    replicas = [r for r in (service.get("replicas") or [])
                if isinstance(r, dict)]
    healthy = [r for r in replicas if r.get("healthy", True)]
    survivors = [r for r in healthy
                 if failed_zone is None
                 or str(r.get("zone") or "zone-unknown") != failed_zone]
    assessment = assess_service(service, min_replicas, min_zones)
    if not replicas:
        return {"service": service.get("name") or "unnamed",
                "status": "insufficient data", "executes": False,
                "requires_human_approval": True, "steps": [],
                "survivors": []}
    steps = [
        "confirm the failure is real (health checks failing, not a "
        "single probe)",
        "stop sending new traffic to the failed replicas/zone",
    ]
    if survivors:
        steps.append(
            "shift traffic to surviving healthy replicas: "
            + ", ".join(str(r.get("id") or "?") for r in survivors))
        steps.append("watch error rate and latency on the survivors "
                     "before declaring the failover complete")
        steps.append("restore redundancy (replacement replicas in a "
                     "healthy zone) before returning to normal")
        status = "plan ready"
    else:
        steps.append("no healthy survivor: declare downtime, restore "
                     "from backup/runbook instead of failing over")
        status = "no survivor"
    return {
        "service": service.get("name") or "unnamed",
        "status": status,
        "failed_zone": failed_zone,
        "survivors": [str(r.get("id") or "?") for r in survivors],
        "redundancy_before": assessment["status"],
        "steps": steps,
        "executes": False,
        "requires_human_approval": True,
    }
