"""Activation criteria, roles and return-to-operation checklists."""
from __future__ import annotations

from src.bc.config import SEVERITIES

# Roles in an incident. Names are declared by the operator; an
# unassigned role is reported as a gap, never filled by assumption.
ROLES = {
    "incident_lead": "Declares activation, owns decisions and stand-down.",
    "technical_lead": "Owns diagnosis, mitigation and recovery steps.",
    "communications_lead": "Owns internal/customer/public updates.",
    "scribe": "Records timeline, decisions and follow-ups.",
}

RETURN_CHECKLIST = (
    "critical functions verified healthy",
    "data integrity checked (DR verify, #152)",
    "monitoring and alerts back to normal thresholds",
    "stakeholders notified of return to operation",
    "incident timeline recorded",
    "follow-up actions opened",
)


def evaluate_activation(severity: str, downtime_minutes: float | None,
                        threshold_minutes: float | None,
                        critical_functions_down: list[str]) -> dict:
    """Recommend BC activation from declared criteria only."""
    if severity not in SEVERITIES:
        return {"activate": None, "status": "insufficient data",
                "reason": f"unknown severity: {severity}"}
    reasons = []
    if severity == "critical" and critical_functions_down:
        reasons.append("critical severity with critical functions down")
    if (downtime_minutes is not None and threshold_minutes is not None
            and downtime_minutes >= threshold_minutes):
        reasons.append(
            f"downtime {downtime_minutes}min >= declared threshold "
            f"{threshold_minutes}min")
    if threshold_minutes is None and not reasons:
        return {"activate": None, "status": "insufficient data",
                "reason": "activation threshold not declared "
                          "(LLM_BC_ACTIVATION_THRESHOLD_MINUTES)"}
    return {"activate": bool(reasons), "status": "ok", "reasons": reasons,
            "severity": severity,
            "critical_functions_down": list(critical_functions_down)}


def assign_roles(assignments: dict) -> dict:
    """Validate role assignments; report unassigned roles as gaps."""
    assigned = {r: assignments.get(r) for r in ROLES}
    gaps = [r for r, person in assigned.items() if not person]
    return {"roles": {r: {"person": assigned[r],
                          "responsibility": ROLES[r]} for r in ROLES},
            "unassigned": gaps,
            "status": "ok" if not gaps else "gaps"}


def return_to_operation(completed: list[str]) -> dict:
    """Check the return-to-operation checklist; never auto-completes."""
    done = [c for c in RETURN_CHECKLIST if c in completed]
    pending = [c for c in RETURN_CHECKLIST if c not in completed]
    unknown = [c for c in completed if c not in RETURN_CHECKLIST]
    return {"ready": not pending, "completed": done, "pending": pending,
            "unknown_items": unknown}
